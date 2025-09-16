"""
API routes that bypass CSRF protection
"""
from flask import Blueprint, request, jsonify
from flask_login import login_required
from app.services.passport_scanner import PassportScanner
from app.models.booking import Booking
from app.models.customer import Customer
from app.models.user import User
import base64

# Create API blueprint 
api_bp = Blueprint('api', __name__, url_prefix='/api')

@api_bp.route('/booking/raw', methods=['GET'])
@login_required
def get_raw_booking_data():
    """API endpoint to get complete raw booking data by booking number or ID"""
    # Get parameters
    booking_id = request.args.get('booking_id')
    booking_number = request.args.get('booking_number')
    
    if not booking_id and not booking_number:
        return jsonify({'error': 'Either booking_id or booking_number parameter is required'}), 400
    
    # Find the booking
    booking = None
    if booking_id:
        try:
            booking = Booking.query.get(int(booking_id))
        except ValueError:
            return jsonify({'error': 'Invalid booking_id format'}), 400
    elif booking_number:
        booking = Booking.query.filter_by(reference_number=booking_number).first()
    
    if not booking:
        return jsonify({'error': 'Booking not found'}), 404
    
    # Prepare complete booking data
    booking_data = {
        'id': booking.id,
        'reference_number': booking.reference_number,
        'status': booking.status,
        'created_at': booking.created_at.isoformat() if booking.created_at else None,
        'updated_at': booking.updated_at.isoformat() if booking.updated_at else None,
        'total_amount': booking.total_amount,
        'deposit_amount': booking.deposit_amount,
        'payment_status': booking.payment_status,
        'invoice_number': booking.invoice_number,
        'invoice_date': booking.invoice_date.isoformat() if booking.invoice_date else None,
        'payment_date': booking.payment_date.isoformat() if booking.payment_date else None,
    }
    
    # Add requester/user information
    if hasattr(booking, 'requester') and booking.requester:
        booking_data['requester'] = {
            'id': booking.requester.id,
            'username': booking.requester.username,
            'email': booking.requester.email
        }
    
    # Add customer information
    if hasattr(booking, 'customer') and booking.customer:
        booking_data['customer'] = {
            'id': booking.customer.id,
            'name': booking.customer.name,
            'email': booking.customer.email,
            'phone': booking.customer.phone,
            'address': booking.customer.address,
            'created_at': booking.customer.created_at.isoformat() if booking.customer.created_at else None
        }
    
    # Add service items with complete details
    service_items = []
    for item in booking.service_items:
        service_data = {
            'id': item.id,
            'service_type': item.service_type,
            'description': item.description,
            'amount': item.amount,
            'status': item.status,
            'start_date': item.start_date.isoformat() if item.start_date else None,
            'end_date': item.end_date.isoformat() if item.end_date else None,
            'created_at': item.created_at.isoformat() if item.created_at else None,
            'documents': []
        }
        
        # Add documents for each service item
        for doc in item.documents:
            doc_data = {
                'id': doc.id,
                'document_type': doc.document_type,
                'document_number': doc.document_number,
                'file_path': doc.file_path,
                'notes': doc.notes,
                'created_at': doc.created_at.isoformat() if doc.created_at else None
            }
            service_data['documents'].append(doc_data)
        
        service_items.append(service_data)
    
    booking_data['service_items'] = service_items
    
    # Add payments
    payments = []
    for payment in booking.payments:
        payment_data = {
            'id': payment.id,
            'amount': payment.amount,
            'payment_date': payment.payment_date.isoformat() if payment.payment_date else None,
            'payment_method': payment.payment_method,
            'notes': payment.notes,
            'created_at': payment.created_at.isoformat() if payment.created_at else None
        }
        payments.append(payment_data)
    
    booking_data['payments'] = payments
    
    return jsonify(booking_data)


@api_bp.route('/scan-passport', methods=['POST'])
def scan_passport():
    """API endpoint to extract customer data from passport image - CSRF exempt"""
    # Manually bypass CSRF for this specific endpoint
    from flask_wtf.csrf import validate_csrf
    from flask import g
    g.csrf_valid = True
    
    try:
        if 'passport_image' not in request.files:
            return jsonify({
                'success': False, 
                'error': 'No passport image provided'
            }), 400
        
        file = request.files['passport_image']
        if file.filename == '':
            return jsonify({
                'success': False, 
                'error': 'No file selected'
            }), 400
        
        # Read and encode the image
        file_content = file.read()
        if not file_content:
            return jsonify({
                'success': False, 
                'error': 'Empty file uploaded'
            }), 400
        
        # Convert to base64
        base64_image = base64.b64encode(file_content).decode('utf-8')
        
        # Initialize passport scanner and extract data
        scanner = PassportScanner()
        extracted_data = scanner.extract_passport_data(base64_image)
        
        if extracted_data:
            return jsonify({
                'success': True,
                'data': extracted_data
            })
        else:
            return jsonify({
                'success': False,
                'error': 'Unable to extract passport data from the image'
            })
            
    except Exception as e:
        return jsonify({
            'success': False,
            'error': f'Error processing passport image: {str(e)}'
        }), 500