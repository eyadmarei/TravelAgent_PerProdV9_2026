"""
Voucher generation routes
"""

from flask import Blueprint, render_template, request, jsonify, flash, redirect, url_for, send_file
from flask_login import login_required, current_user
from app.services.airline_voucher_generator import AirlineVoucherGenerator
from app.models import Booking
from app.models.service import ServiceItem
import tempfile
import os
import json
import logging

voucher_bp = Blueprint('voucher', __name__)

@voucher_bp.route('/booking/<int:booking_id>/voucher/preview')
@login_required
def voucher_preview(booking_id):
    """Show voucher preview page with detailed extracted data"""
    logging.info(f"ROUTE DEBUG: Voucher preview route called for booking {booking_id}")
    
    booking = Booking.query.get_or_404(booking_id)
    logging.info(f"ROUTE DEBUG: Found booking {booking.id} with {len(list(booking.service_items))} service items")
    
    # Extract voucher data using the working extract_voucher_data method
    generator = AirlineVoucherGenerator(booking)
    logging.info(f"ROUTE DEBUG: Calling extract_voucher_data()")
    extracted_data = generator.extract_voucher_data()
    
    # Also extract insurance data from confirmation documents
    insurance_data = []
    for service_item in booking.service_items:
        if service_item.service_type == 'INSURANCE':
            for doc in service_item.documents:
                if doc.document_type and doc.document_type.upper() == 'CONFIRMATION':
                    if doc.notes:
                        try:
                            if isinstance(doc.notes, str):
                                ins_data = json.loads(doc.notes)
                            elif isinstance(doc.notes, dict):
                                ins_data = doc.notes
                            else:
                                ins_data = {}
                            ins_data['service_item_id'] = service_item.id
                            insurance_data.append(ins_data)
                        except (json.JSONDecodeError, TypeError):
                            pass
                    break
    
    extracted_data['insurance'] = insurance_data
    
    logging.info(f"ROUTE DEBUG: Extracted data: {extracted_data}")
    logging.info(f"ROUTE DEBUG: Flights count: {len(extracted_data.get('flights', []))}")
    logging.info(f"ROUTE DEBUG: Hotels count: {len(extracted_data.get('hotels', []))}")
    logging.info(f"ROUTE DEBUG: Insurance count: {len(extracted_data.get('insurance', []))}")
    
    # Import company configuration
    from app.config import CompanyConfig
    
    return render_template('booking/voucher_preview_editable.html', 
                         booking=booking, 
                         extracted_data=extracted_data,
                         company_config=CompanyConfig.get_all_config())

@voucher_bp.route('/booking/<int:booking_id>/voucher', methods=['POST', 'GET'])
@login_required
def generate_voucher(booking_id):
    """Generate voucher - HTML for GET, PDF for POST"""
    booking = Booking.query.get_or_404(booking_id)
    return _generate_voucher_internal(booking_id)

def _generate_voucher_internal(booking_id):
    """Generate voucher - HTML for GET, PDF for POST"""
    try:
        from flask import Response, session
        # Get the booking
        booking = Booking.query.get_or_404(booking_id)
        
        # Check if there are saved voucher updates in session
        voucher_updates = session.get(f'voucher_updates_{booking_id}')
        
        # Generate the voucher using airline generator with custom data
        generator = AirlineVoucherGenerator(booking, custom_data=voucher_updates)
        
        if request.method == 'POST':
            # Generate PDF for download
    
            logging.info(f"Generating PDF for booking {booking.reference_number}")
            pdf_buffer = generator.generate_pdf()
            
            # Log PDF generation success
            pdf_size = len(pdf_buffer.getvalue())
            logging.info(f"PDF generated successfully, size: {pdf_size} bytes")
            
            # Return PDF as download
            return Response(
                pdf_buffer.getvalue(),
                mimetype='application/pdf',
                headers={
                    'Content-Disposition': f'attachment; filename=Voucher_{booking.reference_number}.pdf',
                    'Content-Type': 'application/pdf'
                }
            )
        else:
            # Return HTML voucher for preview
            voucher_html = generator.generate_html()
            return voucher_html
        
    except Exception as e:
        flash(f'Error generating voucher: {str(e)}', 'error')
        return redirect(url_for('voucher.voucher_preview', booking_id=booking_id))



@voucher_bp.route('/booking/<int:booking_id>/voucher/word', methods=['POST'])
@login_required

def generate_voucher_word(booking_id):
    """Generate Word document voucher"""
    try:
        from flask import Response, session
        
        # Validate CSRF token
        from flask_wtf.csrf import validate_csrf
        try:
            validate_csrf(request.form.get('csrf_token'))
        except Exception as e:
            flash('CSRF token validation failed', 'error')
            return redirect(url_for('voucher.voucher_preview', booking_id=booking_id))
        
        # Get the booking
        booking = Booking.query.get_or_404(booking_id)
        
        
        # Check if there are saved voucher updates in session
        voucher_updates = session.get(f'voucher_updates_{booking_id}')
        
        # Generate the voucher using airline generator with custom data
        generator = AirlineVoucherGenerator(booking, custom_data=voucher_updates)
        
        # Generate Word document for download

        logging.info(f"Generating Word document for booking {booking.reference_number}")
        word_buffer = generator.generate_word()
        
        # Log Word generation success
        word_size = len(word_buffer.getvalue())
        logging.info(f"Word document generated successfully, size: {word_size} bytes")
        
        # Return Word document as download
        return Response(
            word_buffer.getvalue(),
            mimetype='application/vnd.openxmlformats-officedocument.wordprocessingml.document',
            headers={
                'Content-Disposition': f'attachment; filename=Voucher_{booking.reference_number}.docx',
                'Content-Type': 'application/vnd.openxmlformats-officedocument.wordprocessingml.document'
            }
        )
        
    except Exception as e:
        logging.error(f"Error generating Word voucher: {str(e)}")
        flash(f'Error generating Word voucher: {str(e)}', 'error')
        return redirect(url_for('voucher.voucher_preview', booking_id=booking_id))

@voucher_bp.route('/api/booking/<int:booking_id>/voucher', methods=['POST'])
@login_required

def api_generate_voucher(booking_id):
    """API endpoint to generate airline-style voucher"""
    try:
        # Get the booking
        booking = Booking.query.get_or_404(booking_id)
        
        
        # Extract voucher data using AirlineVoucherGenerator
        generator = AirlineVoucherGenerator(booking)
        extracted_data = generator.extract_voucher_data()
        # Import company configuration
        from app.config import CompanyConfig
        
        return render_template('booking/voucher_preview_editable.html', 
                             booking=booking, 
                             extracted_data=extracted_data,
                             company_config=CompanyConfig.get_all_config())
        
    except Exception as e:

        logging.error(f"Error loading voucher preview: {e}")
        flash('Error loading voucher preview', 'error')
        return redirect(url_for('booking.booking_details', booking_id=booking_id))

# New service-level voucher endpoints

@voucher_bp.route('/booking/service/<int:service_item_id>/voucher/preview')
@login_required

def service_voucher_preview(service_item_id):
    """Show voucher preview page for a specific service item"""
    import json
    service_item = ServiceItem.query.get_or_404(service_item_id)
    booking = service_item.booking
    
    # Find confirmation document and parse its notes JSON
    confirmation_data = {}
    for doc in service_item.documents:
        if doc.document_type and doc.document_type.upper() == 'CONFIRMATION':
            if doc.notes:
                try:
                    if isinstance(doc.notes, str):
                        confirmation_data = json.loads(doc.notes)
                    elif isinstance(doc.notes, dict):
                        confirmation_data = doc.notes
                except (json.JSONDecodeError, TypeError):
                    pass
            break
    
    # Also check details_json on service item as fallback
    if not confirmation_data and service_item.details_json:
        try:
            if isinstance(service_item.details_json, str):
                confirmation_data = json.loads(service_item.details_json)
            elif isinstance(service_item.details_json, dict):
                confirmation_data = service_item.details_json
        except (json.JSONDecodeError, TypeError):
            pass
    
    return render_template('booking/voucher_preview_new.html', 
                         booking=booking, 
                         service_item=service_item,
                         confirmation_data=confirmation_data)

@voucher_bp.route('/api/service/<int:service_item_id>/rooms', methods=['GET'])
@login_required
def get_service_rooms(service_item_id):
    """Get room data for a specific service item"""
    try:
        service_item = ServiceItem.query.get_or_404(service_item_id)
        booking = service_item.booking
        
        # Return room data as JSON
        return jsonify({
            'success': True,
            'service_item_id': service_item_id,
            'booking_id': booking.id
        })
    except Exception as e:
        logging.error(f"Error getting service rooms: {e}")
        return jsonify({'success': False, 'error': str(e)}), 500
