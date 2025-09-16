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
    """Show voucher preview page"""
    booking = Booking.query.get_or_404(booking_id)
    
    # Authorization check: user must own the booking or have booking permissions
    if not (booking.user_id == current_user.id or current_user.has_permission('bookings')):
        flash('Access denied. You are not authorized to view this voucher.', 'error')
        return redirect(url_for('main.dashboard'))
    
    return render_template('booking/voucher_preview_new.html', booking=booking)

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
        from flask import Response
        # Get the booking
        booking = Booking.query.get_or_404(booking_id)
        
        # Generate the voucher using airline generator
        generator = AirlineVoucherGenerator(booking)
        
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