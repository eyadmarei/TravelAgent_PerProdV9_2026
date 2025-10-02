from flask import Blueprint, jsonify, send_file, request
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
import io
import os
from datetime import datetime

invoice_api = Blueprint('invoice_api', __name__)

@invoice_api.route('/api/invoice/<int:booking_id>/generate', methods=['POST'])
@login_required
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
        
        # Professional Company Header with logo and dark blue background
        logo_path = os.path.join(os.path.dirname(__file__), '../../static/arabilogo.jpg')
        
        # Try to load logo, fallback to text-only if not found
        try:
            if os.path.exists(logo_path):
                logo = Image(logo_path, width=1.2*inch, height=1.2*inch)
                # Create a table with logo and company name side by side
                company_para = Paragraph('<para align="center"><b><font size="18" color="white">Arab Travel Group</font></b><br/><font size="14" color="white">INVOICE</font></para>', styles['Normal'])
                header_data = [[logo, company_para]]
                header_table = Table(header_data, colWidths=[1.5*inch, 6*inch])
                header_table.setStyle(TableStyle([
                    ('BACKGROUND', (0, 0), (-1, -1), colors.HexColor('#2c5aa0')),  # Dark blue background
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
                header_data = [['Arab Travel Group'], ['INVOICE']]
                header_table = Table(header_data, colWidths=[page_width])
                header_table.setStyle(TableStyle([
                    ('BACKGROUND', (0, 0), (-1, -1), colors.HexColor('#2c5aa0')),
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
            header_data = [['Arab Travel Group'], ['INVOICE']]
            header_table = Table(header_data, colWidths=[page_width])
            header_table.setStyle(TableStyle([
                ('BACKGROUND', (0, 0), (-1, -1), colors.HexColor('#2c5aa0')),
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
        
        # Invoice reference with yellow-orange highlight
        ref_data = [[f'Invoice #: {booking.invoice_number or booking.reference_number}']]
        ref_table = Table(ref_data, colWidths=[page_width])
        ref_table.setStyle(TableStyle([
            ('BACKGROUND', (0, 0), (-1, -1), colors.HexColor('#FFB347')),  # Yellow-orange
            ('TEXTCOLOR', (0, 0), (-1, -1), colors.HexColor('#2c5aa0')),   # Dark blue font
            ('ALIGN', (0, 0), (-1, -1), 'CENTER'),
            ('FONTNAME', (0, 0), (-1, -1), 'Helvetica-Bold'),
            ('FONTSIZE', (0, 0), (-1, -1), 14),
            ('TOPPADDING', (0, 0), (-1, -1), 10),
            ('BOTTOMPADDING', (0, 0), (-1, -1), 10),
        ]))
        story.append(ref_table)
        story.append(Spacer(1, 0.3*inch))
        
        # Customer and booking info
        info_data = [
            ['Customer:', booking.requester.first_name + ' ' + booking.requester.last_name if booking.requester else 'Unknown'],
            ['Email:', booking.requester.email if booking.requester else 'N/A'],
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
        
        # Services table
        story.append(Paragraph("Services:", styles['Heading3']))
        story.append(Spacer(1, 0.2*inch))
        
        service_data = [['Service Type', 'Description', 'Dates', 'Amount']]
        total_amount = 0
        
        for item in booking.service_items:
            date_range = ''
            if item.start_date and item.end_date:
                date_range = f"{item.start_date} to {item.end_date}"
            
            service_data.append([
                item.service_type,
                item.description or 'N/A',
                date_range,
                f"${item.amount:.2f}" if item.amount else "$0.00"
            ])
            total_amount += item.amount or 0
        
        service_table = Table(service_data, colWidths=[1.5*inch, 2.5*inch, 1.5*inch, 1*inch])
        service_table.setStyle(TableStyle([
            ('BACKGROUND', (0, 0), (-1, 0), colors.grey),
            ('TEXTCOLOR', (0, 0), (-1, 0), colors.whitesmoke),
            ('FONTNAME', (0, 0), (-1, 0), 'Helvetica-Bold'),
            ('FONTSIZE', (0, 0), (-1, 0), 10),
            ('FONTNAME', (0, 1), (-1, -1), 'Helvetica'),
            ('FONTSIZE', (0, 1), (-1, -1), 9),
            ('ALIGN', (0, 0), (-1, -1), 'LEFT'),
            ('ALIGN', (-1, 0), (-1, -1), 'RIGHT'),
            ('VALIGN', (0, 0), (-1, -1), 'MIDDLE'),
            ('GRID', (0, 0), (-1, -1), 1, colors.black),
        ]))
        story.append(service_table)
        story.append(Spacer(1, 0.3*inch))
        
        # Total
        total_data = [['TOTAL AMOUNT:', f"${total_amount:.2f}"]]
        total_table = Table(total_data, colWidths=[5*inch, 1.5*inch])
        total_table.setStyle(TableStyle([
            ('FONTNAME', (0, 0), (-1, -1), 'Helvetica-Bold'),
            ('FONTSIZE', (0, 0), (-1, -1), 12),
            ('ALIGN', (0, 0), (-1, -1), 'RIGHT'),
            ('BACKGROUND', (0, 0), (-1, -1), colors.lightgrey),
            ('BOX', (0, 0), (-1, -1), 2, colors.black),
        ]))
        story.append(total_table)
        story.append(Spacer(1, 0.4*inch))
        
        # Professional Footer
        footer_data = [
            ['Customer Service: +971 4 123 4567 | support@arabtravelgroup.com'],
            ['Thank you for choosing Arab Travel Group. Have a pleasant journey!']
        ]
        
        footer_table = Table(footer_data, colWidths=[page_width])
        footer_table.setStyle(TableStyle([
            ('BACKGROUND', (0, 0), (-1, -1), colors.HexColor('#f5f5f5')),  # Light grey background
            ('ALIGN', (0, 0), (-1, -1), 'CENTER'),
            ('FONTNAME', (0, 0), (-1, -1), 'Helvetica'),
            ('FONTSIZE', (0, 0), (-1, -1), 10),
            ('TEXTCOLOR', (0, 0), (-1, -1), colors.HexColor('#666666')),
            ('TOPPADDING', (0, 0), (-1, -1), 10),
            ('BOTTOMPADDING', (0, 0), (-1, -1), 10),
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
@login_required
def download_invoice(booking_id):
    """Quick download link for invoice"""
    return generate_invoice_pdf(booking_id)