from flask import Blueprint, request, jsonify
from app import db
from app.models.booking import Booking
from app.models.customer import Customer
from sqlalchemy import or_

search_api = Blueprint('search_api', __name__)

@search_api.route('/api/search')
def quick_search():
    """Quick search API for the floating action button"""
    query = request.args.get('q', '').strip()
    
    if len(query) < 2:
        return jsonify({'error': 'Query too short'}), 400
    
    try:
        # Search bookings by reference number or customer info
        bookings = Booking.query.filter(
            or_(
                Booking.reference_number.ilike(f'%{query}%'),
                # Add more search fields as needed
            )
        ).limit(5).all()
        
        # Search customers by name or email
        customers = Customer.query.filter(
            or_(
                Customer.first_name.ilike(f'%{query}%'),
                Customer.last_name.ilike(f'%{query}%'),
                Customer.email.ilike(f'%{query}%')
            )
        ).limit(5).all()
        
        # Format results
        booking_results = []
        for booking in bookings:
            # Get customer name - check both customer and requester relationships
            customer_name = 'Unknown'
            if booking.customer:
                first = booking.customer.first_name or ''
                last = booking.customer.last_name or ''
                customer_name = f"{first} {last}".strip() or 'Unknown'
            elif hasattr(booking, 'requester') and booking.requester:
                first = booking.requester.first_name or ''
                last = booking.requester.last_name or ''
                customer_name = f"{first} {last}".strip() or 'Unknown'
            
            booking_results.append({
                'id': booking.id,
                'reference_number': booking.reference_number,
                'status': booking.status,
                'total_amount': float(booking.total_amount) if booking.total_amount else 0,
                'customer_name': customer_name
            })
        
        customer_results = []
        for customer in customers:
            customer_results.append({
                'id': customer.id,
                'name': f"{customer.first_name} {customer.last_name}",
                'email': customer.email if customer.email else '',
                'phone': customer.phone if customer.phone else ''
            })
        
        return jsonify({
            'bookings': booking_results,
            'customers': customer_results
        })
        
    except Exception as e:
        return jsonify({'error': 'Search failed'}), 500