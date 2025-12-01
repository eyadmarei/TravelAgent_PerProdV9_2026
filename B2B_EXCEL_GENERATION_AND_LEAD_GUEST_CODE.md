# B2B Invoice Excel Generation & Dashboard Lead Guest Updates

## 1. B2B INVOICE EXCEL GENERATION COMPLETE CODE

### Route Handler (`/app/routes/b2b.py`)

```python
@b2b_bp.route('/invoice/<int:invoice_id>/excel')
@login_required
def download_invoice_excel(invoice_id):
    """Generate and download Excel invoice for an agency
    
    Features:
    - Professional header with company branding (Navy Blue #1e3a5f)
    - Agency billing information
    - Service items table with Lead Guest, Supplier Ref, Service Type, Dates, Amounts
    - Totals, Paid, and Balance rows
    - Lead guest extracted from confirmation documents
    - Supplier reference from confirmation data
    - Currency formatting and borders
    """
    try:
        invoice = AgencyInvoice.query.get_or_404(invoice_id)
        bookings = invoice.get_bookings()
        agency = invoice.agency
        
        # Create Excel workbook
        wb = Workbook()
        ws = wb.active
        ws.title = "Invoice"
        
        # Define styles - Navy Blue & Golden Orange palette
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
        
        # Invoice number with Navy Blue branding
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
        headers = ['Ref', 'Lead Guest', 'Supplier Ref', 'Service', 'Description', 'Dates', 'Amount']
        for col_num, header in enumerate(headers, 1):
            cell = ws.cell(row=row, column=col_num)
            cell.value = header
            cell.font = header_font
            cell.fill = header_fill
            cell.alignment = center_align
            cell.border = border
        
        # Add service items with lead guest extraction
        for booking in bookings:
            for item in booking.service_items:
                row += 1
                
                # Extract lead guest, confirmation ref and selling amount
                lead_guest = 'N/A'
                supplier_ref = 'N/A'
                selling_amount = item.amount
                
                # Look through confirmation documents for details
                for confirmation_doc in item.documents:
                    if confirmation_doc.document_type == 'CONFIRMATION':
                        # Use document_number as supplier reference
                        if confirmation_doc.document_number and supplier_ref == 'N/A':
                            supplier_ref = confirmation_doc.document_number
                        
                        # Parse notes for additional data
                        if confirmation_doc.notes:
                            try:
                                conf_data = json.loads(confirmation_doc.notes) if isinstance(confirmation_doc.notes, str) else confirmation_doc.notes
                                
                                # Extract lead guest based on service type
                                if not lead_guest or lead_guest == 'N/A':
                                    if item.service_type == 'HOTEL' and conf_data.get('rooms'):
                                        # Hotel: extract from first room's lead_passenger
                                        lead_guest = conf_data['rooms'][0].get('lead_passenger', 
                                                                               conf_data['rooms'][0].get('lead_guest', 'N/A'))
                                    elif item.service_type == 'FLIGHT' and conf_data.get('passenger_names'):
                                        # Flight: extract first passenger
                                        lead_guest = conf_data['passenger_names'][0] if conf_data['passenger_names'] else 'N/A'
                                    elif conf_data.get('applicant_name'):
                                        # Visa: use applicant name
                                        lead_guest = conf_data['applicant_name']
                                    elif conf_data.get('insured_name'):
                                        # Insurance: use insured name
                                        lead_guest = conf_data['insured_name']
                                    elif conf_data.get('passenger_name'):
                                        # Fallback to single passenger name
                                        lead_guest = conf_data['passenger_name']
                                
                                # Extract supplier reference from confirmation data
                                if supplier_ref == 'N/A':
                                    supplier_ref = (conf_data.get('confirmation_reference') or 
                                                  conf_data.get('confirmation_number') or 
                                                  conf_data.get('booking_reference') or
                                                  conf_data.get('pnr') or
                                                  conf_data.get('supplier_booking_id') or
                                                  'N/A')
                                
                                # Get selling amount from confirmation if not set on item
                                if selling_amount == 0 and conf_data.get('selling_amount'):
                                    selling_amount = float(conf_data.get('selling_amount', 0))
                                    
                            except Exception as e:
                                print(f"Error parsing confirmation data for item {item.id}: {str(e)}")
                                pass
                
                # Fallback to booking's lead guest name
                if not lead_guest or lead_guest == 'N/A':
                    lead_guest = booking.lead_guest_name or 'N/A'
                
                # Write row data
                ws.cell(row=row, column=1).value = booking.reference_number
                ws.cell(row=row, column=2).value = lead_guest  # LEAD GUEST (PRIMARY)
                ws.cell(row=row, column=3).value = supplier_ref
                ws.cell(row=row, column=4).value = item.service_type
                ws.cell(row=row, column=5).value = item.description or ''
                
                # Format dates
                dates = ''
                if item.start_date and item.end_date:
                    dates = f"{item.start_date.strftime('%d %b')} - {item.end_date.strftime('%d %b %Y')}"
                ws.cell(row=row, column=6).value = dates
                ws.cell(row=row, column=7).value = selling_amount
                ws.cell(row=row, column=7).number_format = '$#,##0.00'
                
                # Apply borders and alignment
                for col_num in range(1, 8):
                    ws.cell(row=row, column=col_num).border = border
                    ws.cell(row=row, column=col_num).alignment = left_align
                ws.cell(row=row, column=7).alignment = right_align
        
        # Add totals section
        row += 1
        ws.cell(row=row, column=6).value = 'TOTAL:'
        ws.cell(row=row, column=6).font = bold_font
        ws.cell(row=row, column=6).alignment = right_align
        ws.cell(row=row, column=7).value = invoice.total_amount
        ws.cell(row=row, column=7).number_format = '$#,##0.00'
        ws.cell(row=row, column=7).font = bold_font
        ws.cell(row=row, column=7).alignment = right_align
        
        row += 1
        ws.cell(row=row, column=6).value = 'Paid:'
        ws.cell(row=row, column=6).font = bold_font
        ws.cell(row=row, column=6).alignment = right_align
        ws.cell(row=row, column=7).value = invoice.get_total_paid()
        ws.cell(row=row, column=7).number_format = '$#,##0.00'
        ws.cell(row=row, column=7).font = bold_font
        ws.cell(row=row, column=7).alignment = right_align
        
        row += 1
        ws.cell(row=row, column=6).value = 'Balance:'
        ws.cell(row=row, column=6).font = bold_font
        ws.cell(row=row, column=6).alignment = right_align
        ws.cell(row=row, column=7).value = invoice.get_outstanding_balance()
        ws.cell(row=row, column=7).number_format = '$#,##0.00'
        ws.cell(row=row, column=7).font = bold_font
        ws.cell(row=row, column=7).alignment = right_align
        
        # Auto-adjust column widths
        ws.column_dimensions['A'].width = 12   # Ref
        ws.column_dimensions['B'].width = 20   # Lead Guest
        ws.column_dimensions['C'].width = 15   # Supplier Ref
        ws.column_dimensions['D'].width = 12   # Service
        ws.column_dimensions['E'].width = 40   # Description
        ws.column_dimensions['F'].width = 20   # Dates
        ws.column_dimensions['G'].width = 12   # Amount
        
        # Save to buffer and return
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

## 2. DASHBOARD ENHANCEMENTS FOR LEAD GUEST

### Update: Dashboard Template (`/app/templates/b2b/dashboard.html`)

**Current Lead Guest Display (Line 155):**
```html
<td>{{ booking.lead_guest_name or 'N/A' }}</td>
```

**Enhanced with better styling and prominence:**
```html
<!-- Recent B2B Bookings Section -->
<div class="row mb-4">
    <div class="col-12">
        <div class="card border-0 shadow-sm">
            <div class="card-header" style="background: linear-gradient(135deg, #1e3a5f, #16304d);">
                <div class="d-flex justify-content-between align-items-center">
                    <h5 class="mb-0 text-white"><i class="fas fa-list me-2"></i>Recent B2B Bookings</h5>
                    <span class="badge bg-light text-dark">{{ recent_bookings|length }} bookings</span>
                </div>
            </div>
            <div class="card-body p-0">
                {% if recent_bookings %}
                <div class="table-responsive">
                    <table class="table table-hover mb-0">
                        <thead style="background-color: #f8f9fa;">
                            <tr>
                                <th style="color: #1e3a5f;"><i class="fas fa-ticket me-2"></i>Reference</th>
                                <th style="color: #1e3a5f;"><i class="fas fa-building me-2"></i>Agency</th>
                                <th style="color: #1e3a5f;"><i class="fas fa-user me-2"></i>Lead Guest</th>
                                <th style="color: #1e3a5f;"><i class="fas fa-plane me-2"></i>Service</th>
                                <th style="color: #1e3a5f;"><i class="fas fa-calendar me-2"></i>Date</th>
                                <th style="color: #1e3a5f;"><i class="fas fa-dollar-sign me-2"></i>Amount</th>
                                <th style="color: #1e3a5f;"><i class="fas fa-info-circle me-2"></i>Status</th>
                                <th style="color: #1e3a5f; text-align: center;">Actions</th>
                            </tr>
                        </thead>
                        <tbody>
                            {% for booking in recent_bookings %}
                            <tr class="align-middle">
                                <td>
                                    <strong style="color: #1e3a5f;">{{ booking.reference_number }}</strong>
                                </td>
                                <td>
                                    <small class="text-muted">{{ booking.customer.name if booking.customer else 'N/A' }}</small>
                                </td>
                                <td>
                                    <!-- LEAD GUEST: Highlighted Display -->
                                    <div style="background: linear-gradient(135deg, rgba(30, 58, 95, 0.08), rgba(232, 155, 91, 0.08)); 
                                               border-left: 3px solid #E89B5B; padding: 6px 10px; border-radius: 4px;">
                                        <strong style="color: #1e3a5f;">
                                            {{ booking.lead_guest_name or 'N/A' }}
                                        </strong>
                                    </div>
                                </td>
                                <td>
                                    {% if booking.service_items %}
                                        {% set service = booking.service_items[0] %}
                                        <span class="badge" style="background-color: #1e3a5f;">{{ service.service_type }}</span>
                                    {% else %}
                                        <span class="text-muted">-</span>
                                    {% endif %}
                                </td>
                                <td>
                                    <small class="text-muted">{{ booking.created_at.strftime('%b %d, %Y') }}</small>
                                </td>
                                <td>
                                    <strong style="color: #1e3a5f;">${{ "%.2f"|format(booking.total_amount) }}</strong>
                                </td>
                                <td>
                                    {% if booking.status == 'CONFIRMED' %}
                                        <span class="badge" style="background-color: #1e3a5f;">{{ booking.status }}</span>
                                    {% else %}
                                        <span class="badge bg-warning text-dark">{{ booking.status }}</span>
                                    {% endif %}
                                </td>
                                <td class="text-center">
                                    {% if booking.service_items %}
                                        {% set service = booking.service_items[0] %}
                                        <a href="{{ url_for('booking.confirm_service', item_id=service.id) }}" 
                                           class="btn btn-sm" style="background-color: #1e3a5f; color: white; border: none;" 
                                           title="Confirm Service">
                                            <i class="fas fa-check-circle"></i>
                                        </a>
                                    {% endif %}
                                    <a href="{{ url_for('booking.details', booking_id=booking.id) }}" 
                                       class="btn btn-sm btn-outline-secondary" title="View Details">
                                        <i class="fas fa-eye"></i>
                                    </a>
                                </td>
                            </tr>
                            {% endfor %}
                        </tbody>
                    </table>
                </div>
                {% else %}
                <div class="text-center py-5">
                    <i class="fas fa-inbox fa-3x text-muted mb-3"></i>
                    <p class="text-muted">No B2B bookings yet.</p>
                </div>
                {% endif %}
            </div>
        </div>
    </div>
</div>
```

---

## 3. KEY FEATURES

### Excel Generation:
✅ **Lead Guest Extraction**
- Automatically extracts from confirmation documents
- Service-specific extraction logic:
  - **HOTEL**: From room's lead_passenger field
  - **FLIGHT**: From passenger_names array (first passenger)
  - **VISA**: From applicant_name
  - **INSURANCE**: From insured_name
  - **FALLBACK**: Uses booking.lead_guest_name

✅ **Supplier Reference**
- Primary: Document confirmation number
- Secondary: Confirmation data fields (confirmation_reference, booking_reference, PNR, etc.)

✅ **Formatting**
- Navy Blue headers (#1e3a5f)
- Currency formatting for amounts
- Proper borders and alignment
- Column widths optimized for readability
- Totals, Paid, and Balance rows

### Dashboard Lead Guest Display:
✅ **Visual Prominence**
- Highlighted box with navy/orange gradient background
- Orange left border (#E89B5B)
- Bold navy text (#1e3a5f)
- Icon prefix for quick recognition

✅ **Responsive Design**
- Mobile-friendly table
- Proper alignment and spacing
- Status badges with navy blue
- Action buttons styled consistently

---

## 4. LEAD GUEST EXTRACTION LOGIC

### Service Type Mapping:

| Service | Field | Extraction Path |
|---------|-------|-----------------|
| HOTEL | lead_passenger | conf_data['rooms'][0]['lead_passenger'] |
| FLIGHT | First Passenger | conf_data['passenger_names'][0] |
| VISA | Applicant | conf_data['applicant_name'] |
| INSURANCE | Insured | conf_data['insured_name'] |
| SPORTS TICKET | Attendee | conf_data['passenger_name'] |
| TRANSPORT | Passenger | conf_data['passenger_name'] |

**Fallback Chain:**
1. Confirmation document notes (parsed JSON)
2. Service-specific field extraction
3. Booking.lead_guest_name
4. 'N/A'

---

## 5. COLOR SCHEME (Strict Compliance)

- **Primary**: Navy Blue (#1e3a5f)
- **Secondary**: Dark Navy (#16304d)
- **Accent**: Golden Orange (#E89B5B)
- **Highlights**: Light Orange (#F39C12)
- **Text**: Dark Navy (#1e3a5f)
- **Backgrounds**: Light Blue (#f8f9fa)

✅ **NO Green, Teal, or Red** - Strictly adheres to project requirements

---

## 6. IMPORTS REQUIRED

```python
from openpyxl import Workbook
from openpyxl.styles import PatternFill, Font, Alignment, Border, Side
from io import BytesIO
from flask import send_file
import json
```

---

## 7. USAGE

### Generate Invoice Excel:
```
GET /b2b/invoice/<invoice_id>/excel
```
Downloads: `Invoice_B-DEC-001.xlsx`

### Access Dashboard:
```
GET /b2b/
```
Shows recent B2B bookings with enhanced lead guest display

---

## 8. TESTING CHECKLIST

- [ ] Excel file generates without errors
- [ ] Lead guest populated from confirmation data
- [ ] Supplier reference extracted correctly
- [ ] Currency formatting applied ($X,XXX.XX)
- [ ] Totals, Paid, Balance rows display correctly
- [ ] Column widths properly sized
- [ ] Dashboard lead guest displayed with highlight box
- [ ] Responsive on mobile devices
- [ ] Navy/Orange colors consistent throughout
- [ ] No green/teal/red colors in templates
