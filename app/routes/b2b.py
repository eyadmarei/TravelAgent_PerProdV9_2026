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
    from sqlalchemy import func
    from app.models.billing_period import BillingPeriod
    
    # Get all agency customers
    agencies = Customer.query.filter(
        (Customer.customer_type == 'Agency') | (Customer.customer_type == 'Corporate')
    ).order_by(Customer.first_name).all()
    
    # Get current billing period
    current_period = BillingPeriod.get_or_create_current()
    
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
                         current_period=current_period)


@b2b_bp.route('/quick-add')
@login_required
def quick_add():
    """Quick add grid for fast B2B booking entry"""
    # Get all agency customers
    agencies = Customer.query.filter(
        (Customer.customer_type == 'Agency') | (Customer.customer_type == 'Corporate')
    ).order_by(Customer.first_name).all()
    
    # Get or create current billing period and get all open periods
    from app.models.billing_period import BillingPeriod
    current_period = BillingPeriod.get_or_create_current()
    billing_periods = BillingPeriod.get_open_periods()
    
    # Get pre-selected agency and period from URL parameters (if coming from agency detail page)
    selected_agency_id = request.args.get('agency_id')
    selected_period_id = request.args.get('period_id')
    
    return render_template('b2b/quick_add.html', 
                         agencies=agencies,
                         billing_periods=billing_periods,
                         current_period=current_period,
                         selected_agency_id=selected_agency_id,
                         selected_period_id=selected_period_id)


@b2b_bp.route('/quick-add/submit', methods=['POST'])
@login_required
def quick_add_submit():
    """Process quick add grid and create multiple confirmed bookings for one agency"""
    try:
        # Get billing period and agency from header
        billing_period_id = request.form.get('billing_period_id')
        agency_id = request.form.get('agency_id')
        
        # Validate billing period
        from app.models.billing_period import BillingPeriod
        if not billing_period_id:
            flash('Please select a billing period', 'warning')
            return redirect(url_for('b2b.quick_add'))
        
        billing_period = BillingPeriod.query.get(billing_period_id)
        if not billing_period:
            flash('Invalid billing period', 'danger')
            return redirect(url_for('b2b.quick_add'))
        
        if billing_period.status != 'OPEN':
            flash(f'Cannot add bookings to {billing_period.status} period. Please select an OPEN period.', 'warning')
            return redirect(url_for('b2b.quick_add'))
        
        # Validate agency
        if not agency_id:
            flash('Please select an agency', 'warning')
            return redirect(url_for('b2b.quick_add'))
        
        agency = Customer.query.get(agency_id)
        if not agency or agency.customer_type not in ['Agency', 'Corporate']:
            flash('Invalid agency selected', 'danger')
            return redirect(url_for('b2b.quick_add'))
        
        # Get arrays from form
        lead_guests = request.form.getlist('lead_guest[]')
        service_types = request.form.getlist('service_type[]')
        descriptions = request.form.getlist('description[]')
        start_dates = request.form.getlist('start_date[]')
        end_dates = request.form.getlist('end_date[]')
        amounts = request.form.getlist('amount[]')
        
        if not lead_guests or len(lead_guests) == 0:
            flash('Please add at least one service', 'warning')
            return redirect(url_for('b2b.quick_add'))
        
        created_bookings = []
        
        # Process each service row
        for i in range(len(lead_guests)):
            if not lead_guests[i] or not service_types[i] or not descriptions[i]:
                continue  # Skip empty rows
            
            # Parse lead guest name
            lead_guest_parts = lead_guests[i].strip().split(' ', 1)
            lead_guest_first = lead_guest_parts[0] if len(lead_guest_parts) > 0 else ''
            lead_guest_last = lead_guest_parts[1] if len(lead_guest_parts) > 1 else ''
            
            # Generate B2B reference number
            reference_number = Booking.generate_b2b_reference_number()
            
            # Create booking
            booking = Booking(
                reference_number=reference_number,
                user_id=current_user.id,
                customer_id=agency_id,
                billing_period_id=billing_period_id,
                status=STATUS_CONFIRMED,
                booking_source='B2B',
                lead_guest_first_name=lead_guest_first,
                lead_guest_last_name=lead_guest_last
            )
            
            db.session.add(booking)
            db.session.flush()
            
            # Parse dates
            start_date = datetime.strptime(start_dates[i], '%Y-%m-%d').date() if start_dates[i] else None
            end_date = datetime.strptime(end_dates[i], '%Y-%m-%d').date() if end_dates[i] else None
            amount = float(amounts[i]) if amounts[i] else 0
            
            # Create service item
            service_item = ServiceItem(
                booking_id=booking.id,
                service_type=service_types[i],
                description=descriptions[i],
                start_date=start_date,
                end_date=end_date,
                amount=amount,
                status=STATUS_CONFIRMED
            )
            
            db.session.add(service_item)
            booking.total_amount = amount
            created_bookings.append(reference_number)
        
        db.session.commit()
        
        if created_bookings:
            flash(f'Successfully created {len(created_bookings)} booking(s) for {agency.name} in {billing_period.period_name}', 'success')
        else:
            flash('No bookings were created', 'warning')
        
        return redirect(url_for('b2b.dashboard'))
        
    except Exception as e:
        db.session.rollback()
        flash(f'Error creating bookings: {str(e)}', 'danger')
        return redirect(url_for('b2b.quick_add'))


@b2b_bp.route('/agency/<int:agency_id>')
@login_required
def agency_detail(agency_id):
    """Agency detail page with period selector and bookings"""
    from app.models.billing_period import BillingPeriod
    from sqlalchemy.orm import joinedload
    
    # Get agency
    agency = Customer.query.get_or_404(agency_id)
    if agency.customer_type not in ['Agency', 'Corporate']:
        flash('Invalid agency', 'danger')
        return redirect(url_for('b2b.dashboard'))
    
    # Get selected period (or default to current)
    period_id = request.args.get('period_id')
    if period_id:
        selected_period = BillingPeriod.query.get_or_404(period_id)
    else:
        selected_period = BillingPeriod.get_or_create_current()
    
    # Get all billing periods for dropdown
    billing_periods = BillingPeriod.query.order_by(
        BillingPeriod.year.desc(),
        BillingPeriod.month.desc()
    ).all()
    
    # Get bookings for this agency in the selected period
    period_bookings = Booking.query.filter_by(
        customer_id=agency_id,
        billing_period_id=selected_period.id,
        booking_source='B2B'
    ).options(joinedload(Booking.service_items)).order_by(Booking.created_at.desc()).all()
    
    # Calculate total revenue
    total_revenue = sum(booking.total_amount for booking in period_bookings)
    
    # Check if invoice exists for this period
    has_invoice = AgencyInvoice.query.filter_by(
        agency_id=agency_id,
        period_start=datetime(selected_period.year, selected_period.month, 1).date()
    ).first() is not None
    
    return render_template('b2b/agency_detail.html',
                         agency=agency,
                         selected_period=selected_period,
                         billing_periods=billing_periods,
                         period_bookings=period_bookings,
                         total_revenue=total_revenue,
                         has_invoice=has_invoice)


@b2b_bp.route('/add-quick-service', methods=['POST'])
@login_required
def add_quick_service():
    """Quickly add a service and stay on agency page"""
    try:
        agency_id = int(request.form.get('agency_id'))
        billing_period_id = int(request.form.get('billing_period_id'))
        service_type = request.form.get('service_type')
        
        print(f"DEBUG: Adding service {service_type} for agency {agency_id}, period {billing_period_id}")
        
        # Generate B2B reference number
        reference_number = Booking.generate_b2b_reference_number()
        
        # Create booking with minimal info
        booking = Booking(
            reference_number=reference_number,
            user_id=current_user.id,
            customer_id=agency_id,
            billing_period_id=billing_period_id,
            status=STATUS_CONFIRMED,
            booking_source='B2B'
        )
        
        db.session.add(booking)
        db.session.flush()
        
        # Create service item
        service_item = ServiceItem(
            booking_id=booking.id,
            service_type=service_type,
            description=f'{service_type} service',
            amount=0,
            status=STATUS_CONFIRMED
        )
        
        db.session.add(service_item)
        db.session.commit()
        
        flash(f'{service_type} service added successfully - Click the eye icon to edit details', 'success')
        
        print(f"DEBUG: Redirecting to agency_detail with agency_id={agency_id}, period_id={billing_period_id}")
        
        # Stay on agency detail page
        return redirect(url_for('b2b.agency_detail', agency_id=agency_id, period_id=billing_period_id))
        
    except Exception as e:
        db.session.rollback()
        print(f"DEBUG ERROR: {str(e)}")
        flash(f'Error creating service: {str(e)}', 'danger')
        return redirect(url_for('b2b.agency_detail', agency_id=int(request.form.get('agency_id'))))


@b2b_bp.route('/service/<int:booking_id>/edit')
@login_required
def edit_service(booking_id):
    """Edit a B2B service"""
    booking = Booking.query.get_or_404(booking_id)
    
    if booking.booking_source != 'B2B':
        flash('Not a B2B booking', 'danger')
        return redirect(url_for('b2b.dashboard'))
    
    return render_template('b2b/service_edit.html', booking=booking)


@b2b_bp.route('/service/<int:booking_id>/update', methods=['POST'])
@login_required
def update_service(booking_id):
    """Update a B2B service"""
    try:
        booking = Booking.query.get_or_404(booking_id)
        
        if booking.booking_source != 'B2B':
            flash('Not a B2B booking', 'danger')
            return redirect(url_for('b2b.dashboard'))
        
        # Update booking info
        lead_guest_name = request.form.get('lead_guest_name', '').strip()
        if lead_guest_name:
            parts = lead_guest_name.split(' ', 1)
            booking.lead_guest_first_name = parts[0] if len(parts) > 0 else ''
            booking.lead_guest_last_name = parts[1] if len(parts) > 1 else ''
        
        # Update service item
        if booking.service_items:
            service = booking.service_items[0]
            service.description = request.form.get('description', '')
            service.amount = float(request.form.get('amount', 0))
            
            start_date = request.form.get('start_date')
            service.start_date = datetime.strptime(start_date, '%Y-%m-%d').date() if start_date else None
            
            end_date = request.form.get('end_date')
            service.end_date = datetime.strptime(end_date, '%Y-%m-%d').date() if end_date else None
            
            booking.total_amount = service.amount
        
        db.session.commit()
        
        flash('Service updated successfully', 'success')
        return redirect(url_for('b2b.agency_detail', agency_id=booking.customer_id, period_id=booking.billing_period_id))
        
    except Exception as e:
        db.session.rollback()
        flash(f'Error updating service: {str(e)}', 'danger')
        return redirect(url_for('b2b.edit_service', booking_id=booking_id))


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
