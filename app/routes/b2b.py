from flask import Blueprint, render_template, request, redirect, url_for, flash, jsonify
from flask_login import login_required, current_user
from app import db
from app.models.booking import Booking, STATUS_CONFIRMED
from app.models.customer import Customer
from app.models.service import ServiceItem
from app.models.invoice import AgencyInvoice, AgencyInvoicePayment
from datetime import datetime, timedelta
from dateutil.relativedelta import relativedelta

b2b_bp = Blueprint('b2b', __name__, url_prefix='/b2b')

@b2b_bp.route('/')
@login_required
def dashboard():
    """B2B Dashboard showing agencies and recent bookings"""
    # Get all agency customers
    agencies = Customer.query.filter(
        (Customer.customer_type == 'Agency') | (Customer.customer_type == 'Corporate')
    ).order_by(Customer.first_name).all()
    
    # Get recent B2B bookings
    recent_bookings = Booking.query.filter_by(
        booking_source='B2B'
    ).order_by(Booking.created_at.desc()).limit(20).all()
    
    # Get pending invoices
    pending_invoices = AgencyInvoice.query.filter_by(
        payment_status='UNPAID'
    ).order_by(AgencyInvoice.invoice_date.desc()).all()
    
    return render_template('b2b/dashboard.html',
                         agencies=agencies,
                         recent_bookings=recent_bookings,
                         pending_invoices=pending_invoices)


@b2b_bp.route('/quick-add')
@login_required
def quick_add():
    """Quick add grid for fast B2B booking entry"""
    # Get all agency customers
    agencies = Customer.query.filter(
        (Customer.customer_type == 'Agency') | (Customer.customer_type == 'Corporate')
    ).order_by(Customer.first_name).all()
    
    return render_template('b2b/quick_add.html', agencies=agencies)


@b2b_bp.route('/quick-add/submit', methods=['POST'])
@login_required
def quick_add_submit():
    """Process quick add form and create confirmed booking"""
    try:
        # Get form data
        agency_id = request.form.get('agency_id')
        lead_guest_first_name = request.form.get('lead_guest_first_name')
        lead_guest_last_name = request.form.get('lead_guest_last_name')
        lead_guest_email = request.form.get('lead_guest_email', '')
        lead_guest_phone = request.form.get('lead_guest_phone', '')
        
        # Validate agency exists
        agency = Customer.query.get(agency_id)
        if not agency or agency.customer_type not in ['Agency', 'Corporate']:
            flash('Invalid agency selected', 'danger')
            return redirect(url_for('b2b.quick_add'))
        
        # Generate B2B reference number
        reference_number = Booking.generate_b2b_reference_number()
        
        # Create booking
        booking = Booking(
            reference_number=reference_number,
            user_id=current_user.id,
            customer_id=agency_id,
            status=STATUS_CONFIRMED,  # Skip booking flow - go straight to confirmed
            booking_source='B2B',
            lead_guest_first_name=lead_guest_first_name,
            lead_guest_last_name=lead_guest_last_name,
            lead_guest_email=lead_guest_email,
            lead_guest_phone=lead_guest_phone
        )
        
        db.session.add(booking)
        db.session.flush()  # Get booking ID
        
        # Add service items
        total_amount = 0
        service_types = ['flight', 'hotel', 'transport', 'visa', 'insurance']
        
        for svc_type in service_types:
            # Check if this service was added
            if request.form.get(f'{svc_type}_description'):
                description = request.form.get(f'{svc_type}_description')
                start_date = request.form.get(f'{svc_type}_start_date')
                end_date = request.form.get(f'{svc_type}_end_date')
                amount = float(request.form.get(f'{svc_type}_amount', 0))
                
                service_item = ServiceItem(
                    booking_id=booking.id,
                    service_type=svc_type.upper(),
                    description=description,
                    start_date=datetime.strptime(start_date, '%Y-%m-%d').date() if start_date else None,
                    end_date=datetime.strptime(end_date, '%Y-%m-%d').date() if end_date else None,
                    amount=amount,
                    status=STATUS_CONFIRMED  # Services are confirmed immediately
                )
                db.session.add(service_item)
                total_amount += amount
        
        # Set booking total
        booking.total_amount = total_amount
        
        db.session.commit()
        
        flash(f'B2B Booking {reference_number} created successfully!', 'success')
        return redirect(url_for('booking.details', booking_id=booking.id))
        
    except Exception as e:
        db.session.rollback()
        flash(f'Error creating booking: {str(e)}', 'danger')
        return redirect(url_for('b2b.quick_add'))


@b2b_bp.route('/agencies')
@login_required
def agencies():
    """List all agency customers"""
    agencies = Customer.query.filter(
        (Customer.customer_type == 'Agency') | (Customer.customer_type == 'Corporate')
    ).order_by(Customer.first_name).all()
    
    return render_template('b2b/agencies.html', agencies=agencies)


@b2b_bp.route('/agency/<int:agency_id>/invoices')
@login_required
def agency_invoices(agency_id):
    """Show all invoices for a specific agency"""
    agency = Customer.query.get_or_404(agency_id)
    
    if agency.customer_type not in ['Agency', 'Corporate']:
        flash('Not a valid agency', 'danger')
        return redirect(url_for('b2b.dashboard'))
    
    # Get all agency invoices
    invoices = AgencyInvoice.query.filter_by(agency_id=agency_id).order_by(
        AgencyInvoice.invoice_date.desc()
    ).all()
    
    # Get unbilled bookings for this agency
    unbilled_bookings = Booking.query.filter_by(
        customer_id=agency_id,
        booking_source='B2B',
        agency_invoice_id=None,
        status=STATUS_CONFIRMED
    ).all()
    
    return render_template('b2b/agency_invoices.html',
                         agency=agency,
                         invoices=invoices,
                         unbilled_bookings=unbilled_bookings)


@b2b_bp.route('/invoice/generate', methods=['POST'])
@login_required
def generate_invoice():
    """Generate monthly consolidated invoice for an agency"""
    try:
        agency_id = request.form.get('agency_id')
        period_start = datetime.strptime(request.form.get('period_start'), '%Y-%m-%d').date()
        period_end = datetime.strptime(request.form.get('period_end'), '%Y-%m-%d').date()
        
        agency = Customer.query.get_or_404(agency_id)
        
        # Convert dates to datetime ranges to include entire days
        period_start_dt = datetime.combine(period_start, datetime.min.time())
        period_end_dt = datetime.combine(period_end, datetime.max.time())
        
        # Get all confirmed B2B bookings for this agency in the period that aren't already invoiced
        bookings = Booking.query.filter(
            Booking.customer_id == agency_id,
            Booking.booking_source == 'B2B',
            Booking.status == STATUS_CONFIRMED,
            Booking.agency_invoice_id == None,
            Booking.created_at >= period_start_dt,
            Booking.created_at <= period_end_dt
        ).all()
        
        if not bookings:
            flash('No unbilled bookings found for this period', 'warning')
            return redirect(url_for('b2b.agency_invoices', agency_id=agency_id))
        
        # Create agency invoice
        invoice_number = AgencyInvoice.generate_invoice_number()
        agency_invoice = AgencyInvoice(
            invoice_number=invoice_number,
            agency_id=agency_id,
            period_start=period_start,
            period_end=period_end,
            payment_status='UNPAID'
        )
        
        db.session.add(agency_invoice)
        db.session.flush()  # Get invoice ID
        
        # Link bookings to this invoice
        total_amount = 0
        for booking in bookings:
            booking.agency_invoice_id = agency_invoice.id
            total_amount += booking.total_amount
        
        agency_invoice.total_amount = total_amount
        
        db.session.commit()
        
        flash(f'Invoice {invoice_number} generated successfully! Total: ${total_amount:.2f}', 'success')
        return redirect(url_for('b2b.invoice_details', invoice_id=agency_invoice.id))
        
    except Exception as e:
        db.session.rollback()
        flash(f'Error generating invoice: {str(e)}', 'danger')
        return redirect(url_for('b2b.dashboard'))


@b2b_bp.route('/invoice/<int:invoice_id>')
@login_required
def invoice_details(invoice_id):
    """Show details of an agency invoice"""
    invoice = AgencyInvoice.query.get_or_404(invoice_id)
    bookings = invoice.get_bookings()
    
    # Get all service items from these bookings for line-by-line display
    service_items = []
    for booking in bookings:
        for item in booking.service_items:
            service_items.append({
                'booking': booking,
                'item': item
            })
    
    return render_template('b2b/invoice_details.html',
                         invoice=invoice,
                         service_items=service_items,
                         today=datetime.now().strftime('%Y-%m-%d'))


@b2b_bp.route('/invoice/<int:invoice_id>/payment', methods=['POST'])
@login_required
def record_payment(invoice_id):
    """Record a payment for an agency invoice"""
    try:
        invoice = AgencyInvoice.query.get_or_404(invoice_id)
        
        amount = float(request.form.get('amount', 0))
        payment_date_str = request.form.get('payment_date')
        payment_method = request.form.get('payment_method')
        notes = request.form.get('notes', '')
        
        if amount <= 0:
            flash('Payment amount must be greater than 0', 'danger')
            return redirect(url_for('b2b.invoice_details', invoice_id=invoice_id))
        
        # Parse payment date  
        payment_date = datetime.strptime(payment_date_str, '%Y-%m-%d').date()
        
        # Create payment record
        payment = AgencyInvoicePayment(
            agency_invoice_id=invoice.id,
            amount=amount,
            payment_date=payment_date,
            payment_method=payment_method,
            notes=notes,
            created_by_id=current_user.id
        )
        
        db.session.add(payment)
        
        # Update invoice payment status
        invoice.update_payment_status()
        
        db.session.commit()
        
        flash(f'Payment of ${amount:.2f} recorded successfully!', 'success')
        return redirect(url_for('b2b.invoice_details', invoice_id=invoice_id))
        
    except Exception as e:
        db.session.rollback()
        flash(f'Error recording payment: {str(e)}', 'danger')
        return redirect(url_for('b2b.invoice_details', invoice_id=invoice_id))
