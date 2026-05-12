import uuid
import json
import sys
from datetime import datetime
from flask import Blueprint, render_template, redirect, url_for, flash, request, jsonify, session
import os
import base64
from werkzeug.utils import secure_filename

from app import db
from app.models.user import User
from app.models.booking import Booking, Payment
from app.models.customer import Customer
from app.models.service import ServiceItem, Document
from app.models import STATUS_REQUEST, STATUS_IN_PROGRESS, STATUS_CONFIRMED
from flask_login import login_required, current_user
from app.utils.openai_helper import analyze_flight_ticket

from app.forms.booking import BookingRequestForm, ServiceItemForm
from app.forms.status import UpdateServiceStatusForm
from app.forms.invoice import GenerateInvoiceForm, PaymentForm

# Create a blueprint for booking-related routes
booking_bp = Blueprint('booking', __name__)

def cascade_booking_status_to_service_items(booking, new_status):
    """Helper function to ensure service items follow booking status changes"""
    if new_status == STATUS_IN_PROGRESS:
        # Update ALL service items to IN_PROGRESS status when booking moves to IN_PROGRESS
        for item in booking.service_items:
            if item.status != STATUS_CONFIRMED:  # Don't change already confirmed items
                old_item_status = item.status
                item.status = STATUS_IN_PROGRESS
                
                # DON'T automatically mark as invoiced - invoicing only happens when explicitly generating an invoice
                # Invoice fields should only be set when actually generating invoice, not when starting operations
                
                print(f"CASCADED: Service item {item.id} from {old_item_status} to IN_PROGRESS", file=sys.stderr)
        
        print(f"CASCADE COMPLETE: All eligible service items updated to IN_PROGRESS for booking {booking.id}", file=sys.stderr)



@booking_bp.route('/api/<int:booking_id>/details', methods=['GET'])
@login_required
def booking_api_details(booking_id):
    """API endpoint to get booking details for the dashboard"""
    booking = Booking.query.get_or_404(booking_id)
    
    # Prepare service items data
    service_items = []
    for item in booking.service_items:
        # Find confirmation document if it exists
        confirmation_doc = next((doc for doc in item.documents if doc.document_type == 'CONFIRMATION'), None)
        confirmation_data = None
        
        if confirmation_doc:
            try:
                # Parse JSON notes if available
                confirmation_data = {
                    'reference': confirmation_doc.document_number,
                    'supplier': ''
                }
                
                if confirmation_doc.notes:
                    notes_data = json.loads(confirmation_doc.notes)
                    if 'supplier' in notes_data:
                        confirmation_data['supplier'] = notes_data['supplier']
            except:
                # If JSON parsing fails, just use document number
                pass
        
        # Format dates for display
        start_date = item.start_date.strftime('%d %b %Y')
        end_date = item.end_date.strftime('%d %b %Y')
        
        service_items.append({
            'id': item.id,
            'service_type': item.service_type,
            'start_date': start_date,
            'end_date': end_date,
            'description': item.description,
            'amount': item.amount,
            'status': item.status,
            'confirmation': confirmation_data
        })
    
    # Format data for response
    booking_data = {
        'id': booking.id,
        'reference_number': booking.reference_number,
        'user_id': booking.user_id,
        'user_name': booking.requester.username,
        'status': booking.status,
        'created_at': booking.created_at.strftime('%d %b %Y'),
        'total_amount': booking.total_amount,
        'service_items': service_items
    }
    
    return jsonify(booking_data)

@booking_bp.route('/create-from-detail', methods=['POST'])
@login_required
def create_booking_from_detail():
    """Create a new booking from the booking details page"""
    from app.models.customer import Customer
    
    if request.method == 'POST':
        # Get the customer ID from the form
        customer_id = request.form.get('customer')
        request_id = request.form.get('request_id')
        booking_date_str = request.form.get('booking_date')
        
        if customer_id:
            customer = Customer.query.get(int(customer_id))
            if customer:
                # Generate reference number (same format as request_id if provided)
                reference = request_id or f"REQ-{str(uuid.uuid4())[:8].upper()}"
                
                # Handle booking date for backdating
                if booking_date_str:
                    try:
                        # Parse the date and convert to datetime
                        booking_date = datetime.strptime(booking_date_str, '%Y-%m-%d').date()
                        booking_datetime = datetime.combine(booking_date, datetime.min.time())
                    except (ValueError, TypeError):
                        # Fallback to current datetime if parsing fails
                        booking_datetime = datetime.utcnow()
                else:
                    # Use current datetime if no date provided
                    booking_datetime = datetime.utcnow()
                
                # Create the booking with custom created_at date
                booking = Booking(
                    reference_number=reference,
                    user_id=1,  # Use a default user_id (first admin user)
                    customer_id=customer.id,
                    status=STATUS_REQUEST,
                    created_at=booking_datetime  # Use the booking date from form
                )
                
                db.session.add(booking)
                db.session.commit()
                
                flash(f'Booking {reference} created successfully!', 'success')
                return redirect(url_for('booking.details', booking_id=booking.id))
            else:
                flash('Customer not found!', 'danger')
        else:
            flash('Please select a customer!', 'danger')
    
    # If something went wrong, redirect back to the dashboard
    return redirect(url_for('main.dashboard'))

@booking_bp.route('/new/detail', methods=['GET'])
@login_required
def new_booking_detail():
    """Create a new booking using the booking details page"""
    # Create an empty booking form
    service_form = ServiceItemForm()
    status_form = UpdateServiceStatusForm()
    
    # Get all customers for the customer selection modal
    from app.models.customer import Customer
    customers = Customer.query.all()
    
    # Generate a new request ID
    request_id = f"IR-{str(uuid.uuid4())[:5].upper()}"
    
    return render_template(
        'booking/booking_details_new.html',
        booking=None,
        service_form=service_form,
        status_form=status_form,
        customers=customers,
        is_new_booking=True,
        request_id=request_id
    )

@booking_bp.route('/quick-add/<service_type>', methods=['GET'])
@login_required
def quick_add(service_type):
    """Quick add page for specific service type (flight, hotel, transport)"""
    from app.models.customer import Customer
    
    # Validate service type
    valid_types = ['flight', 'hotel', 'transport', 'train', 'car_rental', 'cruise', 'tour', 'visa', 'insurance', 'sports_ticket', 'other']
    if service_type.lower() not in valid_types:
        flash('Invalid service type', 'error')
        return redirect(url_for('main.hub'))
    
    # Get all customers (order by first_name since 'name' is a property)
    customers = Customer.query.order_by(Customer.first_name).all()
    
    return render_template(
        'booking/quick_add.html',
        service_type=service_type.upper(),
        customers=customers
    )

@booking_bp.route('/quick-add/submit', methods=['POST'])
@login_required
def quick_add_submit():
    """Process quick add form submission"""
    from app.models.customer import Customer
    
    # Get form data
    customer_id = request.form.get('customer_id')
    service_type = request.form.get('service_type', 'FLIGHT')
    description = request.form.get('description', '')
    start_date_str = request.form.get('start_date')
    end_date_str = request.form.get('end_date')
    amount = request.form.get('amount')
    notes = request.form.get('notes', '')
    
    # Validate customer
    if not customer_id:
        flash('Please select a customer', 'error')
        return redirect(url_for('booking.quick_add', service_type=service_type.lower()))
    
    customer = Customer.query.get(int(customer_id))
    if not customer:
        flash('Customer not found', 'error')
        return redirect(url_for('booking.quick_add', service_type=service_type.lower()))
    
    # Parse dates
    try:
        start_date = datetime.strptime(start_date_str, '%Y-%m-%d').date()
        end_date = datetime.strptime(end_date_str, '%Y-%m-%d').date()
    except (ValueError, TypeError):
        flash('Invalid dates provided', 'error')
        return redirect(url_for('booking.quick_add', service_type=service_type.lower()))
    
    # Parse amount
    try:
        amount_value = float(amount) if amount else 0.0
    except ValueError:
        amount_value = 0.0
    
    # Build description with additional details
    full_description = description
    if service_type == 'FLIGHT':
        passengers = request.form.get('passengers', '1')
        class_type = request.form.get('class_type', 'Economy')
        if passengers or class_type:
            full_description += f" | {passengers} pax, {class_type}"
    elif service_type == 'HOTEL':
        rooms = request.form.get('rooms', '1')
        guests = request.form.get('guests', '2')
        if rooms or guests:
            full_description += f" | {rooms} room(s), {guests} guest(s)"
    elif service_type == 'TRANSPORT':
        vehicle_type = request.form.get('vehicle_type', 'Sedan')
        passengers = request.form.get('passengers', '1')
        if vehicle_type or passengers:
            full_description += f" | {vehicle_type}, {passengers} pax"
    
    if notes:
        full_description += f" | Notes: {notes}"
    
    # Generate reference number
    reference = f"IR-{str(uuid.uuid4())[:5].upper()}"
    
    # Determine booking source based on customer type
    booking_source = 'Retail'
    if customer.customer_type in ['Agency', 'Corporate']:
        booking_source = 'B2B'
    
    # Create booking
    booking = Booking(
        reference_number=reference,
        user_id=current_user.id,
        customer_id=customer.id,
        booking_source=booking_source,
        status=STATUS_REQUEST,
        created_at=datetime.utcnow()
    )
    db.session.add(booking)
    db.session.flush()  # Get the booking ID
    
    # Create service item
    service_item = ServiceItem(
        booking_id=booking.id,
        service_type=service_type,
        start_date=start_date,
        end_date=end_date,
        description=full_description,
        amount=amount_value,
        status=STATUS_REQUEST
    )
    db.session.add(service_item)
    
    # Update booking total
    booking.total_amount = amount_value
    
    db.session.commit()
    
    flash(f'{service_type.title()} booking {reference} created successfully!', 'success')
    return redirect(url_for('booking.details', booking_id=booking.id))

@booking_bp.route('/quick-confirm/<service_type>', methods=['GET'])
@login_required
def quick_confirm(service_type):
    """Quick confirm page - creates booking and goes directly to confirmation"""
    from app.models.customer import Customer
    
    # Validate service type
    valid_types = ['flight', 'hotel', 'transport', 'train', 'car_rental', 'cruise', 'tour', 'visa', 'insurance', 'sports_ticket', 'other']
    if service_type.lower() not in valid_types:
        flash('Invalid service type', 'error')
        return redirect(url_for('main.hub'))
    
    # Get all customers
    customers = Customer.query.order_by(Customer.first_name).all()
    
    return render_template(
        'booking/quick_confirm.html',
        service_type=service_type.upper(),
        customers=customers
    )

@booking_bp.route('/quick-confirm/submit', methods=['POST'])
@login_required
def quick_confirm_submit():
    """Process quick confirm form and redirect to confirmation page"""
    from app.models.customer import Customer
    
    # Get form data
    customer_id = request.form.get('customer_id')
    service_type = request.form.get('service_type', 'FLIGHT')
    description = request.form.get('description', '')
    start_date_str = request.form.get('start_date')
    end_date_str = request.form.get('end_date')
    amount = request.form.get('amount')
    
    # Validate customer
    if not customer_id:
        flash('Please select a customer', 'error')
        return redirect(url_for('booking.quick_confirm', service_type=service_type.lower()))
    
    customer = Customer.query.get(int(customer_id))
    if not customer:
        flash('Customer not found', 'error')
        return redirect(url_for('booking.quick_confirm', service_type=service_type.lower()))
    
    # Parse dates
    try:
        start_date = datetime.strptime(start_date_str, '%Y-%m-%d').date() if start_date_str else datetime.now().date()
        end_date = datetime.strptime(end_date_str, '%Y-%m-%d').date() if end_date_str else datetime.now().date()
    except (ValueError, TypeError):
        start_date = datetime.now().date()
        end_date = datetime.now().date()
    
    # Parse amount
    try:
        amount_value = float(amount) if amount else 0.0
    except ValueError:
        amount_value = 0.0
    
    # Generate reference number
    reference = f"IR-{str(uuid.uuid4())[:5].upper()}"
    
    # Determine booking source based on customer type
    booking_source = 'Retail'
    if customer.customer_type in ['Agency', 'Corporate']:
        booking_source = 'B2B'
    
    # Create booking with IN_PROGRESS status (skipping REQUEST status)
    booking = Booking(
        reference_number=reference,
        user_id=current_user.id,
        customer_id=customer.id,
        booking_source=booking_source,
        status='IN_PROGRESS',
        created_at=datetime.utcnow()
    )
    db.session.add(booking)
    db.session.flush()
    
    # Create service item with IN_PROGRESS status
    service_item = ServiceItem(
        booking_id=booking.id,
        service_type=service_type.upper(),
        start_date=start_date,
        end_date=end_date,
        description=description,
        amount=amount_value,
        status='IN_PROGRESS'
    )
    db.session.add(service_item)
    db.session.flush()
    
    # Update booking total
    booking.total_amount = amount_value
    
    db.session.commit()
    
    flash(f'{service_type.title()} item created - now confirm the details', 'info')
    # Redirect directly to the service confirmation page
    return redirect(url_for('booking.confirm_service', item_id=service_item.id))

@booking_bp.route('/quick-create-confirm', methods=['POST'])
@login_required
def quick_create_and_confirm():
    """Create booking with just customer selection and go directly to confirmation"""
    from app.models.customer import Customer
    
    # Get form data
    customer_id = request.form.get('customer_id')
    service_type = request.form.get('service_type', 'FLIGHT').upper()
    
    # Validate customer
    if not customer_id:
        flash('Please select a customer', 'error')
        return redirect(url_for('main.hub'))
    
    customer = Customer.query.get(int(customer_id))
    if not customer:
        flash('Customer not found', 'error')
        return redirect(url_for('main.hub'))
    
    # Generate reference number
    reference = f"IR-{str(uuid.uuid4())[:5].upper()}"
    
    # Determine booking source based on customer type
    booking_source = 'Retail'
    if customer.customer_type in ['Agency', 'Corporate']:
        booking_source = 'B2B'
    
    # Create booking with IN_PROGRESS status (skipping REQUEST)
    booking = Booking(
        reference_number=reference,
        user_id=current_user.id,
        customer_id=customer.id,
        booking_source=booking_source,
        status='IN_PROGRESS',
        created_at=datetime.utcnow()
    )
    db.session.add(booking)
    db.session.flush()
    
    # Create service item with IN_PROGRESS status
    service_item = ServiceItem(
        booking_id=booking.id,
        service_type=service_type,
        start_date=datetime.now().date(),
        end_date=datetime.now().date(),
        description=f'{service_type.title()} - To be confirmed',
        amount=0.0,
        status='IN_PROGRESS'
    )
    db.session.add(service_item)
    db.session.flush()
    
    db.session.commit()
    
    flash(f'{service_type.title()} created for {customer.name} - now add the details', 'info')
    # Redirect directly to the service confirmation page with quick_confirm flag
    return redirect(url_for('booking.confirm_service', item_id=service_item.id, quick_confirm='1'))

@booking_bp.route('/new', methods=['GET', 'POST'])
@login_required
def new_booking():
    """Create a new booking request with itinerary items"""
    from app.models.customer import Customer
    
    form = BookingRequestForm()
    
    # Get all customers for customer selection dropdown
    customers = Customer.query.all()
    form.customer.choices = [(str(customer.id), f"{customer.name} ({customer.email})") for customer in customers]
    
    # Generate request ID if not already set
    if not form.request_id.data:
        form.request_id.data = f"IR-{str(uuid.uuid4())[:5].upper()}"
        # Start a new session for this booking
        session['service_items'] = []
    
    # Set default booking date to today if not already set
    if not form.booking_date.data:
        form.booking_date.data = datetime.now().date()
    
    # Initialize service items from session
    if 'service_items' not in session:
        session['service_items'] = []
    
    service_items = session['service_items']
    
    # Handle item removal if requested
    item_id_to_remove = request.args.get('remove_item')
    if item_id_to_remove:
        service_items = [item for item in service_items if item.get('item_id') != item_id_to_remove]
        session['service_items'] = service_items
        flash('Service item removed successfully', 'success')
        return redirect(url_for('booking.new_booking'))
    
    if request.method == 'POST':
        print("POST received. Form data:", request.form)
        print("Form is valid?", form.validate())
        if form.errors:
            print("Form errors:", form.errors)
            
        # Reload service items from session to ensure we don't lose anything
        service_items = session.get('service_items', [])

        # Check which button was clicked
        if 'add_item' in request.form or 'quick_add_service_type' in request.form:
            print("Add item button clicked")
            if form.validate():
                # Create a new service item to add to the itinerary
                service_item = {
                    'service_type': form.service_type.data,
                    'from_date': str(form.from_date.data) if form.from_date.data else '',
                    'to_date': str(form.to_date.data) if form.to_date.data else '',
                    'start_date': str(form.from_date.data) if form.from_date.data else '',  # For compatibility
                    'end_date': str(form.to_date.data) if form.to_date.data else '',        # For compatibility
                    'description': form.description.data,
                    'amount': float(form.amount.data) if form.amount.data else None,
                    'currency': form.currency.data,
                    'item_id': str(uuid.uuid4())  # Add a unique ID for each item
                }
                
                # Debug output for the added item
                import sys
                print(f"Adding item to session: {service_item}", file=sys.stderr)
                
                # Add to list and update session
                service_items.append(service_item)
                session['service_items'] = service_items
                
                # Display a specialized message for quick-added items
                if 'quick_add_service_type' in request.form:
                    quick_service_type = request.form.get('quick_add_service_type')
                    service_name = dict(form.service_type.choices).get(quick_service_type, quick_service_type)
                    flash(f'Quick added {service_name} service', 'success')
                else:
                    # Regular add item message
                    flash(f'Item added: {service_item["service_type"]} - {service_item["description"]}', 'success')
                
                # Clear the form fields for next item
                form.description.data = ''
                form.amount.data = None
            else:
                for field, errors in form.errors.items():
                    for error in errors:
                        flash(f'Error in {field}: {error}', 'danger')
            
        elif 'save_action' in request.form:
            print("Save button clicked")
            
            # Check if we already have a booking reference in the request - if so, this is likely an update
            reference = form.request_id.data
            existing_booking = Booking.query.filter_by(reference_number=reference).first()
            
            # When updating an existing booking with invoice amount, we'll bypass strict validation
            # This allows updating just the total_amount without requiring customer selection again
            if existing_booking and request.form.get('save_action') == 'generate_invoice' and (request.form.get('total_amount') or request.form.get('invoice_total')):
                # We have an existing booking, we're generating invoice, and we have a total amount
                print(f"Updating existing booking {reference} with new invoice amount")
                action = 'generate_invoice'
                booking = existing_booking
                
                # Jump directly to the invoice generation code
                import sys
                print(f"Generate invoice action detected, form data: {request.form}", file=sys.stderr)
                
                # Update the total amount if provided
                invoice_total = request.form.get('invoice_total') or request.form.get('total_amount')
                # Check if "Price as Package" checkbox is checked
                is_package = request.form.get('is_package_pricing') == '1'
                booking.is_package_pricing = is_package
                
                try:
                    invoice_total = float(invoice_total) if invoice_total else None
                    
                    # If NOT package pricing, calculate from line items
                    if not is_package:
                        calculated_total = sum(item.amount for item in booking.service_items if item.amount)
                        booking.total_amount = calculated_total
                        print(f"Itemized pricing: Calculated total from line items: {calculated_total}", file=sys.stderr)
                    elif invoice_total and invoice_total > 0:
                        # Package pricing: use the manually entered total
                        booking.total_amount = invoice_total
                        print(f"Package pricing: Using manual total: {invoice_total}", file=sys.stderr)
                except (ValueError, TypeError):
                    print(f"Invalid invoice_total: {invoice_total}", file=sys.stderr)
                
                # Generate invoice number if one doesn't exist
                if not booking.invoice_number:
                    booking.generate_invoice_number()
                    print(f"Generated invoice number: {booking.invoice_number}", file=sys.stderr)
                
                # Update the booking status to IN_PROGRESS
                booking.status = STATUS_IN_PROGRESS
                
                # Invoice data is stored in the booking table as the primary source
                print(f"Invoice data stored in booking table: {booking.invoice_number}", file=sys.stderr)
                
                # Save changes
                db.session.commit()
                flash(f'Invoice {booking.invoice_number} updated successfully with new amount: {booking.total_amount}', 'success')
                
                # Redirect to the booking details page
                return redirect(url_for('booking.details', booking_id=booking.id))
                
            elif form.validate():
                # Regular validation for new bookings
                # Get the action type (save or generate_invoice)
                action = request.form.get('save_action', 'save')
                
                # Create a unique reference number
                reference = form.request_id.data
                
                # Check if a booking with this reference already exists
                booking = Booking.query.filter_by(reference_number=reference).first()
                
                # Only create a new booking if one doesn't already exist with this reference
                if not booking:
                    # Get the selected customer
                    from app.models.customer import Customer
                    customer = Customer.query.get(int(form.customer.data))
                    
                    # Get booking date from form (allows backdating)
                    booking_date = form.booking_date.data
                    if booking_date:
                        # Convert date to datetime for created_at field
                        booking_datetime = datetime.combine(booking_date, datetime.min.time())
                    else:
                        # Fallback to current datetime if no date provided
                        booking_datetime = datetime.utcnow()
                    
                    # Create the booking with customer ID and custom created_at date
                    booking = Booking(
                        reference_number=reference,
                        user_id=1,  # Use a default user_id (first admin user)
                        customer_id=customer.id,  # Store customer ID
                        status=STATUS_REQUEST,
                        created_at=booking_datetime  # Use the booking date from form
                    )
                    
                    db.session.add(booking)
                    db.session.commit()
                else:
                    print(f"Found existing booking with reference {reference}, using it instead of creating a new one.")
                
                # Get service items from session
                session_items = session.get('service_items', [])
                
                # Debug information about session items
                import sys
                print(f"Session items: {session_items}", file=sys.stderr)
                
                # Only add service items if we just created a new booking
                # or if there are no existing service items for this booking
                if not booking.service_items or len(booking.service_items) == 0:
                    # Add all service items from the session
                    if session_items:
                        for item_data in session_items:
                            # Convert string dates back to Python date objects
                            # (datetime is already imported at the top of the file)
                            
                            # Debug output for the item data
                            print(f"Processing item: {item_data}", file=sys.stderr)
                            
                            # Parse the date strings with proper error handling
                            try:
                                # Check if we're using from_date/to_date or start_date/end_date
                                if 'from_date' in item_data and 'to_date' in item_data:
                                    if item_data['from_date'] and item_data['to_date']:
                                        start_date = datetime.strptime(item_data['from_date'], '%Y-%m-%d').date()
                                        end_date = datetime.strptime(item_data['to_date'], '%Y-%m-%d').date()
                                    else:
                                        # Use today's date and a week later as defaults
                                        start_date = datetime.now().date()
                                        end_date = datetime.now().date()
                                elif 'start_date' in item_data and 'end_date' in item_data:
                                    if item_data['start_date'] and item_data['end_date']:
                                        start_date = datetime.strptime(item_data['start_date'], '%Y-%m-%d').date()
                                        end_date = datetime.strptime(item_data['end_date'], '%Y-%m-%d').date()
                                    else:
                                        # Use today's date and a week later as defaults
                                        start_date = datetime.now().date()
                                        end_date = datetime.now().date()
                                else:
                                    # Use today's date and a week later as defaults
                                    start_date = datetime.now().date()
                                    end_date = datetime.now().date()
                                
                                print(f"Parsed dates: start_date={start_date}, end_date={end_date}", file=sys.stderr)
                            except (ValueError, TypeError) as e:
                                # Use today's date as a fallback if parsing fails
                                print(f"Error parsing dates: {e}", file=sys.stderr)
                                start_date = datetime.now().date()
                                end_date = datetime.now().date()
                            
                            service_item = ServiceItem(
                                booking_id=booking.id,
                                service_type=item_data['service_type'],
                                start_date=start_date,
                                end_date=end_date,
                                description=item_data['description'],
                                amount=float(item_data['amount']) if item_data['amount'] else 0.0,
                                status=STATUS_REQUEST
                            )
                            
                            db.session.add(service_item)
                        
                        db.session.commit()
                        booking.calculate_total()
                        db.session.commit()
                
                # Also add the current item if it has data
                elif form.description.data:  # Remove amount requirement for package pricing
                    service_item = ServiceItem(
                        booking_id=booking.id,
                        service_type=form.service_type.data,
                        start_date=form.from_date.data,
                        end_date=form.to_date.data,
                        description=form.description.data,
                        amount=form.amount.data if form.amount.data else 0.0,
                        status=STATUS_REQUEST
                    )
                    
                    db.session.add(service_item)
                    db.session.commit()
                    booking.calculate_total()
                    db.session.commit()
                
                # DON'T clear the session for save
                if action != 'save':
                    session.pop('service_items', None)
                
                # For save action, refresh service_items from the database so they don't disappear
                if action == 'save':
                    # Clear service_items and reload from DB
                    service_items = []
                    db_items = ServiceItem.query.filter_by(booking_id=booking.id).all()
                    for item in db_items:
                        service_items.append({
                            'id': item.id,
                            'service_type': item.service_type,
                            'start_date': item.start_date.strftime('%Y-%m-%d'),
                            'end_date': item.end_date.strftime('%Y-%m-%d'),
                            'description': item.description,
                            'amount': item.amount,
                            'status': item.status
                        })
                    session['service_items'] = service_items
                    # Update for our current scope
                    service_items = session.get('service_items', [])
                
                # Handle invoice generation if requested (but do not try to create a new booking)
                # Check for invoice generation request - prioritize this over checking invoice_notes
                if (action == 'generate_invoice' or action == 'invoice') and booking:
                    import sys
                    print(f"Generate invoice action detected, form data: {request.form}", file=sys.stderr)
                    
                    # Update the total amount if provided either in the modal form or direct form
                    # First check for invoice_total (from modal)
                    invoice_total = request.form.get('invoice_total')
                    
                    # If not found, try total_amount (from direct form field)
                    if not invoice_total:
                        invoice_total = request.form.get('total_amount')
                        
                    if invoice_total:
                        try:
                            invoice_total = float(invoice_total)
                            if invoice_total > 0:
                                print(f"Setting booking total to {invoice_total} (Package Pricing)", file=sys.stderr)
                                booking.total_amount = invoice_total
                                booking.is_package_pricing = True  # Mark as package pricing when manually set
                        except (ValueError, TypeError):
                            print(f"Invalid invoice_total: {invoice_total}", file=sys.stderr)
                    
                    # If no invoice_total was provided, calculate from service items
                    if not invoice_total and booking.service_items:
                        booking.calculate_total()
                        booking.is_package_pricing = False  # Mark as itemized when calculated
                        print(f"Calculated total from service items: {booking.total_amount} (Itemized)", file=sys.stderr)
                    
                    # Generate invoice number if one doesn't exist
                    if not booking.invoice_number:
                        booking.generate_invoice_number()
                        print(f"Generated invoice number: {booking.invoice_number}", file=sys.stderr)
                    
                    # Update the booking status to IN_PROGRESS
                    booking.status = STATUS_IN_PROGRESS
                    
                    # Use helper function to cascade status to all service items
                    cascade_booking_status_to_service_items(booking, STATUS_IN_PROGRESS)
                    
                    # Save invoice notes
                    invoice_notes = request.form.get('invoice_notes', '')
                    print(f"Invoice notes: {invoice_notes}", file=sys.stderr)
                    # You could add the notes to the booking or create a separate model for invoice notes
                    
                    db.session.commit()
                    
                    flash(f'Invoice {booking.invoice_number} generated for booking {reference}', 'success')
                    
                    # Redirect to the invoice details page
                    return redirect(url_for('booking.invoice_details', booking_id=booking.id))
                
                # Check if payment information was provided - allow various action names
                payment_method = request.form.get('payment_method')
                payment_notes = request.form.get('payment_notes')
                if payment_method and booking and (action == 'process_payment' or action == 'payment'):
                    # Make sure we have a valid booking and the action is explicitly for payment
                    # (datetime is already imported at the top of the file)
                    
                    # Create a payment record
                    payment = Payment(
                        booking_id=booking.id,
                        amount=booking.total_amount,  # Use the calculated total amount
                        payment_date=datetime.utcnow(),
                        payment_method=payment_method,
                        transaction_id='MANUAL-' + datetime.utcnow().strftime('%Y%m%d%H%M%S'),
                        notes=payment_notes or ''
                    )
                    
                    db.session.add(payment)
                    
                    # Update booking payment status
                    booking.update_payment_status()
                    
                    # Set payment date on booking if not already set
                    if not booking.payment_date:
                        booking.payment_date = datetime.utcnow()
                    
                    db.session.commit()
                    
                    flash(f'Payment of ${booking.total_amount:.2f} processed for booking {reference}', 'success')
                
                # Handle Start Operations action
                if action == 'start_operations' and booking:
                    # Update booking status to IN_PROGRESS
                    booking.status = STATUS_IN_PROGRESS
                    
                    # Update all service items to IN_PROGRESS too
                    for item in booking.service_items:
                        if item.status == STATUS_REQUEST:
                            item.status = STATUS_IN_PROGRESS
                    
                    db.session.commit()
                    flash(f'Operations started: Booking status updated to {booking.status}', 'success')
                    
                    # Get the first service item to confirm if any exists
                    if booking.service_items and len(booking.service_items) > 0:
                        first_item = booking.service_items[0]
                        return redirect(url_for('booking.confirm_service', item_id=first_item.id))
                
                # Only flash the success message if we're not redirecting elsewhere
                if action == 'save':
                    flash(f'Booking request {reference} created successfully with {len(session_items) or 0} service items', 'success')
                    # Instead of redirecting, we'll continue with the same request
                    # which will render the template with the current service items
                    # return redirect(url_for('booking.new_booking'))
            else:
                for field, errors in form.errors.items():
                    for error in errors:
                        flash(f'Error in {field}: {error}', 'danger')
    
    return render_template('booking/new_request.html', form=form, items=service_items)

@booking_bp.route('/<int:booking_id>', methods=['GET'])
@login_required
def details(booking_id):
    """View details of a specific booking"""
    booking = Booking.query.get_or_404(booking_id)
    service_form = ServiceItemForm()
    status_form = UpdateServiceStatusForm()
    status_form.status.data = booking.status
    
    # Get all customers for the customer selection modal
    from app.models.customer import Customer
    customers = Customer.query.all()
    
    # Get agencies for "Bill Through Agency" feature
    agencies = Customer.query.filter(
        Customer.customer_type.in_(['Agency', 'Corporate'])
    ).order_by(Customer.first_name).all()
    
    # Get open billing periods for agency billing assignment
    from app.models.billing_period import BillingPeriod
    billing_periods = BillingPeriod.get_open_periods() if hasattr(BillingPeriod, 'get_open_periods') else BillingPeriod.query.filter_by(status='OPEN').all()
    
    # Optionally add a booking form for new bookings
    booking_form = BookingRequestForm()
    
    # Get credit memos for this booking
    from app.models.invoice import Invoice
    credit_memos = Invoice.query.filter_by(booking_id=booking.id, is_credit_memo=True).all()
    credit_memo_amount = sum(abs(memo.total_amount) for memo in credit_memos)
    
    return render_template(
        'booking/booking_details_new.html',
        booking=booking,
        service_form=service_form,
        status_form=status_form,
        customers=customers,
        agencies=agencies,
        billing_periods=billing_periods,
        booking_form=booking_form,
        credit_memos=credit_memos,
        credit_memo_amount=credit_memo_amount
    )

@booking_bp.route('/<int:booking_id>/add_service', methods=['POST'])
@login_required
def add_service_item(booking_id):
    """Add a service item to an existing booking"""
    booking = Booking.query.get_or_404(booking_id)
    
    form = ServiceItemForm()
    
    if form.validate_on_submit():
        service_item = ServiceItem(
            booking_id=booking.id,
            service_type=form.service_type.data,
            start_date=form.start_date.data,
            end_date=form.end_date.data,
            description=form.description.data,
            amount=form.amount.data if form.amount.data else 0.0,  # Default to 0.0 for database compatibility
            cost_price=form.cost_price.data if form.cost_price.data else None,
            status=STATUS_REQUEST
        )
        
        from app.models.user import Agent
        # Assign to an agent with the matching specialty if available
        agent = Agent.query.filter_by(specialty=form.service_type.data).first()
        if agent:
            service_item.agent_id = agent.id
        
        import sys
        db.session.add(service_item)
        
        # Check if booking already has an invoice
        has_invoice = booking.invoice_number is not None
        print(f"Booking has invoice: {has_invoice} - Invoice #: {booking.invoice_number}", file=sys.stderr)
        
        # If booking is already invoiced, create a debit memo for the new service
        if has_invoice:
            from app.models.invoice import Invoice
            debit_memo_number = booking.generate_debit_memo_number()
            
            # Create debit memo entry
            debit_memo = Invoice(
                booking_id=booking.id,
                invoice_number=debit_memo_number,
                total_amount=service_item.amount,
                is_debit_memo=True,
                referenced_invoice=booking.invoice_number,
                notes=f"Additional service: {service_item.service_type} - {service_item.description}"
            )
            db.session.add(debit_memo)
            
            # Mark the service item with the debit memo number
            service_item.invoice_number = debit_memo_number
            service_item.is_invoiced = True
            service_item.invoice_date = datetime.utcnow()
            
            print(f"Created debit memo {debit_memo_number} for new service on invoiced booking", file=sys.stderr)
        else:
            # Set service status based on booking status, but DO NOT auto-invoice
            if booking.status == STATUS_IN_PROGRESS:
                # Set the new service item to IN_PROGRESS as well
                service_item.status = STATUS_IN_PROGRESS
                print(f"Set new service item to IN_PROGRESS status", file=sys.stderr)
            
            # Not invoiced yet
            service_item.is_invoiced = False
            print(f"Service item added without auto-invoicing", file=sys.stderr)
        
        # Only recalculate booking total if NOT invoiced (to avoid changing frozen invoice amount)
        if not has_invoice:
            booking.calculate_total()
        
        db.session.commit()
        
        # Flash appropriate message
        if has_invoice:
            flash(f'Service item added successfully. Debit memo {debit_memo_number} created for ${service_item.amount:.2f}', 'success')
        else:
            flash('Service item added successfully', 'success')
        
        # Check if user wants to add additional details
        add_confirmation = request.form.get('add_confirmation')
        if add_confirmation:
            return redirect(url_for('booking.confirm_service', item_id=service_item.id))
    else:
        for field, errors in form.errors.items():
            for error in errors:
                flash(f'Error in {field}: {error}', 'danger')
    
    return redirect(url_for('booking.details', booking_id=booking.id))

@booking_bp.route('/<int:booking_id>/set_accounting_date', methods=['POST'])
@login_required
def set_accounting_date(booking_id):
    """Set or update the accounting date for a booking."""
    booking = Booking.query.get_or_404(booking_id)
    from datetime import date as date_type
    raw = request.form.get('accounting_date', '').strip()
    if raw:
        try:
            from datetime import datetime as dt
            booking.accounting_date = dt.strptime(raw, '%Y-%m-%d').date()
            db.session.commit()
            flash(f'Accounting date updated to {booking.accounting_date.strftime("%d %b %Y")}', 'success')
        except ValueError:
            flash('Invalid date format', 'danger')
    else:
        # Reset to default (created_at)
        booking.accounting_date = booking.created_at.date() if booking.created_at else None
        db.session.commit()
        flash('Accounting date reset to booking creation date', 'info')
    return redirect(url_for('booking.details', booking_id=booking.id))

@booking_bp.route('/<int:booking_id>/set_reference_number', methods=['POST'])
@login_required
def set_reference_number(booking_id):
    """Set or update the reference number for a booking."""
    booking = Booking.query.get_or_404(booking_id)
    raw = request.form.get('reference_number', '').strip()
    if raw:
        booking.reference_number = raw
        db.session.commit()
        flash(f'Reference updated to {raw}', 'success')
    else:
        flash('Reference cannot be empty', 'danger')
    return redirect(url_for('booking.details', booking_id=booking.id))

@booking_bp.route('/<int:booking_id>/update_status', methods=['POST'])
@login_required
def update_booking_status(booking_id):
    """Update the status of an entire booking"""
    booking = Booking.query.get_or_404(booking_id)
    
    # Check if this is a direct status transition to IN_PROGRESS (Start Operations)
    if 'new_status' in request.form and request.form['new_status'] == STATUS_IN_PROGRESS:
        old_status = booking.status
        new_status = STATUS_IN_PROGRESS
        
        # Check payment status when moving to IN_PROGRESS
        if booking.payment_status not in ['FULL', 'PARTIAL']:
            flash('Error: Payment is required before starting operations', 'danger')
            return redirect(url_for('booking.details', booking_id=booking.id))
        
        # If it's only partially paid, show a warning
        if booking.payment_status == 'PARTIAL':
            flash('Warning: This booking has only been partially paid', 'warning')
            
        booking.status = new_status
        
        # Use helper function to cascade status to all service items
        cascade_booking_status_to_service_items(booking, new_status)
        
        db.session.commit()
        flash(f'Operations started: Booking status updated to {booking.status}', 'success')
        
        # Get the first service item to confirm
        if booking.service_items and len(booking.service_items) > 0:
            first_item = booking.service_items[0]
            return redirect(url_for('booking.confirm_service', item_id=first_item.id))
        else:
            return redirect(url_for('booking.details', booking_id=booking.id))
    
    # Regular form submission
    form = UpdateServiceStatusForm()
    if form.validate_on_submit():
        old_status = booking.status
        new_status = form.status.data
        
        # Handle special status transitions
        if new_status == STATUS_CONFIRMED and not booking.can_complete():
            flash('Cannot mark as CONFIRMED until all service items are confirmed', 'danger')
            return redirect(url_for('booking.details', booking_id=booking.id))
        
        # REMOVED AUTOMATIC INVOICE GENERATION - Invoice generation should be independent from status changes
        # Users should manually generate invoices through the "Generate Invoice" button
        # This ensures complete separation between booking status changes and invoicing
        
        # ALWAYS cascade status to service items when moving to IN_PROGRESS
        if new_status == STATUS_IN_PROGRESS:
            cascade_booking_status_to_service_items(booking, new_status)
            print(f"CASCADING STATUS: Updated all service items to IN_PROGRESS for booking {booking.id}", file=sys.stderr)
        
        # Check payment status when moving to IN_PROGRESS
        if new_status == STATUS_IN_PROGRESS and booking.payment_status != 'FULL':
            flash('Warning: This booking has not been fully paid', 'warning')
        
        booking.status = new_status
        db.session.commit()
        flash(f'Booking status updated to {booking.status}', 'success')
    
    return redirect(url_for('booking.details', booking_id=booking.id))

@booking_bp.route('/search', methods=['GET'])
@login_required
def search():
    """Redirect to the new find bookings page"""
    return redirect(url_for('main.find_bookings'))

def export_bookings_csv(bookings):
    """Export search results to CSV"""
    import csv
    import io
    from flask import make_response
    
    output = io.StringIO()
    writer = csv.writer(output)
    
    # Write header
    writer.writerow([
        'Reference Number', 'Customer', 'Created Date', 'Status', 
        'Total Amount', 'Payment Status', 'Invoice Number', 
        'Service Types', 'Service Count'
    ])
    
    # Write data
    for booking in bookings:
        customer_name = booking.customer.name if hasattr(booking, 'customer') and booking.customer else 'No Customer'
        service_types = ', '.join(set(item.service_type for item in booking.service_items))
        service_count = len(booking.service_items)
        
        writer.writerow([
            booking.reference_number,
            customer_name,
            booking.created_at.strftime('%Y-%m-%d'),
            booking.status,
            f"{booking.total_amount:.2f}",
            booking.payment_status,
            booking.invoice_number or 'No Invoice',
            service_types,
            service_count
        ])
    
    # Create response
    response = make_response(output.getvalue())
    response.headers['Content-Type'] = 'text/csv'
    response.headers['Content-Disposition'] = f'attachment; filename=booking_search_results.csv'
    
    return response

@booking_bp.route('/service_item/<int:item_id>/update_cost', methods=['POST'])
@login_required
def update_item_cost(item_id):
    """Update the supplier cost price of a specific service item"""
    from app.models.supplier import SupplierPrepaymentLine
    from app.models.service import ServiceConfirmation

    service_item = ServiceItem.query.get_or_404(item_id)
    cost_str = request.form.get('cost_price', '').strip()
    try:
        new_cost = float(cost_str) if cost_str else None
    except ValueError:
        new_cost = None

    service_item.cost_price = new_cost

    # Keep SupplierPrepaymentLine in sync so supplier statement stays accurate
    if new_cost is not None:
        pl = SupplierPrepaymentLine.query.filter_by(service_item_id=service_item.id).first()
        if pl:
            pl.amount = new_cost

        # Also sync ServiceConfirmation.cost_amount
        conf = ServiceConfirmation.query.filter_by(service_item_id=service_item.id).first()
        if conf:
            conf.cost_amount = new_cost

    db.session.commit()
    flash('Supplier cost updated.', 'success')
    return redirect(url_for('booking.details', booking_id=service_item.booking_id))


@booking_bp.route('/service_item/<int:item_id>/update_status', methods=['POST'])
@login_required
def update_service_status(item_id):
    """Update the status of a specific service item"""
    service_item = ServiceItem.query.get_or_404(item_id)
    booking = service_item.booking
    form = UpdateServiceStatusForm()
    
    if form.validate_on_submit():
        # Check if the booking is in the correct status for service confirmation
        if form.status.data == STATUS_CONFIRMED and booking.status != STATUS_IN_PROGRESS:
            flash('Error: Booking must be IN_PROGRESS before services can be confirmed', 'danger')
        else:
            # Update the service item status
            service_item.status = form.status.data
            db.session.commit()
            
            # If the status is changed to CONFIRMED, check if all items are now confirmed
            if service_item.status == STATUS_CONFIRMED:
                if booking.can_complete():
                    booking.status = STATUS_CONFIRMED
                    db.session.commit()
                    flash('All services are confirmed. Booking marked as confirmed!', 'success')
                
            flash(f'Service item status updated to {service_item.status}', 'success')
    
    # Check for referrer to return to the correct page
    referrer = request.referrer
    if referrer:
        return redirect(referrer)
    
    return redirect(url_for('booking.details', booking_id=service_item.booking_id))

@booking_bp.route('/service_item/<int:item_id>/delete', methods=['POST'])
@login_required
def delete_service_item(item_id):
    """Permanently delete a service item that is not confirmed"""
    service_item = ServiceItem.query.get_or_404(item_id)
    booking = service_item.booking
    booking_id = booking.id
    
    # Only allow deletion if the service is not confirmed
    if service_item.status == STATUS_CONFIRMED:
        flash('Cannot delete a confirmed service item. Please cancel it instead.', 'danger')
        return redirect(url_for('booking.details', booking_id=booking_id))
    
    # First delete any documents related to this service item
    Document.query.filter_by(service_item_id=service_item.id).delete()
    
    # Delete the service item
    db.session.delete(service_item)
    db.session.commit()
    
    # Recalculate booking total
    booking.calculate_total()
    db.session.commit()
    
    flash('Service item successfully deleted', 'success')
    return redirect(url_for('booking.details', booking_id=booking_id))

@booking_bp.route('/service_item/<int:item_id>/cancel', methods=['POST'])
@login_required
def cancel_service_item(item_id):
    """Cancel a service item and generate a credit memo if it was already invoiced"""
    import sys
    print(f"CANCEL SERVICE: Starting cancellation for item_id={item_id}", file=sys.stderr)
    
    try:
        service_item = ServiceItem.query.get_or_404(item_id)
        booking = service_item.booking
        print(f"CANCEL SERVICE: Found service item {item_id} for booking {booking.id}", file=sys.stderr)
    except Exception as e:
        print(f"CANCEL SERVICE ERROR: Failed to get service item {item_id}: {e}", file=sys.stderr)
        flash('Service item not found', 'error')
        return redirect(url_for('main.dashboard'))
    
    # Check if this item can be cancelled
    if service_item.is_cancelled:
        flash('This service item has already been cancelled', 'warning')
        return redirect(url_for('booking.details', booking_id=booking.id))
    
    # Allow cancellation of all items, including confirmed ones
    # We removed the restriction here to enable cancellation of confirmed services
    
    # Process cancellation
    reason = request.form.get('cancel_reason', '')
    print(f"CANCEL SERVICE: Form data - reason='{reason}'", file=sys.stderr)
    
    try:
        credit_amount_str = request.form.get('credit_amount', str(service_item.amount))
        credit_amount = float(credit_amount_str) if credit_amount_str else service_item.amount
        print(f"CANCEL SERVICE: Credit amount = {credit_amount}", file=sys.stderr)
        
        cancellation_fee_str = request.form.get('cancellation_fee', '0')
        cancellation_fee = float(cancellation_fee_str) if cancellation_fee_str else 0
        print(f"CANCEL SERVICE: Cancellation fee = {cancellation_fee}", file=sys.stderr)
    except (ValueError, TypeError) as e:
        print(f"CANCEL SERVICE ERROR: Failed to parse amounts: {e}", file=sys.stderr)
        flash('Invalid credit amount or cancellation fee entered', 'error')
        return redirect(url_for('booking.details', booking_id=booking.id))
    
    # Get supplier cancellation fee from form
    supplier_fee_str = request.form.get('supplier_cancellation_fee', '0')
    supplier_cancellation_fee = float(supplier_fee_str) if supplier_fee_str else 0
    
    # Get the new customer amount (what they should pay after cancellation)
    new_customer_amount_str = request.form.get('new_customer_amount', '')
    
    # Store original amounts before cancellation
    service_item.original_selling_amount = service_item.amount
    # Preserve original cost - use confirmation.cost_amount if available and not None, else cost_price
    if service_item.confirmation and service_item.confirmation.cost_amount is not None:
        service_item.original_cost_amount = service_item.confirmation.cost_amount
    else:
        service_item.original_cost_amount = service_item.cost_price or 0
    
    # Store cancellation details
    service_item.cancellation_date = datetime.utcnow()
    service_item.cancellation_reason = reason
    service_item.supplier_cancellation_fee = supplier_cancellation_fee
    
    # Mark item as cancelled
    service_item.is_cancelled = True
    
    # If the booking is NOT YET INVOICED, we can directly update the amounts
    if not service_item.is_invoiced:
        if new_customer_amount_str:
            new_customer_amount = float(new_customer_amount_str)
            service_item.customer_cancellation_fee = new_customer_amount  # What customer pays after cancellation
            service_item.refund_amount = service_item.original_selling_amount - new_customer_amount
            
            # Update the service item amount to the new customer amount
            service_item.amount = new_customer_amount
            
            # Update cost price to supplier cancellation fee
            service_item.cost_price = supplier_cancellation_fee
            if service_item.confirmation:
                service_item.confirmation.cost_amount = supplier_cancellation_fee
                service_item.confirmation.selling_amount = new_customer_amount
            
            # Recalculate booking total
            booking.total_amount = sum(item.amount for item in booking.service_items)
            
            print(f"CANCEL SERVICE: Updated amounts - selling: {new_customer_amount}, cost: {supplier_cancellation_fee}", file=sys.stderr)
            print(f"CANCEL SERVICE: New booking total: {booking.total_amount}", file=sys.stderr)
        
        flash(f'Service cancelled. Customer amount updated from ${service_item.original_selling_amount:.2f} to ${service_item.amount:.2f}', 'success')
    
    # If the item was invoiced, generate a credit memo
    elif service_item.is_invoiced and service_item.invoice_number:
        credit_memo_number = booking.generate_credit_memo_number()
        service_item.credit_memo_number = credit_memo_number
        
        # Create a credit memo with negative amount
        # This is a record of the refund that would be issued
        credit_memo_date = datetime.utcnow()
        
        # Create a separate invoice record for the credit memo
        # This will be shown as a negative invoice amount
        from app.models.invoice import Invoice
        
        # Use the credit amount entered by user (not the original service amount)
        try:
            final_credit_amount = credit_amount  # Use the user-entered credit amount
            cancellation_fee_amount = cancellation_fee
            
            # The net credit is the credit amount minus cancellation fee
            net_credit_amount = final_credit_amount - cancellation_fee_amount
        except (ValueError, TypeError):
            # Fallback to original amount if parsing fails
            final_credit_amount = service_item.amount
            cancellation_fee_amount = 0
            net_credit_amount = service_item.amount
        
        # CRITICAL: Update cost and fee fields for invoiced cancellations too
        service_item.customer_cancellation_fee = cancellation_fee_amount
        service_item.refund_amount = net_credit_amount
        
        # Update cost_price to supplier cancellation fee for accurate supplier statement
        service_item.cost_price = supplier_cancellation_fee
        if service_item.confirmation:
            service_item.confirmation.cost_amount = supplier_cancellation_fee
        
        # Build notes for the credit memo
        credit_notes = f"Credit memo for cancelled service: {service_item.service_type} - {service_item.description}"
        if cancellation_fee_amount > 0:
            credit_notes += f"\nCancellation fee applied: ${cancellation_fee_amount:.2f}"
        if reason:
            credit_notes += f"\nReason: {reason}"
        
        # Create a new invoice record for the credit memo
        credit_memo = Invoice(
            booking_id=booking.id,
            invoice_number=credit_memo_number,
            invoice_date=credit_memo_date,
            total_amount=-net_credit_amount,  # Negative amount for net credit after fees
            notes=credit_notes,
            is_credit_memo=True,
            referenced_invoice=service_item.invoice_number
        )
        db.session.add(credit_memo)
        
        # Credit memo is an invoice document, not a payment
        # Payments are actual money received - credit memos are invoice adjustments
        
        # Link the credit memo to the original invoice in the database
        # This is important for reporting and settlement
        # Find the original invoice this credit memo references
        original_invoice = Invoice.query.filter_by(invoice_number=service_item.invoice_number).first()
        if original_invoice:
            # Add a note to the original invoice about the credit memo
            if original_invoice.notes:
                original_invoice.notes += f"\nCredit memo {credit_memo_number} applied for ${abs(net_credit_amount):.2f}"
            else:
                original_invoice.notes = f"Credit memo {credit_memo_number} applied for ${abs(net_credit_amount):.2f}"
            
            # Update the original invoice's settled amount if we have a settled_amount field
            # If the field doesn't exist, we'll create it in another migration
            print(f"Credit memo {credit_memo_number} linked to invoice {original_invoice.invoice_number}", file=sys.stderr)
        
        # DO NOT change the booking total amount when cancelling services
        # The original invoice amount should remain the same
        # Credits and refunds are handled separately through payment records
        
        # Update payment status
        booking.update_payment_status()
        
        print(f"Generated credit memo {credit_memo_number} for cancelled item {item_id}", file=sys.stderr)
        print(f"Credit memo amount: ${net_credit_amount}", file=sys.stderr)
        flash(f'Credit memo {credit_memo_number} generated for cancelled service item with amount ${abs(net_credit_amount):.2f}', 'success')
    else:
        # Just mark the item as cancelled without credit memo
        print(f"Item {item_id} cancelled but no credit memo generated (not invoiced)", file=sys.stderr)
        
        # DO NOT change the booking total - it should remain as the original invoice amount
        
    # Update item status and save
    try:
        db.session.commit()
        print(f"CANCEL SERVICE: Database commit successful for item {item_id}", file=sys.stderr)
    except Exception as e:
        print(f"CANCEL SERVICE ERROR: Database commit failed: {e}", file=sys.stderr)
        db.session.rollback()
        flash('Failed to cancel service item due to database error', 'error')
        return redirect(url_for('booking.details', booking_id=booking.id))
    
    flash(f'Service item successfully cancelled', 'success')
    print(f"CANCEL SERVICE: Redirecting to booking details for booking {booking.id}", file=sys.stderr)
    
    try:
        redirect_url = url_for('booking.details', booking_id=booking.id)
        print(f"CANCEL SERVICE: Generated redirect URL: {redirect_url}", file=sys.stderr)
        return redirect(redirect_url)
    except Exception as e:
        print(f"CANCEL SERVICE ERROR: Failed to generate redirect URL: {e}", file=sys.stderr)
        flash('Service cancelled but failed to redirect', 'warning')
        return redirect(url_for('main.dashboard'))

@booking_bp.route('/confirm_service/<int:item_id>', methods=['GET', 'POST'])
@login_required
def confirm_service(item_id):
    """Confirm details for a specific service item with a dedicated form"""
    import sys
    print(f"Confirm service route called for item_id: {item_id}", file=sys.stderr)
    service_item = ServiceItem.query.get_or_404(item_id)
    
    # Handle form submission
    if request.method == 'POST':
        import sys
        print(f"POST request received for confirm_service. Form data:", file=sys.stderr)
        print(f"📋 ALL FORM KEYS: {list(request.form.keys())}", file=sys.stderr)
        print(f"📋 selling_amount in form? {'selling_amount' in request.form}", file=sys.stderr)
        print(f"📋 selling_amount value: '{request.form.get('selling_amount', 'NOT FOUND')}'", file=sys.stderr)
        for key, value in request.form.items():
            print(f"  {key}: {value}", file=sys.stderr)

        # Get confirmation reference and supplier
        confirmation_reference = request.form.get('confirmation_reference', '')
        supplier_code = request.form.get('supplier', '')
        form_notes = request.form.get('notes', '')
        service_type = request.form.get('service_type', '')
        
        # Get the action type (save_request, confirm, next, complete)
        action = request.form.get('action', 'confirm')
        
        # Check if this is a quick confirm flow (from hub quick add)
        is_quick_confirm = request.form.get('quick_confirm') == '1' or request.args.get('quick_confirm') == '1'
        
        # For quick confirm, always treat 'save' as 'confirm' to go directly to confirmed status
        if is_quick_confirm and action == 'save':
            action = 'confirm'
            print(f"🚀 Quick confirm mode - upgrading 'save' to 'confirm'", file=sys.stderr)
        
        print(f"Action: {action}", file=sys.stderr)
        print(f"confirmation_reference: {confirmation_reference}", file=sys.stderr)
        print(f"supplier_code: {supplier_code}", file=sys.stderr)
        print(f"form_notes: {form_notes}", file=sys.stderr)
        print(f"service_type: {service_type}, actual service type: {service_item.service_type}", file=sys.stderr)
        print(f"is_quick_confirm: {is_quick_confirm}", file=sys.stderr)
        
        # Look up the supplier object by code if provided
        from app.models.supplier import Supplier
        supplier_object = None
        if supplier_code:
            supplier_object = Supplier.query.filter_by(code=supplier_code).first()
            if supplier_object:
                print(f"Found supplier: {supplier_object.name} (ID: {supplier_object.id})", file=sys.stderr)
            else:
                print(f"No supplier found with code: {supplier_code}", file=sys.stderr)
        
        # Handle room table generation for hotels
        if action == 'clear_rooms' and service_item.service_type == 'HOTEL':
            # Clear session room data
            session.pop(f'room_rows_{item_id}', None)
            flash('Room table cleared', 'info')
            return redirect(url_for('booking.confirm_service', item_id=item_id))
            
        elif action == 'generate_rooms' and service_item.service_type == 'HOTEL':
            # Generate room data from form inputs
            single_rooms = int(request.form.get('single_rooms', 0))
            double_rooms = int(request.form.get('double_rooms', 0))
            triple_rooms = int(request.form.get('triple_rooms', 0))
            other_rooms = int(request.form.get('other_rooms', 0))
            
            print(f"Room generation requested: S={single_rooms}, D={double_rooms}, T={triple_rooms}, O={other_rooms}", file=sys.stderr)
            
            # Check if we have AI-extracted room data in session first
            ai_room_data = session.get(f'ai_room_data_{item_id}')
            
            # If all room counts are 0 but we have AI data, try to infer room count
            total_rooms = single_rooms + double_rooms + triple_rooms + other_rooms
            if total_rooms == 0 and ai_room_data and 'rooms' in ai_room_data:
                ai_rooms = ai_room_data['rooms']
                other_rooms = len(ai_rooms)  # Default all AI rooms to "other" category
                print(f"No room counts provided, defaulting to {other_rooms} other rooms from AI data", file=sys.stderr)
            
            # Get meal plan from form (may be set by AI scanning)
            meal_plan = request.form.get('meal_plan', 'Room Only')
            
            # PRESERVE FORM DATA: When generating rooms, preserve the hotel form data that was submitted
            # This prevents loss of hotel_name, address, etc. when the page reloads after room generation
            temp_form_data = {
                'hotel_name': request.form.get('hotel_name', ''),
                'hotel_address': request.form.get('hotel_address', ''),
                'supplier': request.form.get('supplier', ''),
                'status': request.form.get('status', ''),
                'cost': request.form.get('cost', ''),
                'currency': request.form.get('currency', '')
            }
            # Store this temporarily in session so it can be retrieved after redirect
            session[f'temp_hotel_form_{item_id}'] = temp_form_data
            print(f"Preserving hotel form data during room generation: {temp_form_data}", file=sys.stderr)
            
            room_rows = []
            
            if ai_room_data and 'rooms' in ai_room_data:
                # Use AI-extracted room data with proper mapping to room configuration
                ai_rooms = ai_room_data['rooms']
                print(f"Using AI-extracted room data: {len(ai_rooms)} rooms found", file=sys.stderr)
                print(f"AI room data: {ai_rooms}", file=sys.stderr)
                
                # Generate rooms based on configuration but populate with AI data when available
                room_index = 0
                
                # Generate single rooms
                for i in range(single_rooms):
                    ai_room = ai_rooms[room_index] if room_index < len(ai_rooms) else {}
                    room_rows.append({
                        'category': 'Single',
                        'lead_guest': ai_room.get('lead_passenger', ''),
                        'hotel_option': ai_room.get('room_type', ''),
                        'board_basis': ai_room.get('meal_plan', ai_room.get('board_basis', meal_plan)),
                        'dietary': '',
                        'checkin': ai_room.get('checkin_date', request.form.get('from_date', '')),
                        'checkout': ai_room.get('checkout_date', request.form.get('to_date', '')),
                        'adults': ai_room.get('adults', 1),
                        'children': ai_room.get('children', 0),
                        'infants': ai_room.get('infants', 0),
                        'extra_beds': ai_room.get('extra_beds', 0)
                    })
                    room_index += 1
                
                # Generate double rooms
                for i in range(double_rooms):
                    ai_room = ai_rooms[room_index] if room_index < len(ai_rooms) else {}
                    room_rows.append({
                        'category': 'Double',
                        'lead_guest': ai_room.get('lead_passenger', ''),
                        'hotel_option': ai_room.get('room_type', ''),
                        'board_basis': ai_room.get('meal_plan', ai_room.get('board_basis', meal_plan)),
                        'dietary': '',
                        'checkin': ai_room.get('checkin_date', request.form.get('from_date', '')),
                        'checkout': ai_room.get('checkout_date', request.form.get('to_date', '')),
                        'adults': ai_room.get('adults', 2),
                        'children': ai_room.get('children', 0),
                        'infants': ai_room.get('infants', 0),
                        'extra_beds': ai_room.get('extra_beds', 0)
                    })
                    room_index += 1
                
                # Generate triple rooms
                for i in range(triple_rooms):
                    ai_room = ai_rooms[room_index] if room_index < len(ai_rooms) else {}
                    room_rows.append({
                        'category': 'Triple',
                        'lead_guest': ai_room.get('lead_passenger', ''),
                        'hotel_option': ai_room.get('room_type', ''),
                        'board_basis': ai_room.get('meal_plan', ai_room.get('board_basis', meal_plan)),
                        'dietary': '',
                        'checkin': ai_room.get('checkin_date', request.form.get('from_date', '')),
                        'checkout': ai_room.get('checkout_date', request.form.get('to_date', '')),
                        'adults': ai_room.get('adults', 3),
                        'children': ai_room.get('children', 0),
                        'infants': ai_room.get('infants', 0),
                        'extra_beds': ai_room.get('extra_beds', 0)
                    })
                    room_index += 1
                
                # Generate other rooms  
                for i in range(other_rooms):
                    ai_room = ai_rooms[room_index] if room_index < len(ai_rooms) else {}
                    room_rows.append({
                        'category': 'Other',
                        'lead_guest': ai_room.get('lead_passenger', ''),
                        'hotel_option': ai_room.get('room_type', ''),
                        'board_basis': ai_room.get('meal_plan', ai_room.get('board_basis', meal_plan)),
                        'dietary': '',
                        'checkin': ai_room.get('checkin_date', request.form.get('from_date', '')),
                        'checkout': ai_room.get('checkout_date', request.form.get('to_date', '')),
                        'adults': ai_room.get('adults', 2),
                        'children': ai_room.get('children', 0),
                        'infants': ai_room.get('infants', 0),
                        'extra_beds': ai_room.get('extra_beds', 0)
                    })
                    room_index += 1
                
                # Clear AI data after use
                session.pop(f'ai_room_data_{item_id}', None)
                print(f"Generated {len(room_rows)} rooms using AI data", file=sys.stderr)
                
            else:
                # Generate rooms with default values (no AI data available)
                print("No AI data available, generating rooms with defaults", file=sys.stderr)
                
                # Generate single rooms
                for i in range(single_rooms):
                    room_rows.append({
                        'category': 'Single',
                        'lead_guest': '',
                        'hotel_option': '',
                        'board_basis': meal_plan,
                        'dietary': '',
                        'checkin': request.form.get('from_date', ''),
                        'checkout': request.form.get('to_date', ''),
                        'adults': 1,  # Default for single room
                        'children': 0,
                        'infants': 0,
                        'extra_beds': 0
                    })
                
                # Generate double rooms
                for i in range(double_rooms):
                    room_rows.append({
                        'category': 'Double',
                        'lead_guest': '',
                        'hotel_option': '',
                        'board_basis': meal_plan,
                        'dietary': '',
                        'checkin': request.form.get('from_date', ''),
                        'checkout': request.form.get('to_date', ''),
                        'adults': 2,  # Default for double room
                        'children': 0,
                        'infants': 0,
                        'extra_beds': 0
                    })
                
                # Generate triple rooms
                for i in range(triple_rooms):
                    room_rows.append({
                        'category': 'Triple',
                        'lead_guest': '',
                        'hotel_option': '',
                        'board_basis': meal_plan,
                        'dietary': '',
                        'checkin': request.form.get('from_date', ''),
                        'checkout': request.form.get('to_date', ''),
                        'adults': 3,  # Default for triple room
                        'children': 0,
                        'infants': 0,
                        'extra_beds': 0
                    })
                
                # Generate other rooms
                for i in range(other_rooms):
                    room_rows.append({
                        'category': 'Other',
                        'lead_guest': '',
                        'hotel_option': '',
                        'board_basis': meal_plan,
                        'dietary': '',
                        'checkin': request.form.get('from_date', ''),
                        'checkout': request.form.get('to_date', ''),
                        'adults': 2,  # Default for other room type
                        'children': 0,
                        'infants': 0,
                        'extra_beds': 0
                    })
            
                    print(f"Generated {len(room_rows)} room rows for hotel service", file=sys.stderr)
            
            # Clear any existing room data and store new data
            session.pop(f'room_rows_{item_id}', None)
            session[f'room_rows_{item_id}'] = room_rows
            
            # Return to GET request with room data
            return redirect(url_for('booking.confirm_service', item_id=item_id))
        
        # Handle different action types
        if action == 'save_request':
            # Save as draft without validation - just save the data
            print("Saving as request (draft mode) - no validation required", file=sys.stderr)
            # Keep current status, don't change to CONFIRMED, but allow it to be confirmable later
            # If service is already CONFIRMED, move it back to IN_PROGRESS so it can be confirmed again
            if service_item.status == STATUS_CONFIRMED:
                service_item.status = STATUS_IN_PROGRESS
                print(f"Moving service item {service_item.id} from CONFIRMED back to IN_PROGRESS for re-confirmation", file=sys.stderr)
        elif action == 'confirm' or action == 'save_and_invoice':
            # Full confirmation with validation
            print(f"Confirmation mode ({action}) - applying validation", file=sys.stderr)
            
            # CRITICAL BUSINESS RULE: Service items can only be confirmed if booking is IN_PROGRESS or CONFIRMED (for B2B)
            # B2B bookings can be confirmed even if already CONFIRMED to allow adding more services
            if service_item.booking.booking_source == 'B2B':
                # B2B: Allow confirmation if booking is IN_PROGRESS or CONFIRMED
                if service_item.booking.status not in [STATUS_IN_PROGRESS, STATUS_CONFIRMED]:
                    flash('Cannot confirm B2B service items. Booking must be IN_PROGRESS or CONFIRMED status.', 'danger')
                    return redirect(url_for('booking.details', booking_id=service_item.booking_id))
            else:
                # Regular bookings: Allow IN_PROGRESS or CONFIRMED (for confirming items added after booking was marked CONFIRMED)
                if service_item.booking.status not in [STATUS_IN_PROGRESS, STATUS_CONFIRMED]:
                    flash('Cannot confirm service items until booking operations are started. The booking must be in IN_PROGRESS or CONFIRMED status first.', 'danger')
                    return redirect(url_for('booking.details', booking_id=service_item.booking_id))
            
            # Set item status to CONFIRMED when confirming
            if service_item.status == STATUS_IN_PROGRESS:
                service_item.status = STATUS_CONFIRMED
            elif service_item.status == STATUS_REQUEST:
                # Allow confirmation from REQUEST status too (for the checkbox flow)
                service_item.status = STATUS_CONFIRMED
            elif service_item.status == STATUS_CONFIRMED:
                # Allow re-confirmation of already confirmed items
                service_item.status = STATUS_CONFIRMED
                print(f"Re-confirming already confirmed service item {service_item.id}", file=sys.stderr)
            else:
                flash('Service item must be in REQUEST, IN_PROGRESS, or CONFIRMED status before it can be confirmed.', 'danger')
                return redirect(url_for('booking.details', booking_id=service_item.booking_id))
        
        # Check if a confirmation document already exists
        document = Document.query.filter_by(
            service_item_id=service_item.id,
            document_type='CONFIRMATION'
        ).first()
        
        if document:
            # Update existing document - don't overwrite notes yet, just update the doc number
            document.document_number = confirmation_reference
            print(f"Updating existing confirmation document: {document.id}")
            # Sync confirmation reference to booking reference_number
            if confirmation_reference:
                service_item.booking.reference_number = confirmation_reference
        else:
            # Create new document - notes will be set later with the JSON data
            document = Document(
                service_item_id=service_item.id,
                document_type='CONFIRMATION',
                document_number=confirmation_reference,
                notes=""  # Will be set below with service-specific data
            )
            print(f"Creating new confirmation document for service item: {service_item.id}")
            # Sync confirmation reference to booking reference_number
            if confirmation_reference:
                service_item.booking.reference_number = confirmation_reference
        
        # Store the service-specific details as JSON in the notes field
        import json
        
        # Process cost tracking data (common for all service types)
        cost_amount_str = request.form.get('cost_amount', '')
        cost_currency = request.form.get('cost_currency', 'USD')
        payment_due_date = request.form.get('payment_due_date', '')
        is_paid = 'is_paid' in request.form
        
        # Convert cost amount to float, but keep None for empty values (package pricing)
        cost_amount = None
        if cost_amount_str and cost_amount_str.strip():
            try:
                cost_amount = float(cost_amount_str)
            except ValueError:
                cost_amount = None
        
        # Process selling price data (customer charge)
        selling_amount_str = request.form.get('selling_amount', '')
        selling_currency = request.form.get('selling_currency', 'USD')
        
        print(f"🔍 RAW SELLING AMOUNT FROM FORM: '{selling_amount_str}' (type: {type(selling_amount_str)})", file=sys.stderr)
        
        # Convert selling amount to float
        selling_amount = None
        if selling_amount_str and selling_amount_str.strip():
            try:
                selling_amount = float(selling_amount_str)
                print(f"✅ CONVERTED SELLING AMOUNT TO FLOAT: {selling_amount}", file=sys.stderr)
            except ValueError:
                print(f"❌ FAILED TO CONVERT SELLING AMOUNT: {selling_amount_str}", file=sys.stderr)
                selling_amount = None
        else:
            print(f"⚠️ SELLING AMOUNT IS EMPTY OR WHITESPACE", file=sys.stderr)
        
        print(f"Cost tracking data: amount={cost_amount}, currency={cost_currency}, due_date={payment_due_date}, is_paid={is_paid}", file=sys.stderr)
        print(f"💰 FINAL SELLING AMOUNT: {selling_amount} {selling_currency}", file=sys.stderr)
        
        if service_item.service_type == 'FLIGHT':
            # Handle multi-segment flight confirmation
            flight_type = request.form.get('flight_type', 'one_way')
            print(f"Processing flight confirmation with type: {flight_type}", file=sys.stderr)
            
            # Collect flight segments
            segments = []
            segment_index = 0
            
            # Process all segments from the form - check multiple fields to detect segment existence
            # This ensures we don't miss segments that have some fields but not others
            def segment_exists(idx):
                fields_to_check = [
                    f'segments[{idx}][airline]',
                    f'segments[{idx}][departure_airport]',
                    f'segments[{idx}][arrival_airport]',
                    f'segments[{idx}][flight_date]',
                    f'segments[{idx}][flight_number]'
                ]
                return any(field in request.form for field in fields_to_check)
            
            while segment_exists(segment_index):
                # Get segment-specific passenger names, types, and ticket numbers
                segment_passenger_names = request.form.getlist(f'segments[{segment_index}][passenger_names][]')
                segment_passenger_types = request.form.getlist(f'segments[{segment_index}][passenger_types][]')
                segment_ticket_numbers = request.form.getlist(f'segments[{segment_index}][ticket_numbers][]')
                
                segment_data = {
                    'airline': request.form.get(f'segments[{segment_index}][airline]', ''),
                    'flight_number': request.form.get(f'segments[{segment_index}][flight_number]', ''),
                    'departure_airport': request.form.get(f'segments[{segment_index}][departure_airport]', ''),
                    'arrival_airport': request.form.get(f'segments[{segment_index}][arrival_airport]', ''),
                    'departure_terminal': request.form.get(f'segments[{segment_index}][departure_terminal]', ''),
                    'arrival_terminal': request.form.get(f'segments[{segment_index}][arrival_terminal]', ''),
                    'flight_date': request.form.get(f'segments[{segment_index}][flight_date]', ''),
                    'departure_time': request.form.get(f'segments[{segment_index}][departure_time]', ''),
                    'arrival_time': request.form.get(f'segments[{segment_index}][arrival_time]', ''),
                    'duration': request.form.get(f'segments[{segment_index}][duration]', ''),
                    'connection_type': request.form.get(f'segments[{segment_index}][connection_type]', ''),
                    'aircraft_type': request.form.get(f'segments[{segment_index}][aircraft_type]', ''),
                    'baggage_allowance': request.form.get(f'segments[{segment_index}][baggage_allowance]', ''),
                    'pnr': request.form.get(f'segments[{segment_index}][pnr]', ''),
                    'selling_price': request.form.get(f'segments[{segment_index}][selling_price]', ''),
                    'cost_price': request.form.get(f'segments[{segment_index}][cost_price]', ''),
                    'passenger_names': segment_passenger_names,
                    'passenger_types': segment_passenger_types,
                    'ticket_numbers': segment_ticket_numbers,
                }
                
                # Add segment if it has essential data (route, flight info, or date)
                has_route = segment_data['departure_airport'] or segment_data['arrival_airport']
                has_flight = segment_data['airline'] or segment_data['flight_number']
                has_date = bool(segment_data['flight_date'])
                if has_route or has_flight or has_date:
                    segments.append(segment_data)
                    print(f"Added segment {segment_index + 1}: {segment_data['departure_airport']}-{segment_data['arrival_airport']} ({segment_data.get('airline', '')} {segment_data.get('flight_number', '')}) with {len(segment_passenger_names)} passengers", file=sys.stderr)
                
                segment_index += 1
            
            # If no segments data found, fall back to old single-flight format for backward compatibility
            if not segments:
                segments = [{
                    'airline': request.form.get('airline', ''),
                    'flight_number': request.form.get('flight_number', ''),
                    'departure_airport': request.form.get('departure_airport', ''),
                    'arrival_airport': request.form.get('arrival_airport', ''),
                    'flight_date': request.form.get('flight_date', ''),
                    'departure_time': request.form.get('flight_time', ''),  # Old field name
                    'arrival_time': request.form.get('arrival_time', ''),
                    'duration': request.form.get('duration', ''),
                    'connection_type': request.form.get('connection_type', ''),
                    'aircraft_type': request.form.get('aircraft_type', ''),
                }]
                print("Using legacy single-flight format for backward compatibility", file=sys.stderr)
            
            flight_details = {
                'flight_type': flight_type,
                'segments': segments,
                'travel_class': request.form.get('travel_class', ''),
                'terminal': request.form.get('terminal', ''),
                'baggage_allowance': request.form.get('baggage_allowance', ''),
                'seat_assignment': request.form.get('seat_assignment', ''),
                'ticket_number': request.form.get('ticket_number', ''),
                'pnr': request.form.get('pnr', ''),
                'supplier': supplier_code,
                'supplier_id': supplier_object.id if supplier_object else None,
                'supplier_name': supplier_object.name if supplier_object else 'Unknown Supplier',
                'passenger_count': {
                    'adults': request.form.get('adults', 1),
                    'children': request.form.get('children', 0),
                    'infants': request.form.get('infants', 0)
                },
                # Selling price (customer charge)
                'selling_amount': selling_amount,
                'selling_currency': selling_currency,
                # Add cost tracking fields
                'cost_amount': cost_amount,
                'cost_currency': cost_currency,
                'payment_due_date': payment_due_date,
                'is_paid': is_paid,
                'notes': form_notes,
                # Legacy fields for backward compatibility with existing voucher templates
                'airline': segments[0]['airline'] if segments else '',
                'flight_number': segments[0]['flight_number'] if segments else '',
                'departure_airport': segments[0]['departure_airport'] if segments else '',
                'arrival_airport': segments[0]['arrival_airport'] if segments else '',
                'flight_date': segments[0]['flight_date'] if segments else '',
                'flight_time': segments[0]['departure_time'] if segments else '',
                'arrival_time': segments[0]['arrival_time'] if segments else '',
                'duration': segments[0]['duration'] if segments else '',
                'connection_type': segments[0]['connection_type'] if segments else '',
                'aircraft_type': segments[0]['aircraft_type'] if segments else '',
            }
            
            # Get global passenger names, types, and ticket numbers (for backward compatibility)
            global_passenger_names = request.form.getlist('passenger_names[]')
            global_passenger_types = request.form.getlist('passenger_types[]')
            global_ticket_numbers = request.form.getlist('ticket_numbers[]')
            
            # If global passengers provided but no segment-specific passengers, assign globally to all segments
            if global_passenger_names and not any(seg.get('passenger_names') for seg in segments):
                print("Assigning global passengers to all segments for backward compatibility", file=sys.stderr)
                # Ensure we have passenger types for all passengers (default to Adult if missing)
                if len(global_passenger_types) < len(global_passenger_names):
                    global_passenger_types.extend(['Adult'] * (len(global_passenger_names) - len(global_passenger_types)))
                
                for segment in segments:
                    if isinstance(segment, dict):
                        segment['passenger_names'] = global_passenger_names
                        segment['passenger_types'] = global_passenger_types
                        segment['ticket_numbers'] = global_ticket_numbers
                
                flight_details['passenger_names'] = global_passenger_names
                flight_details['passenger_types'] = global_passenger_types
                flight_details['ticket_numbers'] = global_ticket_numbers
            else:
                # Collect all unique passengers from all segments for global list
                all_passengers = set()
                all_passenger_types = []
                all_tickets = []
                
                for segment in segments:
                    seg_passengers = segment.get('passenger_names', [])
                    seg_types = segment.get('passenger_types', [])
                    seg_tickets = segment.get('ticket_numbers', [])
                    
                    # Ensure passenger types array matches passenger names length
                    if len(seg_types) < len(seg_passengers):
                        additional_types = ['Adult'] * (len(seg_passengers) - len(seg_types))
                        seg_types.extend(additional_types)
                        segment['passenger_types'] = seg_types
                    
                    for i, passenger in enumerate(seg_passengers):
                        if passenger and passenger not in all_passengers:
                            all_passengers.add(passenger)
                            # Add corresponding passenger type (default to Adult if not provided)
                            passenger_type = seg_types[i] if i < len(seg_types) else 'Adult'
                            all_passenger_types.append(passenger_type)
                    
                    for ticket in seg_tickets:
                        if ticket and ticket not in all_tickets:
                            all_tickets.append(ticket)
                
                flight_details['passenger_names'] = list(all_passengers)
                flight_details['passenger_types'] = all_passenger_types
                flight_details['ticket_numbers'] = all_tickets
                print(f"Collected {len(all_passengers)} unique passengers from all segments", file=sys.stderr)
            
            print(f"Final flight details with {len(segments)} segments prepared for saving", file=sys.stderr)
            print(f"Flight details JSON length: {len(json.dumps(flight_details))}", file=sys.stderr)
            
            # Update service item description with detailed flight info
            # Build airline list from all segments
            airlines = []
            routes = []
            for seg in segments:
                airline = seg.get('airline', '')
                if airline and airline not in airlines:
                    airlines.append(airline)
                
                # Build route from segments
                dep = seg.get('departure_code', seg.get('departure_airport', ''))
                arr = seg.get('arrival_code', seg.get('arrival_airport', ''))
                if dep and arr:
                    routes.append(f"{dep}-{arr}")
                elif dep:
                    routes.append(dep)
                elif arr:
                    routes.append(arr)
            
            # Format: "Airline(s) | X Passengers | Route | First Passenger"
            airline_str = "/".join(airlines) if airlines else "Flight"
            route_str = " → ".join(routes) if routes else ""
            
            passenger_names = flight_details.get('passenger_names', [])
            if passenger_names and len(passenger_names) > 0:
                num_passengers = len(passenger_names)
                first_passenger = passenger_names[0]
                
                if route_str:
                    service_item.description = f"{airline_str} | {num_passengers} PAX | {route_str} | {first_passenger}"
                else:
                    service_item.description = f"{airline_str} | {num_passengers} PAX | {first_passenger}"
                    
                # Update booking lead guest if not already set
                if not service_item.booking.lead_guest_first_name:
                    # Split first passenger name into first/last
                    name_parts = first_passenger.strip().split(' ', 1)
                    service_item.booking.lead_guest_first_name = name_parts[0]
                    if len(name_parts) > 1:
                        service_item.booking.lead_guest_last_name = name_parts[1]
                    print(f"Updated booking lead guest: {first_passenger}", file=sys.stderr)
            elif route_str:
                # No passengers but we have route info
                service_item.description = f"{airline_str} | {route_str}"
            elif airline_str != "Flight":
                # At least we have airline info
                service_item.description = f"{airline_str}"
            
            if service_item.description != "To be confirmed":
                print(f"Updated flight service description: {service_item.description}", file=sys.stderr)
            
            # Update service item amount with selling price if provided
            if selling_amount is not None:
                service_item.amount = selling_amount
                print(f"Updated service item amount to: {selling_amount}", file=sys.stderr)
                
                # CRITICAL: Recalculate booking total_amount after updating service item
                booking = service_item.booking
                booking.total_amount = sum(item.amount for item in booking.service_items)
                print(f"🔄 Recalculated booking total_amount: {booking.total_amount}", file=sys.stderr)
            
            # Save the flight details to the document
            document.notes = json.dumps(flight_details)
            
            # Update service_item.start_date and booking.accounting_date from the first segment's flight_date
            first_flight_date = segments[0].get('flight_date', '') if segments else ''
            if first_flight_date:
                try:
                    from datetime import datetime as _dt
                    parsed_date = _dt.strptime(first_flight_date, '%Y-%m-%d').date()
                    service_item.start_date = parsed_date
                    service_item.booking.accounting_date = parsed_date
                    print(f"Updated service_item.start_date and booking.accounting_date to: {parsed_date}", file=sys.stderr)
                except ValueError:
                    print(f"Could not parse flight_date: {first_flight_date}", file=sys.stderr)
            
            # Verify the document has the data before saving
            print(f"Document notes set - first 200 chars: {document.notes[:200]}", file=sys.stderr)
        
        elif service_item.service_type == 'HOTEL':
            import sys
            print("Processing HOTEL confirmation form submission", file=sys.stderr)
            
            # Debug: log all form keys to see what's being submitted
            print(f"🏨 HOTEL FORM KEYS: {list(request.form.keys())}", file=sys.stderr)
            room_related_keys = [k for k in request.form.keys() if 'room' in k.lower()]
            print(f"🏨 ROOM-RELATED KEYS: {room_related_keys}", file=sys.stderr)
            
            # Get lead guest name from form field (new field)
            lead_guest_name = request.form.get('lead_guest_name', '').strip() or None
            
            # Process room array structure - handle both naming conventions
            rooms_data = []
            room_index = 0
            
            # Check for AI scan format (category, lead_guest) or manual format (room_type, lead_passenger)
            while (f'rooms[{room_index}][room_type]' in request.form or 
                   f'rooms[{room_index}][category]' in request.form):
                
                # Handle both field naming conventions
                room_type = (request.form.get(f'rooms[{room_index}][room_type]', '') or 
                           request.form.get(f'rooms[{room_index}][category]', ''))
                
                lead_passenger = (request.form.get(f'rooms[{room_index}][lead_passenger]', '') or 
                                request.form.get(f'rooms[{room_index}][lead_guest]', ''))
                
                # If no lead guest name from form field, use first room's lead passenger
                if room_index == 0 and lead_passenger and not lead_guest_name:
                    lead_guest_name = lead_passenger
                
                board_basis = request.form.get(f'rooms[{room_index}][board_basis]', 'Room Only')
                
                num_children = int(request.form.get(f'rooms[{room_index}][children]', '0') or 0)
                
                room_data = {
                    'room_type': room_type,
                    'board_basis': board_basis,
                    'adults': int(request.form.get(f'rooms[{room_index}][adults]', '2') or 2),
                    'children': num_children,
                    'lead_passenger': lead_passenger,
                    'guest_name': request.form.get(f'rooms[{room_index}][guest_name]', '') or lead_passenger,
                    'category': request.form.get(f'rooms[{room_index}][category]', room_type),
                    # Add additional AI scan fields if present
                    'infants': int(request.form.get(f'rooms[{room_index}][infants]', '0') or 0),
                    'extra_beds': int(request.form.get(f'rooms[{room_index}][extra_beds]', '0') or 0),
                    'hotel_option': request.form.get(f'rooms[{room_index}][hotel_option]', ''),
                    'dietary': request.form.get(f'rooms[{room_index}][dietary]', ''),
                    'checkin': request.form.get(f'rooms[{room_index}][checkin]', ''),
                    'checkout': request.form.get(f'rooms[{room_index}][checkout]', '')
                }
                
                # Add children details (names and ages)
                for child_idx in range(num_children):
                    child_name = request.form.get(f'rooms[{room_index}][child_{child_idx}_name]', '')
                    child_age = request.form.get(f'rooms[{room_index}][child_{child_idx}_age]', '')
                    room_data[f'child_{child_idx}_name'] = child_name
                    room_data[f'child_{child_idx}_age'] = child_age
                
                rooms_data.append(room_data)
                room_index += 1
            
            print(f"Extracted {len(rooms_data)} rooms from form: {rooms_data}", file=sys.stderr)
            
            # Update service item description with detailed hotel info
            hotel_name = request.form.get('hotel_name', '')
            from_date_str = request.form.get('from_date', '')
            to_date_str = request.form.get('to_date', '')
            
            # Calculate number of nights and update service item dates
            nights = 0
            date_range_str = ""
            if from_date_str and to_date_str:
                try:
                    from datetime import datetime
                    from_date = datetime.strptime(from_date_str, '%Y-%m-%d')
                    to_date = datetime.strptime(to_date_str, '%Y-%m-%d')
                    nights = (to_date - from_date).days
                    date_range_str = f"{from_date.strftime('%d-%b')} - {to_date.strftime('%d-%b')}"
                    # Update service item dates for invoice display
                    service_item.start_date = from_date.date()
                    service_item.end_date = to_date.date()
                    print(f"Updated service item dates: {service_item.start_date} - {service_item.end_date}", file=sys.stderr)
                except:
                    date_range_str = f"{from_date_str} - {to_date_str}"
            
            # Format: "Hotel Name | Check-in - Checkout | Lead Guest | X Nights"
            if hotel_name:
                description_parts = [hotel_name]
                if date_range_str:
                    description_parts.append(date_range_str)
                if lead_guest_name:
                    description_parts.append(lead_guest_name)
                if nights > 0:
                    description_parts.append(f"{nights}N")
                
                service_item.description = " | ".join(description_parts)
                print(f"Updated service description: {service_item.description}", file=sys.stderr)
            
            # Update Booking's lead guest fields if not already set (for display in tables)
            booking = service_item.booking
            if lead_guest_name and not booking.lead_guest_first_name:
                # Split the name into first and last name
                name_parts = lead_guest_name.strip().split(' ', 1)
                booking.lead_guest_first_name = name_parts[0]
                if len(name_parts) > 1:
                    booking.lead_guest_last_name = name_parts[1]
                print(f"Updated booking lead guest: {booking.lead_guest_name}", file=sys.stderr)
            
            # Update service item amount with selling price if provided
            if selling_amount is not None:
                service_item.amount = selling_amount
                print(f"Updated service item amount to: {selling_amount}", file=sys.stderr)
                
                # CRITICAL: Recalculate booking total_amount after updating service item
                booking = service_item.booking
                booking.total_amount = sum(item.amount for item in booking.service_items)
                print(f"🔄 Recalculated booking total_amount: {booking.total_amount}", file=sys.stderr)
            
            hotel_details = {
                'hotel_name': request.form.get('hotel_name', ''),
                'hotel_address': request.form.get('hotel_address', ''),
                'hotel_phone': request.form.get('hotel_phone', ''),
                'lead_guest_name': lead_guest_name or '',
                'from_date': request.form.get('from_date', ''),
                'to_date': request.form.get('to_date', ''),
                'meal_plan': request.form.get('meal_plan', ''),
                'status': request.form.get('status', ''),
                'cost': request.form.get('cost', ''),
                'currency': request.form.get('currency', 'USD'),
                'supplier': supplier_code,
                'supplier_id': supplier_object.id if supplier_object else None,
                'supplier_name': supplier_object.name if supplier_object else 'Unknown Supplier',
                'confirmation_reference': confirmation_reference,
                'special_notes': request.form.get('special_notes', ''),
                'rooms': rooms_data,  # Use new room array structure
                # Room configuration fields
                'room_category': request.form.get('room_category', 'Double'),
                'room_type': request.form.get('room_type', ''),
                'num_adults': int(request.form.get('num_adults', 2) or 2),
                'num_children': int(request.form.get('num_children', 0) or 0),
                'num_rooms': int(request.form.get('num_rooms', 1) or 1),
                # Selling price (customer charge)
                'selling_amount': selling_amount,
                'selling_currency': selling_currency,
                # Add cost tracking fields
                'cost_amount': cost_amount,
                'cost_currency': cost_currency,
                'payment_due_date': payment_due_date,
                'is_paid': is_paid,
                'notes': form_notes
            }
            
            print(f"Hotel details to save: {hotel_details}", file=sys.stderr)
            document.notes = json.dumps(hotel_details)
            
        elif service_item.service_type == 'TRANSPORT':
            # Update service item amount with selling price if provided
            if selling_amount is not None:
                service_item.amount = selling_amount
                print(f"Updated service item amount to: {selling_amount}", file=sys.stderr)
                
                # CRITICAL: Recalculate booking total_amount after updating service item
                booking = service_item.booking
                booking.total_amount = sum(item.amount for item in booking.service_items)
                print(f"🔄 Recalculated booking total_amount: {booking.total_amount}", file=sys.stderr)
            
            # Update service description with passenger name and route information
            passenger_name = request.form.get('passenger_name', '')
            pickup_location = request.form.get('pickup_location', '')
            dropoff_location = request.form.get('dropoff_location', '')
            
            if passenger_name and pickup_location and dropoff_location:
                service_item.description = f"{pickup_location} - {dropoff_location} - {passenger_name}"
            elif passenger_name and pickup_location:
                service_item.description = f"Transport from {pickup_location} - {passenger_name}"
            elif passenger_name and dropoff_location:
                service_item.description = f"Transport to {dropoff_location} - {passenger_name}"
            elif pickup_location and dropoff_location:
                service_item.description = f"{pickup_location} - {dropoff_location}"
            elif pickup_location:
                service_item.description = f"Transport from {pickup_location}"
            elif dropoff_location:
                service_item.description = f"Transport to {dropoff_location}"
            
            transport_details = {
                'vehicle_type': request.form.get('vehicle_type', ''),
                'passenger_name': passenger_name,
                'pickup_location': pickup_location,
                'dropoff_location': dropoff_location,
                'pickup_date': request.form.get('pickup_date', ''),
                'pickup_time': request.form.get('pickup_time', ''),
                'driver_name': request.form.get('driver_name', ''),
                'driver_contact': request.form.get('driver_contact', ''),
                'supplier': supplier_code,
                'supplier_id': supplier_object.id if supplier_object else None,
                'supplier_name': supplier_object.name if supplier_object else 'Unknown Supplier',
                'special_requests': request.form.get('special_requests', ''),
                # Selling price (customer charge)
                'selling_amount': selling_amount,
                'selling_currency': selling_currency,
                # Add cost tracking fields
                'cost_amount': cost_amount,
                'cost_currency': cost_currency,
                'payment_due_date': payment_due_date,
                'is_paid': is_paid,
                'notes': form_notes
            }
            
            document.notes = json.dumps(transport_details)
            
        elif service_item.service_type == 'BUS':
            # Update service item amount with selling price if provided
            if selling_amount is not None:
                service_item.amount = selling_amount
                print(f"Updated service item amount to: {selling_amount}", file=sys.stderr)
                
                # CRITICAL: Recalculate booking total_amount after updating service item
                booking = service_item.booking
                booking.total_amount = sum(item.amount for item in booking.service_items)
                print(f"🔄 Recalculated booking total_amount: {booking.total_amount}", file=sys.stderr)
            
            # Update service description with passenger name and route information
            passenger_name = request.form.get('passenger_name', '')
            departure_city = request.form.get('departure_city', '')
            arrival_city = request.form.get('arrival_city', '')
            bus_operator = request.form.get('bus_operator', '')
            
            if passenger_name and departure_city and arrival_city:
                service_item.description = f"Bus {departure_city} - {arrival_city} - {passenger_name}"
            elif departure_city and arrival_city:
                service_item.description = f"Bus {departure_city} - {arrival_city}"
            elif departure_city:
                service_item.description = f"Bus from {departure_city}"
            elif arrival_city:
                service_item.description = f"Bus to {arrival_city}"
            
            bus_details = {
                'bus_operator': bus_operator,
                'bus_number': request.form.get('bus_number', ''),
                'passenger_name': passenger_name,
                'departure_city': departure_city,
                'arrival_city': arrival_city,
                'departure_terminal': request.form.get('departure_terminal', ''),
                'arrival_terminal': request.form.get('arrival_terminal', ''),
                'departure_date': request.form.get('departure_date', ''),
                'departure_time': request.form.get('departure_time', ''),
                'arrival_date': request.form.get('arrival_date', ''),
                'arrival_time': request.form.get('arrival_time', ''),
                'seat_number': request.form.get('seat_number', ''),
                'class_type': request.form.get('class_type', ''),
                'supplier': supplier_code,
                'supplier_id': supplier_object.id if supplier_object else None,
                'supplier_name': supplier_object.name if supplier_object else 'Unknown Supplier',
                'special_requests': request.form.get('special_requests', ''),
                # Selling price (customer charge)
                'selling_amount': selling_amount,
                'selling_currency': selling_currency,
                # Add cost tracking fields
                'cost_amount': cost_amount,
                'cost_currency': cost_currency,
                'payment_due_date': payment_due_date,
                'is_paid': is_paid,
                'notes': form_notes
            }
            
            document.notes = json.dumps(bus_details)
            
        elif service_item.service_type == 'TRAIN':
            # Update service item amount with selling price if provided
            if selling_amount is not None:
                service_item.amount = selling_amount
                print(f"Updated service item amount to: {selling_amount}", file=sys.stderr)
                
                # CRITICAL: Recalculate booking total_amount after updating service item
                booking = service_item.booking
                booking.total_amount = sum(item.amount for item in booking.service_items)
                print(f"🔄 Recalculated booking total_amount: {booking.total_amount}", file=sys.stderr)
            
            # Update service description with passenger name and route information
            passenger_name = request.form.get('passenger_name', '')
            departure_station = request.form.get('departure_station', '')
            arrival_station = request.form.get('arrival_station', '')
            departure_city = request.form.get('departure_city', '')
            arrival_city = request.form.get('arrival_city', '')
            train_operator = request.form.get('train_operator', '')
            
            if passenger_name and departure_city and arrival_city:
                service_item.description = f"Train {departure_city} - {arrival_city} - {passenger_name}"
            elif departure_city and arrival_city:
                service_item.description = f"Train {departure_city} - {arrival_city}"
            elif departure_station and arrival_station:
                service_item.description = f"Train {departure_station} - {arrival_station}"
            elif departure_city:
                service_item.description = f"Train from {departure_city}"
            elif arrival_city:
                service_item.description = f"Train to {arrival_city}"
            
            train_details = {
                'train_operator': train_operator,
                'train_number': request.form.get('train_number', ''),
                'pnr': request.form.get('pnr', ''),
                'passenger_name': passenger_name,
                'passenger_count': request.form.get('passenger_count', '1'),
                'additional_passengers': request.form.get('additional_passengers', ''),
                'departure_station': departure_station,
                'departure_city': departure_city,
                'departure_date': request.form.get('departure_date', ''),
                'departure_time': request.form.get('departure_time', ''),
                'departure_platform': request.form.get('departure_platform', ''),
                'arrival_station': arrival_station,
                'arrival_city': arrival_city,
                'arrival_date': request.form.get('arrival_date', ''),
                'arrival_time': request.form.get('arrival_time', ''),
                'duration': request.form.get('duration', ''),
                'coach_number': request.form.get('coach_number', ''),
                'seat_number': request.form.get('seat_number', ''),
                'class_type': request.form.get('class_type', ''),
                'train_class': request.form.get('class_type', ''),
                'meal_service': request.form.get('meal_service', ''),
                'luggage_allowance': request.form.get('luggage_allowance', ''),
                'supplier': supplier_code,
                'supplier_id': supplier_object.id if supplier_object else None,
                'supplier_name': supplier_object.name if supplier_object else 'Unknown Supplier',
                'special_requests': request.form.get('special_requests', ''),
                # Selling price (customer charge)
                'selling_amount': selling_amount,
                'selling_currency': selling_currency,
                # Add cost tracking fields
                'cost_amount': cost_amount,
                'cost_currency': cost_currency,
                'payment_due_date': payment_due_date,
                'is_paid': is_paid,
                'notes': form_notes
            }
            
            document.notes = json.dumps(train_details)
            
        elif service_item.service_type == 'VISA':
            import sys
            print("Processing VISA confirmation form submission", file=sys.stderr)
            print(f"Supplier from form: '{supplier_code}'", file=sys.stderr)
            
            # Update service item amount with selling price if provided
            if selling_amount is not None:
                service_item.amount = selling_amount
                print(f"Updated service item amount to: {selling_amount}", file=sys.stderr)
                
                # CRITICAL: Recalculate booking total_amount after updating service item
                booking = service_item.booking
                booking.total_amount = sum(item.amount for item in booking.service_items)
                print(f"🔄 Recalculated booking total_amount: {booking.total_amount}", file=sys.stderr)
            
            # Update service description with applicant name and destination
            applicant_name = request.form.get('applicant_name', '')
            destination_country = request.form.get('destination_country', '')
            if applicant_name and destination_country:
                service_item.description = f"VISA {destination_country} - {applicant_name}"
            elif applicant_name:
                service_item.description = f"VISA - {applicant_name}"
            elif destination_country:
                service_item.description = f"VISA {destination_country}"
            
            visa_details = {
                'applicant_name': applicant_name,
                'passport_number': request.form.get('passport_number', ''),
                'nationality': request.form.get('nationality', ''),
                'date_of_birth': request.form.get('date_of_birth', ''),
                'gender': request.form.get('gender', ''),
                'destination_country': request.form.get('destination_country', ''),
                'visa_type': request.form.get('visa_type', ''),
                'application_date': request.form.get('application_date', ''),
                'application_status': request.form.get('application_status', ''),
                'valid_from': request.form.get('valid_from', ''),
                'valid_until': request.form.get('valid_until', ''),
                'number_of_entries': request.form.get('number_of_entries', ''),
                'processing_type': request.form.get('processing_type', ''),
                'expected_completion': request.form.get('expected_completion', ''),
                'special_notes': request.form.get('special_notes', ''),
                'supplier': supplier_code,
                'supplier_id': supplier_object.id if supplier_object else None,
                'supplier_name': supplier_object.name if supplier_object else 'Unknown Supplier',
                # Selling price (customer charge)
                'selling_amount': selling_amount,
                'selling_currency': selling_currency,
                # Add cost tracking fields
                'cost_amount': cost_amount,
                'cost_currency': cost_currency,
                'payment_due_date': payment_due_date,
                'is_paid': is_paid,
                'notes': form_notes
            }
            
            # Handle visa document uploads (passport copy, ID copy, personal photo)
            upload_dir = os.path.join('static', 'uploads', 'visa_documents', str(service_item.booking_id))
            os.makedirs(upload_dir, exist_ok=True)
            
            # Process passport copy
            passport_file = request.files.get('passport_copy')
            if passport_file and passport_file.filename:
                filename = secure_filename(f"passport_{service_item.id}_{passport_file.filename}")
                file_path = os.path.join(upload_dir, filename)
                passport_file.save(file_path)
                visa_details['passport_copy_path'] = '/' + file_path
                print(f"Saved passport copy: {file_path}", file=sys.stderr)
            
            # Process ID copy
            id_file = request.files.get('id_copy')
            if id_file and id_file.filename:
                filename = secure_filename(f"id_{service_item.id}_{id_file.filename}")
                file_path = os.path.join(upload_dir, filename)
                id_file.save(file_path)
                visa_details['id_copy_path'] = '/' + file_path
                print(f"Saved ID copy: {file_path}", file=sys.stderr)
            
            # Process personal photo
            photo_file = request.files.get('personal_photo')
            if photo_file and photo_file.filename:
                filename = secure_filename(f"photo_{service_item.id}_{photo_file.filename}")
                file_path = os.path.join(upload_dir, filename)
                photo_file.save(file_path)
                visa_details['personal_photo_path'] = '/' + file_path
                print(f"Saved personal photo: {file_path}", file=sys.stderr)
            
            # Preserve existing document paths if not updating
            if document.notes:
                try:
                    existing_data = json.loads(document.notes)
                    for path_key in ['passport_copy_path', 'id_copy_path', 'personal_photo_path']:
                        if path_key not in visa_details and path_key in existing_data:
                            visa_details[path_key] = existing_data[path_key]
                except (json.JSONDecodeError, TypeError):
                    pass
            
            print(f"VISA details to save: {visa_details}", file=sys.stderr)
            document.notes = json.dumps(visa_details)
            print(f"Document notes after setting: {document.notes[:100]}...", file=sys.stderr)
            
        elif service_item.service_type == 'INSURANCE':
            # Update service item amount with selling price if provided
            if selling_amount is not None:
                service_item.amount = selling_amount
                print(f"Updated service item amount to: {selling_amount}", file=sys.stderr)
                
                # CRITICAL: Recalculate booking total_amount after updating service item
                booking = service_item.booking
                booking.total_amount = sum(item.amount for item in booking.service_items)
                print(f"🔄 Recalculated booking total_amount: {booking.total_amount}", file=sys.stderr)
            
            # Collect insured persons from form
            insured_persons = []
            index = 0
            while True:
                name = request.form.get(f'insured_name_{index}')
                if name is None:
                    break
                if name.strip():
                    insured_persons.append({
                        'name': name.strip(),
                        'dob': request.form.get(f'insured_dob_{index}', ''),
                        'passport': request.form.get(f'insured_passport_{index}', '')
                    })
                index += 1
            
            # Get primary insured name for description
            primary_insured = insured_persons[0]['name'] if insured_persons else ''
            insurance_type = request.form.get('insurance_type', '')
            destination = request.form.get('destination_countries', '')
            
            # Update service description
            if primary_insured and insurance_type:
                service_item.description = f"{insurance_type} Insurance - {primary_insured}"
                if destination:
                    service_item.description += f" ({destination})"
            elif primary_insured:
                service_item.description = f"Insurance - {primary_insured}"
            elif insurance_type:
                service_item.description = f"{insurance_type} Insurance"
            
            # Comprehensive insurance details
            insurance_details = {
                # General Information
                'policy_number': request.form.get('policy_number', ''),
                'issuing_date': request.form.get('issuing_date', ''),
                'insurance_type': insurance_type,
                
                # Destination & Coverage Period
                'destination_countries': destination,
                'country_of_residence': request.form.get('country_of_residence', ''),
                'telephone_number': request.form.get('telephone_number', ''),
                'coverage_start': request.form.get('coverage_start', ''),
                'coverage_end': request.form.get('coverage_end', ''),
                'currency': request.form.get('currency', 'USD'),
                
                # Insured Persons
                'insured_persons': insured_persons,
                'num_insured': len(insured_persons),
                
                # Coverage Benefits - Medical
                'cov_medical': 'cov_medical' in request.form,
                'cov_medical_limit': request.form.get('cov_medical_limit', ''),
                'cov_medical_excess': request.form.get('cov_medical_excess', ''),
                'cov_evacuation': 'cov_evacuation' in request.form,
                'cov_evacuation_limit': request.form.get('cov_evacuation_limit', ''),
                'cov_evacuation_excess': request.form.get('cov_evacuation_excess', ''),
                'cov_repatriation': 'cov_repatriation' in request.form,
                'cov_repatriation_limit': request.form.get('cov_repatriation_limit', ''),
                'cov_repatriation_excess': request.form.get('cov_repatriation_excess', ''),
                'cov_dental': 'cov_dental' in request.form,
                'cov_dental_limit': request.form.get('cov_dental_limit', ''),
                'cov_dental_excess': request.form.get('cov_dental_excess', ''),
                
                # Coverage Benefits - Travel
                'cov_flight_cancel': 'cov_flight_cancel' in request.form,
                'cov_flight_cancel_limit': request.form.get('cov_flight_cancel_limit', ''),
                'cov_flight_cancel_wait': request.form.get('cov_flight_cancel_wait', ''),
                'cov_trip_cancel': 'cov_trip_cancel' in request.form,
                'cov_trip_cancel_limit': request.form.get('cov_trip_cancel_limit', ''),
                'cov_trip_cancel_excess': request.form.get('cov_trip_cancel_excess', ''),
                'cov_trip_curtail': 'cov_trip_curtail' in request.form,
                'cov_trip_curtail_limit': request.form.get('cov_trip_curtail_limit', ''),
                'cov_trip_curtail_excess': request.form.get('cov_trip_curtail_excess', ''),
                
                # Coverage Benefits - Baggage
                'cov_baggage_loss': 'cov_baggage_loss' in request.form,
                'cov_baggage_loss_limit': request.form.get('cov_baggage_loss_limit', ''),
                'cov_baggage_loss_excess': request.form.get('cov_baggage_loss_excess', ''),
                'cov_baggage_delay': 'cov_baggage_delay' in request.form,
                'cov_baggage_delay_limit': request.form.get('cov_baggage_delay_limit', ''),
                'cov_baggage_delay_wait': request.form.get('cov_baggage_delay_wait', ''),
                
                # Coverage Benefits - Personal
                'cov_passport_loss': 'cov_passport_loss' in request.form,
                'cov_passport_loss_limit': request.form.get('cov_passport_loss_limit', ''),
                'cov_passport_loss_excess': request.form.get('cov_passport_loss_excess', ''),
                'cov_personal_accident': 'cov_personal_accident' in request.form,
                'cov_personal_accident_limit': request.form.get('cov_personal_accident_limit', ''),
                'cov_personal_accident_excess': request.form.get('cov_personal_accident_excess', ''),
                'cov_personal_liability': 'cov_personal_liability' in request.form,
                'cov_personal_liability_limit': request.form.get('cov_personal_liability_limit', ''),
                'cov_personal_liability_excess': request.form.get('cov_personal_liability_excess', ''),
                
                # Coverage Benefits - Additional
                'cov_winter_sports': 'cov_winter_sports' in request.form,
                'cov_winter_sports_limit': request.form.get('cov_winter_sports_limit', ''),
                'cov_winter_sports_excess': request.form.get('cov_winter_sports_excess', ''),
                'cov_mugging': 'cov_mugging' in request.form,
                'cov_mugging_limit': request.form.get('cov_mugging_limit', ''),
                'cov_mugging_excess': request.form.get('cov_mugging_excess', ''),
                
                # Provider Information
                'underwriter': request.form.get('underwriter', ''),
                'assistance_provider': request.form.get('assistance_provider', ''),
                'confirmation_code': request.form.get('confirmation_code', ''),
                'emergency_phone': request.form.get('emergency_phone', ''),
                'emergency_email': request.form.get('emergency_email', ''),
                
                # Notes & Exclusions
                'policy_notes': request.form.get('policy_notes', ''),
                'exclusions': request.form.get('exclusions', ''),
                'non_refundable': 'non_refundable' in request.form,
                'preexisting_excluded': 'preexisting_excluded' in request.form,
                
                # Supplier & Financials
                'supplier': supplier_code,
                'supplier_id': supplier_object.id if supplier_object else None,
                'supplier_name': supplier_object.name if supplier_object else 'Unknown Supplier',
                'selling_amount': selling_amount,
                'selling_currency': selling_currency,
                'cost_amount': cost_amount,
                'cost_currency': cost_currency,
                'payment_due_date': payment_due_date,
                'is_paid': is_paid,
                'notes': form_notes
            }
            
            document.notes = json.dumps(insurance_details)
        
        elif service_item.service_type == 'SPORTS_TICKET':
            # Update service item amount with selling price if provided
            if selling_amount is not None:
                service_item.amount = selling_amount
                print(f"Updated service item amount to: {selling_amount}", file=sys.stderr)
                
                # CRITICAL: Recalculate booking total_amount after updating service item
                booking = service_item.booking
                booking.total_amount = sum(item.amount for item in booking.service_items)
                print(f"🔄 Recalculated booking total_amount: {booking.total_amount}", file=sys.stderr)
            
            # Update service description with event name and venue
            event_name = request.form.get('event_name', '')
            venue_name = request.form.get('venue_name', '')
            teams = request.form.get('teams', '')
            if event_name:
                if teams:
                    service_item.description = f"{event_name} - {teams}"
                elif venue_name:
                    service_item.description = f"{event_name} @ {venue_name}"
                else:
                    service_item.description = event_name
            
            # Collect additional attendees if provided
            additional_attendees = request.form.getlist('additional_attendees[]')
            additional_attendees = [a for a in additional_attendees if a.strip()]  # Filter empty ones
            
            sports_ticket_details = {
                'event_type': request.form.get('event_type', ''),
                'event_name': event_name,
                'teams': teams,
                'event_date': request.form.get('event_date', ''),
                'event_time': request.form.get('event_time', ''),
                'booking_number': request.form.get('booking_number', ''),
                'venue_name': venue_name,
                'venue_location': request.form.get('venue_location', ''),
                'section': request.form.get('section', ''),
                'row': request.form.get('row', ''),
                'seats': request.form.get('seats', ''),
                'ticket_category': request.form.get('ticket_category', ''),
                'num_tickets': request.form.get('num_tickets', '1'),
                'primary_attendee': request.form.get('primary_attendee', ''),
                'additional_attendees': additional_attendees,
                'delivery_method': request.form.get('delivery_method', 'E-Ticket'),
                'gate': request.form.get('gate', ''),
                'special_instructions': request.form.get('special_instructions', ''),
                # Included services checkboxes
                'includes_parking': 'includes_parking' in request.form,
                'includes_lounge': 'includes_lounge' in request.form,
                'includes_food': 'includes_food' in request.form,
                'includes_merchandise': 'includes_merchandise' in request.form,
                'includes_transport': 'includes_transport' in request.form,
                'includes_meet_greet': 'includes_meet_greet' in request.form,
                # Supplier info
                'supplier': supplier_code,
                'supplier_id': supplier_object.id if supplier_object else None,
                'supplier_name': supplier_object.name if supplier_object else 'Unknown Supplier',
                # Selling price (customer charge)
                'selling_amount': selling_amount,
                'selling_currency': selling_currency,
                # Cost tracking fields
                'cost_amount': cost_amount,
                'cost_currency': cost_currency,
                'payment_due_date': payment_due_date,
                'is_paid': is_paid,
                'notes': form_notes
            }
            
            document.notes = json.dumps(sports_ticket_details)
            print(f"Saved sports ticket details to document: {len(document.notes)} chars", file=sys.stderr)
        
        else:
            # Handle generic services (TRAIN, CAR_RENTAL, CRUISE, TOUR, OTHER)
            import sys
            print(f"Processing generic service confirmation for {service_item.service_type}", file=sys.stderr)
            
            service_name = request.form.get('service_name', '')
            location = request.form.get('location', '')
            people_count = request.form.get('people_count', '1')
            start_date = request.form.get('start_date', '')
            end_date = request.form.get('end_date', '')
            provider_contact = request.form.get('provider_contact', '')
            cancellation_policy = request.form.get('cancellation_policy', '')
            service_details = request.form.get('service_details', '')
            
            # Update service item description with meaningful info
            description_parts = []
            if service_name and service_name != f'{service_item.service_type.title()} - To be confirmed':
                description_parts.append(service_name)
            else:
                description_parts.append(service_item.service_type.title())
            
            if location:
                description_parts.append(location)
            
            if people_count and people_count != '1':
                description_parts.append(f"{people_count} pax")
            
            service_item.description = " | ".join(description_parts)
            print(f"Updated generic service description: {service_item.description}", file=sys.stderr)
            
            # Build generic service details dictionary
            generic_details = {
                'service_type': service_item.service_type,
                'service_name': service_name,
                'location': location,
                'people_count': people_count,
                'start_date': start_date,
                'end_date': end_date,
                'provider_contact': provider_contact,
                'cancellation_policy': cancellation_policy,
                'service_details': service_details,
                'confirmation_reference': confirmation_reference,
                'supplier': supplier_code,
                'supplier_id': supplier_object.id if supplier_object else None,
                'supplier_name': supplier_object.name if supplier_object else 'Unknown Supplier',
                # Selling price (customer charge)
                'selling_amount': selling_amount,
                'selling_currency': selling_currency,
                # Cost tracking fields
                'cost_amount': cost_amount,
                'cost_currency': cost_currency,
                'payment_due_date': payment_due_date,
                'is_paid': is_paid,
                'notes': form_notes
            }
            
            document.notes = json.dumps(generic_details)
            print(f"Saved generic details to document: {len(document.notes)} chars", file=sys.stderr)
            
            # Update service item amount with selling price if provided
            if selling_amount is not None:
                service_item.amount = selling_amount
                print(f"Updated service item amount to: {selling_amount}", file=sys.stderr)
                
                # Recalculate booking total
                booking = service_item.booking
                booking.total_amount = sum(item.amount for item in booking.service_items)
                print(f"🔄 Recalculated booking total_amount: {booking.total_amount}", file=sys.stderr)
        
        # Save changes
        import sys
        print(f"About to save document with notes: {document.notes[:100]}...", file=sys.stderr)
        print(f"Selling price: {selling_amount} {selling_currency}, Cost: {cost_amount} {cost_currency}", file=sys.stderr)
        
        try:
            db.session.add(document)
            db.session.commit()
            print(f"Document successfully saved to database", file=sys.stderr)
            
            # Verify the document was saved by retrieving it again
            saved_doc = Document.query.get(document.id)
            print(f"Document after commit - ID: {saved_doc.id}, Notes length: {len(saved_doc.notes) if saved_doc.notes else 0}", file=sys.stderr)
        except Exception as e:
            print(f"ERROR: Failed to save document: {e}", file=sys.stderr)
            db.session.rollback()
            flash(f'Failed to save confirmation: {e}', 'danger')
            return redirect(url_for('booking.confirm_service', item_id=item_id))
        
        # Only mark as CONFIRMED if action is 'confirm' or 'save_and_invoice', not for 'save_request'
        if action == 'confirm' or action == 'save_and_invoice':
            print(f"🔄 CONFIRMING: Marking service item {service_item.id} as CONFIRMED (was {service_item.status})", file=sys.stderr)
            service_item.status = STATUS_CONFIRMED
        else:
            print(f"📝 SAVING: Keeping service item {service_item.id} in current status: {service_item.status} (action was: {action})", file=sys.stderr)
        
        try:
            db.session.commit()
            print(f"Service item status successfully updated", file=sys.stderr)
        except Exception as e:
            print(f"ERROR: Failed to update service item status: {e}", file=sys.stderr)
            db.session.rollback()
            flash(f'Failed to update service status: {e}', 'danger')
            return redirect(url_for('booking.confirm_service', item_id=item_id))
        
        # CRITICAL: Create or update ServiceConfirmation record for B2B invoicing
        # This ensures the invoice can display supplier booking ID and amounts correctly
        try:
            from app.models.service import ServiceConfirmation
            from app.models.supplier import Supplier
            
            # Parse the document notes to get confirmation data
            confirmation_data = json.loads(document.notes)
            
            # Get or create ServiceConfirmation for this service item
            service_confirmation = ServiceConfirmation.query.filter_by(service_item_id=service_item.id).first()
            
            # Determine supplier_id
            conf_supplier_id = None
            if 'supplier_id' in confirmation_data and confirmation_data['supplier_id']:
                conf_supplier_id = int(confirmation_data['supplier_id'])
            else:
                # Try to find supplier by name
                supplier_name = confirmation_data.get('supplier', 'Direct')
                if supplier_name and supplier_name != 'Direct':
                    supplier = Supplier.query.filter_by(name=supplier_name).first()
                    if supplier:
                        conf_supplier_id = supplier.id
            
            # Get confirmation reference (supplier booking ID)
            conf_reference = confirmation_data.get('confirmation_reference', 
                           confirmation_data.get('confirmation_number',
                           confirmation_data.get('booking_reference', 
                           document.document_number or '')))
            
            # Get selling amount - use what we already have from form processing
            conf_selling_amount = selling_amount if selling_amount is not None else service_item.amount
            conf_selling_currency = selling_currency or 'USD'
            
            # Get cost amount
            conf_cost_amount = cost_amount if cost_amount is not None else 0
            conf_cost_currency = cost_currency or 'USD'
            
            # Get payment due date
            conf_payment_due_date = None
            if payment_due_date:
                try:
                    from datetime import datetime
                    conf_payment_due_date = datetime.strptime(payment_due_date, '%Y-%m-%d').date()
                except (ValueError, TypeError):
                    pass
            
            if service_confirmation:
                # Update existing confirmation — always sync supplier_id so clearing
                # the supplier actually removes this service from the old supplier's statement
                service_confirmation.supplier_id = conf_supplier_id if conf_supplier_id else None
                if conf_reference:
                    service_confirmation.confirmation_reference = conf_reference
                service_confirmation.selling_amount = conf_selling_amount
                service_confirmation.selling_currency = conf_selling_currency
                service_confirmation.cost_amount = conf_cost_amount
                service_confirmation.cost_currency = conf_cost_currency
                if conf_payment_due_date:
                    service_confirmation.payment_due_date = conf_payment_due_date
                service_confirmation.is_paid = is_paid
                service_confirmation.notes = form_notes
                print(f"✅ Updated ServiceConfirmation #{service_confirmation.id} - ref: {conf_reference}, supplier: {conf_supplier_id}, cost: {conf_cost_amount}", file=sys.stderr)

                # Sync SupplierPrepaymentLine: delete old unlinked lines, create fresh one
                from app.models.supplier import SupplierPrepaymentLine as SPL, Supplier as Sup
                old_spl = SPL.query.filter_by(service_item_id=service_item.id, supplier_payment_id=None).all()
                for old in old_spl:
                    db.session.delete(old)
                db.session.flush()
                if conf_supplier_id and conf_cost_amount and conf_cost_amount > 0:
                    _sup = Sup.query.get(conf_supplier_id)
                    new_spl = SPL(
                        supplier_payment_id=None,
                        booking_id=service_item.booking_id,
                        service_item_id=service_item.id,
                        amount=conf_cost_amount,
                        supplier_name=_sup.name if _sup else "Unknown",
                        service_type=service_item.service_type,
                        payment_status='PENDING',
                        notes=f"Supplier cost for {service_item.service_type}"
                    )
                    db.session.add(new_spl)
            else:
                # Create new ServiceConfirmation only if we have a supplier
                if conf_supplier_id and conf_reference:
                    service_confirmation = ServiceConfirmation(
                        service_item_id=service_item.id,
                        supplier_id=conf_supplier_id,
                        confirmation_reference=conf_reference,
                        cost_amount=conf_cost_amount or 0,
                        cost_currency=conf_cost_currency,
                        payment_due_date=conf_payment_due_date,
                        selling_amount=conf_selling_amount,
                        selling_currency=conf_selling_currency,
                        is_paid=is_paid,
                        notes=form_notes
                    )
                    db.session.add(service_confirmation)
                    print(f"✅ Created new ServiceConfirmation for service item #{service_item.id} - ref: {conf_reference}, selling: {conf_selling_amount}", file=sys.stderr)
                else:
                    print(f"⚠️ Skipping ServiceConfirmation creation - missing supplier_id ({conf_supplier_id}) or reference ({conf_reference})", file=sys.stderr)
            
            # CRITICAL: Also update service_item.cost_price for profit calculations
            if conf_cost_amount and conf_cost_amount > 0:
                service_item.cost_price = conf_cost_amount
                print(f"✅ Updated service_item.cost_price to ${conf_cost_amount}", file=sys.stderr)
            
            db.session.commit()
            print(f"✅ ServiceConfirmation saved successfully", file=sys.stderr)
        except Exception as e:
            print(f"⚠️ Warning: Could not create/update ServiceConfirmation: {e}", file=sys.stderr)
            # Don't fail the whole operation, just log the error
            db.session.rollback()
        
        # CRITICAL: Create or update SupplierPrepaymentLine for supplier SOA tracking
        # This must happen EVERY time a service is confirmed with a supplier, regardless of payment
        if action == 'confirm' or action == 'save_and_invoice':
            try:
                from app.models.supplier import SupplierPrepaymentLine, Supplier
                
                # Parse the document notes to get confirmation data
                confirmation_data = json.loads(document.notes)
                
                # Get supplier information
                supplier_id = None
                supplier_name = None
                
                if 'supplier_id' in confirmation_data and confirmation_data['supplier_id']:
                    supplier_id = int(confirmation_data['supplier_id'])
                    supplier = Supplier.query.get(supplier_id)
                    if supplier:
                        supplier_name = supplier.name
                else:
                    # Try to find supplier by name/code
                    supplier_code = confirmation_data.get('supplier', '')
                    if supplier_code and supplier_code != 'Direct':
                        supplier = Supplier.query.filter_by(code=supplier_code).first()
                        if not supplier:
                            supplier = Supplier.query.filter_by(name=supplier_code).first()
                        if supplier:
                            supplier_id = supplier.id
                            supplier_name = supplier.name
                
                if supplier_id and supplier_name:
                    # Get cost amount - fall back to selling_amount if cost is not provided
                    line_cost_amount = 0
                    if 'cost_amount' in confirmation_data and confirmation_data['cost_amount'] is not None:
                        try:
                            line_cost_amount = float(confirmation_data['cost_amount'])
                        except (ValueError, TypeError):
                            line_cost_amount = 0
                    
                    # Fall back to selling_amount if cost_amount is 0 or not provided
                    if line_cost_amount == 0:
                        if 'selling_amount' in confirmation_data and confirmation_data['selling_amount'] is not None:
                            try:
                                line_cost_amount = float(confirmation_data['selling_amount'])
                                print(f"📝 Using selling_amount as cost fallback: ${line_cost_amount}", file=sys.stderr)
                            except (ValueError, TypeError):
                                pass
                        # Also try the service item amount
                        if line_cost_amount == 0 and service_item.amount:
                            line_cost_amount = float(service_item.amount)
                            print(f"📝 Using service item amount as cost fallback: ${line_cost_amount}", file=sys.stderr)
                    
                    # Check if prepayment line already exists for this service item
                    existing_line = SupplierPrepaymentLine.query.filter_by(
                        service_item_id=service_item.id
                    ).first()
                    
                    if existing_line:
                        # Update existing line
                        existing_line.amount = line_cost_amount
                        existing_line.supplier_name = supplier_name
                        existing_line.confirmation_reference = confirmation_data.get('confirmation_reference', document.document_number)
                        existing_line.service_type = service_item.service_type
                        print(f"✅ Updated SupplierPrepaymentLine for supplier '{supplier_name}' - amount: ${line_cost_amount}", file=sys.stderr)
                    else:
                        # Create new prepayment line (NOT linked to payment - standalone cost record)
                        prepayment_line = SupplierPrepaymentLine(
                            supplier_payment_id=None,  # No payment link - standalone supplier cost
                            booking_id=service_item.booking_id,
                            service_item_id=service_item.id,
                            amount=line_cost_amount,
                            supplier_name=supplier_name,
                            service_type=service_item.service_type,
                            confirmation_reference=confirmation_data.get('confirmation_reference', document.document_number),
                            payment_status='PENDING',
                            notes=f"Supplier cost for {service_item.service_type} - Booking #{service_item.booking_id}"
                        )
                        db.session.add(prepayment_line)
                        print(f"✅ Created SupplierPrepaymentLine for supplier '{supplier_name}' - amount: ${line_cost_amount}", file=sys.stderr)
                    
                    db.session.commit()
                else:
                    print(f"⚠️ Skipping SupplierPrepaymentLine - no valid supplier found", file=sys.stderr)
            except Exception as e:
                print(f"⚠️ Error creating/updating SupplierPrepaymentLine: {str(e)}", file=sys.stderr)
                import traceback
                traceback.print_exc()
        
        # Create a supplier payment record based on the confirmation document (only for confirmed items)
        if action == 'confirm' or action == 'save_and_invoice':
            try:
                from app.models.supplier import SupplierPayment, Supplier
                from datetime import datetime
                
                # Parse the document notes to get cost information
                confirmation_data = json.loads(document.notes)
                
                # Check if it has cost information (skip for package pricing where cost is None)
                if 'cost_amount' in confirmation_data and confirmation_data['cost_amount'] is not None and confirmation_data['cost_amount'] > 0:
                    cost_amount = float(confirmation_data['cost_amount'])
                    
                    # Get supplier information
                    supplier_id = None
                    if 'supplier_id' in confirmation_data and confirmation_data['supplier_id']:
                        supplier_id = int(confirmation_data['supplier_id'])
                    else:
                        # Try to find supplier by name
                        supplier_name = confirmation_data.get('supplier', 'Direct')
                        supplier = Supplier.query.filter_by(name=supplier_name).first()
                        if supplier:
                            supplier_id = supplier.id
                    
                    if supplier_id:
                        # Check if payment record exists for this document
                        existing_payment = SupplierPayment.query.filter_by(
                            notes=f"Payment for {service_item.service_type} confirmation document #{document.id}"
                        ).first()
                        
                        if not existing_payment:
                            # Get payment due date if available
                            payment_date = datetime.now().date()
                            due_date = payment_date
                            
                            if 'payment_due_date' in confirmation_data and confirmation_data['payment_due_date']:
                                try:
                                    due_date = datetime.strptime(confirmation_data['payment_due_date'], '%Y-%m-%d').date()
                                except ValueError:
                                    pass
                            
                            # Create payment record
                            payment = SupplierPayment(
                                supplier_id=supplier_id,
                                amount=cost_amount,
                                payment_date=payment_date,
                                due_date=due_date,
                                status='PENDING',
                                payment_reference=document.document_number,
                                payment_method='BANK_TRANSFER',
                                notes=f"Payment for {service_item.service_type} confirmation document #{document.id}"
                            )
                            
                            db.session.add(payment)
                            db.session.commit()
                            print(f"Created supplier payment of ${cost_amount} for confirmation document #{document.id}", file=sys.stderr)
                            
                            # Now create a supplier prepayment line to link the payment with the booking and service item
                            try:
                                from app.models.supplier import SupplierPrepaymentLine
                                
                                # Guard: skip if a prepayment line already exists for this service item
                                existing_pline = SupplierPrepaymentLine.query.filter_by(
                                    service_item_id=service_item.id
                                ).first()
                                if existing_pline:
                                    # Just link the existing line to this payment instead of creating a duplicate
                                    if not existing_pline.supplier_payment_id:
                                        existing_pline.supplier_payment_id = payment.id
                                        db.session.commit()
                                    print(f"Skipped duplicate SupplierPrepaymentLine for service_item {service_item.id} — already exists (id={existing_pline.id})", file=sys.stderr)
                                else:
                                    prepayment_line = SupplierPrepaymentLine(
                                        supplier_payment_id=payment.id,
                                        booking_id=service_item.booking_id,
                                        service_item_id=service_item.id,
                                        amount=cost_amount,
                                        notes=f"Auto-created for {service_item.service_type} confirmation"
                                    )
                                    if hasattr(SupplierPrepaymentLine, 'service_type'):
                                        prepayment_line.service_type = service_item.service_type
                                    if hasattr(SupplierPrepaymentLine, 'supplier_name'):
                                        prepayment_line.supplier_name = confirmation_data.get('supplier_name', 'Unknown Supplier')
                                    if hasattr(SupplierPrepaymentLine, 'confirmation_reference'):
                                        prepayment_line.confirmation_reference = confirmation_data.get('confirmation_reference', document.document_number)
                                    if hasattr(SupplierPrepaymentLine, 'payment_status'):
                                        prepayment_line.payment_status = 'PENDING'
                                    db.session.add(prepayment_line)
                                    db.session.commit()
                                    print(f"Created supplier prepayment line linking payment {payment.id} to booking {service_item.booking_id} and service {service_item.id}", file=sys.stderr)
                            except Exception as e:
                                print(f"Error creating supplier prepayment line: {str(e)}", file=sys.stderr)
            except Exception as e:
                # Log the error but don't fail the response
                print(f"Error creating supplier payment: {str(e)}", file=sys.stderr)
        
        # Set appropriate success message based on action type
        if action == 'save_request':
            flash(f'{service_item.service_type} additional details saved as request', 'success')
        elif action == 'confirm':
            flash(f'{service_item.service_type} confirmation details saved and confirmed', 'success')
        elif action == 'save_and_invoice':
            flash(f'{service_item.service_type} confirmation details saved', 'success')
            # Generate invoice and redirect to invoice page
            return redirect(url_for('booking.generate_quick_invoice', item_id=service_item.id))
        else:
            flash(f'{service_item.service_type} details saved', 'success')
        
        # Get the booking ID for subsequent operations
        booking_id = service_item.booking_id
        
        # Handle the form action
        if action == 'next':
            # Find the next service item that needs confirmation
            next_item = ServiceItem.query.filter_by(
                booking_id=booking_id,
                status=STATUS_IN_PROGRESS
            ).filter(ServiceItem.id != service_item.id).first()
            
            if next_item:
                # Redirect to the next service item confirmation
                flash('Moving to next service item for confirmation', 'info')
                return redirect(url_for('booking.confirm_service', item_id=next_item.id))
        
        # Only check for booking completion if we actually confirmed an item (not for save_request)
        if action == 'confirm':
            # Check if all items are now confirmed using the same logic as update_service_status
            booking = Booking.query.get(booking_id)
            if booking.can_complete():
                booking.status = STATUS_CONFIRMED
                db.session.commit()
                flash('All services are confirmed. Booking marked as confirmed!', 'success')
        
        # Redirect based on booking source
        booking = Booking.query.get(booking_id)
        if booking.booking_source == 'B2B':
            # For B2B bookings, redirect back to the agency detail page
            return redirect(url_for('b2b.agency_detail', agency_id=booking.customer_id, period_id=booking.billing_period_id))
        else:
            # For regular bookings, redirect to booking details
            return redirect(url_for('booking.details', booking_id=booking_id))
    
    # Get existing confirmation document if available
    import sys
    print(f"GET request for item_id: {item_id} - Loading confirmation data", file=sys.stderr)
    
    # CRITICAL: Expire all objects to ensure fresh data from database
    # This fixes the issue where stale cached data was being returned after POST
    db.session.expire_all()
    
    confirmation_doc = Document.query.filter_by(
        service_item_id=service_item.id, 
        document_type='CONFIRMATION'
    ).first()
    
    if confirmation_doc:
        print(f"Found confirmation document ID: {confirmation_doc.id}", file=sys.stderr)
        print(f"Document number: {confirmation_doc.document_number}", file=sys.stderr)
        print(f"Notes length: {len(confirmation_doc.notes) if confirmation_doc.notes else 0}", file=sys.stderr)
    else:
        print("No confirmation document found", file=sys.stderr)
    
    # Prepare data for template with default values
    import json
    
    # Set up base confirmation data
    confirmation_data = {
        'confirmation_reference': '',
        'supplier': 'Direct',
        'cost_amount': 0.00,
        'cost_currency': 'USD',
        'payment_due_date': '',
        'is_paid': False,
        'notes': ''
    }
    
    # Add service-specific default fields
    if service_item.service_type == 'FLIGHT':
        confirmation_data.update({
            'passenger_count': {
                'adults': 1,
                'children': 0,
                'infants': 0
            },
            'passenger_names': [],
            'airline': '',
            'flight_number': '',
            'departure_airport': '',
            'arrival_airport': '',
            'flight_date': service_item.start_date.strftime('%Y-%m-%d') if service_item.start_date else '',
            'flight_time': '',
            'travel_class': 'Economy',
            'terminal': '',
            'ticket_number': '',
            'pnr': ''
        })
    elif service_item.service_type == 'HOTEL':
        confirmation_data.update({
            'hotel_name': '',
            'from_date': service_item.start_date.strftime('%Y-%m-%d') if service_item.start_date else '',
            'to_date': service_item.end_date.strftime('%Y-%m-%d') if service_item.end_date else '',
            'meal_plan': 'Room Only',
            'status': 'confirmed',
            'cost': service_item.amount,
            'currency': 'USD',
            'special_notes': '',
            'rooms': {
                'single': 1,
                'double': 0,
                'twin': 0,
                'triple': 0,
                'other': ''
            }
        })
    elif service_item.service_type == 'VISA':
        confirmation_data.update({
            'applicant_name': '',
            'passport_number': '',
            'nationality': '',
            'date_of_birth': '',
            'gender': '',
            'destination_country': '',
            'visa_type': 'Tourist',
            'application_date': service_item.start_date.strftime('%Y-%m-%d') if service_item.start_date else '',
            'application_status': 'Applied',
            'valid_from': '',
            'valid_until': service_item.end_date.strftime('%Y-%m-%d') if service_item.end_date else '',
            'number_of_entries': 'Single',
            'processing_type': 'Standard',
            'expected_completion': '',
            'special_notes': ''
        })
    elif service_item.service_type == 'INSURANCE':
        confirmation_data.update({
            'policy_number': '',
            'insurance_company': '',
            'policy_type': 'Travel',
            'coverage_type': 'Comprehensive',
            'insured_name': '',
            'start_date': service_item.start_date.strftime('%Y-%m-%d') if service_item.start_date else '',
            'end_date': service_item.end_date.strftime('%Y-%m-%d') if service_item.end_date else '',
            'coverage_amount': service_item.amount,
            'currency': 'USD',
            'premium_amount': '',
            'deductible': '',
            'emergency_contact': '',
            'special_conditions': ''
        })
    
    import sys
    print(f"Default confirmation_data for {service_item.service_type}: {confirmation_data}", file=sys.stderr)
    
    if confirmation_doc:
        # If there's existing confirmation data, parse it
        try:
            if confirmation_doc.notes:
                parsed_data = json.loads(confirmation_doc.notes)
                # Debug output to see what's in the parsed data
                print(f"PARSED DATA CONTENTS: {parsed_data}", file=sys.stderr)
                
                # Handle backward compatibility for hotel room structure
                if service_item.service_type == 'HOTEL' and 'rooms' in parsed_data:
                    if isinstance(parsed_data['rooms'], dict) and 'single' in parsed_data['rooms']:
                        # Convert old format to new format
                        old_rooms = parsed_data['rooms']
                        new_rooms = []
                        
                        # Add rooms based on old counts
                        for room_type, count in [('Single Room', old_rooms.get('single', 0)),
                                               ('Double Room', old_rooms.get('double', 0)),
                                               ('Twin Room', old_rooms.get('twin', 0)),
                                               ('Triple Room', old_rooms.get('triple', 0))]:
                            for i in range(int(count)):
                                new_rooms.append({
                                    'room_type': room_type,
                                    'board_basis': parsed_data.get('meal_plan', 'Room Only'),
                                    'adults': 2 if room_type != 'Single Room' else 1,
                                    'children': 0,
                                    'lead_passenger': ''
                                })
                        
                        if old_rooms.get('other'):
                            new_rooms.append({
                                'room_type': old_rooms['other'],
                                'board_basis': parsed_data.get('meal_plan', 'Room Only'),
                                'adults': 2,
                                'children': 0,
                                'lead_passenger': ''
                            })
                        
                        # If no rooms, add default
                        if not new_rooms:
                            new_rooms.append({
                                'room_type': '',
                                'board_basis': 'Room Only',
                                'adults': 2,
                                'children': 0,
                                'lead_passenger': ''
                            })
                        
                        parsed_data['rooms'] = new_rooms
                        print(f"Converted old room format to new: {new_rooms}", file=sys.stderr)
                
                # Update our defaults with the parsed data
                confirmation_data.update(parsed_data)
                # Add confirmation reference number
                confirmation_data['confirmation_reference'] = confirmation_doc.document_number
                print(f"Parsed confirmation data: {list(confirmation_data.keys())}", file=sys.stderr)
                print(f"FINAL DATA: {confirmation_data}", file=sys.stderr)
            else:
                print("Document notes field is empty", file=sys.stderr)
        except (json.JSONDecodeError, TypeError) as e:
            # If parsing fails, we keep our defaults
            print(f"Error parsing JSON: {str(e)}", file=sys.stderr)
    
    # RETRIEVE PRESERVED FORM DATA: Check if we have temporarily preserved form data from room generation
    # This restores hotel_name, address, etc. after the page reloads from room generation
    temp_form_data = session.pop(f'temp_hotel_form_{item_id}', None)
    if temp_form_data and service_item.service_type == 'HOTEL':
        print(f"Restoring preserved hotel form data: {temp_form_data}", file=sys.stderr)
        # Update confirmation_data with preserved form data
        for key, value in temp_form_data.items():
            if value:  # Only update if we have a non-empty value
                confirmation_data[key] = value
        print(f"Updated confirmation_data with preserved form data", file=sys.stderr)
    
    # Get suppliers from database for the dropdown
    from app.models.supplier import Supplier, SupplierService
    
    # Get all suppliers as base list
    all_suppliers = Supplier.query.filter_by(is_active=True).order_by(Supplier.name).all()
    
    # Filter suppliers by their SupplierService relationships for the specific service type
    service_type_suppliers = []
    
    # Query suppliers that have services matching the service item type
    suppliers_with_service = db.session.query(Supplier).join(SupplierService).filter(
        Supplier.is_active == True,
        SupplierService.service_type == service_item.service_type
    ).order_by(Supplier.name).all()
    
    # Also include suppliers whose comma-separated supplier_type contains the matching type
    _svc_to_type_map = {
        'FLIGHT': 'AIRLINE', 'HOTEL': 'HOTEL', 'TRANSPORT': 'TRANSPORT',
        'BUS': 'BUS', 'VISA': 'VISA', 'INSURANCE': 'INSURANCE',
        'SPORTS_TICKET': 'SPORTS_TICKET', 'TRAIN': 'TRAIN',
        'CAR_RENTAL': 'CAR_RENTAL', 'CRUISE': 'CRUISE', 'TOUR': 'TOUR_OPERATOR',
    }
    _target_type = _svc_to_type_map.get(service_item.service_type, '')
    def _has_type(s, t):
        return t and t in [x.strip() for x in (s.supplier_type or '').split(',')]
    legacy_suppliers = [s for s in all_suppliers if _has_type(s, _target_type)]
    
    # Combine both lists and remove duplicates
    combined_suppliers = suppliers_with_service + legacy_suppliers
    seen_ids = set()
    service_type_suppliers = []
    for supplier in combined_suppliers:
        if supplier.id not in seen_ids:
            service_type_suppliers.append(supplier)
            seen_ids.add(supplier.id)
    
    # If no specific suppliers found, show all suppliers
    if not service_type_suppliers:
        service_type_suppliers = all_suppliers
    
    # Show the appropriate confirmation form based on service type
    if service_item.service_type == 'FLIGHT':
        template = 'booking/confirm_flight.html'
    elif service_item.service_type == 'HOTEL':
        template = 'booking/confirm_hotel.html'
    elif service_item.service_type == 'TRANSPORT':
        template = 'booking/confirm_transport.html'
    elif service_item.service_type == 'BUS':
        template = 'booking/confirm_bus.html'
    elif service_item.service_type == 'VISA':
        template = 'booking/confirm_visa.html'
    elif service_item.service_type == 'INSURANCE':
        template = 'booking/confirm_insurance.html'
    elif service_item.service_type == 'SPORTS_TICKET':
        template = 'booking/confirm_sports_ticket.html'
    elif service_item.service_type == 'TRAIN':
        template = 'booking/confirm_train.html'
    else:
        # Generic confirmation form
        template = 'booking/confirm_generic.html'
    
    # Get room data from session if available, or from confirmation data (for hotel service)
    room_rows = None
    room_data = None
    if service_item.service_type == 'HOTEL':
        room_rows = session.get(f'room_rows_{item_id}', None)
        print(f"Retrieved room rows from session: {room_rows}", file=sys.stderr)
        
        # If no session data, try to get room data from confirmation_data
        if not room_rows and confirmation_data and 'rooms' in confirmation_data:
            room_data = confirmation_data['rooms']
            print(f"Retrieved room data from confirmation_data: {room_data}", file=sys.stderr)
        elif room_rows:
            room_data = room_rows
        
        # Fix old room data that might be missing new fields
        # Only process if room_data is a list of room objects (not old format with room counts)
        if room_data and isinstance(room_data, list) and room_data:
            for room in room_data:
                # Ensure room is a dictionary (room object), not a string
                if isinstance(room, dict):
                    if 'lead_guest' not in room:
                        room['lead_guest'] = room.get('lead_passenger', '')
                    if 'adults' not in room:
                        room['adults'] = 2
                    if 'children' not in room:
                        room['children'] = 0
                    if 'infants' not in room:
                        room['infants'] = 0
                    if 'extra_beds' not in room:
                        room['extra_beds'] = 0
                    # Map lead_passenger to lead_guest for consistency
                    if 'lead_passenger' in room and not room.get('lead_guest'):
                        room['lead_guest'] = room['lead_passenger']
                    # Map room_type to category for consistency
                    if 'room_type' in room and not room.get('category'):
                        room['category'] = room['room_type']
        elif room_data and isinstance(room_data, dict) and any(k in room_data for k in ['single', 'double', 'triple']):
            # This is old format room data (room counts), set room_data to None so template handles it properly
            room_data = None
    
    return render_template(template, 
                          service_item=service_item, 
                          confirmation_data=confirmation_data, 
                          confirmation_doc=confirmation_doc,
                          suppliers=service_type_suppliers,
                          all_suppliers=all_suppliers,
                          room_rows=room_rows,
                          room_data=room_data)

@booking_bp.route('/quick-invoice/<int:item_id>', methods=['GET'])
@login_required
def generate_quick_invoice(item_id):
    """Generate invoice quickly from a service item confirmation page"""
    import sys
    
    service_item = ServiceItem.query.get_or_404(item_id)
    booking = service_item.booking
    
    # Generate invoice if not already generated
    if not booking.invoice_number:
        # Calculate total from service items
        calculated_total = sum(item.amount for item in booking.service_items if item.amount)
        if calculated_total > 0:
            booking.total_amount = calculated_total
        
        # Generate invoice number
        booking.generate_invoice_number()
        
        # Mark all service items as invoiced
        for item in booking.service_items:
            item.is_invoiced = True
            item.invoice_number = booking.invoice_number
            item.invoice_date = booking.invoice_date
        
        db.session.commit()
        print(f"Quick invoice generated: {booking.invoice_number} for booking {booking.id}", file=sys.stderr)
        flash(f'Invoice {booking.invoice_number} generated successfully', 'success')
    
    # Redirect to invoice details page for printing
    return redirect(url_for('booking.invoice_details', booking_id=booking.id))

@booking_bp.route('/<int:booking_id>/generate_invoice', methods=['GET', 'POST'])
@login_required
def generate_invoice(booking_id):
    """Generate an invoice for a booking"""
    booking = Booking.query.get_or_404(booking_id)
    form = GenerateInvoiceForm()
    
    # Pre-fill the form with the current total
    if request.method == 'GET':
        form.total_amount.data = booking.total_amount
    
    if request.method == 'POST':
        import sys
        print(f"POST data received in generate_invoice: {request.form}", file=sys.stderr)
        
        # Handle both direct form submission and AJAX/form submissions with different parameters
        new_total = None
        
        # Check for invoice_total in form data first (this comes from the modal in new_request.html)
        invoice_total = request.form.get('invoice_total')
        if invoice_total:
            try:
                new_total = float(invoice_total)
                print(f"Using invoice_total from form: {new_total}", file=sys.stderr)
            except (ValueError, TypeError):
                print(f"Invalid invoice_total: {invoice_total}", file=sys.stderr)
        
        # Then check for regular form validation
        if new_total is None and form.validate_on_submit():
            new_total = form.total_amount.data
            print(f"Using total_amount from validated form: {new_total}", file=sys.stderr)
        
        # Finally, look for other form fields
        if new_total is None:
            total_amount = request.form.get('total_amount')
            if total_amount:
                try:
                    new_total = float(total_amount)
                    print(f"Using total_amount from form: {new_total}", file=sys.stderr)
                except (ValueError, TypeError):
                    print(f"Invalid total_amount: {total_amount}", file=sys.stderr)
        
        # If still no valid total, use the current booking total
        if new_total is None:
            new_total = booking.total_amount
            print(f"Using existing booking total: {new_total}", file=sys.stderr)
        
        # If we have a valid total, update and generate invoice
        if new_total is not None:
            # Check if "Price as Package" checkbox is checked
            is_package = request.form.get('is_package_pricing') == '1'
            booking.is_package_pricing = is_package
            
            # If NOT package pricing, calculate total from line items
            if not is_package:
                calculated_total = sum(item.amount for item in booking.service_items if item.amount)
                booking.total_amount = calculated_total
                print(f"Itemized pricing: Calculated total from line items: {calculated_total}", file=sys.stderr)
            else:
                # Package pricing: use the manually entered total
                booking.total_amount = new_total
                print(f"Package pricing: Using manual total: {new_total}", file=sys.stderr)
            
            # Check if this is an update or new generation
            is_update = booking.invoice_number is not None
            
            # Generate invoice number if not already set
            if not booking.invoice_number:
                booking.generate_invoice_number()
            
            # DO NOT automatically change booking status - status changes should be independent
            # booking.status = STATUS_IN_PROGRESS  # REMOVED - let users control status separately
            
            # Mark ALL service items as invoiced with the invoice details
            for item in booking.service_items:
                item.is_invoiced = True
                item.invoice_number = booking.invoice_number
                item.invoice_date = booking.invoice_date
            
            # Add invoice notes if provided
            notes = form.notes.data or request.form.get('invoice_notes', '')
            
            # Note: Invoice data is stored in the booking table as the primary source
            # The separate invoice table is only used for credit memos and special cases
            print(f"Invoice data stored in booking table: {booking.invoice_number}, total: {booking.total_amount}", file=sys.stderr)
            
            # Retry logic for transient database connection errors
            max_retries = 3
            for attempt in range(max_retries):
                try:
                    db.session.commit()
                    break
                except Exception as e:
                    if 'SSL connection' in str(e) or 'connection' in str(e).lower():
                        if attempt < max_retries - 1:
                            db.session.rollback()
                            import time
                            time.sleep(0.5)
                            continue
                    db.session.rollback()
                    flash(f'Error generating invoice: {str(e)}', 'danger')
                    return redirect(url_for('booking.view_booking', booking_id=booking.id))
            
            if is_update:
                flash(f'Invoice {booking.invoice_number} updated successfully with total: ${booking.total_amount:.2f}', 'success')
            else:
                flash(f'Invoice {booking.invoice_number} generated successfully', 'success')
            
            # Check if this is from the new booking form by looking at the referrer or a flag
            if 'save_action' in request.form:
                # Return to the new booking form (or stay on current page)
                return redirect(url_for('booking.new_booking'))
            else:
                # Otherwise go to invoice details page
                return redirect(url_for('booking.invoice_details', booking_id=booking.id))
    
    return render_template('booking/generate_invoice.html', form=form, booking=booking)

@booking_bp.route('/<int:booking_id>/invoice', methods=['GET'])
@login_required
def invoice_details(booking_id):
    """View invoice details"""
    import sys
    print(f"Invoice details route called for booking_id: {booking_id}", file=sys.stderr)
    
    booking = Booking.query.get_or_404(booking_id)
    
    # If no invoice yet, redirect to generate page
    if not booking.invoice_number:
        flash('No invoice generated yet. Please generate an invoice first.', 'warning')
        return redirect(url_for('booking.generate_invoice', booking_id=booking.id))
    
    # Ensure we have an invoice date
    if not booking.invoice_date:
        from datetime import datetime
        booking.invoice_date = datetime.utcnow()
        db.session.commit()
        print(f"Added missing invoice date for booking {booking.id}", file=sys.stderr)
    
    print(f"Rendering invoice template with invoice #{booking.invoice_number}", file=sys.stderr)
    return render_template('booking/invoice_details.html', booking=booking)

@booking_bp.route('/<int:booking_id>/add_payment', methods=['GET', 'POST'])
@login_required
def add_payment(booking_id):
    """Process a payment for a booking"""
    booking = Booking.query.get_or_404(booking_id)
    form = PaymentForm()
    
    # Set defaults on GET request
    if request.method == 'GET':
        # Default payment date to today
        form.payment_date.data = datetime.utcnow().date()
        
        # Default amount to remaining balance
        total_paid = sum(payment.amount for payment in booking.payments)
        remaining = booking.total_amount - total_paid
        form.amount.data = remaining if remaining > 0 else booking.total_amount
    
    if form.validate_on_submit():
        # Determine if this is a refund - store as negative amount
        payment_type = form.payment_type.data
        amount = form.amount.data
        if payment_type == 'REFUND':
            amount = -abs(amount)  # Ensure negative for refunds
        
        payment = Payment(
            booking_id=booking.id,
            amount=amount,
            payment_date=form.payment_date.data,
            payment_method=form.payment_method.data,
            transaction_id=form.transaction_id.data,
            notes=form.notes.data
        )
        
        import sys
        if payment_type == 'REFUND':
            print(f"Processing REFUND of ${abs(amount)} for booking #{booking.id}", file=sys.stderr)
        else:
            print(f"Processing payment of ${amount} for booking #{booking.id}", file=sys.stderr)
        
        db.session.add(payment)
        
        # First commit to save the payment
        db.session.commit()
        
        # Now refresh the booking to get the updated payments relationship
        db.session.refresh(booking)
        
        # Now update payment status with the refreshed booking
        booking.update_payment_status()
        
        # Set payment date on booking if not already set
        if not booking.payment_date:
            booking.payment_date = datetime.utcnow()
        
        # Commit again to save the payment status updates
        db.session.commit()
        
        if payment_type == 'REFUND':
            flash(f'Refund of ${abs(amount):.2f} recorded successfully', 'success')
        else:
            flash(f'Payment of ${amount:.2f} processed successfully', 'success')
        return redirect(url_for('booking.details', booking_id=booking.id))
    
    return render_template('booking/add_payment.html', form=form, booking=booking)

@booking_bp.route('/<int:booking_id>/edit_total', methods=['POST'])
@login_required
def edit_total(booking_id):
    """Edit the total amount of a booking"""
    booking = Booking.query.get_or_404(booking_id)
    
    # Get the new total from the form submission
    new_total = request.form.get('total_amount', type=float)
    
    if new_total is not None:
        booking.total_amount = new_total
        db.session.commit()
        flash(f'Total amount updated to ${new_total:.2f}', 'success')
    else:
        flash('Invalid amount provided', 'danger')
    
    return redirect(url_for('booking.details', booking_id=booking.id))


@booking_bp.route('/<int:booking_id>/assign_billing_agency', methods=['POST'])
@login_required
def assign_billing_agency(booking_id):
    """Assign a billing agency to a retail booking so it appears on the agency's invoice"""
    booking = Booking.query.get_or_404(booking_id)
    
    if booking.booking_source == 'B2B':
        flash('B2B bookings are already assigned to an agency through the customer. Cannot assign a separate billing agency.', 'danger')
        return redirect(url_for('booking.details', booking_id=booking.id))
    
    if booking.agency_invoice_id:
        flash('This booking is already included in an agency invoice. Remove it from the invoice first before reassigning.', 'danger')
        return redirect(url_for('booking.details', booking_id=booking.id))
    
    billing_agency_id = request.form.get('billing_agency_id', type=int)
    billing_period_id = request.form.get('billing_period_id', type=int)
    
    if not billing_agency_id:
        flash('Please select an agency', 'danger')
        return redirect(url_for('booking.details', booking_id=booking.id))
    
    if not billing_period_id:
        flash('Please select a billing period', 'danger')
        return redirect(url_for('booking.details', booking_id=booking.id))
    
    from app.models.customer import Customer
    agency = Customer.query.get(billing_agency_id)
    if not agency or agency.customer_type not in ['Agency', 'Corporate']:
        flash('Invalid agency selected', 'danger')
        return redirect(url_for('booking.details', booking_id=booking.id))
    
    booking.billing_agency_id = billing_agency_id
    booking.billing_period_id = billing_period_id
    db.session.commit()
    
    flash(f'Booking {booking.reference_number} will now be billed through {agency.name}', 'success')
    return redirect(url_for('booking.details', booking_id=booking.id))


@booking_bp.route('/<int:booking_id>/remove_billing_agency', methods=['POST'])
@login_required
def remove_billing_agency(booking_id):
    """Remove billing agency assignment from a booking"""
    booking = Booking.query.get_or_404(booking_id)
    
    if booking.agency_invoice_id:
        flash('Cannot remove agency billing - this booking is already included in an agency invoice. Remove it from the invoice first.', 'danger')
        return redirect(url_for('booking.details', booking_id=booking.id))
    
    agency_name = booking.billing_agency.name if booking.billing_agency else 'Unknown'
    booking.billing_agency_id = None
    booking.billing_period_id = None
    db.session.commit()
    
    flash(f'Agency billing through {agency_name} has been removed', 'success')
    return redirect(url_for('booking.details', booking_id=booking.id))


@booking_bp.route('/api/service_items/<service_type>', methods=['GET'])
@login_required
def get_service_items(service_type):
    """API endpoint to get service items by type"""
    items = ServiceItem.query.filter_by(service_type=service_type).all()
    
    result = []
    for item in items:
        result.append({
            'id': item.id,
            'booking_reference': item.booking.reference_number,
            'description': item.description,
            'start_date': item.start_date.strftime('%Y-%m-%d'),
            'end_date': item.end_date.strftime('%Y-%m-%d'),
            'amount': item.amount,
            'status': item.status
        })
    
    return jsonify(result)

@booking_bp.route('/api/<int:booking_id>/details', methods=['GET'])
@login_required
def booking_details_api(booking_id):
    """API endpoint to get booking details for AJAX loading"""
    booking = Booking.query.get_or_404(booking_id)
    
    # Format service items
    service_items = []
    for item in booking.service_items:
        # Check if this item has confirmation details
        confirmation_doc = Document.query.filter_by(
            service_item_id=item.id, 
            document_type='CONFIRMATION'
        ).first()
        
        confirmation_data = None
        if confirmation_doc:
            confirmation_data = {
                'reference': confirmation_doc.document_number
            }
            
            # Add supplier info if available
            try:
                if confirmation_doc.notes:
                    doc_data = json.loads(confirmation_doc.notes)
                    if 'supplier' in doc_data:
                        confirmation_data['supplier'] = doc_data['supplier']
            except (json.JSONDecodeError, ValueError):
                pass
                
        service_items.append({
            'id': item.id,
            'service_type': item.service_type,
            'start_date': item.start_date.strftime('%d %b'),
            'end_date': item.end_date.strftime('%d %b %Y'),
            'description': item.description,
            'amount': item.amount,
            'status': item.status,
            'confirmation': confirmation_data
        })
    
    # Return JSON response with booking details
    return jsonify({
        'id': booking.id,
        'reference_number': booking.reference_number,
        'status': booking.status,
        'created_at': booking.created_at.strftime('%d %b %Y'),
        'total_amount': booking.total_amount,
        'customer_name': booking.requester.username,
        'customer_email': booking.requester.email,
        'service_items': service_items
    })

@booking_bp.route('/api/service/<int:item_id>/details', methods=['GET'])
@login_required
def service_item_details_api(item_id):
    """API endpoint to get service item details including confirmation form HTML"""
    import sys
    import json
    
    service_item = ServiceItem.query.get_or_404(item_id)
    
    # Get confirmation document if available
    confirmation_doc = Document.query.filter_by(
        service_item_id=service_item.id, 
        document_type='CONFIRMATION'
    ).first()
    
    # Prepare confirmation data with defaults
    confirmation_data = {
        'confirmation_reference': '',
        'supplier': 'Direct'
    }
    
    # Add service-specific default fields
    if service_item.service_type == 'FLIGHT':
        confirmation_data.update({
            'passenger_count': {
                'adults': 1,
                'children': 0,
                'infants': 0
            },
            'passenger_names': [],
            'airline': '',
            'flight_number': '',
            'departure_airport': '',
            'arrival_airport': '',
            'flight_date': service_item.start_date.strftime('%Y-%m-%d') if service_item.start_date else '',
            'flight_time': '',
            'travel_class': 'Economy',
            'terminal': '',
            'ticket_number': '',
            'pnr': ''
        })
    elif service_item.service_type == 'HOTEL':
        confirmation_data.update({
            'hotel_name': '',
            'from_date': service_item.start_date.strftime('%Y-%m-%d') if service_item.start_date else '',
            'to_date': service_item.end_date.strftime('%Y-%m-%d') if service_item.end_date else '',
            'meal_plan': 'Room Only',
            'status': 'confirmed',
            'cost': service_item.amount,
            'currency': 'USD',
            'special_notes': '',
            'rooms': {
                'single': 1,
                'double': 0,
                'twin': 0,
                'triple': 0,
                'other': ''
            }
        })
    elif service_item.service_type == 'VISA':
        confirmation_data.update({
            'applicant_name': '',
            'passport_number': '',
            'nationality': '',
            'date_of_birth': '',
            'gender': '',
            'destination_country': '',
            'visa_type': 'Tourist',
            'application_date': service_item.start_date.strftime('%Y-%m-%d') if service_item.start_date else '',
            'application_status': 'Applied',
            'valid_from': '',
            'valid_until': service_item.end_date.strftime('%Y-%m-%d') if service_item.end_date else '',
            'number_of_entries': 'Single',
            'processing_type': 'Standard',
            'expected_completion': '',
            'special_notes': ''
        })
    elif service_item.service_type == 'INSURANCE':
        confirmation_data.update({
            'policy_number': '',
            'insurance_company': '',
            'policy_type': 'Travel',
            'coverage_type': 'Comprehensive',
            'insured_name': '',
            'start_date': service_item.start_date.strftime('%Y-%m-%d') if service_item.start_date else '',
            'end_date': service_item.end_date.strftime('%Y-%m-%d') if service_item.end_date else '',
            'coverage_amount': service_item.amount,
            'currency': 'USD',
            'premium_amount': '',
            'deductible': '',
            'emergency_contact': '',
            'special_conditions': ''
        })
    elif service_item.service_type == 'SPORTS_TICKET':
        confirmation_data.update({
            'event_type': '',
            'event_name': '',
            'teams': '',
            'event_date': service_item.start_date.strftime('%Y-%m-%d') if service_item.start_date else '',
            'event_time': '',
            'booking_number': '',
            'venue_name': '',
            'venue_location': '',
            'section': '',
            'row': '',
            'seats': '',
            'ticket_category': '',
            'num_tickets': 1,
            'primary_attendee': '',
            'delivery_method': 'E-Ticket',
            'gate': '',
            'special_instructions': ''
        })
    
    if confirmation_doc:
        try:
            if confirmation_doc.notes:
                parsed_data = json.loads(confirmation_doc.notes)
                # Update defaults with parsed data
                confirmation_data.update(parsed_data)
                # Add confirmation reference number
                confirmation_data['confirmation_reference'] = confirmation_doc.document_number
        except (json.JSONDecodeError, TypeError) as e:
            print(f"Error parsing JSON in API: {str(e)}", file=sys.stderr)
    
    # Determine which form template to use
    if service_item.service_type == 'FLIGHT':
        form_template = 'booking/forms/confirm_flight_form.html'
    elif service_item.service_type == 'HOTEL':
        form_template = 'booking/forms/confirm_hotel_form.html'
    elif service_item.service_type == 'TRANSPORT':
        form_template = 'booking/forms/confirm_transport_form.html'
    elif service_item.service_type == 'VISA':
        form_template = 'booking/forms/confirm_visa_form.html'
    elif service_item.service_type == 'INSURANCE':
        form_template = 'booking/forms/confirm_insurance_form.html'
    elif service_item.service_type == 'SPORTS_TICKET':
        form_template = 'booking/forms/confirm_sports_ticket_form.html'
    else:
        form_template = 'booking/forms/confirm_generic_form.html'
    
    # Render the form template to HTML
    form_html = render_template(
        form_template,
        service_item=service_item,
        confirmation_data=confirmation_data,
        confirmation_doc=confirmation_doc,
        inline_form=True  # Flag to indicate this is for inline display
    )
    
    # Return both the data and the rendered form HTML
    return jsonify({
        'id': service_item.id,
        'booking_id': service_item.booking_id,
        'service_type': service_item.service_type,
        'description': service_item.description,
        'start_date': service_item.start_date.strftime('%Y-%m-%d') if service_item.start_date else '',
        'end_date': service_item.end_date.strftime('%Y-%m-%d') if service_item.end_date else '',
        'amount': service_item.amount,
        'status': service_item.status,
        'has_confirmation': confirmation_doc is not None,
        'confirmation_reference': confirmation_doc.document_number if confirmation_doc else None,
        'form_html': form_html
    })

@booking_bp.route('/<int:booking_id>/upload_document', methods=['POST'])
@login_required
def upload_document(booking_id):
    """Upload a document for a service item"""
    booking = Booking.query.get_or_404(booking_id)
    
    if request.method == 'POST':
        service_item_id = request.form.get('service_item_id')
        document_type = request.form.get('document_type')
        document_number = request.form.get('document_number')
        notes = request.form.get('notes', '')
        extracted_data = request.form.get('extracted_data', '')
        
        # Validate the service item exists and belongs to this booking
        service_item = ServiceItem.query.get_or_404(service_item_id)
        if service_item.booking_id != booking.id:
            flash('Invalid service item', 'danger')
            return redirect(url_for('booking.details', booking_id=booking.id))
        
        # Handle file upload if provided
        file = request.files.get('document_file')
        file_path = None
        
        if file and file.filename:
            # Create uploads directory if it doesn't exist
            upload_dir = os.path.join('static', 'uploads', 'documents', str(booking.id))
            os.makedirs(upload_dir, exist_ok=True)
            
            # Secure the filename and save the file
            filename = secure_filename(file.filename)
            file_path = os.path.join(upload_dir, filename)
            file.save(file_path)
            
            # If it's a ticket, check if we should analyze it
            if document_type == 'TICKET' and not extracted_data:
                try:
                    # Process image for AI analysis if it's a supported format
                    if filename.lower().endswith(('.jpg', '.jpeg', '.png')):
                        # Read file and convert to base64
                        with open(file_path, 'rb') as img_file:
                            img_data = base64.b64encode(img_file.read()).decode('utf-8')
                        
                        # Analyze the image with OpenAI
                        analysis_results = analyze_flight_ticket(img_data)
                        
                        # Add the analysis results to the notes field as JSON
                        if notes:
                            notes += "\n\n"
                        
                        notes += f"AI Analysis Results:\n"
                        notes += f"Flight: {analysis_results.get('flight_number', 'Unknown')}\n"
                        notes += f"Airline: {analysis_results.get('airline', 'Unknown')}\n"
                        notes += f"From: {analysis_results.get('departure_airport', 'Unknown')} ({analysis_results.get('departure_code', '')})\n"
                        notes += f"To: {analysis_results.get('arrival_airport', 'Unknown')} ({analysis_results.get('arrival_code', '')})\n"
                        notes += f"Date: {analysis_results.get('departure_date', 'Unknown')}\n"
                        notes += f"Time: {analysis_results.get('departure_time', 'Unknown')}\n"
                        
                        # Use the analyzed ticket number if available and not manually provided
                        if not document_number and analysis_results.get('ticket_numbers'):
                            document_number = analysis_results.get('ticket_numbers')[0]
                        
                        # Use the analyzed booking reference if available and not in notes
                        if analysis_results.get('booking_reference') and 'booking reference' not in notes.lower():
                            notes += f"Booking Reference: {analysis_results.get('booking_reference')}\n"
                except Exception as e:
                    flash(f'Error analyzing ticket: {str(e)}', 'warning')
                    print(f"Error in ticket analysis: {str(e)}")
        
        # Create a new document
        document = Document(
            service_item_id=service_item.id,
            document_type=document_type,
            file_path=file_path,
            document_number=document_number,
            notes=notes
        )
        
        db.session.add(document)
        db.session.commit()
        
        flash('Document uploaded successfully', 'success')
    
    return redirect(url_for('booking.details', booking_id=booking.id))

@booking_bp.route('/api/analyze_ticket', methods=['POST'])
@login_required
def analyze_ticket_api():
    """API endpoint for analyzing ticket images with AI"""
    if 'file' not in request.files:
        return jsonify({'error': 'No file provided'}), 400
    
    file = request.files['file']
    if not file or not file.filename:
        return jsonify({'error': 'Invalid file'}), 400
    
    # Check if the file is an image
    if not file.filename.lower().endswith(('.jpg', '.jpeg', '.png')):
        return jsonify({'error': 'File must be an image (JPG, JPEG, PNG)'}), 400
    
    try:
        # Read file and convert to base64
        file_data = file.read()
        img_data = base64.b64encode(file_data).decode('utf-8')
        
        # Analyze the image with OpenAI
        analysis_results = analyze_flight_ticket(img_data)
        
        return jsonify({
            'success': True,
            'results': analysis_results
        })
    except Exception as e:
        print(f"Error in API ticket analysis: {str(e)}")
        return jsonify({'error': str(e)}), 500

@booking_bp.route('/api/scan-hotel-voucher', methods=['POST'])
@login_required
def scan_hotel_voucher():
    """API endpoint for analyzing hotel voucher images with AI"""
    try:
        if 'image' not in request.files:
            return jsonify({'error': 'No file provided'}), 400
        
        file = request.files['image']
        if not file or not file.filename:
            return jsonify({'error': 'Invalid file'}), 400
        
        # Check if the file is an image or PDF
        if not file.filename.lower().endswith(('.jpg', '.jpeg', '.png', '.pdf')):
            return jsonify({'error': 'File must be an image (JPG, JPEG, PNG) or PDF'}), 400
        
        # Handle different file types
        if file.filename.lower().endswith('.pdf'):
            # For PDF files, convert to images first
            import tempfile
            import os
            from pdf2image import convert_from_bytes
            
            file_data = file.read()
            
            # Convert PDF to images
            images = convert_from_bytes(file_data)
            if not images:
                return jsonify({'error': 'Could not process PDF file'}), 400
            
            # Use the first page for analysis
            import io
            img_buffer = io.BytesIO()
            images[0].save(img_buffer, format='PNG')
            img_buffer.seek(0)
            img_data = base64.b64encode(img_buffer.getvalue()).decode('utf-8')
        else:
            # For image files
            file_data = file.read()
            img_data = base64.b64encode(file_data).decode('utf-8')
        
        # Analyze with OpenAI
        from app.utils.openai_helper import analyze_hotel_voucher
        analysis_results = analyze_hotel_voucher(img_data)
        
        return jsonify({
            'success': True,
            'data': analysis_results
        })
    except Exception as e:
        print(f"Error in hotel voucher analysis: {str(e)}")
        return jsonify({'error': str(e)}), 500

@booking_bp.route('/api/store-ai-data', methods=['POST'])
@login_required
def store_ai_data():
    """Store AI-extracted data in session for room generation"""
    try:
        data = request.get_json()
        item_id = data.get('item_id')
        ai_data = data.get('ai_data')
        
        if item_id and ai_data:
            session[f'ai_room_data_{item_id}'] = ai_data
            print(f"Stored AI data for item {item_id}", file=sys.stderr)
            return jsonify({'success': True})
        else:
            return jsonify({'success': False, 'message': 'Missing item_id or ai_data'})
            
    except Exception as e:
        print(f"Error storing AI data: {e}", file=sys.stderr)
        return jsonify({'success': False, 'message': str(e)})

@booking_bp.route('/booking/<int:booking_id>/add_credit_line', methods=['POST'])
@login_required
def add_credit_line(booking_id):
    """Add a manual credit line to a booking"""
    booking = Booking.query.get_or_404(booking_id)
    
    try:
        credit_amount = float(request.form.get('credit_amount', 0))
        credit_reason = request.form.get('credit_reason', '')
        notes = request.form.get('notes', '')
        
        if credit_amount <= 0:
            flash('Credit amount must be greater than zero', 'danger')
            return redirect(url_for('booking.details', booking_id=booking_id))
        
        # Generate a credit memo number
        credit_memo_number = booking.generate_credit_memo_number()
        
        # Credit memo is an invoice document, not a payment
        # Payments represent actual money received - credits are invoice adjustments
        from datetime import datetime
        
        # Create invoice record for the credit memo if booking is invoiced
        if booking.invoice_number:
            from app.models.invoice import Invoice
            credit_memo = Invoice(
                booking_id=booking.id,
                invoice_number=credit_memo_number,
                invoice_date=datetime.utcnow(),
                total_amount=-credit_amount,
                notes=f"Manual Credit Line - {credit_reason}: {notes}",
                is_credit_memo=True,
                referenced_invoice=booking.invoice_number
            )
            db.session.add(credit_memo)
        
        db.session.commit()
        flash(f'Credit line of ${credit_amount:.2f} successfully added', 'success')
        
    except ValueError:
        flash('Invalid credit amount entered', 'danger')
    except Exception as e:
        db.session.rollback()
        flash(f'Error adding credit line: {str(e)}', 'danger')
    
    return redirect(url_for('booking.details', booking_id=booking_id))


@booking_bp.route('/scan-flight-document', methods=['POST'])
@login_required

def scan_flight_document():
    """API endpoint to scan flight confirmation documents using AI"""
    try:
        if 'document' not in request.files:
            return jsonify({'success': False, 'error': 'No document uploaded'})
        
        file = request.files['document']
        if file.filename == '':
            return jsonify({'success': False, 'error': 'No file selected'})
        
        # Read file data
        file_data = file.read()
        
        # Analyze the document using OpenAI
        from app.utils.openai_helper import analyze_document
        result = analyze_document(file_data, file.filename)
        
        if result and ('segments' in result and result['segments']) or any(key in result for key in ['flight_number', 'airline']):
            return jsonify({
                'success': True, 
                'flight_data': result,
                'message': 'Document analyzed successfully'
            })
        else:
            return jsonify({
                'success': False, 
                'error': 'No flight information found in document'
            })
            
    except Exception as e:
        return jsonify({
            'success': False, 
            'error': f'Error processing document: {str(e)}'
        })
