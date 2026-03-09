from flask import Blueprint, jsonify, send_file, request, render_template
from flask_login import login_required
from app import db
from app.models.booking import Booking
from app.models.customer import Customer
from reportlab.pdfgen import canvas
from reportlab.lib.pagesizes import letter
from reportlab.lib import colors
from reportlab.platypus import SimpleDocTemplate, Table, TableStyle, Paragraph, Spacer, Image
from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
from reportlab.lib.units import inch
from docx import Document
from docx.shared import Inches, Pt, RGBColor
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.oxml.parser import OxmlElement
from docx.oxml.ns import qn
import io
import os
from datetime import datetime

invoice_api = Blueprint('invoice_api', __name__)

@invoice_api.route('/api/invoice/<int:booking_id>/generate', methods=['GET', 'POST'])

def generate_invoice_pdf(booking_id):
    """Generate PDF invoice for a booking"""
    try:
        booking = Booking.query.get(booking_id)
        if not booking:
            return jsonify({'error': 'Booking not found'}), 404
        
        # Create PDF in memory
        buffer = io.BytesIO()
        doc = SimpleDocTemplate(buffer, pagesize=letter, 
                               topMargin=0.5*inch, bottomMargin=0.5*inch,
                               leftMargin=0.5*inch, rightMargin=0.5*inch)
        styles = getSampleStyleSheet()
        story = []
        
        # Full page width (letter size with 0.5" margins on each side = 7.5")
        page_width = 7.5*inch
        
        # Brand colors - Navy + Orange
        NAVY_COLOR = '#0B1F3B'
        ORANGE_COLOR = '#F36B21'
        
        # Professional Company Header with logo and navy background
        logo_path = os.path.join(os.path.dirname(__file__), '../../static/arabilogo.jpg')
        
        # Try to load logo, fallback to text-only if not found
        try:
            if os.path.exists(logo_path):
                logo = Image(logo_path, width=1.2*inch, height=1.2*inch)
                # Create a table with logo and company name side by side
                company_para = Paragraph('<para align="center"><b><font size="18" color="white">Arab Office Travel &amp; Tourism</font></b><br/><font size="14" color="white">INVOICE</font></para>', styles['Normal'])
                header_data = [[logo, company_para]]
                header_table = Table(header_data, colWidths=[1.5*inch, 6*inch])
                header_table.setStyle(TableStyle([
                    ('BACKGROUND', (0, 0), (-1, -1), colors.HexColor(NAVY_COLOR)),
                    ('ALIGN', (0, 0), (0, 0), 'CENTER'),
                    ('ALIGN', (1, 0), (1, 0), 'CENTER'),
                    ('VALIGN', (0, 0), (-1, -1), 'MIDDLE'),
                    ('TOPPADDING', (0, 0), (-1, -1), 15),
                    ('BOTTOMPADDING', (0, 0), (-1, -1), 15),
                    ('LEFTPADDING', (0, 0), (-1, -1), 15),
                    ('RIGHTPADDING', (0, 0), (-1, -1), 15),
                ]))
            else:
                # Fallback to text-only header
                header_data = [['Arab Office Travel & Tourism'], ['INVOICE']]
                header_table = Table(header_data, colWidths=[page_width])
                header_table.setStyle(TableStyle([
                    ('BACKGROUND', (0, 0), (-1, -1), colors.HexColor(NAVY_COLOR)),
                    ('TEXTCOLOR', (0, 0), (-1, -1), colors.white),
                    ('ALIGN', (0, 0), (-1, -1), 'CENTER'),
                    ('FONTNAME', (0, 0), (0, 0), 'Helvetica-Bold'),
                    ('FONTSIZE', (0, 0), (0, 0), 18),
                    ('FONTNAME', (0, 1), (0, 1), 'Helvetica'),
                    ('FONTSIZE', (0, 1), (0, 1), 14),
                    ('VALIGN', (0, 0), (-1, -1), 'MIDDLE'),
                    ('TOPPADDING', (0, 0), (-1, -1), 15),
                    ('BOTTOMPADDING', (0, 0), (-1, -1), 15),
                ]))
        except Exception as e:
            # If logo loading fails, use text-only header
            header_data = [['Arab Office Travel & Tourism'], ['INVOICE']]
            header_table = Table(header_data, colWidths=[page_width])
            header_table.setStyle(TableStyle([
                ('BACKGROUND', (0, 0), (-1, -1), colors.HexColor(NAVY_COLOR)),
                ('TEXTCOLOR', (0, 0), (-1, -1), colors.white),
                ('ALIGN', (0, 0), (-1, -1), 'CENTER'),
                ('FONTNAME', (0, 0), (0, 0), 'Helvetica-Bold'),
                ('FONTSIZE', (0, 0), (0, 0), 18),
                ('FONTNAME', (0, 1), (0, 1), 'Helvetica'),
                ('FONTSIZE', (0, 1), (0, 1), 14),
                ('VALIGN', (0, 0), (-1, -1), 'MIDDLE'),
                ('TOPPADDING', (0, 0), (-1, -1), 15),
                ('BOTTOMPADDING', (0, 0), (-1, -1), 15),
            ]))
        
        story.append(header_table)
        story.append(Spacer(1, 0.3*inch))
        
        # Invoice reference with light gray background
        ref_data = [[f'Invoice #: {booking.invoice_number or booking.reference_number}']]
        ref_table = Table(ref_data, colWidths=[page_width])
        ref_table.setStyle(TableStyle([
            ('BACKGROUND', (0, 0), (-1, -1), colors.HexColor('#F3F4F6')),  # Light gray
            ('TEXTCOLOR', (0, 0), (-1, -1), colors.HexColor(NAVY_COLOR)),   # Navy font
            ('ALIGN', (0, 0), (-1, -1), 'CENTER'),
            ('FONTNAME', (0, 0), (-1, -1), 'Helvetica-Bold'),
            ('FONTSIZE', (0, 0), (-1, -1), 14),
            ('TOPPADDING', (0, 0), (-1, -1), 10),
            ('BOTTOMPADDING', (0, 0), (-1, -1), 10),
        ]))
        story.append(ref_table)
        story.append(Spacer(1, 0.3*inch))
        
        # Customer and booking info
        customer_name = 'Unknown'
        customer_email = 'N/A'
        if booking.customer:
            customer_name = booking.customer.name
            customer_email = booking.customer.email
        elif booking.requester:
            customer_name = booking.requester.first_name + ' ' + booking.requester.last_name
            customer_email = booking.requester.email
        
        info_data = [
            ['Customer:', customer_name],
            ['Email:', customer_email],
            ['Booking Reference:', booking.reference_number],
            ['Booking Date:', booking.created_at.strftime('%Y-%m-%d') if booking.created_at else 'N/A'],
            ['Status:', booking.status],
            ['Invoice Date:', datetime.now().strftime('%Y-%m-%d')]
        ]
        
        info_table = Table(info_data, colWidths=[2*inch, 4*inch])
        info_table.setStyle(TableStyle([
            ('FONTNAME', (0, 0), (-1, -1), 'Helvetica'),
            ('FONTSIZE', (0, 0), (-1, -1), 10),
            ('FONTNAME', (0, 0), (0, -1), 'Helvetica-Bold'),
            ('ALIGN', (0, 0), (-1, -1), 'LEFT'),
            ('VALIGN', (0, 0), (-1, -1), 'TOP'),
        ]))
        story.append(info_table)
        story.append(Spacer(1, 0.5*inch))
        
        # Services table with Type flags
        story.append(Paragraph("Services:", styles['Heading3']))
        story.append(Spacer(1, 0.2*inch))
        
        service_data = [['Type', 'Service', 'Description', 'Dates', 'Amount']]
        
        # Show all service items with flags
        for item in booking.service_items:
            # Determine the type flag
            if item.invoice_number == booking.invoice_number:
                type_flag = 'Invoice'
            elif item.invoice_number and item.invoice_number.startswith('DM-'):
                type_flag = 'Debit'
            elif item.invoice_number and item.invoice_number.startswith('CM-'):
                type_flag = 'Credit'
            else:
                continue  # Skip items without invoice numbers
                
            date_range = ''
            
            # Try to get dates from confirmation document
            confirmation_doc = None
            if hasattr(item, 'documents') and item.documents:
                for service_doc in item.documents:
                    if service_doc.document_type == 'CONFIRMATION':
                        confirmation_doc = service_doc
                        break
            
            if confirmation_doc:
                try:
                    import json
                    conf_data = json.loads(confirmation_doc.notes) if confirmation_doc.notes else {}
                    
                    if item.service_type == 'FLIGHT':
                        segments = conf_data.get('segments', [])
                        if segments:
                            first_date = segments[0].get('flight_date', '')
                            last_date = segments[-1].get('flight_date', '') if len(segments) > 1 else first_date
                            if first_date and last_date and first_date != last_date:
                                date_range = f"{first_date} to {last_date}"
                            elif first_date:
                                date_range = first_date
                    elif item.service_type == 'HOTEL':
                        checkin = conf_data.get('checkin_date', '') or conf_data.get('from_date', '') or conf_data.get('check_in_date', '')
                        checkout = conf_data.get('checkout_date', '') or conf_data.get('to_date', '') or conf_data.get('check_out_date', '')
                        if checkin and checkout:
                            date_range = f"{checkin} to {checkout}"
                        elif checkin:
                            date_range = checkin
                    elif item.service_type == 'INSURANCE':
                        start_date = conf_data.get('start_date', '') or conf_data.get('policy_start_date', '')
                        end_date = conf_data.get('end_date', '') or conf_data.get('policy_end_date', '')
                        if start_date and end_date:
                            date_range = f"{start_date} to {end_date}"
                        elif start_date:
                            date_range = start_date
                    elif item.service_type == 'VISA':
                        app_date = conf_data.get('application_date', '')
                        valid_date = conf_data.get('validity_date', '') or conf_data.get('valid_until', '')
                        if app_date and valid_date:
                            date_range = f"{app_date} to {valid_date}"
                        elif app_date:
                            date_range = app_date
                except Exception:
                    pass
            
            # Fallback to service item dates
            if not date_range and item.start_date and item.end_date:
                start = item.start_date.strftime('%Y-%m-%d') if hasattr(item.start_date, 'strftime') else str(item.start_date)
                end = item.end_date.strftime('%Y-%m-%d') if hasattr(item.end_date, 'strftime') else str(item.end_date)
                date_range = f"{start} to {end}"
            elif not date_range and item.start_date:
                date_range = item.start_date.strftime('%Y-%m-%d') if hasattr(item.start_date, 'strftime') else str(item.start_date)
            
            # For package pricing, don't show individual amounts for invoice items
            if booking.is_package_pricing and type_flag == 'Invoice':
                amount_display = '-'
            else:
                # Show negative for credit memos
                if type_flag == 'Credit':
                    amount_display = f"-${abs(item.amount):.2f}" if item.amount else "$0.00"
                else:
                    amount_display = f"${item.amount:.2f}" if item.amount else "$0.00"
            
            # Use full description - no truncation to preserve customer names
            description = item.description or 'N/A'
            
            service_data.append([
                type_flag,
                item.service_type,
                Paragraph(description, styles['Normal']),
                date_range,
                amount_display
            ])
        
        # Use the booking's total_amount (handles both calculated and manually set amounts)
        total_amount = booking.total_amount or 0
        
        service_table = Table(service_data, colWidths=[0.8*inch, 1.1*inch, 2.4*inch, 1.6*inch, 1.1*inch])
        service_table.setStyle(TableStyle([
            ('BACKGROUND', (0, 0), (-1, 0), colors.HexColor(NAVY_COLOR)),  # Navy header
            ('TEXTCOLOR', (0, 0), (-1, 0), colors.whitesmoke),
            ('FONTNAME', (0, 0), (-1, 0), 'Helvetica-Bold'),
            ('FONTSIZE', (0, 0), (-1, 0), 10),
            ('FONTNAME', (0, 1), (-1, -1), 'Helvetica'),
            ('FONTSIZE', (0, 1), (-1, -1), 9),
            ('ALIGN', (0, 0), (-1, -1), 'LEFT'),
            ('ALIGN', (-1, 0), (-1, -1), 'RIGHT'),
            ('VALIGN', (0, 0), (-1, -1), 'TOP'),
            ('GRID', (0, 0), (-1, -1), 1, colors.HexColor('#cccccc')),
            ('TOPPADDING', (0, 0), (-1, -1), 8),
            ('BOTTOMPADDING', (0, 0), (-1, -1), 8),
            ('LEFTPADDING', (0, 0), (-1, -1), 6),
            ('RIGHTPADDING', (0, 0), (-1, -1), 6),
            ('WORDWRAP', (0, 0), (-1, -1), True),
        ]))
        story.append(service_table)
        story.append(Spacer(1, 0.3*inch))
        
        # Total and Net Amount Due
        # Calculate payments and credits
        from app.models.invoice import Invoice
        
        total_paid = sum(payment.amount for payment in booking.payments) if booking.payments else 0
        credit_memos = Invoice.query.filter_by(booking_id=booking.id, is_credit_memo=True).all()
        debit_memos = Invoice.query.filter_by(booking_id=booking.id, is_debit_memo=True).all()
        total_credited = sum(abs(memo.total_amount) for memo in credit_memos)
        total_debits = sum(memo.total_amount for memo in debit_memos)
        net_amount_due = total_amount + total_debits - total_credited - total_paid
        
        # Total summary table - build dynamically based on what exists
        summary_data = [
            ['Subtotal:', f"${total_amount:.2f}"],
            ['Tax:', '$0.00']
        ]
        
        # Add debit memos total if any
        if total_debits > 0:
            summary_data.append(['Add: Debit Memos:', f"+${total_debits:.2f}"])
        
        # Add credit memos total if any
        if total_credited > 0:
            summary_data.append(['Less: Credit Memos:', f"-${total_credited:.2f}"])
        
        # Invoice total - show cancellation fee label if there are credits
        if total_credited > 0:
            summary_data.append(['INVOICE TOTAL (Cancellation Fee):', f"${total_amount + total_debits - total_credited:.2f}"])
        else:
            summary_data.append(['INVOICE TOTAL:', f"${total_amount + total_debits - total_credited:.2f}"])
        
        # Calculate payment totals (positive = payments, negative = refunds)
        if booking.payments:
            total_payments_amount = sum(p.amount for p in booking.payments if p.amount > 0)
            total_refunds_amount = sum(abs(p.amount) for p in booking.payments if p.amount < 0)
            
            if total_payments_amount > 0:
                summary_data.append(['Less: Payments Applied:', f"-${total_payments_amount:.2f}"])
            
            if total_refunds_amount > 0:
                summary_data.append(['Add: Refund Issued:', f"+${total_refunds_amount:.2f}"])
        
        # Net amount due
        summary_data.append(['NET AMOUNT DUE:', f"${net_amount_due:.2f}"])
        
        summary_table = Table(summary_data, colWidths=[5.5*inch, 1.5*inch])
        last_row = len(summary_data) - 1  # Index of the last row (NET AMOUNT DUE)
        summary_table.setStyle(TableStyle([
            ('FONTNAME', (0, 0), (-1, -1), 'Helvetica-Bold'),
            ('FONTSIZE', (0, 0), (-1, -1), 11),
            ('ALIGN', (0, 0), (-1, -1), 'RIGHT'),
            ('BACKGROUND', (0, last_row), (1, last_row), colors.HexColor('#F3F4F6')),  # Light gray for net due
            ('TEXTCOLOR', (0, last_row), (1, last_row), colors.HexColor(NAVY_COLOR)),   # Navy text
            ('FONTSIZE', (0, last_row), (1, last_row), 14),
            ('BOX', (0, 0), (-1, -1), 1, colors.HexColor('#cccccc')),
            ('LINEABOVE', (0, last_row), (-1, last_row), 2, colors.HexColor(NAVY_COLOR)),
            ('TOPPADDING', (0, 0), (-1, -1), 10),
            ('BOTTOMPADDING', (0, 0), (-1, -1), 10),
            ('LEFTPADDING', (0, 0), (-1, -1), 10),
            ('RIGHTPADDING', (0, 0), (-1, -1), 10),
        ]))
        story.append(summary_table)
        story.append(Spacer(1, 0.3*inch))
        
        # Bank Details Section
        bank_header = [['BANK DETAILS']]
        bank_header_table = Table(bank_header, colWidths=[page_width])
        bank_header_table.setStyle(TableStyle([
            ('BACKGROUND', (0, 0), (-1, -1), colors.HexColor(NAVY_COLOR)),
            ('TEXTCOLOR', (0, 0), (-1, -1), colors.white),
            ('ALIGN', (0, 0), (-1, -1), 'CENTER'),
            ('FONTNAME', (0, 0), (-1, -1), 'Helvetica-Bold'),
            ('FONTSIZE', (0, 0), (-1, -1), 11),
            ('TOPPADDING', (0, 0), (-1, -1), 8),
            ('BOTTOMPADDING', (0, 0), (-1, -1), 8),
        ]))
        story.append(bank_header_table)
        
        # Bank details data - three banks (simplified layout)
        bank_data = [
            ['Arab Bank', 'Bank of Palestine', 'Al-Quds Bank'],
            ['USD ACC: 9070-142464-510', 'USD ACC: 2220908', 'ACC: 0402/8052590/002/0010/000'],
            ['IBAN: PS76 ARAB 0000 0000', 'IBAN: PS58 PALS 0458 2220', 'IBAN: PS57 ALDN 0402 8052'],
            ['9070 1424 6457 0', '9080 0130 0000 0', '5900 0200 1000 0'],
        ]
        
        bank_table = Table(bank_data, colWidths=[2.5*inch, 2.5*inch, 2.5*inch])
        bank_table.setStyle(TableStyle([
            ('FONTNAME', (0, 0), (-1, -1), 'Helvetica'),
            ('FONTSIZE', (0, 0), (-1, -1), 8),
            ('FONTNAME', (0, 0), (-1, 0), 'Helvetica-Bold'),
            ('ALIGN', (0, 0), (-1, -1), 'CENTER'),
            ('VALIGN', (0, 0), (-1, -1), 'MIDDLE'),
            ('BACKGROUND', (0, 0), (-1, 0), colors.HexColor('#e8e8e8')),
            ('BACKGROUND', (0, 1), (-1, -1), colors.HexColor('#f8f8f8')),
            ('BOX', (0, 0), (-1, -1), 1, colors.HexColor('#cccccc')),
            ('INNERGRID', (0, 0), (-1, -1), 0.5, colors.HexColor('#dddddd')),
            ('TOPPADDING', (0, 0), (-1, -1), 6),
            ('BOTTOMPADDING', (0, 0), (-1, -1), 6),
            ('LEFTPADDING', (0, 0), (-1, -1), 5),
            ('RIGHTPADDING', (0, 0), (-1, -1), 5),
        ]))
        story.append(bank_table)
        story.append(Spacer(1, 0.3*inch))
        
        # Thank You Message
        thank_you_data = [['Thank You for Your Business!']]
        thank_you_table = Table(thank_you_data, colWidths=[page_width])
        thank_you_table.setStyle(TableStyle([
            ('BACKGROUND', (0, 0), (-1, -1), colors.HexColor(NAVY_COLOR)),
            ('TEXTCOLOR', (0, 0), (-1, -1), colors.white),
            ('ALIGN', (0, 0), (-1, -1), 'CENTER'),
            ('FONTNAME', (0, 0), (-1, -1), 'Helvetica-Bold'),
            ('FONTSIZE', (0, 0), (-1, -1), 14),
            ('TOPPADDING', (0, 0), (-1, -1), 12),
            ('BOTTOMPADDING', (0, 0), (-1, -1), 12),
        ]))
        story.append(thank_you_table)
        story.append(Spacer(1, 0.2*inch))
        
        # Professional Footer with company information - Customer email for regular invoices
        footer_data = [
            ['Arab Office Travel & Tourism'],
            ['Ramallah, Palestine'],
            ['Tel: +970 2 2956640 | +970 2 2953537 | Fax: +970 2 2951331 | Mob: +970 599 440441 | P.O.Box: 27'],
            ['Email: Info@arabtravel.ps'],
            ['Web: www.arabtravel.ps']
        ]
        
        footer_table = Table(footer_data, colWidths=[page_width])
        footer_table.setStyle(TableStyle([
            ('BACKGROUND', (0, 0), (-1, -1), colors.HexColor('#f5f5f5')),
            ('ALIGN', (0, 0), (-1, -1), 'CENTER'),
            ('FONTNAME', (0, 0), (0, 0), 'Helvetica-Bold'),
            ('FONTNAME', (0, 1), (-1, -1), 'Helvetica'),
            ('FONTSIZE', (0, 0), (-1, -1), 8),
            ('TEXTCOLOR', (0, 0), (-1, -1), colors.HexColor('#666666')),
            ('TOPPADDING', (0, 0), (-1, -1), 4),
            ('BOTTOMPADDING', (0, 0), (-1, -1), 4),
        ]))
        story.append(footer_table)
        
        # Build PDF
        doc.build(story)
        buffer.seek(0)
        
        return send_file(
            buffer,
            as_attachment=True,
            download_name=f"invoice_{booking.reference_number}.pdf",
            mimetype='application/pdf'
        )
        
    except Exception as e:
        return jsonify({'error': f'Failed to generate invoice: {str(e)}'}), 500

@invoice_api.route('/api/invoice/<int:booking_id>/download')

def download_invoice(booking_id):
    """Quick download link for invoice"""
    return generate_invoice_pdf(booking_id)

@invoice_api.route('/api/invoice/<int:booking_id>/print')
@login_required
def print_invoice(booking_id):
    booking = Booking.query.get_or_404(booking_id)
    return render_template('booking/invoice_print.html', booking=booking)

@invoice_api.route('/api/invoice/<int:booking_id>/word', methods=['GET'])

def generate_invoice_word(booking_id):
    """Generate Word document invoice for a booking"""
    try:
        booking = Booking.query.get(booking_id)
        if not booking:
            return jsonify({'error': 'Booking not found'}), 404
        
        # Create Word document
        doc = Document()
        
        # Set document margins
        sections = doc.sections
        for section in sections:
            section.top_margin = Inches(0.5)
            section.bottom_margin = Inches(0.5)
            section.left_margin = Inches(0.5)
            section.right_margin = Inches(0.5)
        
        # Add logo and header
        logo_path = os.path.join(os.path.dirname(__file__), '../../static/arabilogo.jpg')
        if os.path.exists(logo_path):
            try:
                header_table = doc.add_table(rows=1, cols=2)
                header_table.autofit = False
                
                # Logo cell
                logo_cell = header_table.rows[0].cells[0]
                logo_para = logo_cell.paragraphs[0]
                logo_run = logo_para.add_run()
                logo_run.add_picture(logo_path, width=Inches(1.2))
                
                # Company name cell
                company_cell = header_table.rows[0].cells[1]
                company_para = company_cell.paragraphs[0]
                company_para.alignment = WD_ALIGN_PARAGRAPH.CENTER
                
                company_run = company_para.add_run('Arab Travel Group\n')
                company_run.font.size = Pt(20)
                company_run.font.bold = True
                company_run.font.color.rgb = RGBColor(255, 255, 255)
                
                invoice_run = company_para.add_run('INVOICE')
                invoice_run.font.size = Pt(16)
                invoice_run.font.color.rgb = RGBColor(255, 255, 255)
                
                # Apply blue background to table
                for cell in header_table.rows[0].cells:
                    shading_elm = OxmlElement('w:shd')
                    shading_elm.set(qn('w:fill'), '2c5aa0')
                    cell._element.get_or_add_tcPr().append(shading_elm)
                
            except Exception as e:
                # Fallback to text header if logo fails
                header = doc.add_heading('Arab Travel Group', 0)
                header.alignment = WD_ALIGN_PARAGRAPH.CENTER
                subheader = doc.add_heading('INVOICE', level=2)
                subheader.alignment = WD_ALIGN_PARAGRAPH.CENTER
        else:
            header = doc.add_heading('Arab Travel Group', 0)
            header.alignment = WD_ALIGN_PARAGRAPH.CENTER
            subheader = doc.add_heading('INVOICE', level=2)
            subheader.alignment = WD_ALIGN_PARAGRAPH.CENTER
        
        doc.add_paragraph()
        
        # Invoice reference with yellow background
        ref_para = doc.add_paragraph()
        ref_para.alignment = WD_ALIGN_PARAGRAPH.CENTER
        ref_run = ref_para.add_run(f'Invoice #: {booking.invoice_number or booking.reference_number}')
        ref_run.font.size = Pt(14)
        ref_run.font.bold = True
        ref_run.font.color.rgb = RGBColor(44, 90, 160)  # Dark blue
        
        doc.add_paragraph()
        
        # Customer and booking info
        info_table = doc.add_table(rows=6, cols=2)
        info_table.style = 'Light Grid Accent 1'
        
        customer_name = 'Unknown'
        customer_email = 'N/A'
        if booking.customer:
            customer_name = booking.customer.name
            customer_email = booking.customer.email
        elif booking.requester:
            customer_name = booking.requester.first_name + ' ' + booking.requester.last_name
            customer_email = booking.requester.email
        
        info_data = [
            ['Customer:', customer_name],
            ['Email:', customer_email],
            ['Booking Reference:', booking.reference_number],
            ['Booking Date:', booking.created_at.strftime('%Y-%m-%d') if booking.created_at else 'N/A'],
            ['Status:', booking.status],
            ['Invoice Date:', datetime.now().strftime('%Y-%m-%d')]
        ]
        
        for i, (label, value) in enumerate(info_data):
            info_table.rows[i].cells[0].text = label
            info_table.rows[i].cells[0].paragraphs[0].runs[0].font.bold = True
            info_table.rows[i].cells[1].text = value
        
        doc.add_paragraph()
        
        # Services heading
        doc.add_heading('Services:', level=3)
        
        # Services table - show all items with type flags
        all_service_items = []
        for item in booking.service_items:
            if item.invoice_number == booking.invoice_number:
                all_service_items.append((item, 'Invoice'))
            elif item.invoice_number and item.invoice_number.startswith('DM-'):
                all_service_items.append((item, 'Debit'))
            elif item.invoice_number and item.invoice_number.startswith('CM-'):
                all_service_items.append((item, 'Credit'))
        
        service_table = doc.add_table(rows=1 + len(all_service_items), cols=5)
        service_table.style = 'Light Grid Accent 1'
        
        # Header row
        header_cells = service_table.rows[0].cells
        headers = ['Type', 'Service', 'Description', 'Dates', 'Amount']
        for i, header in enumerate(headers):
            header_cells[i].text = header
            header_cells[i].paragraphs[0].runs[0].font.bold = True
        
        # Data rows - all items with type flags
        for i, (item, type_flag) in enumerate(all_service_items, start=1):
            row_cells = service_table.rows[i].cells
            date_range = ''
            if item.start_date and item.end_date:
                date_range = f"{item.start_date} to {item.end_date}"
            
            # For package pricing, don't show individual amounts for invoice items
            if booking.is_package_pricing and type_flag == 'Invoice':
                amount_display = '-'
            else:
                # Show negative for credit memos
                if type_flag == 'Credit':
                    amount_display = f"-${abs(item.amount):.2f}" if item.amount else "$0.00"
                else:
                    amount_display = f"${item.amount:.2f}" if item.amount else "$0.00"
            
            row_cells[0].text = type_flag
            row_cells[1].text = item.service_type
            row_cells[2].text = item.description or 'N/A'
            row_cells[3].text = date_range
            row_cells[4].text = amount_display
        
        # Use the booking's total_amount (handles both calculated and manually set amounts)
        total_amount = booking.total_amount or 0
        
        doc.add_paragraph()
        
        # Total summary
        from app.models.invoice import Invoice
        
        total_paid = sum(payment.amount for payment in booking.payments) if booking.payments else 0
        credit_memos = Invoice.query.filter_by(booking_id=booking.id, is_credit_memo=True).all()
        debit_memos = Invoice.query.filter_by(booking_id=booking.id, is_debit_memo=True).all()
        total_credited = sum(abs(memo.total_amount) for memo in credit_memos)
        total_debits = sum(memo.total_amount for memo in debit_memos)
        net_amount_due = total_amount + total_debits - total_credited - total_paid
        
        # Build summary data dynamically
        summary_data = [
            ['Subtotal:', f"${total_amount:.2f}"],
            ['Tax:', '$0.00']
        ]
        
        # Add debit memos total if any
        if total_debits > 0:
            summary_data.append(['Add: Debit Memos:', f"+${total_debits:.2f}"])
        
        # Add credit memos total if any
        if total_credited > 0:
            summary_data.append(['Less: Credit Memos:', f"-${total_credited:.2f}"])
        
        # Invoice total - show cancellation fee label if there are credits
        if total_credited > 0:
            summary_data.append(['INVOICE TOTAL (Cancellation Fee):', f"${total_amount + total_debits - total_credited:.2f}"])
        else:
            summary_data.append(['INVOICE TOTAL:', f"${total_amount + total_debits - total_credited:.2f}"])
        
        # Calculate payment totals (positive = payments, negative = refunds)
        if booking.payments:
            total_payments_amount = sum(p.amount for p in booking.payments if p.amount > 0)
            total_refunds_amount = sum(abs(p.amount) for p in booking.payments if p.amount < 0)
            
            if total_payments_amount > 0:
                summary_data.append(['Less: Payments Applied:', f"-${total_payments_amount:.2f}"])
            
            if total_refunds_amount > 0:
                summary_data.append(['Add: Refund Issued:', f"+${total_refunds_amount:.2f}"])
        
        # Net amount due
        summary_data.append(['NET AMOUNT DUE:', f"${net_amount_due:.2f}"])
        
        summary_table = doc.add_table(rows=len(summary_data), cols=2)
        summary_table.style = 'Light Grid Accent 1'
        
        for i, (label, value) in enumerate(summary_data):
            summary_table.rows[i].cells[0].text = label
            summary_table.rows[i].cells[0].paragraphs[0].runs[0].font.bold = True
            summary_table.rows[i].cells[0].paragraphs[0].alignment = WD_ALIGN_PARAGRAPH.RIGHT
            summary_table.rows[i].cells[1].text = value
            summary_table.rows[i].cells[1].paragraphs[0].runs[0].font.bold = True
            summary_table.rows[i].cells[1].paragraphs[0].alignment = WD_ALIGN_PARAGRAPH.RIGHT
            
            # Highlight NET AMOUNT DUE row (last row)
            if i == len(summary_data) - 1:
                summary_table.rows[i].cells[0].paragraphs[0].runs[0].font.size = Pt(14)
                summary_table.rows[i].cells[1].paragraphs[0].runs[0].font.size = Pt(14)
                summary_table.rows[i].cells[0].paragraphs[0].runs[0].font.color.rgb = RGBColor(44, 90, 160)
                summary_table.rows[i].cells[1].paragraphs[0].runs[0].font.color.rgb = RGBColor(44, 90, 160)
        
        doc.add_paragraph()
        
        # Bank Information Section
        bank_header = doc.add_paragraph()
        bank_header.alignment = WD_ALIGN_PARAGRAPH.CENTER
        bank_header_run = bank_header.add_run('BANK DETAILS')
        bank_header_run.font.bold = True
        bank_header_run.font.size = Pt(11)
        
        bank_info = doc.add_paragraph()
        bank_info.alignment = WD_ALIGN_PARAGRAPH.CENTER
        bank_info_run = bank_info.add_run(
            'Arab Bank: USD ACC: 9070-142464-510 | IBAN: PS76 ARAB 0000 0000 9070 1424 6457 0\n'
            'Bank of Palestine: USD ACC: 2220908 | IBAN: PS58 PALS 0458 2220 9080 0130 0000 0\n'
            'Al-Quds Bank (بنك القدس): ACC: 0402/8052590/002/0010/000 | IBAN: PS57 ALDN 0402 8052 5900 0200 1000 0'
        )
        bank_info_run.font.size = Pt(8)
        bank_info_run.font.color.rgb = RGBColor(102, 102, 102)
        
        doc.add_paragraph()
        
        # Footer
        footer_para = doc.add_paragraph()
        footer_para.alignment = WD_ALIGN_PARAGRAPH.CENTER
        footer_run1 = footer_para.add_run('The Arab Office for Travel and Tourism | المكتب العربي للسياحة والسفر\n')
        footer_run1.font.size = Pt(10)
        footer_run1.font.color.rgb = RGBColor(102, 102, 102)
        
        footer_run2 = footer_para.add_run('رام الله – ش.الارسال – عمارة لجنة الزكاة – مقابل مجمع المعراج – بجانب الطريفي مول – ط1\n')
        footer_run2.font.size = Pt(9)
        footer_run2.font.color.rgb = RGBColor(102, 102, 102)
        
        footer_run3 = footer_para.add_run('Tel: +970 2 2956640 | +970 2 2953537 | Fax: +970 2 2951331 | Mob: +970 599 440441 | P.O.Box: 27\n')
        footer_run3.font.size = Pt(8)
        footer_run3.font.color.rgb = RGBColor(102, 102, 102)
        
        footer_run4 = footer_para.add_run('Customer Email (للزبائن): Info@arabtravel.ps | Web: www.arabtravel.ps')
        footer_run4.font.bold = True
        footer_run4.font.size = Pt(8)
        footer_run4.font.color.rgb = RGBColor(102, 102, 102)
        
        # Save to buffer
        buffer = io.BytesIO()
        doc.save(buffer)
        buffer.seek(0)
        
        return send_file(
            buffer,
            as_attachment=True,
            download_name=f"invoice_{booking.reference_number}.docx",
            mimetype='application/vnd.openxmlformats-officedocument.wordprocessingml.document'
        )
        
    except Exception as e:
        return jsonify({'error': f'Failed to generate Word invoice: {str(e)}'}), 500