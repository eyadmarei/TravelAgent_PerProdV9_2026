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

voucher_bp = Blueprint('voucher', __name__)

@voucher_bp.route('/booking/<int:booking_id>/voucher/preview')
@login_required
def voucher_preview(booking_id):
    """Show voucher preview page with detailed extracted data"""
    booking = Booking.query.get_or_404(booking_id)
    
    # Authorization check: user must own the booking or have booking permissions
    if not (booking.user_id == current_user.id or current_user.has_permission('bookings')):
        flash('Access denied. You are not authorized to view this voucher.', 'error')
        return redirect(url_for('main.dashboard'))
    
    # Extract detailed voucher data using the voucher generator
    generator = AirlineVoucherGenerator(booking)
    service_items = list(booking.service_items)
    
    # Extract detailed data for each service type
    extracted_data = {
        'flights': [],
        'hotels': [],
        'customer': generator._prepare_passenger_data(booking.customer if hasattr(booking, 'customer') else None)
    }
    
    for item in service_items:
        if item.service_type == 'FLIGHT':
            flight_data = generator._extract_flight_data([item])
            if flight_data:
                extracted_data['flights'].extend(flight_data)
        elif item.service_type == 'HOTEL':
            hotel_data = generator._extract_hotel_data([item])
            if hotel_data:
                extracted_data['hotels'].extend(hotel_data)
    
    return render_template('booking/voucher_preview_editable.html', 
                         booking=booking, 
                         extracted_data=extracted_data)

@voucher_bp.route('/booking/<int:booking_id>/voucher', methods=['POST', 'GET'])
@login_required
def generate_voucher(booking_id):
    """Generate voucher - HTML for GET, PDF for POST"""
    booking = Booking.query.get_or_404(booking_id)
    
    # Authorization check: user must own the booking or have booking permissions
    if not (booking.user_id == current_user.id or current_user.has_permission('bookings')):
        flash('Access denied. You are not authorized to generate this voucher.', 'error')
        return redirect(url_for('main.dashboard'))
    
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
            import logging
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



@voucher_bp.route('/api/booking/<int:booking_id>/voucher', methods=['POST'])
@login_required
def api_generate_voucher(booking_id):
    """API endpoint to generate airline-style voucher"""
    try:
        # Get the booking
        booking = Booking.query.get_or_404(booking_id)
        
        # Authorization check: user must own the booking or have booking permissions
        if not (booking.user_id == current_user.id or current_user.has_permission('bookings')):
            return jsonify({
                'success': False,
                'error': 'Access denied. You are not authorized to generate this voucher.'
            }), 403
        
        # Generate the voucher PDF using airline generator
        generator = AirlineVoucherGenerator(booking)
        voucher_buffer = generator.generate_pdf()
        
        return jsonify({
            'success': True,
            'message': f'Voucher generated successfully for booking {booking.reference_number}',
            'voucher_url': f'/booking/{booking_id}/voucher'
        })
        
    except Exception as e:
        return jsonify({
            'success': False,
            'error': str(e)
        }), 500


@voucher_bp.route('/api/booking/<int:booking_id>/voucher/update', methods=['POST'])
@login_required  
def update_voucher_data(booking_id):
    """Update voucher data with user edits"""
    try:
        booking = Booking.query.get_or_404(booking_id)
        
        # Authorization check: user must own the booking or have booking permissions
        if not (booking.user_id == current_user.id or current_user.has_permission('bookings')):
            return jsonify({
                'success': False,
                'error': 'Access denied. You are not authorized to update this voucher.'
            }), 403
        
        # Store the updated voucher data in session for the PDF generation
        voucher_updates = {}
        
        # Extract customer data
        if request.form.get('customer_name'):
            voucher_updates['customer'] = {
                'name': request.form.get('customer_name', ''),
                'email': request.form.get('customer_email', ''),
                'phone': request.form.get('customer_phone', ''),
                'address': request.form.get('customer_address', '')
            }
        
        # Extract flight data
        flights = []
        i = 0
        while request.form.get(f'flights[{i}][flight_number]') is not None:
            flight = {
                'flight_number': request.form.get(f'flights[{i}][flight_number]', ''),
                'route': request.form.get(f'flights[{i}][route]', ''),
                'pnr': request.form.get(f'flights[{i}][pnr]', ''),
                'eticket': request.form.get(f'flights[{i}][eticket]', ''),
                'departure': request.form.get(f'flights[{i}][departure]', ''),
                'arrival': request.form.get(f'flights[{i}][arrival]', ''),
                'class': request.form.get(f'flights[{i}][class]', ''),
                'aircraft': request.form.get(f'flights[{i}][aircraft]', ''),
                'baggage': request.form.get(f'flights[{i}][baggage]', ''),
                'passengers': request.form.get(f'flights[{i}][passengers]', '').split('\n') if request.form.get(f'flights[{i}][passengers]') else []
            }
            flights.append(flight)
            i += 1
        
        if flights:
            voucher_updates['flights'] = flights
        
        # Extract hotel data  
        hotels = []
        i = 0
        while request.form.get(f'hotels[{i}][name]') is not None:
            hotel = {
                'name': request.form.get(f'hotels[{i}][name]', ''),
                'confirmation_reference': request.form.get(f'hotels[{i}][confirmation_reference]', ''),
                'address': request.form.get(f'hotels[{i}][address]', ''),
                'phone': request.form.get(f'hotels[{i}][phone]', ''),
                'checkin_date': request.form.get(f'hotels[{i}][checkin_date]', ''),
                'checkout_date': request.form.get(f'hotels[{i}][checkout_date]', ''),
                'nights': request.form.get(f'hotels[{i}][nights]', ''),
                'room_type': request.form.get(f'hotels[{i}][room_type]', ''),
                'meal_plan': request.form.get(f'hotels[{i}][meal_plan]', ''),
                'total_room_count': request.form.get(f'hotels[{i}][total_room_count]', ''),
                'lead_passengers': request.form.get(f'hotels[{i}][lead_passengers]', '').split('\n') if request.form.get(f'hotels[{i}][lead_passengers]') else [],
                'description': request.form.get(f'hotels[{i}][description]', '')
            }
            hotels.append(hotel)
            i += 1
        
        if hotels:
            voucher_updates['hotels'] = hotels
        
        # Store special instructions
        if request.form.get('special_instructions'):
            voucher_updates['special_instructions'] = request.form.get('special_instructions', '')
        
        # Store the updated data in session for the voucher generator to use
        from flask import session
        session[f'voucher_updates_{booking_id}'] = voucher_updates
        
        return jsonify({
            'success': True,
            'message': 'Voucher data updated successfully'
        })
        
    except Exception as e:
        import logging
        logging.error(f"Error updating voucher data: {e}")
        return jsonify({
            'success': False,
            'error': str(e)
        }), 500

@voucher_bp.route('/booking/<int:booking_id>/voucher/preview')
@login_required
def booking_voucher_preview(booking_id):
    """Show editable voucher preview page for a booking"""
    import logging
    logging.info(f"ROUTE DEBUG: Voucher preview route called for booking {booking_id}")
    
    try:
        booking = Booking.query.get_or_404(booking_id)
        logging.info(f"ROUTE DEBUG: Found booking {booking.id} with {len(list(booking.service_items))} service items")
        
        # Authorization check: user must own the booking or have booking permissions
        if not (booking.user_id == current_user.id or current_user.has_permission('bookings')):
            flash('Access denied. You are not authorized to view this voucher.', 'error')
            return redirect(url_for('main.dashboard'))
        
        # Extract voucher data using AirlineVoucherGenerator
        logging.info(f"ROUTE DEBUG: Creating AirlineVoucherGenerator for booking {booking_id}")
        generator = AirlineVoucherGenerator(booking)
        
        logging.info(f"ROUTE DEBUG: Calling extract_voucher_data()")
        extracted_data = generator.extract_voucher_data()
        
        # Debug logging to see what data is extracted
        logging.info(f"DEBUG: Extracted data for booking {booking_id}: {extracted_data}")
        logging.info(f"DEBUG: Flights count: {len(extracted_data.get('flights', []))}")
        logging.info(f"DEBUG: Hotels count: {len(extracted_data.get('hotels', []))}")
        if extracted_data.get('flights'):
            for i, flight in enumerate(extracted_data['flights']):
                logging.info(f"DEBUG: Flight {i+1}: {flight}")
        if extracted_data.get('hotels'):
            for i, hotel in enumerate(extracted_data['hotels']):
                logging.info(f"DEBUG: Hotel {i+1}: {hotel}")
        
        logging.info(f"ROUTE DEBUG: Rendering template with extracted data")
        return render_template('booking/voucher_preview_editable.html', 
                             booking=booking, 
                             extracted_data=extracted_data)
        
    except Exception as e:
        import logging
        logging.error(f"Error loading voucher preview: {e}")
        flash('Error loading voucher preview', 'error')
        return redirect(url_for('booking.booking_details', booking_id=booking_id))

# New service-level voucher endpoints

@voucher_bp.route('/booking/service/<int:service_item_id>/voucher/preview')
@login_required
def service_voucher_preview(service_item_id):
    """Show voucher preview page for a specific service item"""
    service_item = ServiceItem.query.get_or_404(service_item_id)
    booking = service_item.booking
    
    # Authorization check: user must own the booking or have booking permissions
    if not (booking.user_id == current_user.id or current_user.has_permission('bookings')):
        flash('Access denied. You are not authorized to view this voucher.', 'error')
        return redirect(url_for('main.dashboard'))
    
    return render_template('booking/voucher_preview_new.html', booking=booking, service_item=service_item)

@voucher_bp.route('/api/service/<int:service_item_id>/rooms', methods=['GET'])
@login_required
def get_service_rooms(service_item_id):
    """Get room data for a specific service item"""
    try:
        service_item = ServiceItem.query.get_or_404(service_item_id)
        booking = service_item.booking
        
        # Authorization check: user must own the booking or have booking permissions
        if not (booking.user_id == current_user.id or current_user.has_permission('bookings')):
            return jsonify({
                'success': False,
                'error': 'Access denied. You are not authorized to access this service.'
            }), 403
        
        # Find confirmation document with room data
        confirmation_doc = None
        for doc in service_item.documents:
            if doc.document_type == 'CONFIRMATION' and doc.notes:
                confirmation_doc = doc
                break
        
        rooms = []
        if confirmation_doc and confirmation_doc.notes:
            try:
                confirmation_data = json.loads(confirmation_doc.notes)
                if 'rooms' in confirmation_data and isinstance(confirmation_data['rooms'], list):
                    rooms = confirmation_data['rooms']
            except (json.JSONDecodeError, KeyError):
                pass
        
        return jsonify({
            'success': True,
            'rooms': rooms,
            'hotel_name': service_item.description,
            'checkin_date': service_item.start_date.strftime('%Y-%m-%d'),
            'checkout_date': service_item.end_date.strftime('%Y-%m-%d')
        })
        
    except Exception as e:
        return jsonify({
            'success': False,
            'error': str(e)
        }), 500


@voucher_bp.route('/api/service/<int:service_item_id>/voucher/rooms', methods=['POST'])
@login_required
def generate_room_vouchers(service_item_id):
    """Generate vouchers for specific rooms"""
    try:
        service_item = ServiceItem.query.get_or_404(service_item_id)
        booking = service_item.booking
        
        # Authorization check: user must own the booking or have booking permissions
        if not (booking.user_id == current_user.id or current_user.has_permission('bookings')):
            return jsonify({
                'success': False,
                'error': 'Access denied. You are not authorized to generate vouchers for this service.'
            }), 403
        
        data = request.get_json()
        room_indices = data.get('room_indices', [])
        
        if not room_indices:
            return jsonify({
                'success': False,
                'error': 'No rooms selected'
            }), 400
        
        # Get room data
        confirmation_doc = None
        for doc in service_item.documents:
            if doc.document_type == 'CONFIRMATION' and doc.notes:
                confirmation_doc = doc
                break
        
        selected_rooms = []
        if confirmation_doc and confirmation_doc.notes:
            try:
                confirmation_data = json.loads(confirmation_doc.notes)
                all_rooms = confirmation_data.get('rooms', [])
                selected_rooms = [all_rooms[i] for i in room_indices if i < len(all_rooms)]
            except (json.JSONDecodeError, KeyError, IndexError):
                pass
        
        # Generate voucher with selected room data
        generator = AirlineVoucherGenerator(booking, service_item=service_item, selected_rooms=selected_rooms)
        
        return jsonify({
            'success': True,
            'message': f'Generated vouchers for {len(selected_rooms)} rooms',
            'voucher_url': f'/booking/{booking.id}/voucher'
        })
        
    except Exception as e:
        return jsonify({
            'success': False,
            'error': str(e)
        }), 500

@voucher_bp.route('/api/service/<int:service_item_id>/voucher/general', methods=['POST'])
@login_required
def generate_general_service_voucher(service_item_id):
    """Generate a general voucher for the service item"""
    try:
        service_item = ServiceItem.query.get_or_404(service_item_id)
        booking = service_item.booking
        
        # Authorization check: user must own the booking or have booking permissions
        if not (booking.user_id == current_user.id or current_user.has_permission('bookings')):
            return jsonify({
                'success': False,
                'error': 'Access denied. You are not authorized to generate vouchers for this service.'
            }), 403
        
        # Generate voucher for the service item
        generator = AirlineVoucherGenerator(booking, service_item=service_item)
        
        return jsonify({
            'success': True,
            'message': f'General voucher generated for {service_item.description}',
            'voucher_url': f'/booking/{booking.id}/voucher'
        })
        
    except Exception as e:
        return jsonify({
            'success': False,
            'error': str(e)
        }), 500

@voucher_bp.route('/api/service/<int:service_item_id>/voucher/preview', methods=['POST'])
@login_required
def update_voucher_preview(service_item_id):
    """Update voucher preview with custom data"""
    try:
        service_item = ServiceItem.query.get_or_404(service_item_id)
        booking = service_item.booking
        
        # Authorization check: user must own the booking or have booking permissions
        if not (booking.user_id == current_user.id or current_user.has_permission('bookings')):
            return jsonify({
                'success': False,
                'error': 'Access denied. You are not authorized to update voucher preview for this service.'
            }), 403
        
        # Get custom data from form
        custom_data = {
            'hotel_name': request.form.get('hotel_name', service_item.description),
            'checkin_date': request.form.get('checkin_date', service_item.start_date.strftime('%Y-%m-%d')),
            'checkout_date': request.form.get('checkout_date', service_item.end_date.strftime('%Y-%m-%d')),
            'confirmation_ref': request.form.get('confirmation_ref', ''),
            'special_instructions': request.form.get('special_instructions', '')
        }
        
        # Generate preview HTML
        generator = AirlineVoucherGenerator(booking, service_item=service_item, custom_data=custom_data)
        preview_html = generator.generate_html()
        
        return jsonify({
            'success': True,
            'preview_html': preview_html
        })
        
    except Exception as e:
        return jsonify({
            'success': False,
            'error': str(e)
        }), 500

@voucher_bp.route('/api/service/<int:service_item_id>/voucher/generate', methods=['POST'])
@login_required
def save_and_generate_voucher(service_item_id):
    """Save custom voucher data and generate voucher"""
    try:
        service_item = ServiceItem.query.get_or_404(service_item_id)
        booking = service_item.booking
        
        # Authorization check: user must own the booking or have booking permissions
        if not (booking.user_id == current_user.id or current_user.has_permission('bookings')):
            return jsonify({
                'success': False,
                'error': 'Access denied. You are not authorized to generate vouchers for this service.'
            }), 403
        
        # Get custom data from form
        custom_data = {
            'hotel_name': request.form.get('hotel_name', service_item.description),
            'checkin_date': request.form.get('checkin_date', service_item.start_date.strftime('%Y-%m-%d')),
            'checkout_date': request.form.get('checkout_date', service_item.end_date.strftime('%Y-%m-%d')),
            'confirmation_ref': request.form.get('confirmation_ref', ''),
            'special_instructions': request.form.get('special_instructions', '')
        }
        
        # Save custom data to service item if needed
        # You could extend the ServiceItem model to store custom voucher data
        
        # Generate voucher with custom data
        generator = AirlineVoucherGenerator(booking, service_item=service_item, custom_data=custom_data)
        
        return jsonify({
            'success': True,
            'message': 'Voucher saved and generated successfully',
            'voucher_url': f'/booking/{booking.id}/voucher'
        })
        
    except Exception as e:
        return jsonify({
            'success': False,
            'error': str(e)
        }), 500