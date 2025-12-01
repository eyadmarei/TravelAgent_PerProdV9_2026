# B2B Agency Dashboard & Balance Summary Code

## 1. MAIN DASHBOARD ROUTE (`/app/routes/b2b.py`)

```python
@b2b_bp.route('/')
@login_required
def dashboard():
    """B2B Dashboard showing agencies and recent bookings"""
    from sqlalchemy import func
    from app.models.billing_period import BillingPeriod
    
    # Get selected period or default to current
    period_id = request.args.get('period_id')
    if period_id:
        current_period = BillingPeriod.query.get_or_404(period_id)
    else:
        current_period = BillingPeriod.get_or_create_current()
    
    # Get all billing periods for dropdown
    billing_periods = BillingPeriod.query.order_by(
        BillingPeriod.year.desc(),
        BillingPeriod.month.desc()
    ).all()
    
    # Get all agency customers
    agencies = Customer.query.filter(
        (Customer.customer_type == 'Agency') | (Customer.customer_type == 'Corporate')
    ).order_by(Customer.first_name).all()
    
    # Calculate stats by agency for current period
    agency_stats = db.session.query(
        Customer.id,
        Customer.first_name,
        Customer.last_name,
        Customer.company_name,
        func.count(Booking.id).label('booking_count'),
        func.coalesce(func.sum(Booking.total_amount), 0).label('total_revenue')
    ).outerjoin(
        Booking, 
        (Customer.id == Booking.customer_id) & 
        (Booking.billing_period_id == current_period.id) &
        (Booking.booking_source == 'B2B')
    ).filter(
        (Customer.customer_type == 'Agency') | (Customer.customer_type == 'Corporate')
    ).group_by(
        Customer.id,
        Customer.first_name,
        Customer.last_name,
        Customer.company_name
    ).order_by(
        func.sum(Booking.total_amount).desc().nullslast()
    ).all()
    
    # Get recent B2B bookings with service items
    from sqlalchemy.orm import joinedload
    recent_bookings = Booking.query.filter_by(
        booking_source='B2B'
    ).options(joinedload(Booking.service_items)).order_by(Booking.created_at.desc()).limit(20).all()
    
    # Get pending invoices
    pending_invoices = AgencyInvoice.query.filter_by(
        payment_status='UNPAID'
    ).order_by(AgencyInvoice.invoice_date.desc()).all()
    
    return render_template('b2b/dashboard.html',
                         agencies=agencies,
                         recent_bookings=recent_bookings,
                         pending_invoices=pending_invoices,
                         agency_stats=agency_stats,
                         current_period=current_period,
                         billing_periods=billing_periods)
```

---

## 2. BALANCE SUMMARY ROUTE (`/app/routes/b2b.py`)

```python
@b2b_bp.route('/balance-summary')
@login_required
def balance_summary():
    """Agency Balance Summary Report - shows all agencies with outstanding balances"""
    from sqlalchemy import func
    
    # Get selected period or default to current
    period_id = request.args.get('period_id')
    if period_id:
        current_period = BillingPeriod.query.get_or_404(period_id)
    else:
        current_period = BillingPeriod.get_or_create_current()
    
    # Get all billing periods for dropdown
    billing_periods = BillingPeriod.query.order_by(
        BillingPeriod.year.desc(),
        BillingPeriod.month.desc()
    ).all()
    
    # Get invoice totals by agency using SQL aggregation (faster)
    invoice_totals = db.session.query(
        AgencyInvoice.agency_id,
        func.sum(AgencyInvoice.total_amount).label('invoice_amount')
    ).filter(
        AgencyInvoice.billing_period_id == current_period.id
    ).group_by(AgencyInvoice.agency_id).all()
    
    # Get payment totals by agency
    payment_totals = db.session.query(
        AgencyInvoice.agency_id,
        func.sum(AgencyInvoicePayment.amount).label('paid_amount')
    ).join(
        AgencyInvoicePayment, AgencyInvoice.id == AgencyInvoicePayment.agency_invoice_id
    ).filter(
        AgencyInvoice.billing_period_id == current_period.id
    ).group_by(AgencyInvoice.agency_id).all()
    
    # Convert to dicts for easy lookup
    payment_dict = {row.agency_id: float(row.paid_amount or 0) for row in payment_totals}
    invoice_dict = {row.agency_id: {
        'invoice_amount': float(row.invoice_amount or 0),
        'paid_amount': payment_dict.get(row.agency_id, 0)
    } for row in invoice_totals}
    
    # Get agencies that have invoices for this period
    agency_ids_with_invoices = set(invoice_dict.keys())
    
    # Get all agencies
    agencies = Customer.query.filter(
        (Customer.customer_type == 'Agency') | (Customer.customer_type == 'Corporate')
    ).order_by(Customer.first_name).all()
    
    # Build summary data for each agency
    summary_data = []
    totals = {
        'invoice_amount': 0,
        'paid_amount': 0,
        'invoice_outstanding': 0,
        'previous_debit': 0,
        'total_due': 0
    }
    
    for agency in agencies:
        # Get invoice data from pre-computed dict
        inv_data = invoice_dict.get(agency.id, {'invoice_amount': 0, 'paid_amount': 0})
        invoice_amount = inv_data['invoice_amount']
        paid_amount = inv_data['paid_amount']
        invoice_outstanding = invoice_amount - paid_amount
        
        # Get previous debit balance
        previous_debit = AgencyDebit.get_agency_debit_balance(agency.id)
        
        # Total amount due
        total_due = invoice_outstanding + previous_debit
        
        # Only include agencies with invoices or debits
        if invoice_amount > 0 or previous_debit > 0:
            # Get invoices for this agency
            invoices = AgencyInvoice.query.filter_by(
                agency_id=agency.id,
                billing_period_id=current_period.id
            ).all() if agency.id in agency_ids_with_invoices else []
            
            summary_data.append({
                'agency': agency,
                'invoices': invoices,
                'invoice_amount': invoice_amount,
                'paid_amount': paid_amount,
                'invoice_outstanding': invoice_outstanding,
                'previous_debit': previous_debit,
                'total_due': total_due
            })
            
            # Update totals
            totals['invoice_amount'] += invoice_amount
            totals['paid_amount'] += paid_amount
            totals['invoice_outstanding'] += invoice_outstanding
            totals['previous_debit'] += previous_debit
            totals['total_due'] += total_due
    
    return render_template('b2b/balance_summary.html',
                         summary_data=summary_data,
                         totals=totals,
                         current_period=current_period,
                         billing_periods=billing_periods)
```

---

## 3. BALANCE SUMMARY PDF EXPORT

```python
@b2b_bp.route('/balance-summary/pdf')
@login_required
def balance_summary_pdf():
    """Download Agency Balance Summary as PDF"""
    # Get selected period
    period_id = request.args.get('period_id')
    if period_id:
        current_period = BillingPeriod.query.get_or_404(period_id)
    else:
        current_period = BillingPeriod.get_or_create_current()
    
    # Get all agencies with their balance data
    agencies = Customer.query.filter(
        (Customer.customer_type == 'Agency') | (Customer.customer_type == 'Corporate')
    ).order_by(Customer.first_name).all()
    
    # Build summary data
    summary_data = []
    totals = {'invoice_amount': 0, 'paid_amount': 0, 'invoice_outstanding': 0, 'previous_debit': 0, 'total_due': 0}
    
    for agency in agencies:
        invoices = AgencyInvoice.query.filter_by(agency_id=agency.id, billing_period_id=current_period.id).all()
        invoice_amount = sum(inv.total_amount for inv in invoices)
        paid_amount = sum(inv.get_total_paid() for inv in invoices)
        invoice_outstanding = sum(inv.get_outstanding_balance() for inv in invoices)
        previous_debit = AgencyDebit.get_agency_debit_balance(agency.id)
        total_due = invoice_outstanding + previous_debit
        
        if invoice_amount > 0 or previous_debit > 0:
            summary_data.append({
                'agency': agency,
                'invoice_amount': invoice_amount,
                'paid_amount': paid_amount,
                'invoice_outstanding': invoice_outstanding,
                'previous_debit': previous_debit,
                'total_due': total_due
            })
            totals['invoice_amount'] += invoice_amount
            totals['paid_amount'] += paid_amount
            totals['invoice_outstanding'] += invoice_outstanding
            totals['previous_debit'] += previous_debit
            totals['total_due'] += total_due
    
    # Create PDF
    buffer = io.BytesIO()
    doc = SimpleDocTemplate(buffer, pagesize=letter, topMargin=0.5*inch, bottomMargin=0.5*inch,
                           leftMargin=0.5*inch, rightMargin=0.5*inch)
    styles = getSampleStyleSheet()
    story = []
    
    page_width = 7.5*inch
    navy_color = colors.HexColor('#1e3a5f')
    navy_light = colors.HexColor('#16304d')
    
    # Header table
    header_data = [['Arab Travel Group'], ['AGENCY BALANCE SUMMARY']]
    header_table = Table(header_data, colWidths=[page_width])
    header_table.setStyle(TableStyle([
        ('BACKGROUND', (0, 0), (-1, -1), navy_color),
        ('TEXTCOLOR', (0, 0), (-1, -1), colors.white),
        ('ALIGN', (0, 0), (-1, -1), 'CENTER'),
        ('FONTNAME', (0, 0), (0, 0), 'Helvetica-Bold'),
        ('FONTSIZE', (0, 0), (0, 0), 18),
        ('FONTSIZE', (0, 1), (0, 1), 14),
        ('TOPPADDING', (0, 0), (-1, -1), 15),
        ('BOTTOMPADDING', (0, 0), (-1, -1), 15),
    ]))
    
    story.append(header_table)
    story.append(Spacer(1, 0.3*inch))
    
    # Period info
    period_data = [[f'Period: {current_period.period_name}', f'Generated: {datetime.now().strftime("%B %d, %Y")}']]
    period_table = Table(period_data, colWidths=[3.75*inch, 3.75*inch])
    period_table.setStyle(TableStyle([
        ('BACKGROUND', (0, 0), (-1, -1), colors.HexColor('#E8F6F6')),
        ('TEXTCOLOR', (0, 0), (-1, -1), navy_light),
        ('ALIGN', (0, 0), (0, 0), 'LEFT'),
        ('ALIGN', (1, 0), (1, 0), 'RIGHT'),
        ('FONTNAME', (0, 0), (-1, -1), 'Helvetica-Bold'),
        ('TOPPADDING', (0, 0), (-1, -1), 8),
        ('BOTTOMPADDING', (0, 0), (-1, -1), 8),
    ]))
    story.append(period_table)
    story.append(Spacer(1, 0.3*inch))
    
    # Data table
    table_data = [['Agency', 'Invoice Amount', 'Paid', 'Outstanding', 'Prev. Debit', 'Total Due']]
    
    for item in summary_data:
        table_data.append([
            item['agency'].name,
            f"${item['invoice_amount']:.2f}",
            f"${item['paid_amount']:.2f}",
            f"${item['invoice_outstanding']:.2f}",
            f"${item['previous_debit']:.2f}" if item['previous_debit'] > 0 else '-',
            f"${item['total_due']:.2f}"
        ])
    
    # Totals row
    table_data.append([
        'TOTALS',
        f"${totals['invoice_amount']:.2f}",
        f"${totals['paid_amount']:.2f}",
        f"${totals['invoice_outstanding']:.2f}",
        f"${totals['previous_debit']:.2f}",
        f"${totals['total_due']:.2f}"
    ])
    
    data_table = Table(table_data, colWidths=[2.0*inch, 1.1*inch, 1.1*inch, 1.1*inch, 1.1*inch, 1.1*inch])
    data_table.setStyle(TableStyle([
        ('BACKGROUND', (0, 0), (-1, 0), navy_color),
        ('TEXTCOLOR', (0, 0), (-1, 0), colors.white),
        ('ALIGN', (0, 0), (-1, 0), 'CENTER'),
        ('FONTNAME', (0, 0), (-1, 0), 'Helvetica-Bold'),
        ('GRID', (0, 0), (-1, -1), 1, colors.HexColor('#CCCCCC')),
        ('FONTSIZE', (0, 1), (-1, -1), 9),
        ('ALIGN', (1, 1), (-1, -1), 'RIGHT'),
        ('ALIGN', (0, 1), (0, -1), 'LEFT'),
        ('BACKGROUND', (0, -1), (-1, -1), colors.HexColor('#E8F6F6')),
        ('FONTNAME', (0, -1), (-1, -1), 'Helvetica-Bold'),
        ('TEXTCOLOR', (0, -1), (-1, -1), navy_light),
    ]))
    story.append(data_table)
    story.append(Spacer(1, 0.3*inch))
    
    # Footer
    footer_text = Paragraph(
        '<para align="center"><font size="8" color="#666666">'
        'For any inquiries, please contact us at info@arabtravelgroup.com'
        '</font></para>',
        styles['Normal']
    )
    story.append(footer_text)
    
    doc.build(story)
    buffer.seek(0)
    
    filename = f'Balance_Summary_{current_period.period_name.replace(" ", "_")}.pdf'
    return send_file(buffer, as_attachment=True, download_name=filename, mimetype='application/pdf')
```

---

## 4. BALANCE SUMMARY EXCEL EXPORT

```python
@b2b_bp.route('/balance-summary/excel')
@login_required
def balance_summary_excel():
    """Download Agency Balance Summary as Excel"""
    from openpyxl import Workbook
    from openpyxl.styles import Font, Alignment, PatternFill, Border, Side
    
    # Get selected period
    period_id = request.args.get('period_id')
    if period_id:
        current_period = BillingPeriod.query.get_or_404(period_id)
    else:
        current_period = BillingPeriod.get_or_create_current()
    
    # Get all agencies with their balance data
    agencies = Customer.query.filter(
        (Customer.customer_type == 'Agency') | (Customer.customer_type == 'Corporate')
    ).order_by(Customer.first_name).all()
    
    # Build summary data
    summary_data = []
    totals = {'invoice_amount': 0, 'paid_amount': 0, 'invoice_outstanding': 0, 'previous_debit': 0, 'total_due': 0}
    
    for agency in agencies:
        invoices = AgencyInvoice.query.filter_by(agency_id=agency.id, billing_period_id=current_period.id).all()
        invoice_amount = sum(inv.total_amount for inv in invoices)
        paid_amount = sum(inv.get_total_paid() for inv in invoices)
        invoice_outstanding = sum(inv.get_outstanding_balance() for inv in invoices)
        previous_debit = AgencyDebit.get_agency_debit_balance(agency.id)
        total_due = invoice_outstanding + previous_debit
        
        if invoice_amount > 0 or previous_debit > 0:
            summary_data.append({
                'agency': agency,
                'invoice_amount': invoice_amount,
                'paid_amount': paid_amount,
                'invoice_outstanding': invoice_outstanding,
                'previous_debit': previous_debit,
                'total_due': total_due
            })
            totals['invoice_amount'] += invoice_amount
            totals['paid_amount'] += paid_amount
            totals['invoice_outstanding'] += invoice_outstanding
            totals['previous_debit'] += previous_debit
            totals['total_due'] += total_due
    
    # Create Excel workbook
    wb = Workbook()
    ws = wb.active
    ws.title = "Balance Summary"
    
    # Styles
    navy_fill = PatternFill(start_color="1e3a5f", end_color="1e3a5f", fill_type="solid")
    light_navy_fill = PatternFill(start_color="E8F6F6", end_color="E8F6F6", fill_type="solid")
    header_font = Font(bold=True, color="FFFFFF", size=11)
    title_font = Font(bold=True, size=14)
    totals_font = Font(bold=True, color="16304d")
    thin_border = Border(
        left=Side(style='thin'),
        right=Side(style='thin'),
        top=Side(style='thin'),
        bottom=Side(style='thin')
    )
    
    # Title
    ws.merge_cells('A1:F1')
    ws['A1'] = f"Agency Balance Summary - {current_period.period_name}"
    ws['A1'].font = title_font
    ws['A1'].alignment = Alignment(horizontal='center')
    
    ws.merge_cells('A2:F2')
    ws['A2'] = f"Generated: {datetime.now().strftime('%B %d, %Y')}"
    ws['A2'].alignment = Alignment(horizontal='center')
    
    # Headers
    headers = ['Agency', 'Invoice Amount', 'Paid', 'Outstanding', 'Previous Debit', 'Total Due']
    for col, header in enumerate(headers, 1):
        cell = ws.cell(row=4, column=col, value=header)
        cell.fill = navy_fill
        cell.font = header_font
        cell.alignment = Alignment(horizontal='center')
        cell.border = thin_border
    
    # Data rows
    row = 5
    for item in summary_data:
        ws.cell(row=row, column=1, value=item['agency'].name).border = thin_border
        ws.cell(row=row, column=2, value=item['invoice_amount']).border = thin_border
        ws.cell(row=row, column=2).number_format = '$#,##0.00'
        ws.cell(row=row, column=3, value=item['paid_amount']).border = thin_border
        ws.cell(row=row, column=3).number_format = '$#,##0.00'
        ws.cell(row=row, column=4, value=item['invoice_outstanding']).border = thin_border
        ws.cell(row=row, column=4).number_format = '$#,##0.00'
        ws.cell(row=row, column=5, value=item['previous_debit'] if item['previous_debit'] > 0 else 0).border = thin_border
        ws.cell(row=row, column=5).number_format = '$#,##0.00'
        ws.cell(row=row, column=6, value=item['total_due']).border = thin_border
        ws.cell(row=row, column=6).number_format = '$#,##0.00'
        row += 1
    
    # Totals row
    totals_row = row
    ws.cell(row=totals_row, column=1, value='TOTALS').font = totals_font
    ws.cell(row=totals_row, column=1).fill = light_navy_fill
    
    for col, key in enumerate(['invoice_amount', 'paid_amount', 'invoice_outstanding', 'previous_debit', 'total_due'], 2):
        cell = ws.cell(row=totals_row, column=col, value=totals[key])
        cell.font = totals_font
        cell.fill = light_navy_fill
        cell.border = thin_border
        cell.number_format = '$#,##0.00'
    
    # Adjust column widths
    ws.column_dimensions['A'].width = 25
    for col in ['B', 'C', 'D', 'E', 'F']:
        ws.column_dimensions[col].width = 15
    
    # Save to buffer
    buffer = io.BytesIO()
    wb.save(buffer)
    buffer.seek(0)
    
    filename = f'Balance_Summary_{current_period.period_name.replace(" ", "_")}.xlsx'
    return send_file(buffer, as_attachment=True, download_name=filename, 
                    mimetype='application/vnd.openxmlformats-officedocument.spreadsheetml.sheet')
```

---

## 5. DASHBOARD TEMPLATE (`/app/templates/b2b/dashboard.html`)

**Key Features:**
- Total Agencies stat card
- Recent Bookings stat card
- Pending Invoices stat card
- Agency cards with booking count and revenue
- Recent B2B bookings table with Reference, Agency, Lead Guest, Service, Date, Amount, Status
- Pending invoices table with Invoice #, Agency, Period, Amount, Status
- Search/filter for agencies
- Period selector dropdown

---

## 6. BALANCE SUMMARY TEMPLATE (`/app/templates/b2b/balance_summary.html`)

**Key Features:**
- 4 summary cards: Total Invoice Amount, Total Paid, Previous Debits, Total Amount Due
- Period selector dropdown
- Export buttons: PDF, Excel, Word
- Agency table with columns:
  - Agency name (linked to agency detail)
  - Invoice Amount
  - Paid amount
  - Outstanding balance
  - Previous debit
  - Total Due
  - Actions (view invoices, view debits)
- Totals row with summary data
- Color-coded amounts (navy for paid, orange for debits, warning for outstanding)

---

## 7. ROUTES SUMMARY

| Route | Method | Purpose |
|-------|--------|---------|
| `/b2b/` | GET | Main B2B dashboard |
| `/b2b/balance-summary` | GET | Agency balance summary view |
| `/b2b/balance-summary/pdf` | GET | Download summary as PDF |
| `/b2b/balance-summary/excel` | GET | Download summary as Excel |
| `/b2b/balance-summary/word` | GET | Download summary as Word |

---

## 8. KEY FEATURES

✅ **Dashboard Overview**
- Total agencies count
- Recent bookings (20 most recent)
- Pending unpaid invoices
- Agency cards with revenue metrics

✅ **Balance Summary**
- All agencies with current period invoices
- Invoice totals, paid amounts, outstanding balances
- Previous debit tracking from prior periods
- Total amount due calculation

✅ **Multi-Format Export**
- PDF with professional header, period info, totals row
- Excel with formatting, currency formatting, borders
- Word document with tables and styling

✅ **Performance Optimized**
- SQL aggregation for summary totals (not per-agency loops)
- Efficient queries with proper filtering
- Indexed lookups

✅ **Visual Design**
- Navy blue (#1e3a5f) headers and accents
- Golden orange (#E89B5B - #E67E22) for debit amounts
- Color-coded status indicators
- Responsive card layouts
- Sortable/filterable tables

---

## 9. DATABASE QUERIES

The dashboard and summary use optimized SQL aggregation:

```python
# Fast invoice totals aggregation
invoice_totals = db.session.query(
    AgencyInvoice.agency_id,
    func.sum(AgencyInvoice.total_amount).label('invoice_amount')
).filter(
    AgencyInvoice.billing_period_id == current_period.id
).group_by(AgencyInvoice.agency_id).all()

# Fast payment totals aggregation
payment_totals = db.session.query(
    AgencyInvoice.agency_id,
    func.sum(AgencyInvoicePayment.amount).label('paid_amount')
).join(
    AgencyInvoicePayment, AgencyInvoice.id == AgencyInvoicePayment.agency_invoice_id
).filter(
    AgencyInvoice.billing_period_id == current_period.id
).group_by(AgencyInvoice.agency_id).all()
```

This approach is much faster than looping through agencies and calculating totals per agency.

---

## 10. COLOR SCHEME

- **Primary**: Navy Blue (#1e3a5f)
- **Accent**: Golden Orange (#E89B5B to #E67E22)
- **Highlight**: Light Blue (#E8F6F6)
- **Text**: Dark Blue (#16304d)
- **Neutral**: Light Gray (#f8f9fa)

All colors follow the required design palette.
