# B2B Invoice Generation, Excel Export & Payment Code

## 1. INVOICE GENERATION (`/app/routes/b2b.py`)

```python
@b2b_bp.route('/invoice/generate', methods=['POST'])
@login_required
def generate_invoice():
    """Generate monthly consolidated invoice for an agency for the current billing period
    Allows regeneration until the billing period is closed"""
    try:
        agency_id = request.form.get('agency_id')
        billing_period_id = request.form.get('billing_period_id')
        
        if not agency_id:
            flash('Agency ID is required', 'danger')
            return redirect(url_for('b2b.dashboard'))
        
        agency = Customer.query.get_or_404(agency_id)
        
        # Get the billing period (use provided or current)
        if billing_period_id:
            billing_period = BillingPeriod.query.get_or_404(billing_period_id)
        else:
            billing_period = BillingPeriod.get_or_create_current()
        
        # Check if billing period is closed - prevent invoice generation if closed
        if billing_period.status == 'CLOSED':
            flash(f'Cannot generate invoice: Billing period {billing_period.period_name} is CLOSED', 'danger')
            return redirect(url_for('b2b.agency_detail', agency_id=agency_id, period_id=billing_period.id))
        
        # Calculate period dates from billing period
        period_start = datetime(billing_period.year, billing_period.month, 1).date()
        # Get last day of the month
        if billing_period.month == 12:
            period_end = datetime(billing_period.year + 1, 1, 1).date() - timedelta(days=1)
        else:
            period_end = datetime(billing_period.year, billing_period.month + 1, 1).date() - timedelta(days=1)
        
        # Get all confirmed B2B bookings for this agency in the billing period
        bookings = Booking.query.filter(
            Booking.customer_id == agency_id,
            Booking.booking_source == 'B2B',
            Booking.status == STATUS_CONFIRMED,
            Booking.billing_period_id == billing_period.id
        ).all()
        
        if not bookings:
            flash(f'No confirmed bookings found for {billing_period.period_name}', 'warning')
            return redirect(url_for('b2b.agency_detail', agency_id=agency_id, period_id=billing_period.id))
        
        # Check if there are existing invoices for this agency/period
        existing_invoices = AgencyInvoice.query.filter(
            AgencyInvoice.agency_id == agency_id,
            AgencyInvoice.period_start == period_start,
            AgencyInvoice.period_end == period_end
        ).all()
        
        # If regenerating, unlink bookings from old invoices
        if existing_invoices:
            for booking in bookings:
                booking.agency_invoice_id = None
            db.session.flush()
            flash(f'Regenerating invoice for {billing_period.period_name}', 'info')
        
        # Create new agency invoice
        invoice_number = AgencyInvoice.generate_invoice_number()
        agency_invoice = AgencyInvoice(
            invoice_number=invoice_number,
            agency_id=agency_id,
            billing_period_id=billing_period.id,
            period_start=period_start,
            period_end=period_end,
            payment_status='UNPAID'
        )
        
        db.session.add(agency_invoice)
        db.session.flush()  # Get invoice ID
        
        # Link bookings to this new invoice
        total_amount = 0
        for booking in bookings:
            booking.agency_invoice_id = agency_invoice.id
            total_amount += booking.total_amount
        
        agency_invoice.total_amount = total_amount
        
        db.session.commit()
        
        flash(f'Invoice {invoice_number} generated! Total: ${total_amount:.2f} ({len(bookings)} bookings)', 'success')
        return redirect(url_for('b2b.invoice_details', invoice_id=agency_invoice.id))
        
    except Exception as e:
        db.session.rollback()
        flash(f'Error generating invoice: {str(e)}', 'danger')
        return redirect(url_for('b2b.dashboard'))
```

---

## 2. EXCEL EXPORT (`/app/routes/b2b.py`)

```python
@b2b_bp.route('/invoice/<int:invoice_id>/excel')
@login_required
def download_invoice_excel(invoice_id):
    """Generate and download Excel invoice for an agency"""
    try:
        invoice = AgencyInvoice.query.get_or_404(invoice_id)
        bookings = invoice.get_bookings()
        agency = invoice.agency
        
        # Create Excel workbook
        wb = Workbook()
        ws = wb.active
        ws.title = "Invoice"
        
        # Define styles
        header_fill = PatternFill(start_color="1e3a5f", end_color="1e3a5f", fill_type="solid")
        header_font = Font(color="FFFFFF", bold=True, size=12)
        title_font = Font(bold=True, size=16, color="1e3a5f")
        bold_font = Font(bold=True)
        center_align = Alignment(horizontal="center", vertical="center")
        left_align = Alignment(horizontal="left", vertical="center")
        right_align = Alignment(horizontal="right", vertical="center")
        border = Border(
            left=Side(style='thin'),
            right=Side(style='thin'),
            top=Side(style='thin'),
            bottom=Side(style='thin')
        )
        
        # Add company header
        ws.merge_cells('A1:G1')
        ws['A1'] = 'Arab Travel Group'
        ws['A1'].font = title_font
        ws['A1'].alignment = center_align
        
        ws.merge_cells('A2:G2')
        ws['A2'] = 'INVOICE'
        ws['A2'].font = Font(bold=True, size=14, color="1e3a5f")
        ws['A2'].alignment = center_align
        
        # Invoice number
        ws.merge_cells('A4:G4')
        ws['A4'] = f'Invoice #: {invoice.invoice_number}'
        ws['A4'].font = Font(bold=True, size=12, color="1e3a5f")
        ws['A4'].alignment = center_align
        
        # Agency and invoice info
        row = 6
        ws[f'A{row}'] = 'Bill To:'
        ws[f'A{row}'].font = bold_font
        ws[f'B{row}'] = agency.name
        
        row += 1
        ws[f'B{row}'] = agency.company_name or ''
        
        row += 1
        ws[f'A{row}'] = 'Invoice Date:'
        ws[f'A{row}'].font = bold_font
        ws[f'B{row}'] = invoice.invoice_date.strftime('%B %d, %Y')
        
        row += 1
        ws[f'A{row}'] = 'Period:'
        ws[f'A{row}'].font = bold_font
        ws[f'B{row}'] = f"{invoice.period_start.strftime('%b %d')} - {invoice.period_end.strftime('%b %d, %Y')}"
        
        row += 1
        ws[f'A{row}'] = 'Payment Status:'
        ws[f'A{row}'].font = bold_font
        ws[f'B{row}'] = invoice.payment_status
        
        # Service items table header
        row += 2
        header_row = row
        headers = ['Ref', 'Lead Guest', 'Supplier Ref', 'Service', 'Description', 'Dates', 'Amount']
        for col_num, header in enumerate(headers, 1):
            cell = ws.cell(row=row, column=col_num)
            cell.value = header
            cell.font = header_font
            cell.fill = header_fill
            cell.alignment = center_align
            cell.border = border
        
        # Add service items
        for booking in bookings:
            for item in booking.service_items:
                row += 1
                
                # Extract lead guest, confirmation ref and selling amount
                lead_guest = 'N/A'
                supplier_ref = 'N/A'
                selling_amount = item.amount
                
                # Look through documents for confirmation data
                for confirmation_doc in item.documents:
                    if confirmation_doc.document_type == 'CONFIRMATION':
                        if confirmation_doc.document_number and supplier_ref == 'N/A':
                            supplier_ref = confirmation_doc.document_number
                        
                        # Parse notes for additional data
                        if confirmation_doc.notes:
                            try:
                                conf_data = json.loads(confirmation_doc.notes) if isinstance(confirmation_doc.notes, str) else confirmation_doc.notes
                                
                                # Extract lead guest based on service type
                                if not lead_guest or lead_guest == 'N/A':
                                    if item.service_type == 'HOTEL' and conf_data.get('rooms'):
                                        lead_guest = conf_data['rooms'][0].get('lead_passenger', 'N/A')
                                    elif item.service_type == 'FLIGHT' and conf_data.get('passenger_names'):
                                        lead_guest = conf_data['passenger_names'][0] if conf_data['passenger_names'] else 'N/A'
                                    elif conf_data.get('applicant_name'):
                                        lead_guest = conf_data['applicant_name']
                                    elif conf_data.get('insured_name'):
                                        lead_guest = conf_data['insured_name']
                                
                                # Fallback confirmation reference from notes
                                if supplier_ref == 'N/A':
                                    supplier_ref = (conf_data.get('confirmation_reference') or 
                                                  conf_data.get('confirmation_number') or 
                                                  conf_data.get('booking_reference') or
                                                  conf_data.get('pnr') or
                                                  'N/A')
                                
                                # Get selling amount from confirmation data if item.amount is 0
                                if selling_amount == 0 and conf_data.get('selling_amount'):
                                    selling_amount = float(conf_data.get('selling_amount', 0))
                                    
                            except Exception as e:
                                print(f"Error parsing confirmation data: {str(e)}")
                
                # Fallback to booking's lead guest name if not found
                if not lead_guest or lead_guest == 'N/A':
                    lead_guest = booking.lead_guest_name or 'N/A'
                
                # Write data
                ws.cell(row=row, column=1).value = booking.reference_number
                ws.cell(row=row, column=2).value = lead_guest
                ws.cell(row=row, column=3).value = supplier_ref
                ws.cell(row=row, column=4).value = item.service_type
                ws.cell(row=row, column=5).value = item.description or ''
                
                dates = ''
                if item.start_date and item.end_date:
                    dates = f"{item.start_date.strftime('%d %b')} - {item.end_date.strftime('%d %b %Y')}"
                ws.cell(row=row, column=6).value = dates
                ws.cell(row=row, column=7).value = f'${selling_amount:.2f}'
                
                # Apply borders
                for col_num in range(1, 8):
                    ws.cell(row=row, column=col_num).border = border
                    ws.cell(row=row, column=col_num).alignment = left_align
                ws.cell(row=row, column=7).alignment = right_align
        
        # Add totals
        row += 1
        ws.cell(row=row, column=6).value = 'TOTAL:'
        ws.cell(row=row, column=6).font = bold_font
        ws.cell(row=row, column=6).alignment = right_align
        ws.cell(row=row, column=7).value = f'${invoice.total_amount:.2f}'
        ws.cell(row=row, column=7).font = bold_font
        ws.cell(row=row, column=7).alignment = right_align
        
        row += 1
        ws.cell(row=row, column=6).value = 'Paid:'
        ws.cell(row=row, column=6).font = bold_font
        ws.cell(row=row, column=6).alignment = right_align
        ws.cell(row=row, column=7).value = f'${invoice.get_total_paid():.2f}'
        ws.cell(row=row, column=7).font = bold_font
        ws.cell(row=row, column=7).alignment = right_align
        
        row += 1
        ws.cell(row=row, column=6).value = 'Balance:'
        ws.cell(row=row, column=6).font = bold_font
        ws.cell(row=row, column=6).alignment = right_align
        ws.cell(row=row, column=7).value = f'${invoice.get_outstanding_balance():.2f}'
        ws.cell(row=row, column=7).font = bold_font
        ws.cell(row=row, column=7).alignment = right_align
        
        # Auto-adjust column widths
        ws.column_dimensions['A'].width = 12
        ws.column_dimensions['B'].width = 20
        ws.column_dimensions['C'].width = 15
        ws.column_dimensions['D'].width = 12
        ws.column_dimensions['E'].width = 40
        ws.column_dimensions['F'].width = 20
        ws.column_dimensions['G'].width = 12
        
        # Save to buffer
        buffer = io.BytesIO()
        wb.save(buffer)
        buffer.seek(0)
        
        return send_file(
            buffer,
            as_attachment=True,
            download_name=f'Invoice_{invoice.invoice_number}.xlsx',
            mimetype='application/vnd.openxmlformats-officedocument.spreadsheetml.sheet'
        )
        
    except Exception as e:
        flash(f'Error generating Excel file: {str(e)}', 'danger')
        return redirect(url_for('b2b.invoice_details', invoice_id=invoice_id))
```

---

## 3. PAYMENT RECORDING (`/app/routes/b2b.py`)

```python
@b2b_bp.route('/invoice/<int:invoice_id>/payment', methods=['POST'])
@login_required
def record_payment(invoice_id):
    """Record a payment for an agency invoice"""
    try:
        invoice = AgencyInvoice.query.get_or_404(invoice_id)
        
        amount = float(request.form.get('amount', 0))
        payment_date_str = request.form.get('payment_date')
        payment_method = request.form.get('payment_method')
        notes = request.form.get('notes', '')
        
        if amount <= 0:
            flash('Payment amount must be greater than 0', 'danger')
            return redirect(url_for('b2b.invoice_details', invoice_id=invoice_id))
        
        # Parse payment date  
        payment_date = datetime.strptime(payment_date_str, '%Y-%m-%d').date()
        
        # Create payment record
        created_by_id = current_user.id if current_user.is_authenticated else None
        payment = AgencyInvoicePayment(
            agency_invoice_id=invoice.id,
            amount=amount,
            payment_date=payment_date,
            payment_method=payment_method,
            notes=notes,
            created_by_id=created_by_id
        )
        
        db.session.add(payment)
        
        # Update invoice payment status
        invoice.update_payment_status()
        
        db.session.commit()
        
        flash(f'Payment of ${amount:.2f} recorded successfully!', 'success')
        return redirect(url_for('b2b.invoice_details', invoice_id=invoice_id))
        
    except Exception as e:
        db.session.rollback()
        flash(f'Error recording payment: {str(e)}', 'danger')
        return redirect(url_for('b2b.invoice_details', invoice_id=invoice_id))
```

---

## 4. MODELS (`/app/models/invoice.py`)

### AgencyInvoice Model
```python
class AgencyInvoice(db.Model):
    """Monthly consolidated invoice for B2B agencies"""
    __tablename__ = 'agency_invoice'
    
    id = db.Column(db.Integer, primary_key=True)
    invoice_number = db.Column(db.String(30), unique=True, nullable=False)  # B-MONTH-Serial
    agency_id = db.Column(db.Integer, db.ForeignKey('customer.id'), nullable=False)
    billing_period_id = db.Column(db.Integer, db.ForeignKey('billing_period.id'), nullable=True)
    invoice_date = db.Column(db.DateTime, default=datetime.utcnow)
    period_start = db.Column(db.Date, nullable=False)
    period_end = db.Column(db.Date, nullable=False)
    total_amount = db.Column(db.Float, default=0.0)
    payment_status = db.Column(db.String(20), default='UNPAID')  # UNPAID, PARTIAL, PAID
    notes = db.Column(db.Text, nullable=True)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    
    # Relationships
    agency = db.relationship('Customer', backref='agency_invoices', foreign_keys=[agency_id])
    billing_period = db.relationship('BillingPeriod', backref='invoices', foreign_keys=[billing_period_id])
    
    @staticmethod
    def generate_invoice_number():
        """Generate invoice reference in format B-MONTH-Serial (e.g., B-NOV-001)"""
        import re
        month = datetime.now().strftime('%b').upper()
        
        # Find the highest serial number for this month
        existing_invoices = AgencyInvoice.query.filter(
            AgencyInvoice.invoice_number.like(f'B-{month}-%')
        ).all()
        
        max_serial = 0
        for inv in existing_invoices:
            match = re.search(r'B-[A-Z]+-(\d+)$', inv.invoice_number)
            if match:
                serial_num = int(match.group(1))
                if serial_num > max_serial:
                    max_serial = serial_num
        
        serial = str(max_serial + 1).zfill(3)
        return f"B-{month}-{serial}"
    
    def get_bookings(self):
        """Get all bookings included in this invoice"""
        from app.models.booking import Booking
        return Booking.query.filter_by(agency_invoice_id=self.id).all()
    
    def get_total_paid(self):
        """Calculate total amount paid from all payment records"""
        payments = AgencyInvoicePayment.query.filter_by(agency_invoice_id=self.id).all()
        return sum(payment.amount for payment in payments)
    
    def get_outstanding_balance(self):
        """Calculate outstanding balance"""
        return self.total_amount - self.get_total_paid()
    
    def update_payment_status(self):
        """Update payment status based on total payments"""
        total_paid = self.get_total_paid()
        
        if total_paid <= 0:
            self.payment_status = 'UNPAID'
        elif total_paid >= self.total_amount:
            self.payment_status = 'PAID'
        else:
            self.payment_status = 'PARTIAL'
        
        return self.payment_status
```

### AgencyInvoicePayment Model
```python
class AgencyInvoicePayment(db.Model):
    """Payment records for agency invoices"""
    __tablename__ = 'agency_invoice_payment'
    
    id = db.Column(db.Integer, primary_key=True)
    agency_invoice_id = db.Column(db.Integer, db.ForeignKey('agency_invoice.id'), nullable=False)
    amount = db.Column(db.Float, nullable=False)
    payment_date = db.Column(db.Date, nullable=False)
    payment_method = db.Column(db.String(50), nullable=False)
    notes = db.Column(db.Text, nullable=True)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    created_by_id = db.Column(db.Integer, db.ForeignKey('user.id'), nullable=True)
    prepayment_id = db.Column(db.Integer, db.ForeignKey('agency_prepayment.id'), nullable=True)
    
    # Relationships
    agency_invoice = db.relationship('AgencyInvoice', backref='payments')
    prepayment = db.relationship('AgencyPrepayment', backref='allocations')
```

### AgencyPrepayment Model
```python
class AgencyPrepayment(db.Model):
    """Prepayments/credits received from agencies"""
    __tablename__ = 'agency_prepayment'
    
    id = db.Column(db.Integer, primary_key=True)
    agency_id = db.Column(db.Integer, db.ForeignKey('customer.id'), nullable=False)
    amount = db.Column(db.Float, nullable=False)
    payment_date = db.Column(db.Date, nullable=False)
    payment_method = db.Column(db.String(50), nullable=False)
    reference_number = db.Column(db.String(50), nullable=True)
    notes = db.Column(db.Text, nullable=True)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    created_by_id = db.Column(db.Integer, db.ForeignKey('user.id'), nullable=True)
    
    # Relationships
    agency = db.relationship('Customer', backref='prepayments')
    
    @staticmethod
    def get_agency_credit_balance(agency_id):
        """Get total available credit balance for an agency"""
        prepayments = AgencyPrepayment.query.filter_by(agency_id=agency_id).all()
        return sum(p.get_available_balance() for p in prepayments)
```

---

## 5. IMPORTS REQUIRED

Add these imports to `/app/routes/b2b.py`:

```python
from openpyxl import Workbook
from openpyxl.styles import PatternFill, Font, Alignment, Border, Side
from reportlab.lib.pagesizes import letter
from reportlab.lib.units import inch
from reportlab.platypus import SimpleDocTemplate, Table, TableStyle, Paragraph, Spacer, Image
from reportlab.lib import colors
from reportlab.lib.styles import getSampleStyleSheet
from io import BytesIO
from flask import send_file
import json
from datetime import datetime, timedelta
```

---

## 6. ROUTES SUMMARY

| Route | Method | Purpose |
|-------|--------|---------|
| `/invoice/generate` | POST | Create new consolidated invoice for agency |
| `/invoice/<id>/payment` | POST | Record payment for invoice |
| `/invoice/<id>/excel` | GET | Download invoice as Excel (.xlsx) |
| `/invoice/<id>/pdf` | GET | Download invoice as PDF |
| `/invoice/<id>/word` | GET | Download invoice as Word (.docx) |
| `/agency/<id>/prepayments` | GET | View agency prepayments/credits |
| `/agency/<id>/prepayment/add` | POST | Add new prepayment |

---

## 7. KEY FEATURES

✅ **Invoice Number Generation**: Format B-MONTH-Serial (e.g., B-DEC-001)  
✅ **Consolidated Invoicing**: Combines all confirmed B2B bookings for a period  
✅ **Payment Tracking**: Records payments with date, method, and notes  
✅ **Excel Export**: Professional Excel format with formatting, totals, and balance  
✅ **Status Tracking**: UNPAID → PARTIAL → PAID  
✅ **Prepayment Management**: Track agency credits and available balance  
✅ **Regeneration**: Recreate invoices if billing period is OPEN  
✅ **Multi-format Export**: PDF, Excel, Word documents  

---

## 8. DATABASE SCHEMA

### agency_invoice table
- `id` (PK)
- `invoice_number` (unique)
- `agency_id` (FK)
- `billing_period_id` (FK)
- `period_start` / `period_end`
- `total_amount`
- `payment_status` (UNPAID/PARTIAL/PAID)
- `created_at`

### agency_invoice_payment table
- `id` (PK)
- `agency_invoice_id` (FK)
- `amount`
- `payment_date`
- `payment_method`
- `notes`
- `created_by_id` (FK to user)

### agency_prepayment table
- `id` (PK)
- `agency_id` (FK)
- `amount`
- `payment_date`
- `payment_method`
- `reference_number`
- `created_by_id` (FK to user)
