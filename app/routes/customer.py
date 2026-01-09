from datetime import datetime
import os
import uuid
from flask import (
    Blueprint, render_template, request, redirect, 
    url_for, flash, jsonify, current_app, send_file
)
from werkzeug.utils import secure_filename
from weasyprint import HTML
import io
from app import db
from app.forms.customer import CustomerForm, CustomerDocumentForm, CustomerSearchForm
from app.models.customer import Customer, CustomerDocument
from app.models.booking import Booking, Payment
from app.models.invoice import Invoice
from app.services.passport_scanner import PassportScanner

# Create blueprint
customer_bp = Blueprint('customer', __name__, url_prefix='/customers')

# Ensure upload directory exists
def ensure_upload_dir(directory):
    """Create upload directory if it doesn't exist"""
    if not os.path.exists(directory):
        os.makedirs(directory)

@customer_bp.route('/')
def list_customers():
    """Display list of customers with filtering options"""
    from sqlalchemy.orm import joinedload
    
    # Get search parameters
    query = request.args.get('query', '')
    customer_type = request.args.get('customer_type', '')
    country = request.args.get('country', '')
    
    # Create base query with eager loading for documents to avoid N+1 queries
    customers_query = Customer.query.options(joinedload(Customer.documents))
    
    # Apply filters
    if query:
        customers_query = customers_query.filter(
            db.or_(
                Customer.first_name.ilike(f'%{query}%'),
                Customer.last_name.ilike(f'%{query}%'),
                Customer.email.ilike(f'%{query}%'),
                Customer.phone.ilike(f'%{query}%'),
                Customer.company_name.ilike(f'%{query}%')
            )
        )
    
    if customer_type:
        customers_query = customers_query.filter(Customer.customer_type == customer_type)
    
    if country:
        customers_query = customers_query.filter(Customer.country == country)
    
    # Get results - order by first name, then last name
    customers = customers_query.order_by(Customer.first_name, Customer.last_name).all()
    
    # Prepare search form with country options
    form = CustomerSearchForm()
    
    # Get unique countries for dropdown
    countries = [(c.country, c.country) for c in Customer.query.filter(
        Customer.country.isnot(None)
    ).with_entities(Customer.country).distinct().order_by(Customer.country)]
    
    # Add 'All Countries' option at the start
    form.country.choices = [('', 'All Countries')] + countries
    
    return render_template(
        'customer/list.html',
        customers=customers,
        form=form,
        query=query,
        customer_type=customer_type,
        country=country
    )

@customer_bp.route('/quick-add', methods=['POST'])
def quick_add_customer():
    """Quick add customer via AJAX - returns JSON for inline forms"""
    try:
        first_name = request.form.get('first_name', '').strip()
        last_name = request.form.get('last_name', '').strip()
        email = request.form.get('email', '').strip()
        phone = request.form.get('phone', '').strip()
        customer_type = request.form.get('customer_type', 'Individual')
        company_name = request.form.get('company_name', '').strip()
        
        # Validate required fields
        errors = []
        if not first_name:
            errors.append('First name is required')
        if not email:
            errors.append('Email is required')
        if not phone:
            errors.append('Phone is required')
        
        if errors:
            return jsonify({'success': False, 'errors': errors}), 400
        
        # Create customer
        customer = Customer(
            first_name=first_name,
            last_name=last_name,
            email=email,
            phone=phone,
            customer_type=customer_type,
            company_name=company_name if customer_type in ['Corporate', 'Agency'] else None
        )
        
        db.session.add(customer)
        db.session.commit()
        
        return jsonify({
            'success': True,
            'customer_id': customer.id,
            'name': customer.name,
            'email': customer.email,
            'customer_type': customer.customer_type
        })
        
    except Exception as e:
        db.session.rollback()
        error_msg = str(e)
        if 'duplicate key' in error_msg.lower() or 'unique constraint' in error_msg.lower():
            return jsonify({'success': False, 'errors': ['Phone number already exists']}), 400
        return jsonify({'success': False, 'errors': ['Failed to create customer']}), 500

@customer_bp.route('/new', methods=['GET', 'POST'])
def new_customer():
    """Create a new customer"""
    form = CustomerForm()
    
    if form.validate_on_submit():
        customer = Customer(
            first_name=form.first_name.data,
            last_name=form.last_name.data,
            email=form.email.data,
            phone=form.phone.data,
            address=form.address.data,
            city=form.city.data,
            country=form.country.data,
            passport_number=form.passport_number.data,
            passport_expiry=form.passport_expiry.data,
            date_of_birth=form.date_of_birth.data,
            nationality=form.nationality.data,
            customer_type=form.customer_type.data,
            company_name=form.company_name.data,
            tax_number=form.tax_number.data,
            notes=form.notes.data
        )
        
        try:
            db.session.add(customer)
            db.session.commit()
            
            flash(f'Customer {customer.name} created successfully', 'success')
            return redirect(url_for('customer.view_customer', customer_id=customer.id))
        except Exception as e:
            db.session.rollback()
            if 'UNIQUE constraint failed: customer.phone' in str(e) or 'duplicate key value violates unique constraint' in str(e) or 'uq_customer_phone' in str(e):
                form.phone.errors.append('This phone number is already registered to another customer.')
                flash('Phone number already exists. Please use a different phone number.', 'error')
            else:
                flash('An error occurred while creating the customer. Please try again.', 'error')
    
    return render_template('customer/edit.html', form=form, is_new=True)

@customer_bp.route('/<int:customer_id>/edit', methods=['GET', 'POST'])
def edit_customer(customer_id):
    """Edit an existing customer"""
    customer = Customer.query.get_or_404(customer_id)
    form = CustomerForm(obj=customer)
    
    if form.validate_on_submit():
        try:
            form.populate_obj(customer)
            db.session.commit()
            
            flash(f'Customer {customer.name} updated successfully', 'success')
            return redirect(url_for('customer.view_customer', customer_id=customer.id))
        except Exception as e:
            db.session.rollback()
            if 'UNIQUE constraint failed: customer.phone' in str(e) or 'duplicate key value violates unique constraint' in str(e) or 'uq_customer_phone' in str(e):
                form.phone.errors.append('This phone number is already registered to another customer.')
                flash('Phone number already exists. Please use a different phone number.', 'error')
            else:
                flash('An error occurred while updating the customer. Please try again.', 'error')
    
    return render_template('customer/edit.html', form=form, customer=customer, is_new=False)

@customer_bp.route('/<int:customer_id>')
def view_customer(customer_id):
    """View customer details"""
    customer = Customer.query.get_or_404(customer_id)
    document_form = CustomerDocumentForm()
    
    return render_template(
        'customer/view.html',
        customer=customer,
        document_form=document_form,
        now=datetime.utcnow()  # Pass current date for expiry checks
    )

@customer_bp.route('/<int:customer_id>/upload-document', methods=['POST'])
def upload_document(customer_id):
    """Upload a document for a customer"""
    customer = Customer.query.get_or_404(customer_id)
    form = CustomerDocumentForm()
    
    if form.validate_on_submit():
        # Process the file upload
        file = form.file.data
        if file:
            # Create unique filename
            filename = secure_filename(file.filename)
            unique_filename = f"{uuid.uuid4().hex}_{filename}"
            
            # Ensure upload directory exists
            upload_dir = os.path.join(current_app.root_path, 'static/uploads/customer_documents')
            ensure_upload_dir(upload_dir)
            
            # Save the file
            file_path = os.path.join(upload_dir, unique_filename)
            file.save(file_path)
            
            # Create relative path for storage
            relative_path = f'uploads/customer_documents/{unique_filename}'
            
            # Create document record
            document = CustomerDocument(
                customer_id=customer.id,
                document_type=form.document_type.data,
                document_number=form.document_number.data,
                issue_date=form.issue_date.data,
                expiry_date=form.expiry_date.data,
                issuing_country=form.issuing_country.data,
                notes=form.notes.data,
                file_path=relative_path,
                upload_date=datetime.utcnow()
            )
            
            db.session.add(document)
            db.session.commit()
            
            flash(f'Document uploaded successfully', 'success')
        else:
            flash('No file uploaded', 'danger')
    else:
        for field, errors in form.errors.items():
            for error in errors:
                flash(f'{getattr(form, field).label.text}: {error}', 'danger')
    
    return redirect(url_for('customer.view_customer', customer_id=customer.id))

@customer_bp.route('/<int:customer_id>/delete-document/<int:document_id>', methods=['POST'])
def delete_document(customer_id, document_id):
    """Delete a customer document"""
    document = CustomerDocument.query.get_or_404(document_id)
    
    # Check if document belongs to the specified customer
    if document.customer_id != customer_id:
        flash('Document not found', 'danger')
        return redirect(url_for('customer.view_customer', customer_id=customer_id))
    
    # Get the file path
    file_path = os.path.join(current_app.root_path, 'static', document.file_path)
    
    # Delete the file if it exists
    if os.path.exists(file_path):
        os.remove(file_path)
    
    # Delete the database record
    db.session.delete(document)
    db.session.commit()
    
    flash('Document deleted successfully', 'success')
    return redirect(url_for('customer.view_customer', customer_id=customer_id))

@customer_bp.route('/<int:customer_id>/document/<int:document_id>')
def view_document(customer_id, document_id):
    """Serve a customer document file"""
    document = CustomerDocument.query.get_or_404(document_id)
    
    # Check if document belongs to the specified customer
    if document.customer_id != customer_id:
        flash('Document not found', 'danger')
        return redirect(url_for('customer.view_customer', customer_id=customer_id))
    
    # Get the full file path
    file_path = os.path.join(current_app.root_path, 'static', document.file_path)
    
    # Check if file exists
    if not os.path.exists(file_path):
        flash('Document file not found', 'danger')
        return redirect(url_for('customer.view_customer', customer_id=customer_id))
    
    # Serve the file
    return send_file(file_path)

@customer_bp.route('/api/list')
def api_list_customers():
    """API endpoint to return customers as JSON"""
    customers = Customer.query.order_by(Customer.first_name, Customer.last_name).all()
    
    customers_list = [{
        'id': c.id,
        'name': c.name,
        'email': c.email,
        'phone': c.phone,
        'customer_type': c.customer_type,
        'company_name': c.company_name
    } for c in customers]
    
    return jsonify(customers_list)

@customer_bp.route('/api/scan-passport', methods=['POST'])
def scan_passport():
    """API endpoint to extract customer data from passport image"""
    
    try:
        print(f"DEBUG: Scanning passport, request files: {list(request.files.keys())}")
        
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
        
        # Read the file data
        file_content = file.read()
        if not file_content:
            return jsonify({
                'success': False, 
                'error': 'Empty file uploaded'
            }), 400
        
        print(f"DEBUG: File size: {len(file_content)} bytes")
        
        # Initialize passport scanner and extract data with raw file data
        scanner = PassportScanner()
        extracted_data = scanner.extract_passport_data(file_content, file.filename or '')
        
        print(f"DEBUG: Extracted data: {extracted_data}")
        
        if extracted_data and any(v for v in extracted_data.values() if v):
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
        print(f"DEBUG: Exception in scan_passport: {str(e)}")
        import traceback
        traceback.print_exc()
        return jsonify({
            'success': False,
            'error': f'Error processing passport image: {str(e)}'
        }), 500

@customer_bp.route('/api/search')
def api_search_customers():
    """API endpoint to search customers with filters"""
    # Get search parameters
    query = request.args.get('query', '')
    customer_type = request.args.get('customer_type', '')
    
    # Create base query
    customers_query = Customer.query
    
    # Apply filters
    if query:
        customers_query = customers_query.filter(
            db.or_(
                Customer.first_name.ilike(f'%{query}%'),
                Customer.last_name.ilike(f'%{query}%'),
                Customer.email.ilike(f'%{query}%'),
                Customer.phone.ilike(f'%{query}%'),
                Customer.company_name.ilike(f'%{query}%')
            )
        )
    
    if customer_type:
        customers_query = customers_query.filter(Customer.customer_type == customer_type)
    
    # Limit results
    limit = request.args.get('limit', 10, type=int)
    customers = customers_query.order_by(Customer.first_name, Customer.last_name).limit(limit).all()
    
    # Format for select2
    results = [{
        'id': str(c.id),
        'text': f"{c.name} ({c.email})",
        'name': c.name,
        'email': c.email,
        'phone': c.phone,
        'customer_type': c.customer_type,
        'company_name': c.company_name or ''
    } for c in customers]
    
    return jsonify({'results': results})

@customer_bp.route('/api/create', methods=['POST'])
def api_create_customer():
    """API endpoint to create a new customer via AJAX"""
    data = request.json
    
    if not data or not data.get('first_name') or not data.get('email'):
        return jsonify({
            'success': False,
            'message': 'First name and email are required'
        }), 400
    
    # Check if customer with this email already exists
    existing_customer = Customer.query.filter_by(email=data.get('email')).first()
    if existing_customer:
        return jsonify({
            'success': False,
            'message': 'A customer with this email already exists',
            'customer': {
                'id': existing_customer.id,
                'name': existing_customer.name,
                'email': existing_customer.email
            }
        }), 400
    
    # Create a new customer
    try:
        customer = Customer(
            first_name=data.get('first_name'),
            last_name=data.get('last_name', ''),
            email=data.get('email'),
            phone=data.get('phone', ''),
            customer_type=data.get('customer_type', 'Individual'),
            company_name=data.get('company_name', '') if data.get('customer_type') == 'Corporate' else '',
        )
        
        db.session.add(customer)
        db.session.commit()
        
        return jsonify({
            'success': True,
            'message': 'Customer created successfully',
            'customer': {
                'id': customer.id,
                'name': customer.name,
                'email': customer.email,
                'value': str(customer.id),
                'text': f"{customer.name} ({customer.email})"
            }
        })
    except Exception as e:
        db.session.rollback()
        return jsonify({
            'success': False,
            'message': f'Error creating customer: {str(e)}'
        }), 500

@customer_bp.route('/<int:customer_id>/statement')
def statement(customer_id):
    """Generate customer statement of account with filtering"""
    customer = Customer.query.get_or_404(customer_id)
    
    # Get filter parameters
    start_date = request.args.get('start_date')
    end_date = request.args.get('end_date')
    status = request.args.get('status', '')
    
    # Build query for bookings
    bookings_query = Booking.query.filter_by(customer_id=customer_id)
    
    # Apply date filters
    if start_date:
        try:
            start_dt = datetime.strptime(start_date, '%Y-%m-%d')
            bookings_query = bookings_query.filter(Booking.created_at >= start_dt)
        except ValueError:
            pass
    
    if end_date:
        try:
            end_dt = datetime.strptime(end_date, '%Y-%m-%d')
            bookings_query = bookings_query.filter(Booking.created_at <= end_dt)
        except ValueError:
            pass
    
    # Apply status filter
    if status:
        bookings_query = bookings_query.filter(Booking.status == status)
    
    # Get filtered bookings
    filtered_bookings = bookings_query.order_by(Booking.created_at).all()
    
    # Also include bookings with payments/credits in the period (even if booking is outside period)
    additional_bookings = []
    if start_date or end_date:
        all_bookings_for_customer = Booking.query.filter_by(customer_id=customer_id).all()
        filtered_ids = {b.id for b in filtered_bookings}
        
        for booking in all_bookings_for_customer:
            if booking.id in filtered_ids:
                continue
            has_period_activity = False
            # Check payments in period
            for payment in booking.payments:
                if payment.payment_date:
                    in_period = True
                    if start_date:
                        try:
                            if payment.payment_date < datetime.strptime(start_date, '%Y-%m-%d').date():
                                in_period = False
                        except ValueError:
                            pass
                    if end_date and in_period:
                        try:
                            if payment.payment_date > datetime.strptime(end_date, '%Y-%m-%d').date():
                                in_period = False
                        except ValueError:
                            pass
                    if in_period:
                        has_period_activity = True
                        break
            # Check credit memos in period
            if not has_period_activity:
                for memo in Invoice.query.filter_by(booking_id=booking.id, is_credit_memo=True).all():
                    if memo.invoice_date:
                        in_period = True
                        if start_date:
                            try:
                                if memo.invoice_date < datetime.strptime(start_date, '%Y-%m-%d').date():
                                    in_period = False
                            except ValueError:
                                pass
                        if end_date and in_period:
                            try:
                                if memo.invoice_date > datetime.strptime(end_date, '%Y-%m-%d').date():
                                    in_period = False
                            except ValueError:
                                pass
                        if in_period:
                            has_period_activity = True
                            break
            if has_period_activity:
                additional_bookings.append(booking)
    
    # Combine and sort all bookings (handle None created_at)
    bookings = sorted(filtered_bookings + additional_bookings, key=lambda b: b.created_at or datetime.min)
    
    # Mark which bookings are cross-period (for template to skip their charges)
    cross_period_booking_ids = {b.id for b in additional_bookings}
    
    # Calculate opening balance (transactions before start_date)
    opening_balance = 0
    if start_date:
        try:
            start_dt = datetime.strptime(start_date, '%Y-%m-%d')
            
            # All bookings for this customer
            all_bookings = Booking.query.filter_by(customer_id=customer_id).all()
            
            for booking in all_bookings:
                # Add charges from bookings created before start_date
                if booking.created_at and booking.created_at < start_dt:
                    opening_balance += (booking.total_amount or 0)
                
                # Subtract payments dated before start_date
                for payment in booking.payments:
                    if payment.payment_date and payment.payment_date < start_dt.date():
                        opening_balance -= payment.amount
                
                # Subtract credit memos dated before start_date
                credit_memos = Invoice.query.filter_by(booking_id=booking.id, is_credit_memo=True).all()
                for memo in credit_memos:
                    if memo.invoice_date and memo.invoice_date < start_dt.date():
                        opening_balance -= abs(memo.total_amount)
        except ValueError:
            pass
    
    # Calculate totals - only count charges from period bookings (not cross-period)
    total_invoiced = sum(booking.total_amount or 0 for booking in filtered_bookings)
    total_paid = 0
    total_credits = 0
    
    # Get all bookings for this customer to find period payments/credits
    all_customer_bookings = Booking.query.filter_by(customer_id=customer_id).all()
    
    # Collect payments and credit memos from the filtered period
    for booking in all_customer_bookings:
        for payment in booking.payments:
            # Include payment if it's in the date range
            if payment.payment_date:
                include_payment = True
                if start_date:
                    try:
                        start_dt = datetime.strptime(start_date, '%Y-%m-%d').date()
                        if payment.payment_date < start_dt:
                            include_payment = False
                    except ValueError:
                        pass
                if end_date and include_payment:
                    try:
                        end_dt = datetime.strptime(end_date, '%Y-%m-%d').date()
                        if payment.payment_date > end_dt:
                            include_payment = False
                    except ValueError:
                        pass
                if include_payment:
                    total_paid += payment.amount
        
        # Get credit memos in the filtered period
        credit_memos = Invoice.query.filter_by(booking_id=booking.id, is_credit_memo=True).all()
        for memo in credit_memos:
            if memo.invoice_date:
                include_memo = True
                if start_date:
                    try:
                        start_dt = datetime.strptime(start_date, '%Y-%m-%d').date()
                        if memo.invoice_date < start_dt:
                            include_memo = False
                    except ValueError:
                        pass
                if end_date and include_memo:
                    try:
                        end_dt = datetime.strptime(end_date, '%Y-%m-%d').date()
                        if memo.invoice_date > end_dt:
                            include_memo = False
                    except ValueError:
                        pass
                if include_memo:
                    total_credits += abs(memo.total_amount)
    
    balance_due = opening_balance + total_invoiced - total_paid - total_credits
    
    # Convert date strings to date objects for template
    start_date_obj = None
    end_date_obj = None
    if start_date:
        try:
            start_date_obj = datetime.strptime(start_date, '%Y-%m-%d').date()
        except ValueError:
            pass
    if end_date:
        try:
            end_date_obj = datetime.strptime(end_date, '%Y-%m-%d').date()
        except ValueError:
            pass
    
    return render_template(
        'customer/statement.html',
        customer=customer,
        bookings=bookings,
        cross_period_booking_ids=cross_period_booking_ids,
        total_invoiced=total_invoiced,
        total_paid=total_paid,
        total_credits=total_credits,
        balance_due=balance_due,
        opening_balance=opening_balance,
        statement_date=datetime.utcnow(),
        start_date=start_date,
        end_date=end_date,
        start_date_obj=start_date_obj,
        end_date_obj=end_date_obj,
        status=status
    )

@customer_bp.route('/<int:customer_id>/statement/pdf')
def statement_pdf(customer_id):
    """Generate and download customer statement as PDF with filtering"""
    customer = Customer.query.get_or_404(customer_id)
    
    # Get filter parameters
    start_date = request.args.get('start_date')
    end_date = request.args.get('end_date')
    status = request.args.get('status', '')
    
    # Build query for bookings
    bookings_query = Booking.query.filter_by(customer_id=customer_id)
    
    # Apply date filters
    if start_date:
        try:
            start_dt = datetime.strptime(start_date, '%Y-%m-%d')
            bookings_query = bookings_query.filter(Booking.created_at >= start_dt)
        except ValueError:
            pass
    
    if end_date:
        try:
            end_dt = datetime.strptime(end_date, '%Y-%m-%d')
            bookings_query = bookings_query.filter(Booking.created_at <= end_dt)
        except ValueError:
            pass
    
    # Apply status filter
    if status:
        bookings_query = bookings_query.filter(Booking.status == status)
    
    # Get filtered bookings
    filtered_bookings = bookings_query.order_by(Booking.created_at).all()
    
    # Also include bookings with payments/credits in the period (even if booking is outside period)
    additional_bookings = []
    if start_date or end_date:
        all_bookings_for_customer = Booking.query.filter_by(customer_id=customer_id).all()
        filtered_ids = {b.id for b in filtered_bookings}
        
        for booking in all_bookings_for_customer:
            if booking.id in filtered_ids:
                continue
            has_period_activity = False
            # Check payments in period
            for payment in booking.payments:
                if payment.payment_date:
                    in_period = True
                    if start_date:
                        try:
                            if payment.payment_date < datetime.strptime(start_date, '%Y-%m-%d').date():
                                in_period = False
                        except ValueError:
                            pass
                    if end_date and in_period:
                        try:
                            if payment.payment_date > datetime.strptime(end_date, '%Y-%m-%d').date():
                                in_period = False
                        except ValueError:
                            pass
                    if in_period:
                        has_period_activity = True
                        break
            # Check credit memos in period
            if not has_period_activity:
                for memo in Invoice.query.filter_by(booking_id=booking.id, is_credit_memo=True).all():
                    if memo.invoice_date:
                        in_period = True
                        if start_date:
                            try:
                                if memo.invoice_date < datetime.strptime(start_date, '%Y-%m-%d').date():
                                    in_period = False
                            except ValueError:
                                pass
                        if end_date and in_period:
                            try:
                                if memo.invoice_date > datetime.strptime(end_date, '%Y-%m-%d').date():
                                    in_period = False
                            except ValueError:
                                pass
                        if in_period:
                            has_period_activity = True
                            break
            if has_period_activity:
                additional_bookings.append(booking)
    
    # Combine and sort all bookings (handle None created_at)
    bookings = sorted(filtered_bookings + additional_bookings, key=lambda b: b.created_at or datetime.min)
    
    # Mark which bookings are cross-period (for template to skip their charges)
    cross_period_booking_ids = {b.id for b in additional_bookings}
    
    # Calculate opening balance (transactions before start_date)
    opening_balance = 0
    if start_date:
        try:
            start_dt = datetime.strptime(start_date, '%Y-%m-%d')
            
            # All bookings for this customer
            all_bookings = Booking.query.filter_by(customer_id=customer_id).all()
            
            for booking in all_bookings:
                # Add charges from bookings created before start_date
                if booking.created_at and booking.created_at < start_dt:
                    opening_balance += (booking.total_amount or 0)
                
                # Subtract payments dated before start_date
                for payment in booking.payments:
                    if payment.payment_date and payment.payment_date < start_dt.date():
                        opening_balance -= payment.amount
                
                # Subtract credit memos dated before start_date
                credit_memos = Invoice.query.filter_by(booking_id=booking.id, is_credit_memo=True).all()
                for memo in credit_memos:
                    if memo.invoice_date and memo.invoice_date < start_dt.date():
                        opening_balance -= abs(memo.total_amount)
        except ValueError:
            pass
    
    # Calculate totals - only count charges from period bookings (not cross-period)
    total_invoiced = sum(booking.total_amount or 0 for booking in filtered_bookings)
    total_paid = 0
    total_credits = 0
    
    # Get all bookings for this customer to find period payments/credits
    all_customer_bookings = Booking.query.filter_by(customer_id=customer_id).all()
    
    # Collect payments and credit memos from the filtered period
    for booking in all_customer_bookings:
        for payment in booking.payments:
            # Include payment if it's in the date range
            if payment.payment_date:
                include_payment = True
                if start_date:
                    try:
                        start_dt = datetime.strptime(start_date, '%Y-%m-%d').date()
                        if payment.payment_date < start_dt:
                            include_payment = False
                    except ValueError:
                        pass
                if end_date and include_payment:
                    try:
                        end_dt = datetime.strptime(end_date, '%Y-%m-%d').date()
                        if payment.payment_date > end_dt:
                            include_payment = False
                    except ValueError:
                        pass
                if include_payment:
                    total_paid += payment.amount
        
        # Get credit memos in the filtered period
        credit_memos = Invoice.query.filter_by(booking_id=booking.id, is_credit_memo=True).all()
        for memo in credit_memos:
            if memo.invoice_date:
                include_memo = True
                if start_date:
                    try:
                        start_dt = datetime.strptime(start_date, '%Y-%m-%d').date()
                        if memo.invoice_date < start_dt:
                            include_memo = False
                    except ValueError:
                        pass
                if end_date and include_memo:
                    try:
                        end_dt = datetime.strptime(end_date, '%Y-%m-%d').date()
                        if memo.invoice_date > end_dt:
                            include_memo = False
                    except ValueError:
                        pass
                if include_memo:
                    total_credits += abs(memo.total_amount)
    
    balance_due = opening_balance + total_invoiced - total_paid - total_credits
    
    # Convert date strings to date objects for template
    start_date_obj = None
    end_date_obj = None
    if start_date:
        try:
            start_date_obj = datetime.strptime(start_date, '%Y-%m-%d').date()
        except ValueError:
            pass
    if end_date:
        try:
            end_date_obj = datetime.strptime(end_date, '%Y-%m-%d').date()
        except ValueError:
            pass
    
    # Render template with PDF styling
    html_content = render_template(
        'customer/statement_pdf.html',
        customer=customer,
        bookings=bookings,
        cross_period_booking_ids=cross_period_booking_ids,
        total_invoiced=total_invoiced,
        total_paid=total_paid,
        total_credits=total_credits,
        balance_due=balance_due,
        opening_balance=opening_balance,
        statement_date=datetime.utcnow(),
        start_date=start_date,
        end_date=end_date,
        start_date_obj=start_date_obj,
        end_date_obj=end_date_obj,
        status=status
    )
    
    # Generate PDF
    pdf = HTML(string=html_content).write_pdf()
    
    # Create response
    pdf_buffer = io.BytesIO(pdf)
    pdf_buffer.seek(0)
    
    filename = f"Statement_{customer.name.replace(' ', '_')}_{datetime.utcnow().strftime('%Y%m%d')}.pdf"
    
    return send_file(
        pdf_buffer,
        as_attachment=True,
        download_name=filename,
        mimetype='application/pdf'
    )

@customer_bp.route('/<int:customer_id>/statement/excel')
def statement_excel(customer_id):
    """Generate and download customer statement as Excel with filtering"""
    from openpyxl import Workbook
    from openpyxl.styles import Font, PatternFill, Alignment, Border, Side
    
    customer = Customer.query.get_or_404(customer_id)
    
    # Get filter parameters
    start_date = request.args.get('start_date')
    end_date = request.args.get('end_date')
    status = request.args.get('status', '')
    
    # Build query for bookings (same logic as statement route)
    bookings_query = Booking.query.filter_by(customer_id=customer_id)
    
    # Apply date filters
    if start_date:
        try:
            start_dt = datetime.strptime(start_date, '%Y-%m-%d')
            bookings_query = bookings_query.filter(Booking.created_at >= start_dt)
        except ValueError:
            pass
    
    if end_date:
        try:
            end_dt = datetime.strptime(end_date, '%Y-%m-%d')
            bookings_query = bookings_query.filter(Booking.created_at <= end_dt)
        except ValueError:
            pass
    
    # Apply status filter
    if status:
        bookings_query = bookings_query.filter(Booking.status == status)
    
    # Get filtered bookings
    filtered_bookings = bookings_query.order_by(Booking.created_at).all()
    
    # Also include bookings with payments/credits in the period
    additional_bookings = []
    if start_date or end_date:
        all_bookings_for_customer = Booking.query.filter_by(customer_id=customer_id).all()
        filtered_ids = {b.id for b in filtered_bookings}
        
        for booking in all_bookings_for_customer:
            if booking.id in filtered_ids:
                continue
            has_period_activity = False
            # Check payments in period
            for payment in booking.payments:
                if payment.payment_date:
                    include_payment = True
                    if start_date:
                        try:
                            start_dt = datetime.strptime(start_date, '%Y-%m-%d').date()
                            if payment.payment_date < start_dt:
                                include_payment = False
                        except ValueError:
                            pass
                    if end_date and include_payment:
                        try:
                            end_dt = datetime.strptime(end_date, '%Y-%m-%d').date()
                            if payment.payment_date > end_dt:
                                include_payment = False
                        except ValueError:
                            pass
                    if include_payment:
                        has_period_activity = True
                        break
            
            # Check credit memos in period
            if not has_period_activity:
                credit_memos = Invoice.query.filter_by(booking_id=booking.id, is_credit_memo=True).all()
                for memo in credit_memos:
                    if memo.invoice_date:
                        include_memo = True
                        if start_date:
                            try:
                                start_dt = datetime.strptime(start_date, '%Y-%m-%d').date()
                                if memo.invoice_date < start_dt:
                                    include_memo = False
                            except ValueError:
                                pass
                        if end_date and include_memo:
                            try:
                                end_dt = datetime.strptime(end_date, '%Y-%m-%d').date()
                                if memo.invoice_date > end_dt:
                                    include_memo = False
                            except ValueError:
                                pass
                        if include_memo:
                            has_period_activity = True
                            break
            if has_period_activity:
                additional_bookings.append(booking)
    
    # Combine and sort all bookings
    bookings = sorted(filtered_bookings + additional_bookings, key=lambda b: b.created_at or datetime.min)
    cross_period_booking_ids = {b.id for b in additional_bookings}
    
    # Calculate opening balance
    opening_balance = 0
    if start_date:
        try:
            start_dt = datetime.strptime(start_date, '%Y-%m-%d')
            all_bookings = Booking.query.filter_by(customer_id=customer_id).all()
            
            for booking in all_bookings:
                # Add charges from bookings created before start_date
                if booking.created_at and booking.created_at < start_dt:
                    opening_balance += (booking.total_amount or 0)
                
                # Subtract payments dated before start_date
                for payment in booking.payments:
                    if payment.payment_date and payment.payment_date < start_dt.date():
                        opening_balance -= payment.amount
                
                # Subtract credit memos dated before start_date
                credit_memos = Invoice.query.filter_by(booking_id=booking.id, is_credit_memo=True).all()
                for memo in credit_memos:
                    if memo.invoice_date and memo.invoice_date < start_dt.date():
                        opening_balance -= abs(memo.total_amount)
        except ValueError:
            pass
    
    # Calculate totals
    total_invoiced = sum((b.total_amount or 0) for b in filtered_bookings)
    total_paid = 0
    total_credits = 0
    
    for booking in bookings:
        for payment in booking.payments:
            if payment.payment_date:
                include_payment = True
                if start_date:
                    try:
                        start_dt = datetime.strptime(start_date, '%Y-%m-%d').date()
                        if payment.payment_date < start_dt:
                            include_payment = False
                    except ValueError:
                        pass
                if end_date and include_payment:
                    try:
                        end_dt = datetime.strptime(end_date, '%Y-%m-%d').date()
                        if payment.payment_date > end_dt:
                            include_payment = False
                    except ValueError:
                        pass
                if include_payment:
                    total_paid += payment.amount
        
        credit_memos = Invoice.query.filter_by(booking_id=booking.id, is_credit_memo=True).all()
        for memo in credit_memos:
            if memo.invoice_date:
                include_memo = True
                if start_date:
                    try:
                        start_dt = datetime.strptime(start_date, '%Y-%m-%d').date()
                        if memo.invoice_date < start_dt:
                            include_memo = False
                    except ValueError:
                        pass
                if end_date and include_memo:
                    try:
                        end_dt = datetime.strptime(end_date, '%Y-%m-%d').date()
                        if memo.invoice_date > end_dt:
                            include_memo = False
                    except ValueError:
                        pass
                if include_memo:
                    total_credits += abs(memo.total_amount)
    
    balance_due = opening_balance + total_invoiced - total_paid - total_credits
    
    # Create Excel workbook
    wb = Workbook()
    ws = wb.active
    ws.title = "Statement of Account"
    
    # Styles
    header_fill = PatternFill(start_color="223A5E", end_color="223A5E", fill_type="solid")
    header_font = Font(color="FFFFFF", bold=True, size=11)
    title_font = Font(bold=True, size=14, color="223A5E")
    bold_font = Font(bold=True)
    center_align = Alignment(horizontal="center", vertical="center")
    right_align = Alignment(horizontal="right", vertical="center")
    border = Border(
        left=Side(style='thin'),
        right=Side(style='thin'),
        top=Side(style='thin'),
        bottom=Side(style='thin')
    )
    
    # Header
    ws.merge_cells('A1:H1')
    ws['A1'] = "STATEMENT OF ACCOUNT"
    ws['A1'].font = title_font
    ws['A1'].alignment = center_align
    
    ws.merge_cells('A2:H2')
    ws['A2'] = "The Arab Office for Travel and Tourism"
    ws['A2'].alignment = center_align
    
    # Customer Info
    row = 4
    ws[f'A{row}'] = "Customer:"
    ws[f'A{row}'].font = bold_font
    ws[f'B{row}'] = customer.name
    ws[f'F{row}'] = "Statement Date:"
    ws[f'F{row}'].font = bold_font
    ws[f'G{row}'] = datetime.utcnow().strftime('%B %d, %Y')
    
    row += 1
    ws[f'A{row}'] = "Email:"
    ws[f'A{row}'].font = bold_font
    ws[f'B{row}'] = customer.email or ''
    ws[f'F{row}'] = "Customer ID:"
    ws[f'F{row}'].font = bold_font
    ws[f'G{row}'] = str(customer.id)
    
    # Filter info
    if start_date or end_date or status:
        row += 2
        filter_text = "Filtered: "
        if start_date:
            filter_text += f"From {start_date} "
        if end_date:
            filter_text += f"To {end_date} "
        if status:
            filter_text += f"| Status: {status}"
        ws.merge_cells(f'A{row}:H{row}')
        ws[f'A{row}'] = filter_text
        ws[f'A{row}'].font = Font(italic=True)
    
    # Table headers
    row += 2
    headers = ['Date', 'Booking Ref', 'Invoice No.', 'Description', 'Charges', 'Payments', 'Credits', 'Balance']
    for col_num, header in enumerate(headers, 1):
        cell = ws.cell(row=row, column=col_num)
        cell.value = header
        cell.font = header_font
        cell.fill = header_fill
        cell.alignment = center_align
        cell.border = border
    
    # Opening balance
    running_balance = opening_balance
    row += 1
    if opening_balance != 0:
        ws.merge_cells(f'A{row}:D{row}')
        ws[f'A{row}'] = f"Opening Balance (Prior to {start_date or 'start'})"
        ws[f'A{row}'].font = bold_font
        ws[f'H{row}'] = opening_balance
        ws[f'H{row}'].number_format = '$#,##0.00'
        ws[f'H{row}'].alignment = right_align
        row += 1
    
    # Convert date strings to date objects for filtering
    start_date_obj = None
    end_date_obj = None
    if start_date:
        try:
            start_date_obj = datetime.strptime(start_date, '%Y-%m-%d').date()
        except ValueError:
            pass
    if end_date:
        try:
            end_date_obj = datetime.strptime(end_date, '%Y-%m-%d').date()
        except ValueError:
            pass
    
    # Transaction rows
    for booking in bookings:
        # Service items breakdown
        if booking.id not in cross_period_booking_ids:
            if booking.service_items:
                for idx, service_item in enumerate(booking.service_items):
                    running_balance += (service_item.amount or 0)
                    
                    # Date
                    ws[f'A{row}'] = service_item.start_date.strftime('%b %d, %Y') if service_item.start_date else (booking.created_at.strftime('%b %d, %Y') if booking.created_at else '-')
                    
                    # Booking ref (only first row)
                    if idx == 0:
                        ws[f'B{row}'] = f"{booking.reference_number}\n{booking.status}"
                    
                    # Invoice (only first row)
                    if idx == 0 and booking.invoice_number:
                        ws[f'C{row}'] = booking.invoice_number
                    
                    # Description
                    desc = service_item.service_type
                    if service_item.confirmation and service_item.confirmation.supplier:
                        desc += f"\nSupplier: {service_item.confirmation.supplier.name}"
                    if service_item.description:
                        desc += f"\n{service_item.description}"
                    if service_item.start_date and service_item.end_date:
                        desc += f"\n{service_item.start_date.strftime('%b %d')} - {service_item.end_date.strftime('%b %d, %Y')}"
                    ws[f'D{row}'] = desc
                    
                    # Charges
                    ws[f'E{row}'] = service_item.amount or 0
                    ws[f'E{row}'].number_format = '$#,##0.00'
                    ws[f'E{row}'].alignment = right_align
                    
                    # Balance
                    ws[f'H{row}'] = running_balance
                    ws[f'H{row}'].number_format = '$#,##0.00'
                    ws[f'H{row}'].alignment = right_align
                    
                    row += 1
            else:
                # No service items
                running_balance += (booking.total_amount or 0)
                ws[f'A{row}'] = booking.created_at.strftime('%b %d, %Y') if booking.created_at else '-'
                ws[f'B{row}'] = f"{booking.reference_number}\n{booking.status}"
                if booking.invoice_number:
                    ws[f'C{row}'] = booking.invoice_number
                ws[f'D{row}'] = "Travel booking"
                ws[f'E{row}'] = booking.total_amount or 0
                ws[f'E{row}'].number_format = '$#,##0.00'
                ws[f'E{row}'].alignment = right_align
                ws[f'H{row}'] = running_balance
                ws[f'H{row}'].number_format = '$#,##0.00'
                ws[f'H{row}'].alignment = right_align
                row += 1
        
        # Payments
        for payment in booking.payments:
            if payment.payment_date:
                show_payment = True
                if start_date_obj and payment.payment_date < start_date_obj:
                    show_payment = False
                if end_date_obj and payment.payment_date > end_date_obj:
                    show_payment = False
                if show_payment:
                    running_balance -= payment.amount
                    ws[f'A{row}'] = payment.payment_date.strftime('%b %d, %Y')
                    ws.merge_cells(f'B{row}:D{row}')
                    ws[f'B{row}'] = f"Payment received - {payment.payment_method}"
                    if payment.notes:
                        ws[f'B{row}'].value += f"\n{payment.notes}"
                    ws[f'F{row}'] = payment.amount
                    ws[f'F{row}'].number_format = '$#,##0.00'
                    ws[f'F{row}'].alignment = right_align
                    ws[f'F{row}'].font = Font(bold=True, color="008000")
                    ws[f'H{row}'] = running_balance
                    ws[f'H{row}'].number_format = '$#,##0.00'
                    ws[f'H{row}'].alignment = right_align
                    row += 1
        
        # Credit memos
        credit_memos = Invoice.query.filter_by(booking_id=booking.id, is_credit_memo=True).all()
        for memo in credit_memos:
            if memo.invoice_date:
                show_memo = True
                if start_date_obj and memo.invoice_date < start_date_obj:
                    show_memo = False
                if end_date_obj and memo.invoice_date > end_date_obj:
                    show_memo = False
                if show_memo:
                    running_balance -= abs(memo.total_amount)
                    ws[f'A{row}'] = memo.invoice_date.strftime('%b %d, %Y')
                    ws.merge_cells(f'B{row}:D{row}')
                    ws[f'B{row}'] = f"Credit Memo {memo.invoice_number}"
                    if memo.notes:
                        ws[f'B{row}'].value += f"\n{memo.notes}"
                    ws[f'G{row}'] = abs(memo.total_amount)
                    ws[f'G{row}'].number_format = '$#,##0.00'
                    ws[f'G{row}'].alignment = right_align
                    ws[f'G{row}'].font = Font(bold=True, color="FF8C00")
                    ws[f'H{row}'] = running_balance
                    ws[f'H{row}'].number_format = '$#,##0.00'
                    ws[f'H{row}'].alignment = right_align
                    row += 1
    
    # Summary section
    row += 1
    if opening_balance != 0:
        ws[f'F{row}'] = "Opening Balance:"
        ws[f'F{row}'].font = bold_font
        ws[f'H{row}'] = opening_balance
        ws[f'H{row}'].number_format = '$#,##0.00'
        ws[f'H{row}'].alignment = right_align
        row += 1
    
    ws[f'F{row}'] = "Total Charges:"
    ws[f'F{row}'].font = bold_font
    ws[f'H{row}'] = total_invoiced
    ws[f'H{row}'].number_format = '$#,##0.00'
    ws[f'H{row}'].alignment = right_align
    row += 1
    
    ws[f'F{row}'] = "Total Payments:"
    ws[f'F{row}'].font = bold_font
    ws[f'H{row}'] = total_paid
    ws[f'H{row}'].number_format = '$#,##0.00'
    ws[f'H{row}'].alignment = right_align
    row += 1
    
    ws[f'F{row}'] = "Total Credits:"
    ws[f'F{row}'].font = bold_font
    ws[f'H{row}'] = total_credits
    ws[f'H{row}'].number_format = '$#,##0.00'
    ws[f'H{row}'].alignment = right_align
    row += 1
    
    ws[f'F{row}'] = "BALANCE DUE:"
    ws[f'F{row}'].font = Font(bold=True, size=12)
    ws[f'H{row}'] = balance_due
    ws[f'H{row}'].number_format = '$#,##0.00'
    ws[f'H{row}'].alignment = right_align
    ws[f'H{row}'].font = Font(bold=True, size=12)
    
    # Adjust column widths
    ws.column_dimensions['A'].width = 15
    ws.column_dimensions['B'].width = 15
    ws.column_dimensions['C'].width = 15
    ws.column_dimensions['D'].width = 40
    ws.column_dimensions['E'].width = 12
    ws.column_dimensions['F'].width = 12
    ws.column_dimensions['G'].width = 12
    ws.column_dimensions['H'].width = 12
    
    # Save to BytesIO
    excel_buffer = io.BytesIO()
    wb.save(excel_buffer)
    excel_buffer.seek(0)
    
    filename = f"Statement_{customer.name.replace(' ', '_')}_{datetime.utcnow().strftime('%Y%m%d')}.xlsx"
    
    return send_file(
        excel_buffer,
        as_attachment=True,
        download_name=filename,
        mimetype='application/vnd.openxmlformats-officedocument.spreadsheetml.sheet'
    )