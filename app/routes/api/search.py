from flask import Blueprint, request, jsonify
from app import db
from app.models.booking import Booking
from app.models.customer import Customer
from app.models.supplier import Supplier
from app.models.invoice import Invoice
from app.models.service import ServiceItem
from sqlalchemy import or_

search_api = Blueprint('search_api', __name__)

@search_api.route('/api/search')
def quick_search():
    """Unified comprehensive search API - searches everything"""
    query = request.args.get('q', '').strip()
    
    if len(query) < 1:
        return jsonify({'error': 'Query too short'}), 400
    
    try:
        # Search bookings by reference number
        booking_filters = [Booking.reference_number.ilike(f'%{query}%')]
        if hasattr(Booking, 'notes'):
            booking_filters.append(Booking.notes.ilike(f'%{query}%'))
        
        bookings = Booking.query.filter(
            or_(*booking_filters)
        ).order_by(Booking.created_at.desc()).limit(10).all()
        
        # Search customers by name, email, or phone
        customers = Customer.query.filter(
            or_(
                Customer.first_name.ilike(f'%{query}%'),
                Customer.last_name.ilike(f'%{query}%'),
                Customer.email.ilike(f'%{query}%'),
                Customer.phone.ilike(f'%{query}%')
            )
        ).order_by(Customer.first_name).limit(10).all()
        
        # Search suppliers by name
        supplier_filters = [Supplier.name.ilike(f'%{query}%')]
        if hasattr(Supplier, 'contact_person'):
            supplier_filters.append(Supplier.contact_person.ilike(f'%{query}%'))
        
        suppliers = Supplier.query.filter(
            or_(*supplier_filters)
        ).order_by(Supplier.name).limit(5).all()
        
        # Search invoices by invoice number
        invoice_order = Invoice.created_at.desc() if hasattr(Invoice, 'created_at') else Invoice.id.desc()
        invoices = Invoice.query.filter(
            Invoice.invoice_number.ilike(f'%{query}%')
        ).order_by(invoice_order).limit(5).all()
        
        # Search services by description
        service_filters = [ServiceItem.description.ilike(f'%{query}%')]
        if hasattr(ServiceItem, 'pnr'):
            service_filters.append(ServiceItem.pnr.ilike(f'%{query}%'))
        if hasattr(ServiceItem, 'ticket_number'):
            service_filters.append(ServiceItem.ticket_number.ilike(f'%{query}%'))
        
        service_order = ServiceItem.created_at.desc() if hasattr(ServiceItem, 'created_at') else ServiceItem.id.desc()
        services = ServiceItem.query.filter(
            or_(*service_filters)
        ).order_by(service_order).limit(5).all()
        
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
                'name': f"{customer.first_name} {customer.last_name}".strip(),
                'email': customer.email if customer.email else '',
                'phone': customer.phone if customer.phone else ''
            })
        
        # Format supplier results
        supplier_results = []
        for supplier in suppliers:
            supplier_results.append({
                'id': supplier.id,
                'name': supplier.name,
                'contact_person': supplier.contact_person if supplier.contact_person else '',
                'service_type': supplier.service_type if supplier.service_type else ''
            })
        
        # Format invoice results
        invoice_results = []
        for invoice in invoices:
            customer_name = 'Unknown'
            if invoice.booking and invoice.booking.customer:
                first = invoice.booking.customer.first_name or ''
                last = invoice.booking.customer.last_name or ''
                customer_name = f"{first} {last}".strip() or 'Unknown'
            
            invoice_results.append({
                'id': invoice.id,
                'invoice_number': invoice.invoice_number,
                'booking_ref': invoice.booking.reference_number if invoice.booking else '',
                'total_amount': float(invoice.total_amount) if invoice.total_amount else 0,
                'customer_name': customer_name
            })
        
        # Format service results
        service_results = []
        for service in services:
            booking_ref = service.booking.reference_number if service.booking else ''
            service_results.append({
                'id': service.id,
                'booking_id': service.booking_id,
                'booking_ref': booking_ref,
                'type': service.service_type,
                'description': service.description if service.description else '',
                'pnr': service.pnr if service.pnr else '',
                'ticket_number': service.ticket_number if service.ticket_number else ''
            })
        
        return jsonify({
            'bookings': booking_results,
            'customers': customer_results,
            'suppliers': supplier_results,
            'invoices': invoice_results,
            'services': service_results,
            'total_results': len(booking_results) + len(customer_results) + len(supplier_results) + len(invoice_results) + len(service_results)
        })
        
    except Exception as e:
        import traceback
        traceback.print_exc()
        return jsonify({'error': 'Search failed'}), 500