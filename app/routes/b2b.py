from flask import Blueprint, render_template, request, redirect, url_for, flash, jsonify, send_file
from flask_login import login_required, current_user
from app import db
from app.models.booking import Booking
from app.models import STATUS_CONFIRMED, STATUS_IN_PROGRESS
from app.models.customer import Customer
from app.models.service import ServiceItem
from app.models.invoice import AgencyInvoice, AgencyInvoicePayment, AgencyPrepayment, AgencyDebit, AgencyDebitPayment, PaymentReceipt
from app.models.billing_period import BillingPeriod
from datetime import datetime, timedelta
from dateutil.relativedelta import relativedelta
import io
import os
import json
from reportlab.pdfgen import canvas
from reportlab.lib.pagesizes import letter, landscape
from reportlab.lib import colors
from reportlab.platypus import SimpleDocTemplate, Table, TableStyle, Paragraph, Spacer, Image
from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
from reportlab.lib.units import inch
from docx import Document
from docx.shared import Inches, Pt, RGBColor
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.oxml.parser import OxmlElement
from docx.oxml.ns import qn
from openpyxl import Workbook
from openpyxl.styles import Font, Alignment, PatternFill, Border, Side
from openpyxl.utils import get_column_letter

b2b_bp = Blueprint('b2b', __name__, url_prefix='/b2b')


def _get_rolling_previous_balance(invoice):
    """Calculate rolling previous balance for an invoice.
    Uses open-item approach: sums only genuinely unpaid previous invoices (positive outstanding).
    Uses smart accounting: underpaid invoices contribute their full positive outstanding;
    overpaid invoices only contribute the portion NOT formally captured as prepayments
    (raw uncaptured overpayments offset other balances; captured ones are tracked separately).
    Returns (debit_balance, credit_balance) tuple."""
    debit_memo_balance = AgencyDebit.get_agency_debit_balance(invoice.agency_id)

    all_prior_invoices = AgencyInvoice.query.filter(
        AgencyInvoice.agency_id == invoice.agency_id,
        AgencyInvoice.invoice_date < invoice.invoice_date
    ).order_by(AgencyInvoice.invoice_date.asc()).all()

    all_prepayments = AgencyPrepayment.query.filter_by(agency_id=invoice.agency_id).all()

    # Build map: payment_id -> total prepayment amount formally generated from that payment
    payment_prepayment_map = {}
    for prep in all_prepayments:
        if prep.source_payment_id:
            pid = prep.source_payment_id
            payment_prepayment_map[pid] = payment_prepayment_map.get(pid, 0.0) + prep.amount

    rolling_balance = float(debit_memo_balance)
    for prev_inv in all_prior_invoices:
        paid = sum(p.amount for p in prev_inv.payments)
        net = prev_inv.total_amount - paid
        if net >= 0:
            rolling_balance += net
        else:
            # Overpaid: only the portion NOT captured as formal prepayments offsets other balances
            prepayments_generated = sum(payment_prepayment_map.get(p.id, 0.0) for p in prev_inv.payments)
            overpayment = abs(net)
            captured = min(overpayment, prepayments_generated)
            rolling_balance -= (overpayment - captured)

    debit_balance = max(0.0, rolling_balance)

    invoice_payment_ids = [p.id for p in invoice.payments]
    credit_balance = sum(
        max(0.0, p.get_available_balance()) for p in all_prepayments
        if p.source_payment_id not in invoice_payment_ids
    )

    return debit_balance, credit_balance


def _get_rolling_balance_for_period(agency_id, current_period):
    """Calculate rolling previous balance for a single agency (used by invoice detail pages).
    For bulk/summary use _calculate_all_rolling_balances instead."""
    from sqlalchemy import func as _func
    # Debit balance
    debit_rows = db.session.query(
        AgencyDebit.amount,
        _func.coalesce(_func.sum(AgencyDebitPayment.amount), 0).label('paid_amount')
    ).outerjoin(AgencyDebitPayment, AgencyDebit.id == AgencyDebitPayment.agency_debit_id
    ).filter(AgencyDebit.agency_id == agency_id
    ).group_by(AgencyDebit.id, AgencyDebit.amount).all()
    debit_balance = sum(max(0.0, float(r.amount) - float(r.paid_amount)) for r in debit_rows)

    # Prior invoices with total paid
    prior_inv_rows = db.session.query(
        AgencyInvoice.id,
        AgencyInvoice.total_amount,
        _func.coalesce(_func.sum(AgencyInvoicePayment.amount), 0).label('paid_amount')
    ).outerjoin(AgencyInvoicePayment, AgencyInvoice.id == AgencyInvoicePayment.agency_invoice_id
    ).filter(AgencyInvoice.agency_id == agency_id,
             AgencyInvoice.billing_period_id != current_period.id
    ).group_by(AgencyInvoice.id, AgencyInvoice.total_amount).all()

    # Payment -> prepayment map
    prep_rows = db.session.query(
        AgencyPrepayment.source_payment_id,
        AgencyPrepayment.amount
    ).filter(AgencyPrepayment.agency_id == agency_id,
             AgencyPrepayment.source_payment_id != None).all()
    payment_prepayment_map = {}
    for r in prep_rows:
        payment_prepayment_map[r.source_payment_id] = payment_prepayment_map.get(r.source_payment_id, 0.0) + float(r.amount)

    # Payment id -> invoice id for prior invoices
    inv_ids = [r.id for r in prior_inv_rows]
    pay_rows = db.session.query(
        AgencyInvoicePayment.id,
        AgencyInvoicePayment.agency_invoice_id
    ).filter(AgencyInvoicePayment.agency_invoice_id.in_(inv_ids)).all() if inv_ids else []
    inv_payment_ids = {}
    for r in pay_rows:
        inv_payment_ids.setdefault(r.agency_invoice_id, []).append(r.id)

    rolling_balance = debit_balance
    for inv in prior_inv_rows:
        net = float(inv.total_amount) - float(inv.paid_amount)
        if net >= 0:
            rolling_balance += net
        else:
            pids = inv_payment_ids.get(inv.id, [])
            prepayments_generated = sum(payment_prepayment_map.get(pid, 0.0) for pid in pids)
            overpayment = abs(net)
            captured = min(overpayment, prepayments_generated)
            rolling_balance -= (overpayment - captured)

    return max(0.0, rolling_balance)


def _calculate_all_rolling_balances(agency_ids, current_period):
    """Bulk-calculate rolling balances for ALL agencies in ~4 queries instead of N*4."""
    from sqlalchemy import func as _func
    if not agency_ids:
        return {}

    agency_id_list = list(agency_ids)

    # Q1: Debit balances for all agencies
    debit_rows = db.session.query(
        AgencyDebit.agency_id,
        AgencyDebit.amount,
        _func.coalesce(_func.sum(AgencyDebitPayment.amount), 0).label('paid_amount')
    ).outerjoin(AgencyDebitPayment, AgencyDebit.id == AgencyDebitPayment.agency_debit_id
    ).filter(AgencyDebit.agency_id.in_(agency_id_list)
    ).group_by(AgencyDebit.id, AgencyDebit.agency_id, AgencyDebit.amount).all()

    rolling_balances = {aid: 0.0 for aid in agency_id_list}
    for r in debit_rows:
        outstanding = max(0.0, float(r.amount) - float(r.paid_amount))
        rolling_balances[r.agency_id] += outstanding

    # Q2: All prior invoices + their total paid amounts for all agencies
    prior_inv_rows = db.session.query(
        AgencyInvoice.id,
        AgencyInvoice.agency_id,
        AgencyInvoice.total_amount,
        _func.coalesce(_func.sum(AgencyInvoicePayment.amount), 0).label('paid_amount')
    ).outerjoin(AgencyInvoicePayment, AgencyInvoice.id == AgencyInvoicePayment.agency_invoice_id
    ).filter(AgencyInvoice.agency_id.in_(agency_id_list),
             AgencyInvoice.billing_period_id != current_period.id
    ).group_by(AgencyInvoice.id, AgencyInvoice.agency_id, AgencyInvoice.total_amount).all()

    prior_inv_ids = [r.id for r in prior_inv_rows]

    # Q3: Payment id -> invoice id for those prior invoices
    inv_payment_ids = {}  # invoice_id -> [payment_id, ...]
    if prior_inv_ids:
        pay_rows = db.session.query(
            AgencyInvoicePayment.id,
            AgencyInvoicePayment.agency_invoice_id
        ).filter(AgencyInvoicePayment.agency_invoice_id.in_(prior_inv_ids)).all()
        for r in pay_rows:
            inv_payment_ids.setdefault(r.agency_invoice_id, []).append(r.id)

    # Q4: Prepayments with source_payment_id for all agencies
    prep_rows = db.session.query(
        AgencyPrepayment.source_payment_id,
        AgencyPrepayment.amount
    ).filter(AgencyPrepayment.agency_id.in_(agency_id_list),
             AgencyPrepayment.source_payment_id != None).all()
    payment_prepayment_map = {}
    for r in prep_rows:
        pid = r.source_payment_id
        payment_prepayment_map[pid] = payment_prepayment_map.get(pid, 0.0) + float(r.amount)

    # Calculate rolling balance per agency using smart accounting
    for inv in prior_inv_rows:
        net = float(inv.total_amount) - float(inv.paid_amount)
        if net >= 0:
            rolling_balances[inv.agency_id] += net
        else:
            pids = inv_payment_ids.get(inv.id, [])
            prepayments_generated = sum(payment_prepayment_map.get(pid, 0.0) for pid in pids)
            overpayment = abs(net)
            captured = min(overpayment, prepayments_generated)
            rolling_balances[inv.agency_id] -= (overpayment - captured)

    return {aid: max(0.0, bal) for aid, bal in rolling_balances.items()}

@b2b_bp.route('/')
@login_required
def dashboard():
    """B2B Dashboard showing agencies and recent bookings"""
    from sqlalchemy import func
    from app.models.billing_period import BillingPeriod
    
    # Get selected period or default to current
    period_id = request.args.get('period_id')
    if period_id:
        current_period = BillingPeriod.query.get_or_404(period_id)
    else:
        current_period = BillingPeriod.get_or_create_current()
    
    # Get all billing periods for dropdown
    billing_periods = BillingPeriod.query.order_by(
        BillingPeriod.year.desc(),
        BillingPeriod.month.desc()
    ).all()
    
    # Get all agency customers
    agencies = Customer.query.filter(
        (Customer.customer_type == 'Agency') | (Customer.customer_type == 'Corporate')
    ).order_by(Customer.first_name).all()
    
    # Calculate stats by agency for current period
    agency_stats_raw = db.session.query(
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
    
    # Calculate TOTAL outstanding balances across ALL periods
    # Must calculate per-invoice outstanding (capped at 0) to avoid double-counting overpayments
    all_invoices = db.session.query(
        AgencyInvoice.agency_id,
        AgencyInvoice.id,
        AgencyInvoice.total_amount
    ).all()
    
    # Get payments per invoice
    invoice_payments = db.session.query(
        AgencyInvoicePayment.agency_invoice_id,
        func.sum(AgencyInvoicePayment.amount).label('paid_amount')
    ).group_by(AgencyInvoicePayment.agency_invoice_id).all()
    invoice_payment_dict = {row.agency_invoice_id: float(row.paid_amount or 0) for row in invoice_payments}
    
    # Check which agencies have invoices for current period
    current_period_invoices = db.session.query(
        AgencyInvoice.agency_id
    ).filter(
        AgencyInvoice.billing_period_id == current_period.id
    ).all()
    agencies_with_current_invoice = {row.agency_id for row in current_period_invoices}
    
    # Check which agencies have uninvoiced bookings in current period
    # (bookings in current period that are not part of any invoice)
    from sqlalchemy import or_, case, literal_column
    uninvoiced_b2b = db.session.query(
        Booking.customer_id.label('agency_id'),
        func.sum(Booking.total_amount).label('uninvoiced_amount')
    ).filter(
        Booking.billing_period_id == current_period.id,
        Booking.booking_source == 'B2B',
        Booking.agency_invoice_id.is_(None),
        Booking.status == 'CONFIRMED'
    ).group_by(Booking.customer_id).all()
    
    uninvoiced_retail_via_agency = db.session.query(
        Booking.billing_agency_id.label('agency_id'),
        func.sum(Booking.total_amount).label('uninvoiced_amount')
    ).filter(
        Booking.billing_period_id == current_period.id,
        Booking.billing_agency_id.isnot(None),
        Booking.booking_source != 'B2B',
        Booking.agency_invoice_id.is_(None),
        Booking.status == 'CONFIRMED'
    ).group_by(Booking.billing_agency_id).all()
    
    uninvoiced_dict = {}
    for row in uninvoiced_b2b:
        uninvoiced_dict[row.agency_id] = uninvoiced_dict.get(row.agency_id, 0) + float(row.uninvoiced_amount or 0)
    for row in uninvoiced_retail_via_agency:
        uninvoiced_dict[row.agency_id] = uninvoiced_dict.get(row.agency_id, 0) + float(row.uninvoiced_amount or 0)
    
    # Build total outstanding balance lookup across all periods
    # CRITICAL: sum totals and payments separately, then subtract — never sum max(0, each invoice)
    # because that would discard credits that should offset other outstanding amounts.
    total_outstanding_dict = {}
    for invoice in all_invoices:
        agency_id = invoice.agency_id
        invoice_amt = float(invoice.total_amount or 0)
        paid_amt = invoice_payment_dict.get(invoice.id, 0)

        if agency_id not in total_outstanding_dict:
            total_outstanding_dict[agency_id] = {
                'total_invoice_amount': 0,
                'total_paid_amount': 0,
                'total_outstanding': 0,
                'has_any_invoice': True
            }
        total_outstanding_dict[agency_id]['total_invoice_amount'] += invoice_amt
        total_outstanding_dict[agency_id]['total_paid_amount'] += paid_amt

    # Compute net outstanding after accumulating all invoices and payments
    for agency_id, data in total_outstanding_dict.items():
        data['total_outstanding'] = data['total_invoice_amount'] - data['total_paid_amount']
    
    # PRE-CALCULATE all debit and prepayment balances in BULK to avoid N+1 queries
    # Get all agency IDs we need to calculate for
    agency_ids = [stat.id for stat in agency_stats_raw]
    
    # Bulk query for debit balances: sum(debit.amount) - sum(debit_payments.amount) per agency
    debit_totals = db.session.query(
        AgencyDebit.agency_id,
        func.coalesce(func.sum(AgencyDebit.amount), 0).label('total_debit')
    ).filter(AgencyDebit.agency_id.in_(agency_ids)).group_by(AgencyDebit.agency_id).all()
    debit_dict = {row.agency_id: float(row.total_debit or 0) for row in debit_totals}
    
    # Get debit payments per agency
    debit_payments = db.session.query(
        AgencyDebit.agency_id,
        func.coalesce(func.sum(AgencyDebitPayment.amount), 0).label('paid_amount')
    ).join(AgencyDebitPayment, AgencyDebit.id == AgencyDebitPayment.agency_debit_id
    ).filter(AgencyDebit.agency_id.in_(agency_ids)).group_by(AgencyDebit.agency_id).all()
    debit_paid_dict = {row.agency_id: float(row.paid_amount or 0) for row in debit_payments}
    
    # Bulk query for prepayment balances - calculate AVAILABLE credit (total - allocated)
    # Total prepayments per agency
    prepayment_totals = db.session.query(
        AgencyPrepayment.agency_id,
        func.coalesce(func.sum(AgencyPrepayment.amount), 0).label('total')
    ).filter(
        AgencyPrepayment.agency_id.in_(agency_ids)
    ).group_by(AgencyPrepayment.agency_id).all()
    prepayment_total_dict = {row.agency_id: float(row.total or 0) for row in prepayment_totals}
    
    # Allocated prepayments (used as invoice payments)
    prepayment_allocated = db.session.query(
        AgencyPrepayment.agency_id,
        func.coalesce(func.sum(AgencyInvoicePayment.amount), 0).label('allocated')
    ).join(AgencyInvoicePayment, AgencyPrepayment.id == AgencyInvoicePayment.prepayment_id
    ).filter(
        AgencyPrepayment.agency_id.in_(agency_ids)
    ).group_by(AgencyPrepayment.agency_id).all()
    prepayment_allocated_dict = {row.agency_id: float(row.allocated or 0) for row in prepayment_allocated}
    
    # Available credit = total prepayments - allocated prepayments
    prepayment_dict = {}
    for agency_id in agency_ids:
        total = prepayment_total_dict.get(agency_id, 0)
        allocated = prepayment_allocated_dict.get(agency_id, 0)
        prepayment_dict[agency_id] = max(0, total - allocated)
    
    # Enrich agency_stats with payment status info
    agency_stats = []
    for stat in agency_stats_raw:
        outstanding_data = total_outstanding_dict.get(stat.id, {
            'total_invoice_amount': 0,
            'total_paid_amount': 0,
            'total_outstanding': 0,
            'has_any_invoice': False
        })
        
        # Check if agency has uninvoiced bookings in current period
        uninvoiced_amount = uninvoiced_dict.get(stat.id, 0)
        has_current_invoice = stat.id in agencies_with_current_invoice
        
        # Get previous debit balance from pre-calculated dict
        total_debit = debit_dict.get(stat.id, 0)
        paid_debit = debit_paid_dict.get(stat.id, 0)
        previous_debit = max(0, total_debit - paid_debit)
        
        # Get available prepayment credits from pre-calculated dict
        available_credit = prepayment_dict.get(stat.id, 0)
        
        # Net outstanding = unpaid invoices + previous debit - available credits
        total_owed = outstanding_data['total_outstanding'] + previous_debit - available_credit
        
        # Determine payment status:
        # - has_uninvoiced: current period bookings not yet invoiced
        # - total_owed: unpaid invoice amounts + previous debits
        agency_stats.append({
            'id': stat.id,
            'first_name': stat.first_name,
            'last_name': stat.last_name,
            'company_name': stat.company_name,
            'booking_count': stat.booking_count,
            'total_revenue': float(stat.total_revenue),
            'total_outstanding': total_owed,
            'previous_debit': previous_debit,
            'invoice_outstanding': outstanding_data['total_outstanding'],
            'has_any_invoice': outstanding_data['has_any_invoice'] or previous_debit > 0,
            'has_current_invoice': has_current_invoice,
            'uninvoiced_amount': uninvoiced_amount,
            'total_invoice_amount': outstanding_data['total_invoice_amount'],
            'total_paid_amount': outstanding_data['total_paid_amount']
        })
    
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
                         current_period=current_period,
                         billing_periods=billing_periods)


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
        
        if not billing_period_id or not agency_id:
            flash('Please select both agency and billing period', 'danger')
            return redirect(url_for('b2b.quick_add'))
        
        agency = Customer.query.get_or_404(agency_id)
        
        # Get all form arrays - Flask receives [] notation as lists
        service_types = request.form.getlist('service_type[]')
        descriptions = request.form.getlist('description[]')
        amounts = request.form.getlist('amount[]')
        lead_guests = request.form.getlist('lead_guest[]')
        start_dates = request.form.getlist('start_date[]')
        end_dates = request.form.getlist('end_date[]')
        
        booking_count = 0
        
        for i in range(len(service_types)):
            service_type = service_types[i] if i < len(service_types) else ''
            description = descriptions[i].strip() if i < len(descriptions) else ''
            amount_str = amounts[i] if i < len(amounts) else '0'
            lead_guest = lead_guests[i].strip() if i < len(lead_guests) else ''
            start_date = start_dates[i] if i < len(start_dates) else ''
            end_date = end_dates[i] if i < len(end_dates) else ''
            
            # Skip empty rows
            if not service_type or not description:
                continue
            
            try:
                amount = float(amount_str) if amount_str else 0.0
            except ValueError:
                amount = 0.0
            
            # Parse dates
            from datetime import datetime
            parsed_start = None
            parsed_end = None
            if start_date:
                try:
                    parsed_start = datetime.strptime(start_date, '%Y-%m-%d').date()
                except ValueError:
                    pass
            if end_date:
                try:
                    parsed_end = datetime.strptime(end_date, '%Y-%m-%d').date()
                except ValueError:
                    pass
            
            # Generate B2B reference number
            reference_number = Booking.generate_b2b_reference_number()
            
            # Create booking
            # Get user_id safely (handle anonymous user)
            user_id = current_user.id if current_user.is_authenticated else None
            booking = Booking(
                reference_number=reference_number,
                customer_id=agency_id,
                booking_source='B2B',
                status=STATUS_IN_PROGRESS,  # B2B bookings start IN_PROGRESS so services can be confirmed
                billing_period_id=billing_period_id,
                total_amount=amount,
                user_id=user_id
            )
            
            # Add lead guest if provided
            if lead_guest:
                parts = lead_guest.split(' ', 1)
                booking.lead_guest_first_name = parts[0] if len(parts) > 0 else ''
                booking.lead_guest_last_name = parts[1] if len(parts) > 1 else ''
            
            db.session.add(booking)
            db.session.flush()  # Get the booking ID
            
            # Create service item with dates
            service_item = ServiceItem(
                booking_id=booking.id,
                service_type=service_type,
                description=description,
                amount=amount,
                start_date=parsed_start,
                end_date=parsed_end
            )
            db.session.add(service_item)
            
            booking_count += 1
        
        if booking_count == 0:
            flash('No valid bookings to create', 'warning')
            return redirect(url_for('b2b.quick_add'))
        
        db.session.commit()
        
        flash(f'Successfully created {booking_count} booking(s) for {agency.name}', 'success')
        return redirect(url_for('b2b.agency_detail', agency_id=agency_id, period_id=billing_period_id))
        
    except Exception as e:
        db.session.rollback()
        flash(f'Error creating bookings: {str(e)}', 'danger')
        return redirect(url_for('b2b.quick_add'))


@b2b_bp.route('/agency/<int:agency_id>')
@login_required

def agency_detail(agency_id):
    """Agency detail page showing bookings and quick add"""
    from app.models.billing_period import BillingPeriod
    
    agency = Customer.query.get_or_404(agency_id)
    
    if agency.customer_type not in ['Agency', 'Corporate']:
        flash('Not a valid agency', 'danger')
        return redirect(url_for('b2b.dashboard'))
    
    # Get selected period or default to current
    period_id = request.args.get('period_id')
    if period_id:
        current_period = BillingPeriod.query.get_or_404(period_id)
    else:
        current_period = BillingPeriod.get_or_create_current()
    
    # Get all billing periods
    billing_periods = BillingPeriod.query.order_by(
        BillingPeriod.year.desc(),
        BillingPeriod.month.desc()
    ).all()
    
    # Get B2B bookings for this agency in the selected period
    from sqlalchemy.orm import joinedload
    from sqlalchemy import or_
    bookings = Booking.query.filter(
        or_(
            db.and_(
                Booking.customer_id == agency_id,
                Booking.booking_source == 'B2B'
            ),
            Booking.billing_agency_id == agency_id
        ),
        Booking.billing_period_id == current_period.id
    ).options(joinedload(Booking.service_items)).order_by(Booking.created_at.desc()).all()
    
    # Calculate stats
    total_bookings = len(bookings)
    total_revenue = sum(b.total_amount for b in bookings)
    
    credit_balance = AgencyPrepayment.get_agency_credit_balance(agency_id)
    
    debit_balance = AgencyDebit.get_agency_debit_balance(agency_id)
    
    previous_balance = _get_rolling_balance_for_period(agency_id, current_period)
    
    period_invoice = AgencyInvoice.query.filter_by(
        agency_id=agency_id,
        billing_period_id=current_period.id
    ).first()
    has_invoice = period_invoice is not None
    
    period_invoice_payments = 0
    if period_invoice:
        period_invoice_payments = sum(p.amount for p in period_invoice.payments)
    
    from datetime import datetime
    today = datetime.now().strftime('%Y-%m-%d')
    
    total_outstanding = previous_balance
    
    return render_template('b2b/agency_detail.html',
                         agency=agency,
                         bookings=bookings,
                         total_bookings=total_bookings,
                         total_revenue=total_revenue,
                         current_period=current_period,
                         billing_periods=billing_periods,
                         credit_balance=credit_balance,
                         debit_balance=debit_balance,
                         previous_balance=previous_balance,
                         total_outstanding=total_outstanding,
                         has_invoice=has_invoice,
                         period_invoice=period_invoice,
                         period_invoice_payments=period_invoice_payments,
                         today=today)


@b2b_bp.route('/agency/<int:agency_id>/add-service', methods=['POST'])
@login_required

def add_service(agency_id):
    """Create a new booking with a service for an agency"""
    try:
        from app.models.billing_period import BillingPeriod
        
        service_type = request.form.get('service_type')
        period_id = request.form.get('period_id')
        
        if not all([agency_id, service_type, period_id]):
            flash('Missing required information', 'danger')
            return redirect(url_for('b2b.dashboard'))
        
        # Verify agency exists
        agency = Customer.query.get_or_404(agency_id)
        
        # Generate B2B reference number
        reference_number = Booking.generate_b2b_reference_number()
        
        # Create booking
        # Get user_id safely (handle anonymous user)
        user_id = current_user.id if current_user.is_authenticated else None
        booking = Booking(
            reference_number=reference_number,
            customer_id=agency_id,
            booking_source='B2B',
            status=STATUS_IN_PROGRESS,  # B2B bookings start IN_PROGRESS so services can be confirmed
            billing_period_id=period_id,
            total_amount=0,  # Will be set when service is confirmed
            user_id=user_id
        )
        db.session.add(booking)
        db.session.flush()
        
        # Create service item
        service_item = ServiceItem(
            booking_id=booking.id,
            service_type=service_type,
            description=f'{service_type} Service',
            amount=0
        )
        db.session.add(service_item)
        db.session.commit()
        
        # Redirect to confirmation page
        return redirect(url_for('booking.confirm_service', item_id=service_item.id))
        
    except Exception as e:
        db.session.rollback()
        flash(f'Error creating service: {str(e)}', 'danger')
        return redirect(url_for('b2b.dashboard'))


@b2b_bp.route('/agencies')
@login_required

def agencies():
    """List all B2B agencies"""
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
    
    # Get unbilled B2B bookings for this agency
    unbilled_b2b = Booking.query.filter_by(
        customer_id=agency_id,
        booking_source='B2B',
        agency_invoice_id=None,
        status=STATUS_CONFIRMED
    ).all()
    
    # Also get unbilled retail bookings billed through this agency
    unbilled_agency_billed = Booking.query.filter(
        Booking.billing_agency_id == agency_id,
        Booking.agency_invoice_id == None,
        Booking.status == STATUS_CONFIRMED
    ).all()
    
    # Combine (avoid duplicates)
    seen_ids = set()
    unbilled_bookings = []
    for b in unbilled_b2b + unbilled_agency_billed:
        if b.id not in seen_ids:
            unbilled_bookings.append(b)
            seen_ids.add(b.id)
    
    return render_template('b2b/agency_invoices.html',
                         agency=agency,
                         invoices=invoices,
                         unbilled_bookings=unbilled_bookings)


@b2b_bp.route('/period/<int:period_id>/close', methods=['POST'])
@login_required

def close_period(period_id):
    """Close a billing period - no new bookings can be added"""
    period = BillingPeriod.query.get_or_404(period_id)
    
    if period.status == 'CLOSED':
        flash('Period is already closed', 'warning')
    else:
        period.status = 'CLOSED'
        period.closed_at = datetime.utcnow()
        db.session.commit()
        flash(f'Billing period {period.period_name} has been closed', 'success')
    
    # Redirect back to the agency detail page
    # Get any booking from this period to find the agency
    booking = Booking.query.filter_by(billing_period_id=period_id).first()
    if booking:
        return redirect(url_for('b2b.agency_detail', agency_id=booking.customer_id, period_id=period_id))
    return redirect(url_for('b2b.dashboard'))


@b2b_bp.route('/period/<int:period_id>/open', methods=['POST'])
@login_required

def open_period(period_id):
    """Reopen a closed billing period"""
    period = BillingPeriod.query.get_or_404(period_id)
    
    if period.status == 'OPEN':
        flash('Period is already open', 'warning')
    else:
        period.status = 'OPEN'
        period.closed_at = None
        db.session.commit()
        flash(f'Billing period {period.period_name} has been reopened', 'success')
    
    # Redirect back to the agency detail page
    booking = Booking.query.filter_by(billing_period_id=period_id).first()
    if booking:
        return redirect(url_for('b2b.agency_detail', agency_id=booking.customer_id, period_id=period_id))
    return redirect(url_for('b2b.dashboard'))


@b2b_bp.route('/invoice/generate', methods=['POST'])
@login_required

def generate_invoice():
    """Generate monthly consolidated invoice for an agency for the current billing period
    Allows regeneration until the billing period is closed"""
    try:
        agency_id = request.form.get('agency_id')
        billing_period_id = request.form.get('billing_period_id')
        
        if not agency_id:
            flash('Agency ID is required', 'danger')
            return redirect(url_for('b2b.dashboard'))
        
        agency = Customer.query.get_or_404(agency_id)
        
        # Get the billing period (use provided or current)
        if billing_period_id:
            billing_period = BillingPeriod.query.get_or_404(billing_period_id)
        else:
            billing_period = BillingPeriod.get_or_create_current()
        
        # Check if billing period is closed - prevent invoice generation if closed
        if billing_period.status == 'CLOSED':
            flash(f'Cannot generate invoice: Billing period {billing_period.period_name} is CLOSED', 'danger')
            return redirect(url_for('b2b.agency_detail', agency_id=agency_id, period_id=billing_period.id))
        
        # Calculate period dates from billing period
        period_start = datetime(billing_period.year, billing_period.month, 1).date()
        # Get last day of the month
        if billing_period.month == 12:
            period_end = datetime(billing_period.year + 1, 1, 1).date() - timedelta(days=1)
        else:
            period_end = datetime(billing_period.year, billing_period.month + 1, 1).date() - timedelta(days=1)
        
        # Get all confirmed B2B bookings for this agency in the billing period
        # NOTE: We allow regeneration, so we don't filter by agency_invoice_id
        b2b_bookings = Booking.query.filter(
            Booking.customer_id == agency_id,
            Booking.booking_source == 'B2B',
            Booking.status == STATUS_CONFIRMED,
            Booking.billing_period_id == billing_period.id
        ).all()
        
        # Also get retail bookings billed through this agency
        agency_billed_bookings = Booking.query.filter(
            Booking.billing_agency_id == agency_id,
            Booking.status == STATUS_CONFIRMED,
            Booking.billing_period_id == billing_period.id
        ).all()
        
        # Combine both lists (avoid duplicates)
        booking_ids_seen = set()
        bookings = []
        for b in b2b_bookings + agency_billed_bookings:
            if b.id not in booking_ids_seen:
                bookings.append(b)
                booking_ids_seen.add(b.id)
        
        if not bookings:
            flash(f'No confirmed bookings found for {billing_period.period_name}', 'warning')
            return redirect(url_for('b2b.agency_detail', agency_id=agency_id, period_id=billing_period.id))
        
        # Check if there's an existing invoice for this agency/period
        existing_invoice = AgencyInvoice.query.filter(
            AgencyInvoice.agency_id == agency_id,
            AgencyInvoice.billing_period_id == billing_period.id
        ).first()
        
        if existing_invoice:
            # Update existing invoice instead of creating a new one
            agency_invoice = existing_invoice
            # Unlink old bookings first
            for booking in bookings:
                booking.agency_invoice_id = None
            db.session.flush()
            flash(f'Updating existing invoice {agency_invoice.invoice_number} for {billing_period.period_name}', 'info')
        else:
            # Create new agency invoice only if none exists
            invoice_number = AgencyInvoice.generate_invoice_number()
            agency_invoice = AgencyInvoice(
                invoice_number=invoice_number,
                agency_id=agency_id,
                billing_period_id=billing_period.id,
                period_start=period_start,
                period_end=period_end,
                payment_status='UNPAID'
            )
            db.session.add(agency_invoice)
            db.session.flush()  # Get invoice ID
        
        # Link bookings to this new invoice
        total_amount = 0
        for booking in bookings:
            booking.agency_invoice_id = agency_invoice.id
            total_amount += booking.total_amount
        
        agency_invoice.total_amount = total_amount
        
        # Calculate opening balance from ALL other invoices
        # Include overpaid invoices (negative outstanding) so overpayments offset underpayments
        previous_invoices = AgencyInvoice.query.filter(
            AgencyInvoice.agency_id == agency_id,
            AgencyInvoice.id != agency_invoice.id
        ).all()
        
        opening_balance = 0.0
        for prev_inv in previous_invoices:
            outstanding = max(0, prev_inv.get_outstanding_balance())
            if outstanding > 0:
                opening_balance += outstanding
        
        # Also include any debit balances not tied to invoices
        debit_balance = AgencyDebit.get_agency_debit_balance(agency_id)
        credit_balance = AgencyPrepayment.get_agency_credit_balance(agency_id)
        net_debits_credits = debit_balance - credit_balance
        
        # Only add net debits if positive (credits reduce opening balance)
        if net_debits_credits > 0:
            opening_balance += net_debits_credits
        elif net_debits_credits < 0:
            # Credits available - reduce opening balance but not below 0
            opening_balance = max(0, opening_balance + net_debits_credits)
        
        # CRITICAL: Save the opening balance to the invoice!
        agency_invoice.opening_balance = opening_balance
        
        db.session.commit()
        
        # Build message with opening balance info
        net_amount = total_amount + opening_balance
        balance_info = ""
        if opening_balance > 0:
            balance_info = f" (includes ${opening_balance:.2f} previous balance)"
        elif opening_balance < 0:
            balance_info = f" (includes ${abs(opening_balance):.2f} credit)"
        
        flash(f'Invoice {agency_invoice.invoice_number} generated for {billing_period.period_name}! Current: ${total_amount:.2f}, Net Due: ${net_amount:.2f}{balance_info}', 'success')
        return redirect(url_for('b2b.invoice_details', invoice_id=agency_invoice.id))
        
    except Exception as e:
        db.session.rollback()
        flash(f'Error generating invoice: {str(e)}', 'danger')
        return redirect(url_for('b2b.dashboard'))


@b2b_bp.route('/agency/<int:agency_id>/statement', methods=['POST'])
@login_required
def generate_statement(agency_id):
    """Generate a statement for outstanding balance when there are no current bookings"""
    try:
        agency = Customer.query.get_or_404(agency_id)
        period_id = request.form.get('period_id')
        
        # Get current period
        if period_id:
            current_period = BillingPeriod.query.get_or_404(period_id)
        else:
            current_period = BillingPeriod.get_or_create_current()
        
        # Get outstanding debit balance
        debit_balance = AgencyDebit.get_agency_debit_balance(agency_id)
        
        # Get net outstanding from ALL invoices from previous periods
        # CRITICAL: net of all invoice totals minus all payments — never cap per invoice
        previous_invoices = AgencyInvoice.query.filter(
            AgencyInvoice.agency_id == agency_id,
            AgencyInvoice.billing_period_id != current_period.id
        ).all()
        unpaid_invoice_balance = sum(inv.get_outstanding_balance() for inv in previous_invoices)

        # Total outstanding
        total_outstanding = debit_balance + unpaid_invoice_balance
        
        if total_outstanding <= 0:
            flash('No outstanding balance to send statement for', 'warning')
            return redirect(url_for('b2b.agency_detail', agency_id=agency_id))
        
        # Calculate period dates
        period_start = datetime(current_period.year, current_period.month, 1).date()
        if current_period.month == 12:
            period_end = datetime(current_period.year + 1, 1, 1).date() - timedelta(days=1)
        else:
            period_end = datetime(current_period.year, current_period.month + 1, 1).date() - timedelta(days=1)
        
        # Check if statement already exists for this period
        existing_invoice = AgencyInvoice.query.filter(
            AgencyInvoice.agency_id == agency_id,
            AgencyInvoice.billing_period_id == current_period.id
        ).first()
        
        if existing_invoice:
            flash(f'Statement already exists for this period: {existing_invoice.invoice_number}', 'info')
            return redirect(url_for('b2b.invoice_details', invoice_id=existing_invoice.id))
        
        # Create a statement invoice with $0 current charges
        invoice_number = AgencyInvoice.generate_invoice_number()
        statement = AgencyInvoice(
            invoice_number=invoice_number,
            agency_id=agency_id,
            billing_period_id=current_period.id,
            period_start=period_start,
            period_end=period_end,
            total_amount=0.0,  # No current charges
            payment_status='UNPAID',
            notes=f'Statement for outstanding balance of ${total_outstanding:.2f}'
        )
        db.session.add(statement)
        db.session.commit()
        
        flash(f'Statement {invoice_number} generated for outstanding balance of ${total_outstanding:.2f}', 'success')
        return redirect(url_for('b2b.invoice_details', invoice_id=statement.id))
        
    except Exception as e:
        db.session.rollback()
        flash(f'Error generating statement: {str(e)}', 'danger')
        return redirect(url_for('b2b.agency_detail', agency_id=agency_id))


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
    
    # Get available prepayments for this agency
    available_prepayments = AgencyPrepayment.get_agency_prepayments_with_balance(invoice.agency_id)
    
    debit_balance, credit_balance = _get_rolling_previous_balance(invoice)
    debit_memo_balance = AgencyDebit.get_agency_debit_balance(invoice.agency_id)
    unpaid_invoice_balance = max(0, debit_balance - debit_memo_balance)

    # Separate payments on THIS invoice into:
    # - carry-forward credits (from invoice overpayments, source_invoice_id set) → show above NET AMOUNT DUE
    # - deposits / cash payments → show as "Total Paid"
    carry_forward_credit = 0.0
    deposits_and_cash_paid = 0.0
    for pmt in invoice.payments:
        if pmt.prepayment_id and pmt.prepayment and pmt.prepayment.source_invoice_id:
            carry_forward_credit += pmt.amount
        else:
            deposits_and_cash_paid += pmt.amount

    # Check for unlinked confirmed bookings that should be on this invoice
    unlinked_bookings = []
    unlinked_total = 0.0
    if invoice.billing_period:
        unlinked_bookings = Booking.query.filter(
            Booking.customer_id == invoice.agency_id,
            Booking.booking_source == 'B2B',
            Booking.status == STATUS_CONFIRMED,
            Booking.billing_period_id == invoice.billing_period_id,
            Booking.agency_invoice_id.is_(None)
        ).all()
        for b in unlinked_bookings:
            unlinked_total += b.total_amount

    return render_template('b2b/invoice_details.html',
                         invoice=invoice,
                         service_items=service_items,
                         available_prepayments=available_prepayments,
                         credit_balance=credit_balance,
                         debit_balance=debit_balance,
                         unpaid_invoice_balance=unpaid_invoice_balance,
                         debit_memo_balance=debit_memo_balance,
                         carry_forward_credit=carry_forward_credit,
                         deposits_and_cash_paid=deposits_and_cash_paid,
                         unlinked_bookings=unlinked_bookings,
                         unlinked_total=unlinked_total,
                         today=datetime.now().strftime('%Y-%m-%d'))


@b2b_bp.route('/invoice/<int:invoice_id>/regenerate', methods=['POST'])
@login_required

def regenerate_invoice(invoice_id):
    """Regenerate an existing invoice (only allowed if billing period is OPEN)"""
    try:
        invoice = AgencyInvoice.query.get_or_404(invoice_id)
        
        # Check if billing period exists and is OPEN
        if not invoice.billing_period:
            flash('Cannot regenerate: Invoice is not linked to a billing period', 'danger')
            return redirect(url_for('b2b.invoice_details', invoice_id=invoice_id))
        
        if invoice.billing_period.status != 'OPEN':
            flash(f'Cannot regenerate: Billing period {invoice.billing_period.period_name} is CLOSED', 'danger')
            return redirect(url_for('b2b.invoice_details', invoice_id=invoice_id))
        
        # Get all confirmed B2B bookings for this agency in the same billing period
        b2b_bookings = Booking.query.filter(
            Booking.customer_id == invoice.agency_id,
            Booking.booking_source == 'B2B',
            Booking.status == STATUS_CONFIRMED,
            Booking.billing_period_id == invoice.billing_period_id
        ).all()
        
        # Also get retail bookings billed through this agency
        agency_billed_bookings = Booking.query.filter(
            Booking.billing_agency_id == invoice.agency_id,
            Booking.status == STATUS_CONFIRMED,
            Booking.billing_period_id == invoice.billing_period_id
        ).all()
        
        # Combine both lists (avoid duplicates)
        booking_ids_seen = set()
        bookings = []
        for b in b2b_bookings + agency_billed_bookings:
            if b.id not in booking_ids_seen:
                bookings.append(b)
                booking_ids_seen.add(b.id)
        
        if not bookings:
            flash('No confirmed bookings found for this period', 'warning')
            return redirect(url_for('b2b.invoice_details', invoice_id=invoice_id))
        
        # Unlink all bookings from this invoice
        for booking in Booking.query.filter_by(agency_invoice_id=invoice.id).all():
            booking.agency_invoice_id = None
        
        db.session.flush()
        
        # Relink the bookings and recalculate total
        total_amount = 0
        for booking in bookings:
            booking.agency_invoice_id = invoice.id
            total_amount += booking.total_amount
        
        invoice.total_amount = total_amount
        invoice.invoice_date = datetime.utcnow()  # Update invoice date
        
        db.session.commit()
        
        flash(f'Invoice {invoice.invoice_number} regenerated successfully! Total: ${total_amount:.2f} ({len(bookings)} bookings)', 'success')
        return redirect(url_for('b2b.invoice_details', invoice_id=invoice_id))
        
    except Exception as e:
        db.session.rollback()
        flash(f'Error regenerating invoice: {str(e)}', 'danger')
        return redirect(url_for('b2b.invoice_details', invoice_id=invoice_id))


@b2b_bp.route('/invoice/<int:invoice_id>/payment', methods=['POST'])
@login_required

def record_payment(invoice_id):
    """Record a payment for an agency invoice - handles overpayments as credit with proper audit trail"""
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
        
        # Get user_id safely (handle anonymous user)
        created_by_id = current_user.id if current_user.is_authenticated else None
        
        # Calculate outstanding balance before this payment
        outstanding_before = invoice.get_outstanding_balance()
        
        # Calculate the FULL outstanding including previous balance from other unpaid invoices/debits
        # This prevents false surplus creation when there's still previous balance owed
        previous_invoices = AgencyInvoice.query.filter(
            AgencyInvoice.agency_id == invoice.agency_id,
            AgencyInvoice.id != invoice.id
        ).all()
        net_previous = sum(inv.get_outstanding_balance() for inv in previous_invoices)
        debit_memo_bal = AgencyDebit.get_agency_debit_balance(invoice.agency_id)
        credit_bal = AgencyPrepayment.get_agency_credit_balance(invoice.agency_id)

        # Net total owed across all obligations (include negative outstanding from overpaid invoices)
        total_net_outstanding = outstanding_before + net_previous + debit_memo_bal - credit_bal
        
        # Surplus only if payment exceeds ALL outstanding obligations (not just this invoice)
        surplus_amount = max(0, amount - total_net_outstanding) if total_net_outstanding > 0 else amount
        
        # ACCOUNTING RULE: Always record the FULL payment amount received
        # This preserves the audit trail and matches bank statements
        payment = AgencyInvoicePayment(
            agency_invoice_id=invoice.id,
            amount=amount,  # Full amount received
            payment_date=payment_date,
            payment_method=payment_method,
            notes=notes,
            created_by_id=created_by_id
        )
        db.session.add(payment)
        db.session.flush()  # Get the payment ID

        # Auto-apply any available credits to cover remaining invoice balance
        # (Credits shown in the NET AMOUNT DUE display must be formally allocated)
        _auto_apply_credits_to_invoice(invoice, payment_date, created_by_id)

        # Create credit/prepayment for surplus amount (if any)
        # This represents the liability - we owe the agency this credit for future invoices
        if surplus_amount > 0:
            credit_note = f"Surplus from invoice {invoice.invoice_number} (Payment ID: {payment.id}, Receipt: ${amount:.2f})"
            if notes:
                credit_note += f" - {notes}"
            
            prepayment = AgencyPrepayment(
                agency_id=invoice.agency_id,
                amount=surplus_amount,
                payment_date=payment_date,
                payment_method=payment_method,
                reference_number=AgencyPrepayment.generate_reference_number(),
                notes=credit_note,
                created_by_id=created_by_id,
                source_payment_id=payment.id,  # Link to original payment for audit trail
                source_invoice_id=invoice.id   # Link to source invoice
            )
            db.session.add(prepayment)
        
        # Update invoice payment status
        invoice.update_payment_status()
        
        # Create payment receipt (use outstanding_before which was captured BEFORE adding the payment)
        receipt = PaymentReceipt.create_for_payment(payment, balance_before=outstanding_before, issued_by_id=created_by_id)
        db.session.add(receipt)
        
        db.session.commit()
        
        # Build success message
        if surplus_amount > 0:
            applied_amount = amount - surplus_amount
            flash(f'Payment of ${amount:.2f} recorded! ${applied_amount:.2f} applied to invoice, ${surplus_amount:.2f} added to credit balance. Receipt #{receipt.receipt_number} generated.', 'success')
        else:
            flash(f'Payment of ${amount:.2f} recorded successfully! Receipt #{receipt.receipt_number} generated.', 'success')
        
        return redirect(url_for('b2b.invoice_details', invoice_id=invoice_id))
        
    except Exception as e:
        db.session.rollback()
        flash(f'Error recording payment: {str(e)}', 'danger')
        return redirect(url_for('b2b.invoice_details', invoice_id=invoice_id))


@b2b_bp.route('/invoice/<int:invoice_id>/pdf')
@login_required

def download_invoice_pdf(invoice_id):
    """Generate and download PDF invoice for an agency"""
    try:
        invoice = AgencyInvoice.query.get_or_404(invoice_id)
        bookings = invoice.get_bookings()
        agency = invoice.agency
        
        debit_balance, credit_balance = _get_rolling_previous_balance(invoice)

        # Separate carry-forward credits (from invoice overpayments) from deposits/cash
        carry_forward_credit = sum(
            p.amount for p in invoice.payments
            if p.prepayment_id and p.prepayment and p.prepayment.source_invoice_id
        )
        deposits_and_cash_paid = sum(
            p.amount for p in invoice.payments
            if not (p.prepayment_id and p.prepayment and p.prepayment.source_invoice_id)
        )

        # Create PDF in memory - landscape for better table layout
        buffer = io.BytesIO()
        doc = SimpleDocTemplate(buffer, pagesize=landscape(letter), 
                               topMargin=0.5*inch, bottomMargin=0.5*inch,
                               leftMargin=0.5*inch, rightMargin=0.5*inch)
        styles = getSampleStyleSheet()
        story = []
        
        # Full page width (landscape letter = 11" - 1" margins = 10")
        page_width = 10.0*inch
        
        # Brand colors - Navy + Orange theme
        navy_primary = colors.HexColor('#0B1F3B')
        navy_dark = colors.HexColor('#081728')
        light_gray = colors.HexColor('#F3F4F6')
        warning_red = colors.HexColor('#DC3545')
        warning_red_light = colors.HexColor('#FFF3F3')
        
        # Professional Company Header with logo and navy background
        logo_path = os.path.join(os.path.dirname(__file__), '../static/arabilogo.jpg')
        
        # Try to load logo, fallback to text-only if not found
        try:
            if os.path.exists(logo_path):
                logo = Image(logo_path, width=1.2*inch, height=1.2*inch)
                # Create a table with logo and company name side by side
                company_para = Paragraph('<para align="center"><b><font size="18" color="white">Arab Travel Group</font></b><br/><font size="14" color="white">INVOICE</font></para>', styles['Normal'])
                header_data = [[logo, company_para]]
                header_table = Table(header_data, colWidths=[1.5*inch, page_width - 1.5*inch])
                header_table.setStyle(TableStyle([
                    ('BACKGROUND', (0, 0), (-1, -1), navy_primary),
                    ('ALIGN', (0, 0), (0, 0), 'CENTER'),
                    ('ALIGN', (1, 0), (1, 0), 'CENTER'),
                    ('VALIGN', (0, 0), (-1, -1), 'MIDDLE'),
                    ('TOPPADDING', (0, 0), (-1, -1), 15),
                    ('BOTTOMPADDING', (0, 0), (-1, -1), 15),
                    ('LEFTPADDING', (0, 0), (-1, -1), 15),
                    ('RIGHTPADDING', (0, 0), (-1, -1), 15),
                ]))
            else:
                # Fallback to text-only header
                header_data = [['Arab Travel Group'], ['INVOICE']]
                header_table = Table(header_data, colWidths=[page_width])
                header_table.setStyle(TableStyle([
                    ('BACKGROUND', (0, 0), (-1, -1), navy_primary),
                    ('TEXTCOLOR', (0, 0), (-1, -1), colors.white),
                    ('ALIGN', (0, 0), (-1, -1), 'CENTER'),
                    ('FONTNAME', (0, 0), (0, 0), 'Helvetica-Bold'),
                    ('FONTSIZE', (0, 0), (0, 0), 18),
                    ('FONTNAME', (0, 1), (0, 1), 'Helvetica'),
                    ('FONTSIZE', (0, 1), (0, 1), 14),
                    ('VALIGN', (0, 0), (-1, -1), 'MIDDLE'),
                    ('TOPPADDING', (0, 0), (-1, -1), 15),
                    ('BOTTOMPADDING', (0, 0), (-1, -1), 15),
                ]))
        except Exception as e:
            # If logo loading fails, use text-only header
            header_data = [['Arab Travel Group'], ['INVOICE']]
            header_table = Table(header_data, colWidths=[page_width])
            header_table.setStyle(TableStyle([
                ('BACKGROUND', (0, 0), (-1, -1), navy_primary),
                ('TEXTCOLOR', (0, 0), (-1, -1), colors.white),
                ('ALIGN', (0, 0), (-1, -1), 'CENTER'),
                ('FONTNAME', (0, 0), (0, 0), 'Helvetica-Bold'),
                ('FONTSIZE', (0, 0), (0, 0), 18),
                ('FONTNAME', (0, 1), (0, 1), 'Helvetica'),
                ('FONTSIZE', (0, 1), (0, 1), 14),
                ('VALIGN', (0, 0), (-1, -1), 'MIDDLE'),
                ('TOPPADDING', (0, 0), (-1, -1), 15),
                ('BOTTOMPADDING', (0, 0), (-1, -1), 15),
            ]))
        
        story.append(header_table)
        story.append(Spacer(1, 0.3*inch))
        
        # Invoice reference with light gray highlight
        ref_data = [[f'Invoice #: {invoice.invoice_number}']]
        ref_table = Table(ref_data, colWidths=[page_width])
        ref_table.setStyle(TableStyle([
            ('BACKGROUND', (0, 0), (-1, -1), light_gray),
            ('TEXTCOLOR', (0, 0), (-1, -1), navy_primary),
            ('ALIGN', (0, 0), (-1, -1), 'CENTER'),
            ('FONTNAME', (0, 0), (-1, -1), 'Helvetica-Bold'),
            ('FONTSIZE', (0, 0), (-1, -1), 14),
            ('TOPPADDING', (0, 0), (-1, -1), 10),
            ('BOTTOMPADDING', (0, 0), (-1, -1), 10),
        ]))
        story.append(ref_table)
        story.append(Spacer(1, 0.3*inch))
        
        # Agency and invoice info
        info_data = [
            ['Bill To:', agency.name],
            ['', agency.company_name or ''],
            ['Invoice Date:', invoice.invoice_date.strftime('%B %d, %Y')],
            ['Period:', f"{invoice.period_start.strftime('%b %d')} - {invoice.period_end.strftime('%b %d, %Y')}"],
            ['Payment Status:', invoice.payment_status]
        ]
        
        info_table = Table(info_data, colWidths=[2*inch, page_width - 2*inch])
        info_table.setStyle(TableStyle([
            ('FONTNAME', (0, 0), (0, -1), 'Helvetica-Bold'),
            ('TEXTCOLOR', (0, 0), (0, -1), navy_primary),
            ('FONTSIZE', (0, 0), (-1, -1), 10),
            ('VALIGN', (0, 0), (-1, -1), 'TOP'),
            ('TOPPADDING', (0, 0), (-1, -1), 3),
            ('BOTTOMPADDING', (0, 0), (-1, -1), 3),
        ]))
        story.append(info_table)
        story.append(Spacer(1, 0.3*inch))
        
        # Service items table - matching on-screen columns
        table_data = [['Ref', 'Lead Guest', 'Service', 'Description', 'Dates', 'Supplier Booking ID', 'Amount']]
        
        for booking in bookings:
            for item in booking.service_items:
                dates = ''
                if item.start_date and item.end_date:
                    dates = f"{item.start_date.strftime('%d %b')} - {item.end_date.strftime('%d %b %Y')}"
                
                # Clean up description - extract just the service name, remove dates and guest info
                description = item.description or ''
                # If description contains pipe separators, take just the first part (service name)
                if '|' in description:
                    description = description.split('|')[0].strip()
                # If description starts with service type, clean it up
                if description.upper().startswith(item.service_type):
                    description = description[len(item.service_type):].strip()
                    if description.startswith('-'):
                        description = description[1:].strip()
                
                # Use selling_amount from confirmation if available (matches on-screen view)
                service_amount = 0
                if hasattr(item, 'confirmation') and item.confirmation:
                    if item.confirmation.selling_amount and item.confirmation.selling_amount > 0:
                        service_amount = item.confirmation.selling_amount
                if service_amount == 0 and item.amount and item.amount > 0:
                    service_amount = item.amount
                
                # Get lead guest from confirmation data (matches on-screen view)
                lead_guest = ''
                if hasattr(item, 'confirmation') and item.confirmation:
                    conf_ref = item.confirmation.confirmation_reference or ''
                else:
                    conf_ref = ''
                
                if not conf_ref and item.documents:
                    for item_doc in item.documents:
                        if item_doc.document_type == 'CONFIRMATION' and item_doc.notes:
                            try:
                                import json
                                conf_data = json.loads(item_doc.notes)
                                if not conf_ref and conf_data:
                                    conf_ref = conf_data.get('confirmation_reference', conf_data.get('confirmation_number', conf_data.get('booking_reference', '')))
                                if not lead_guest:
                                    if item.service_type == 'HOTEL' and conf_data.get('rooms'):
                                        lead_guest = conf_data['rooms'][0].get('lead_passenger', conf_data['rooms'][0].get('lead_guest', ''))
                                    elif item.service_type == 'FLIGHT' and conf_data.get('passenger_names'):
                                        lead_guest = conf_data['passenger_names'][0]
                                    elif conf_data.get('applicant_name'):
                                        lead_guest = conf_data['applicant_name']
                                    elif conf_data.get('insured_name'):
                                        lead_guest = conf_data['insured_name']
                                    elif conf_data.get('passenger_name'):
                                        lead_guest = conf_data['passenger_name']
                            except (json.JSONDecodeError, KeyError, IndexError):
                                pass
                
                if not lead_guest:
                    lead_guest = booking.lead_guest_name or 'N/A'
                
                table_data.append([
                    booking.reference_number,
                    lead_guest,
                    item.service_type,
                    description,
                    dates,
                    conf_ref or '-',
                    f'${service_amount:.2f}'
                ])
        
        # Track where service items end for styling
        service_items_count = len(table_data)
        
        # Calculate opening balance and net amounts (same logic as on-screen view)
        opening_bal = debit_balance - credit_balance
        net_amount_due = invoice.total_amount + opening_bal - carry_forward_credit
        net_balance_due = net_amount_due - deposits_and_cash_paid

        # Add totals - matching on-screen layout exactly (7 columns)
        table_data.append(['Current Period Charges:', '', '', '', '', '', f'${invoice.total_amount:.2f}'])

        # Track position for special row styling
        debit_row_index = None
        credit_row_index = None
        net_amount_due_row_index = None

        # Previous Balance Due (debit) - matches on-screen
        if debit_balance > 0:
            debit_row_index = len(table_data)
            table_data.append(['Previous Balance Due:', '', '', '', '', '', f'+${debit_balance:.2f}'])

        # Available Credit row (unallocated from _get_rolling_previous_balance)
        if credit_balance > 0:
            credit_row_index = len(table_data)
            table_data.append(['Available Credit:', '', '', '', '', '', f'-${credit_balance:.2f}'])

        # Carry-forward credit (formally allocated to this invoice from overpayment)
        if carry_forward_credit > 0:
            credit_row_index = len(table_data)
            table_data.append(['Available Credit:', '', '', '', '', '', f'-${carry_forward_credit:.2f}'])

        # NET AMOUNT DUE row - only if there's opening balance or carry-forward credit
        if opening_bal != 0 or carry_forward_credit > 0:
            net_amount_due_row_index = len(table_data)
            table_data.append(['NET AMOUNT DUE:', '', '', '', '', '', f'${net_amount_due:.2f}'])

        # Total Paid (deposits and cash only, not carry-forward credits)
        table_data.append(['Total Paid:', '', '', '', '', '', f'${deposits_and_cash_paid:.2f}'])

        # Net Balance Due / Outstanding Balance
        display_balance = max(0, net_balance_due)
        balance_label = 'Net Balance Due:' if (opening_bal != 0 or carry_forward_credit > 0) else 'Outstanding Balance:'
        table_data.append([balance_label, '', '', '', '', '', f'${display_balance:.2f}'])

        # Show overpayment as credit note if applicable
        if net_balance_due < 0:
            table_data.append(['Overpayment (Credit):', '', '', '', '', '', f'${abs(net_balance_due):.2f}'])

        # Payment Status
        if net_balance_due <= 0:
            payment_status_text = 'PAID'
        elif deposits_and_cash_paid > 0 or carry_forward_credit > 0:
            payment_status_text = 'PARTIAL'
        else:
            payment_status_text = 'UNPAID'
        table_data.append(['Payment Status:', '', '', '', '', '', payment_status_text])
        
        totals_start_row = service_items_count  # First row of totals section
        
        # Wrap long text properly
        from reportlab.lib.styles import ParagraphStyle
        wrapped_table_data = []
        desc_style = ParagraphStyle('DescWrap', fontSize=9, leading=11)
        guest_style = ParagraphStyle('GuestWrap', fontSize=9, leading=11)
        ref_style = ParagraphStyle('RefWrap', fontSize=8, leading=10)
        
        for i, row in enumerate(table_data):
            if i == 0:  # Header row - keep as is
                wrapped_table_data.append(row)
            else:
                new_row = list(row)
                if i < service_items_count:
                    # Wrap the lead guest column (index 1)
                    if len(new_row) > 1 and new_row[1]:
                        new_row[1] = Paragraph(str(new_row[1]), guest_style)
                    # Wrap the description column (index 3)
                    if len(new_row) > 3 and new_row[3]:
                        new_row[3] = Paragraph(str(new_row[3]), desc_style)
                    # Wrap the supplier booking ID column (index 5)
                    if len(new_row) > 5 and new_row[5]:
                        new_row[5] = Paragraph(str(new_row[5]), ref_style)
                wrapped_table_data.append(new_row)
        
        # Landscape column widths (10" usable): Ref=1.0, Lead=1.5, Service=0.7, Description=2.8, Dates=1.5, SupplierID=1.2, Amount=1.3
        items_table = Table(wrapped_table_data, colWidths=[1.0*inch, 1.5*inch, 0.7*inch, 2.8*inch, 1.5*inch, 1.2*inch, 1.3*inch])
        
        # Base table styling
        table_style = [
            ('BACKGROUND', (0, 0), (-1, 0), navy_primary),
            ('TEXTCOLOR', (0, 0), (-1, 0), colors.white),
            ('ALIGN', (0, 0), (-1, 0), 'CENTER'),
            ('FONTNAME', (0, 0), (-1, 0), 'Helvetica-Bold'),
            ('FONTSIZE', (0, 0), (-1, 0), 10),
            ('BOTTOMPADDING', (0, 0), (-1, 0), 10),
            ('TOPPADDING', (0, 0), (-1, 0), 10),
            ('GRID', (0, 0), (-1, -1), 1, colors.HexColor('#CCCCCC')),
            ('FONTSIZE', (0, 1), (-1, -1), 9),
            ('ALIGN', (-1, 1), (-1, -1), 'RIGHT'),
            ('ALIGN', (0, totals_start_row), (5, -1), 'RIGHT'),
            ('FONTNAME', (0, totals_start_row), (-1, -1), 'Helvetica-Bold'),
            ('BACKGROUND', (0, totals_start_row), (-1, -1), light_gray),
            ('TEXTCOLOR', (0, totals_start_row), (-1, -1), navy_primary),
        ]
        
        # Add spanning for all totals rows - span columns 0-5 for labels (amount in col 6)
        for row_idx in range(totals_start_row, totals_start_row + 10):  # Cover all possible totals rows
            table_style.append(('SPAN', (0, row_idx), (5, row_idx)))
        
        # Add warning styling for Previous Balance Due row
        if debit_row_index is not None:
            table_style.extend([
                ('BACKGROUND', (0, debit_row_index), (-1, debit_row_index), colors.HexColor('#FFF3CD')),
                ('TEXTCOLOR', (0, debit_row_index), (-1, debit_row_index), colors.HexColor('#F36B21')),
            ])
        
        # Add green styling for Available Credit row
        if credit_row_index is not None:
            table_style.extend([
                ('BACKGROUND', (0, credit_row_index), (-1, credit_row_index), colors.HexColor('#D1FAE5')),
                ('TEXTCOLOR', (0, credit_row_index), (-1, credit_row_index), colors.HexColor('#198754')),
            ])
        
        # Add navy emphasis styling for NET AMOUNT DUE row
        if net_amount_due_row_index is not None:
            table_style.extend([
                ('BACKGROUND', (0, net_amount_due_row_index), (-1, net_amount_due_row_index), navy_primary),
                ('TEXTCOLOR', (0, net_amount_due_row_index), (-1, net_amount_due_row_index), colors.HexColor('#F36B21')),
            ])
        
        items_table.setStyle(TableStyle(table_style))
        story.append(items_table)
        story.append(Spacer(1, 0.4*inch))
        
        # Payment History Section
        if invoice.payments:
            payment_title = Paragraph('<b><font color="#0B1F3B">PAYMENT HISTORY</font></b>', styles['Normal'])
            story.append(payment_title)
            story.append(Spacer(1, 0.15*inch))
            
            payment_data = [['Date', 'Amount', 'Method', 'Notes']]
            for payment in invoice.payments:
                payment_date = payment.payment_date.strftime('%B %d, %Y') if payment.payment_date else 'N/A'
                if payment.amount and payment.amount < 0:
                    payment_amount = f'-${abs(payment.amount):.2f}'
                else:
                    payment_amount = f'${payment.amount:.2f}' if payment.amount else '$0.00'
                payment_method = payment.payment_method or 'N/A'
                payment_notes = payment.notes or '-'
                payment_data.append([payment_date, payment_amount, payment_method, payment_notes[:50]])
            
            payment_table = Table(payment_data, colWidths=[2.0*inch, 1.5*inch, 2.0*inch, 4.5*inch])
            payment_table.setStyle(TableStyle([
                ('BACKGROUND', (0, 0), (-1, 0), navy_primary),
                ('TEXTCOLOR', (0, 0), (-1, 0), colors.white),
                ('FONTNAME', (0, 0), (-1, 0), 'Helvetica-Bold'),
                ('FONTSIZE', (0, 0), (-1, 0), 10),
                ('FONTSIZE', (0, 1), (-1, -1), 9),
                ('ALIGN', (0, 0), (-1, -1), 'LEFT'),
                ('ALIGN', (1, 0), (1, -1), 'RIGHT'),
                ('VALIGN', (0, 0), (-1, -1), 'TOP'),
                ('GRID', (0, 0), (-1, -1), 1, colors.HexColor('#CCCCCC')),
                ('TOPPADDING', (0, 0), (-1, -1), 6),
                ('BOTTOMPADDING', (0, 0), (-1, -1), 6),
            ]))
            story.append(payment_table)
            story.append(Spacer(1, 0.4*inch))
        
        # Bank Payment Information Section
        bank_title = Paragraph('<b><font color="#0B1F3B">PAYMENT INFORMATION</font></b>', styles['Normal'])
        story.append(bank_title)
        story.append(Spacer(1, 0.15*inch))
        
        # Bank info with text wrapping for long IBANs
        bank_style = ParagraphStyle('BankInfo', fontName='Helvetica', fontSize=7, leading=9)
        bank_header_style = ParagraphStyle('BankHeader', fontName='Helvetica-Bold', fontSize=8, leading=10, textColor=navy_primary)
        
        bank_info_data = [
            [Paragraph('Arab Bank (USD)', bank_header_style), Paragraph('Bank of Palestine (USD)', bank_header_style), Paragraph('Al-Quds Bank', bank_header_style)],
            [Paragraph('Account: 9070-142464-510', bank_style), Paragraph('Account: 2220908', bank_style), Paragraph('Account: 0402/8052590/002/0010/000', bank_style)],
            [Paragraph('IBAN: PS76 ARAB 0000 0000 9070 1424 6457 0', bank_style), Paragraph('IBAN: PS58 PALS 0458 2220 9080 0130 0000 0', bank_style), Paragraph('IBAN: PS57 ALDN 0402 8052 5900 0200 1000 0', bank_style)],
        ]
        
        bank_table = Table(bank_info_data, colWidths=[3.3*inch, 3.4*inch, 3.3*inch])
        bank_table.setStyle(TableStyle([
            ('BACKGROUND', (0, 0), (-1, 0), light_gray),
            ('FONTNAME', (0, 0), (-1, 0), 'Helvetica-Bold'),
            ('TEXTCOLOR', (0, 0), (-1, 0), navy_primary),
            ('FONTSIZE', (0, 0), (-1, -1), 8),
            ('ALIGN', (0, 0), (-1, -1), 'LEFT'),
            ('VALIGN', (0, 0), (-1, -1), 'TOP'),
            ('TOPPADDING', (0, 0), (-1, -1), 6),
            ('BOTTOMPADDING', (0, 0), (-1, -1), 6),
            ('LEFTPADDING', (0, 0), (-1, -1), 6),
            ('RIGHTPADDING', (0, 0), (-1, -1), 6),
            ('BOX', (0, 0), (-1, -1), 1, navy_primary),
            ('LINEBELOW', (0, 0), (-1, 0), 1, navy_primary),
            ('LINEBEFORE', (1, 0), (1, -1), 1, navy_primary),
            ('LINEBEFORE', (2, 0), (2, -1), 1, navy_primary),
        ]))
        story.append(bank_table)
        story.append(Spacer(1, 0.4*inch))
        
        # Thank You Message
        thank_you_data = [['Thank you for your business!']]
        thank_you_table = Table(thank_you_data, colWidths=[page_width])
        thank_you_table.setStyle(TableStyle([
            ('BACKGROUND', (0, 0), (-1, -1), navy_primary),
            ('TEXTCOLOR', (0, 0), (-1, -1), colors.white),
            ('ALIGN', (0, 0), (-1, -1), 'CENTER'),
            ('FONTNAME', (0, 0), (-1, -1), 'Helvetica-Bold'),
            ('FONTSIZE', (0, 0), (-1, -1), 12),
            ('TOPPADDING', (0, 0), (-1, -1), 12),
            ('BOTTOMPADDING', (0, 0), (-1, -1), 12),
        ]))
        story.append(thank_you_table)
        story.append(Spacer(1, 0.15*inch))
        
        # Contact footer - Corporate email for B2B with full address
        footer_text = Paragraph(
            '<para align="center"><font size="8" color="#666666">'
            'Ramallah - Al-Irsal Street - Opposite Al-Miaraj Complex<br/>'
            'Tel: +970 2 2956640 | +970 2 2953537 | Fax: +970 2 2951331 | Mob: +970 599 440441 | P.O.Box: 27<br/>'
            '<b>Corporate Email: Arabi@nowworld.com</b> | Web: www.arabtravel.ps'
            '</font></para>',
            styles['Normal']
        )
        story.append(footer_text)
        
        # Build PDF
        doc.build(story)
        buffer.seek(0)
        
        return send_file(
            buffer,
            as_attachment=True,
            download_name=f'Invoice_{invoice.invoice_number}.pdf',
            mimetype='application/pdf'
        )
        
    except Exception as e:
        import traceback
        traceback.print_exc()
        flash(f'Error generating PDF: {str(e)}', 'danger')
        return redirect(url_for('b2b.invoice_details', invoice_id=invoice_id))


@b2b_bp.route('/receipt/<int:receipt_id>/pdf')
@login_required
def download_receipt_pdf(receipt_id):
    """Generate and download PDF payment receipt"""
    try:
        receipt = PaymentReceipt.query.get_or_404(receipt_id)
        agency = receipt.agency
        invoice = receipt.invoice
        
        buffer = io.BytesIO()
        doc = SimpleDocTemplate(buffer, pagesize=letter, 
                               topMargin=0.5*inch, bottomMargin=0.5*inch,
                               leftMargin=0.5*inch, rightMargin=0.5*inch)
        styles = getSampleStyleSheet()
        story = []
        
        page_width = 7.5*inch
        
        navy_primary = colors.HexColor('#0B1F3B')
        light_gray = colors.HexColor('#F3F4F6')
        success_green = colors.HexColor('#28A745')
        success_green_light = colors.HexColor('#D4EDDA')
        
        logo_path = os.path.join(os.path.dirname(__file__), '../static/arabilogo.jpg')
        
        try:
            if os.path.exists(logo_path):
                logo = Image(logo_path, width=1.2*inch, height=1.2*inch)
                company_para = Paragraph('<para align="center"><b><font size="18" color="white">Arab Travel Group</font></b><br/><font size="14" color="white">PAYMENT RECEIPT</font></para>', styles['Normal'])
                header_data = [[logo, company_para]]
                header_table = Table(header_data, colWidths=[1.5*inch, 6*inch])
                header_table.setStyle(TableStyle([
                    ('BACKGROUND', (0, 0), (-1, -1), navy_primary),
                    ('ALIGN', (0, 0), (0, 0), 'CENTER'),
                    ('ALIGN', (1, 0), (1, 0), 'CENTER'),
                    ('VALIGN', (0, 0), (-1, -1), 'MIDDLE'),
                    ('TOPPADDING', (0, 0), (-1, -1), 15),
                    ('BOTTOMPADDING', (0, 0), (-1, -1), 15),
                    ('LEFTPADDING', (0, 0), (-1, -1), 15),
                    ('RIGHTPADDING', (0, 0), (-1, -1), 15),
                ]))
            else:
                header_data = [['Arab Travel Group'], ['PAYMENT RECEIPT']]
                header_table = Table(header_data, colWidths=[page_width])
                header_table.setStyle(TableStyle([
                    ('BACKGROUND', (0, 0), (-1, -1), navy_primary),
                    ('TEXTCOLOR', (0, 0), (-1, -1), colors.white),
                    ('ALIGN', (0, 0), (-1, -1), 'CENTER'),
                    ('FONTNAME', (0, 0), (0, 0), 'Helvetica-Bold'),
                    ('FONTSIZE', (0, 0), (0, 0), 18),
                    ('FONTNAME', (0, 1), (0, 1), 'Helvetica'),
                    ('FONTSIZE', (0, 1), (0, 1), 14),
                    ('VALIGN', (0, 0), (-1, -1), 'MIDDLE'),
                    ('TOPPADDING', (0, 0), (-1, -1), 15),
                    ('BOTTOMPADDING', (0, 0), (-1, -1), 15),
                ]))
        except Exception:
            header_data = [['Arab Travel Group'], ['PAYMENT RECEIPT']]
            header_table = Table(header_data, colWidths=[page_width])
            header_table.setStyle(TableStyle([
                ('BACKGROUND', (0, 0), (-1, -1), navy_primary),
                ('TEXTCOLOR', (0, 0), (-1, -1), colors.white),
                ('ALIGN', (0, 0), (-1, -1), 'CENTER'),
                ('FONTNAME', (0, 0), (0, 0), 'Helvetica-Bold'),
                ('FONTSIZE', (0, 0), (0, 0), 18),
                ('FONTNAME', (0, 1), (0, 1), 'Helvetica'),
                ('FONTSIZE', (0, 1), (0, 1), 14),
                ('TOPPADDING', (0, 0), (-1, -1), 15),
                ('BOTTOMPADDING', (0, 0), (-1, -1), 15),
            ]))
        
        story.append(header_table)
        story.append(Spacer(1, 0.3*inch))
        
        ref_data = [[f'Receipt #: {receipt.receipt_number}']]
        ref_table = Table(ref_data, colWidths=[page_width])
        ref_table.setStyle(TableStyle([
            ('BACKGROUND', (0, 0), (-1, -1), success_green_light),
            ('TEXTCOLOR', (0, 0), (-1, -1), success_green),
            ('ALIGN', (0, 0), (-1, -1), 'CENTER'),
            ('FONTNAME', (0, 0), (-1, -1), 'Helvetica-Bold'),
            ('FONTSIZE', (0, 0), (-1, -1), 14),
            ('TOPPADDING', (0, 0), (-1, -1), 10),
            ('BOTTOMPADDING', (0, 0), (-1, -1), 10),
        ]))
        story.append(ref_table)
        story.append(Spacer(1, 0.3*inch))
        
        info_data = [
            ['Received From:', agency.name],
            ['', agency.company_name or ''],
            ['Receipt Date:', receipt.issued_at.strftime('%B %d, %Y')],
            ['Payment Date:', receipt.payment_date.strftime('%B %d, %Y')],
            ['Payment Method:', receipt.payment_method],
            ['For Invoice:', invoice.invoice_number]
        ]
        
        info_table = Table(info_data, colWidths=[2*inch, 5.5*inch])
        info_table.setStyle(TableStyle([
            ('FONTNAME', (0, 0), (0, -1), 'Helvetica-Bold'),
            ('TEXTCOLOR', (0, 0), (0, -1), navy_primary),
            ('FONTSIZE', (0, 0), (-1, -1), 11),
            ('VALIGN', (0, 0), (-1, -1), 'TOP'),
            ('TOPPADDING', (0, 0), (-1, -1), 4),
            ('BOTTOMPADDING', (0, 0), (-1, -1), 4),
        ]))
        story.append(info_table)
        story.append(Spacer(1, 0.4*inch))
        
        payment_details = [
            ['Description', 'Amount'],
            [f'Payment for Invoice {invoice.invoice_number}', f'${receipt.amount_received:.2f}'],
            ['', ''],
            ['Invoice Amount:', f'${invoice.total_amount:.2f}'],
            ['Balance Before Payment:', f'${receipt.balance_before:.2f}'],
            ['Amount Received:', f'${receipt.amount_received:.2f}'],
            ['Balance After Payment:', f'${receipt.balance_after:.2f}'],
        ]
        
        payment_table = Table(payment_details, colWidths=[5*inch, 2.5*inch])
        payment_table.setStyle(TableStyle([
            ('BACKGROUND', (0, 0), (-1, 0), navy_primary),
            ('TEXTCOLOR', (0, 0), (-1, 0), colors.white),
            ('FONTNAME', (0, 0), (-1, 0), 'Helvetica-Bold'),
            ('FONTSIZE', (0, 0), (-1, 0), 11),
            ('FONTSIZE', (0, 1), (-1, -1), 10),
            ('ALIGN', (1, 0), (1, -1), 'RIGHT'),
            ('ALIGN', (0, 3), (0, -1), 'RIGHT'),
            ('FONTNAME', (0, 3), (-1, -1), 'Helvetica-Bold'),
            ('BACKGROUND', (0, 3), (-1, -1), light_gray),
            ('TEXTCOLOR', (0, 3), (-1, -1), navy_primary),
            ('GRID', (0, 0), (-1, -1), 1, colors.HexColor('#CCCCCC')),
            ('TOPPADDING', (0, 0), (-1, -1), 8),
            ('BOTTOMPADDING', (0, 0), (-1, -1), 8),
        ]))
        story.append(payment_table)
        story.append(Spacer(1, 0.5*inch))
        
        if receipt.balance_after <= 0:
            status_text = 'PAID IN FULL'
            status_bg = success_green
        else:
            status_text = f'REMAINING BALANCE: ${receipt.balance_after:.2f}'
            status_bg = colors.HexColor('#FFC107')
        
        status_data = [[status_text]]
        status_table = Table(status_data, colWidths=[page_width])
        status_table.setStyle(TableStyle([
            ('BACKGROUND', (0, 0), (-1, -1), status_bg),
            ('TEXTCOLOR', (0, 0), (-1, -1), colors.white),
            ('ALIGN', (0, 0), (-1, -1), 'CENTER'),
            ('FONTNAME', (0, 0), (-1, -1), 'Helvetica-Bold'),
            ('FONTSIZE', (0, 0), (-1, -1), 14),
            ('TOPPADDING', (0, 0), (-1, -1), 12),
            ('BOTTOMPADDING', (0, 0), (-1, -1), 12),
        ]))
        story.append(status_table)
        story.append(Spacer(1, 0.5*inch))
        
        thank_you_data = [['Thank you for your payment!']]
        thank_you_table = Table(thank_you_data, colWidths=[page_width])
        thank_you_table.setStyle(TableStyle([
            ('BACKGROUND', (0, 0), (-1, -1), navy_primary),
            ('TEXTCOLOR', (0, 0), (-1, -1), colors.white),
            ('ALIGN', (0, 0), (-1, -1), 'CENTER'),
            ('FONTNAME', (0, 0), (-1, -1), 'Helvetica-Bold'),
            ('FONTSIZE', (0, 0), (-1, -1), 12),
            ('TOPPADDING', (0, 0), (-1, -1), 12),
            ('BOTTOMPADDING', (0, 0), (-1, -1), 12),
        ]))
        story.append(thank_you_table)
        story.append(Spacer(1, 0.15*inch))
        
        footer_text = Paragraph(
            '<para align="center"><font size="7" color="#666666">'
            'رام الله – ش.الارسال – عمارة لجنة الزكاة – مقابل مجمع المعراج – بجانب الطريفي مول – ط1<br/>'
            'Tel: +970 2 2956640 | +970 2 2953537 | Fax: +970 2 2951331 | Mob: +970 599 440441 | P.O.Box: 27<br/>'
            '<b>Corporate Email: Arabi@nowworld.com</b> | Web: www.arabtravel.ps'
            '</font></para>',
            styles['Normal']
        )
        story.append(footer_text)
        
        doc.build(story)
        buffer.seek(0)
        
        return send_file(
            buffer,
            as_attachment=True,
            download_name=f'Receipt_{receipt.receipt_number}.pdf',
            mimetype='application/pdf'
        )
        
    except Exception as e:
        flash(f'Error generating receipt PDF: {str(e)}', 'danger')
        return redirect(url_for('b2b.invoices'))


@b2b_bp.route('/invoice/<int:invoice_id>/word')
@login_required

def download_invoice_word(invoice_id):
    """Generate and download Word invoice for an agency"""
    try:
        invoice = AgencyInvoice.query.get_or_404(invoice_id)
        bookings = invoice.get_bookings()
        agency = invoice.agency
        
        debit_balance, credit_balance = _get_rolling_previous_balance(invoice)

        # Separate carry-forward credits (from invoice overpayments) from deposits/cash
        carry_forward_credit = sum(
            p.amount for p in invoice.payments
            if p.prepayment_id and p.prepayment and p.prepayment.source_invoice_id
        )
        deposits_and_cash_paid = sum(
            p.amount for p in invoice.payments
            if not (p.prepayment_id and p.prepayment and p.prepayment.source_invoice_id)
        )

        # Brand colors - Navy theme (RGB values)
        navy_primary_hex = '0B1F3B'
        navy_primary_rgb = RGBColor(11, 31, 59)
        
        # Create Word document
        word_doc = Document()
        
        # Set document margins
        sections = word_doc.sections
        for section in sections:
            section.top_margin = Inches(0.5)
            section.bottom_margin = Inches(0.5)
            section.left_margin = Inches(0.5)
            section.right_margin = Inches(0.5)
        
        # Add logo and header
        logo_path = os.path.join(os.path.dirname(__file__), '../static/arabilogo.jpg')
        if os.path.exists(logo_path):
            try:
                header_table = word_doc.add_table(rows=1, cols=2)
                header_table.autofit = False
                
                # Logo cell
                logo_cell = header_table.rows[0].cells[0]
                logo_para = logo_cell.paragraphs[0]
                logo_run = logo_para.add_run()
                logo_run.add_picture(logo_path, width=Inches(1.2))
                
                # Company name cell
                company_cell = header_table.rows[0].cells[1]
                company_para = company_cell.paragraphs[0]
                company_para.alignment = WD_ALIGN_PARAGRAPH.CENTER
                
                company_run = company_para.add_run('Arab Travel Group\n')
                company_run.font.size = Pt(20)
                company_run.font.bold = True
                company_run.font.color.rgb = RGBColor(255, 255, 255)
                
                invoice_run = company_para.add_run('INVOICE')
                invoice_run.font.size = Pt(16)
                invoice_run.font.color.rgb = RGBColor(255, 255, 255)
                
                # Apply teal background to table
                for cell in header_table.rows[0].cells:
                    shading_elm = OxmlElement('w:shd')
                    shading_elm.set(qn('w:fill'), navy_primary_hex)
                    cell._element.get_or_add_tcPr().append(shading_elm)
                
            except Exception as e:
                # Fallback to text header if logo fails
                header = word_doc.add_heading('Arab Travel Group', 0)
                header.alignment = WD_ALIGN_PARAGRAPH.CENTER
                subheader = word_doc.add_heading('INVOICE', level=2)
                subheader.alignment = WD_ALIGN_PARAGRAPH.CENTER
        else:
            # Text-only header
            header = word_doc.add_heading('Arab Travel Group', 0)
            header.alignment = WD_ALIGN_PARAGRAPH.CENTER
            subheader = word_doc.add_heading('INVOICE', level=2)
            subheader.alignment = WD_ALIGN_PARAGRAPH.CENTER
        
        word_doc.add_paragraph()  # Spacing
        
        # Invoice number with teal highlight
        inv_para = word_doc.add_paragraph()
        inv_para.alignment = WD_ALIGN_PARAGRAPH.CENTER
        inv_run = inv_para.add_run(f'Invoice #: {invoice.invoice_number}')
        inv_run.font.size = Pt(14)
        inv_run.font.bold = True
        inv_run.font.color.rgb = navy_primary_rgb
        
        word_doc.add_paragraph()  # Spacing
        
        # Agency and invoice info
        info_table = word_doc.add_table(rows=5, cols=2)
        info_table.style = 'Light Grid'
        
        info_table.rows[0].cells[0].text = 'Bill To:'
        info_table.rows[0].cells[1].text = agency.name
        info_table.rows[1].cells[0].text = ''
        info_table.rows[1].cells[1].text = agency.company_name or ''
        info_table.rows[2].cells[0].text = 'Invoice Date:'
        info_table.rows[2].cells[1].text = invoice.invoice_date.strftime('%B %d, %Y')
        info_table.rows[3].cells[0].text = 'Period:'
        info_table.rows[3].cells[1].text = f"{invoice.period_start.strftime('%b %d')} - {invoice.period_end.strftime('%b %d, %Y')}"
        info_table.rows[4].cells[0].text = 'Payment Status:'
        info_table.rows[4].cells[1].text = invoice.payment_status
        
        # Make first column bold
        for row in info_table.rows:
            row.cells[0].paragraphs[0].runs[0].font.bold = True
        
        word_doc.add_paragraph()  # Spacing
        
        # Service items table with 7 columns now (added Supplier Ref)
        items_table = word_doc.add_table(rows=1, cols=7)
        items_table.style = 'Light Grid Accent 1'
        
        # Header row
        header_cells = items_table.rows[0].cells
        header_cells[0].text = 'Ref'
        header_cells[1].text = 'Lead Guest'
        header_cells[2].text = 'Supplier Ref'
        header_cells[3].text = 'Service'
        header_cells[4].text = 'Description'
        header_cells[5].text = 'Dates'
        header_cells[6].text = 'Amount'
        
        # Make header bold
        for cell in header_cells:
            for paragraph in cell.paragraphs:
                for run in paragraph.runs:
                    run.font.bold = True
        
        # Add service items
        for booking in bookings:
            for item in booking.service_items:
                row_cells = items_table.add_row().cells
                row_cells[0].text = booking.reference_number
                
                # Extract lead guest, confirmation ref and selling amount from document
                lead_guest = 'N/A'
                supplier_ref = 'N/A'
                selling_amount = item.amount  # Default to service item amount
                
                # Look through documents for confirmation data
                for confirmation_doc in item.documents:
                    if confirmation_doc.document_type == 'CONFIRMATION':
                        # First, use document_number as supplier reference (this is the confirmation number)
                        if confirmation_doc.document_number and supplier_ref == 'N/A':
                            supplier_ref = confirmation_doc.document_number
                        
                        # Parse notes for additional data
                        if confirmation_doc.notes:
                            try:
                                conf_data = json.loads(confirmation_doc.notes) if isinstance(confirmation_doc.notes, str) else confirmation_doc.notes
                                
                                # Extract lead guest based on service type
                                if not lead_guest or lead_guest == 'N/A':
                                    if item.service_type == 'HOTEL' and conf_data.get('rooms'):
                                        lead_guest = conf_data['rooms'][0].get('lead_passenger', conf_data['rooms'][0].get('lead_guest', 'N/A'))
                                    elif item.service_type == 'FLIGHT' and conf_data.get('passenger_names'):
                                        lead_guest = conf_data['passenger_names'][0] if conf_data['passenger_names'] else 'N/A'
                                    elif conf_data.get('applicant_name'):
                                        lead_guest = conf_data['applicant_name']
                                    elif conf_data.get('insured_name'):
                                        lead_guest = conf_data['insured_name']
                                    elif conf_data.get('passenger_name'):
                                        lead_guest = conf_data['passenger_name']
                                
                                # Fallback confirmation reference from notes if not in document_number
                                if supplier_ref == 'N/A':
                                    supplier_ref = (conf_data.get('confirmation_reference') or 
                                                  conf_data.get('confirmation_number') or 
                                                  conf_data.get('booking_reference') or
                                                  conf_data.get('pnr') or
                                                  conf_data.get('supplier_booking_id') or
                                                  'N/A')
                                
                                # Get selling amount from confirmation data if item.amount is 0
                                if selling_amount == 0 and conf_data.get('selling_amount'):
                                    selling_amount = float(conf_data.get('selling_amount', 0))
                                    
                            except Exception as e:
                                print(f"Error parsing confirmation data for item {item.id}: {str(e)}")
                                pass
                
                # Fallback to booking's lead guest name if not found
                if not lead_guest or lead_guest == 'N/A':
                    lead_guest = booking.lead_guest_name or 'N/A'
                
                row_cells[1].text = lead_guest
                row_cells[2].text = supplier_ref
                row_cells[3].text = item.service_type
                row_cells[4].text = item.description or ''
                
                dates = ''
                if item.start_date and item.end_date:
                    dates = f"{item.start_date.strftime('%d %b')} - {item.end_date.strftime('%d %b %Y')}"
                row_cells[5].text = dates
                row_cells[6].text = f'${selling_amount:.2f}'
        
        # Add totals - matching HTML template structure exactly
        opening_bal = debit_balance - credit_balance
        net_amount_due = invoice.total_amount + opening_bal - carry_forward_credit
        net_balance_due = net_amount_due - deposits_and_cash_paid

        # Row 1: Current Period Charges
        row_cells = items_table.add_row().cells
        row_cells[5].text = 'Current Period Charges:'
        row_cells[6].text = f'${invoice.total_amount:.2f}'
        row_cells[5].paragraphs[0].runs[0].font.bold = True
        row_cells[6].paragraphs[0].runs[0].font.bold = True

        # Row 2: Previous Balance (Outstanding Debit) - only if debit exists
        if debit_balance > 0:
            row_cells = items_table.add_row().cells
            row_cells[5].text = 'Previous Balance Due:'
            row_cells[6].text = f'+${debit_balance:.2f}'
            row_cells[5].paragraphs[0].runs[0].font.bold = True
            row_cells[5].paragraphs[0].runs[0].font.color.rgb = RGBColor(192, 0, 0)
            row_cells[6].paragraphs[0].runs[0].font.bold = True
            row_cells[6].paragraphs[0].runs[0].font.color.rgb = RGBColor(192, 0, 0)

        # Row 3: Available Credit (carry-forward) - only if applied
        if carry_forward_credit > 0:
            row_cells = items_table.add_row().cells
            row_cells[5].text = 'Available Credit:'
            row_cells[6].text = f'-${carry_forward_credit:.2f}'
            row_cells[5].paragraphs[0].runs[0].font.bold = True
            row_cells[5].paragraphs[0].runs[0].font.color.rgb = RGBColor(0, 128, 0)
            row_cells[6].paragraphs[0].runs[0].font.bold = True
            row_cells[6].paragraphs[0].runs[0].font.color.rgb = RGBColor(0, 128, 0)

        # Row 4: NET AMOUNT DUE - only if there's a previous balance or credit
        if opening_bal != 0 or carry_forward_credit > 0:
            row_cells = items_table.add_row().cells
            row_cells[5].text = 'NET AMOUNT DUE:'
            row_cells[6].text = f'${net_amount_due:.2f}'
            row_cells[5].paragraphs[0].runs[0].font.bold = True
            row_cells[6].paragraphs[0].runs[0].font.bold = True
            for cell_idx in [5, 6]:
                shading_elm = OxmlElement('w:shd')
                shading_elm.set(qn('w:fill'), navy_primary_hex)
                row_cells[cell_idx]._element.get_or_add_tcPr().append(shading_elm)
                row_cells[cell_idx].paragraphs[0].runs[0].font.color.rgb = RGBColor(255, 255, 255)

        # Row 5: Total Paid (cash + deposits only, not carry-forward credits)
        row_cells = items_table.add_row().cells
        row_cells[5].text = 'Total Paid:'
        row_cells[6].text = f'${deposits_and_cash_paid:.2f}'
        row_cells[5].paragraphs[0].runs[0].font.bold = True
        row_cells[6].paragraphs[0].runs[0].font.bold = True

        # Row 6: Net Balance Due
        balance_label = 'Net Balance Due:' if (opening_bal != 0 or carry_forward_credit > 0) else 'Outstanding Balance:'
        display_balance = max(0, net_balance_due)
        row_cells = items_table.add_row().cells
        row_cells[5].text = balance_label
        row_cells[6].text = f'${display_balance:.2f}'
        row_cells[5].paragraphs[0].runs[0].font.bold = True
        row_cells[6].paragraphs[0].runs[0].font.bold = True

        if net_balance_due < 0:
            row_cells = items_table.add_row().cells
            row_cells[5].text = 'Overpayment (Credit):'
            row_cells[6].text = f'${abs(net_balance_due):.2f}'
            row_cells[5].paragraphs[0].runs[0].font.bold = True
            row_cells[6].paragraphs[0].runs[0].font.bold = True

        # Row 7: Payment Status
        if net_balance_due <= 0:
            status_text = 'PAID'
        elif deposits_and_cash_paid > 0 or carry_forward_credit > 0:
            status_text = 'PARTIAL'
        else:
            status_text = 'UNPAID'

        row_cells = items_table.add_row().cells
        row_cells[5].text = 'Payment Status:'
        row_cells[6].text = status_text
        row_cells[5].paragraphs[0].runs[0].font.bold = True
        row_cells[6].paragraphs[0].runs[0].font.bold = True
        if status_text == 'PAID':
            row_cells[6].paragraphs[0].runs[0].font.color.rgb = RGBColor(0, 100, 0)
        elif status_text == 'PARTIAL':
            row_cells[6].paragraphs[0].runs[0].font.color.rgb = RGBColor(255, 165, 0)
        else:
            row_cells[6].paragraphs[0].runs[0].font.color.rgb = RGBColor(192, 0, 0)
        
        word_doc.add_paragraph()  # Spacing
        
        # Payment History Section
        if invoice.payments:
            payment_title = word_doc.add_paragraph()
            payment_title_run = payment_title.add_run('PAYMENT HISTORY')
            payment_title_run.font.bold = True
            payment_title_run.font.size = Pt(12)
            payment_title_run.font.color.rgb = navy_primary_rgb
            
            payment_table = word_doc.add_table(rows=1, cols=4)
            payment_table.style = 'Light Grid Accent 1'
            
            # Header row
            payment_header = payment_table.rows[0].cells
            payment_header[0].text = 'Date'
            payment_header[1].text = 'Amount'
            payment_header[2].text = 'Method'
            payment_header[3].text = 'Notes'
            
            # Make header bold
            for cell in payment_header:
                for paragraph in cell.paragraphs:
                    for run in paragraph.runs:
                        run.font.bold = True
            
            # Add payment rows
            for payment in invoice.payments:
                row_cells = payment_table.add_row().cells
                row_cells[0].text = payment.payment_date.strftime('%B %d, %Y') if payment.payment_date else 'N/A'
                if payment.amount and payment.amount < 0:
                    row_cells[1].text = f'-${abs(payment.amount):.2f}'
                else:
                    row_cells[1].text = f'${payment.amount:.2f}' if payment.amount else '$0.00'
                row_cells[2].text = payment.payment_method or 'N/A'
                row_cells[3].text = (payment.notes or '-')[:50]
            
            word_doc.add_paragraph()  # Spacing
        
        # Bank Payment Information Section
        bank_title = word_doc.add_paragraph()
        bank_title_run = bank_title.add_run('PAYMENT INFORMATION')
        bank_title_run.font.bold = True
        bank_title_run.font.size = Pt(12)
        bank_title_run.font.color.rgb = navy_primary_rgb
        
        # Bank details table - 3 banks
        bank_table = word_doc.add_table(rows=3, cols=3)
        bank_table.style = 'Light Grid'
        
        # Arab Bank column
        bank_table.rows[0].cells[0].text = 'Arab Bank (USD)'
        bank_table.rows[1].cells[0].text = 'Account: 9070-142464-510'
        bank_table.rows[2].cells[0].text = 'IBAN: PS76 ARAB 0000 0000 9070 1424 6457 0'
        
        # Bank of Palestine column
        bank_table.rows[0].cells[1].text = 'Bank of Palestine (USD)'
        bank_table.rows[1].cells[1].text = 'Account: 2220908'
        bank_table.rows[2].cells[1].text = 'IBAN: PS58 PALS 0458 2220 9080 0130 0000 0'
        
        # Al-Quds Bank column
        bank_table.rows[0].cells[2].text = 'Al-Quds Bank'
        bank_table.rows[1].cells[2].text = 'Account: 0402/8052590/002/0010/000'
        bank_table.rows[2].cells[2].text = 'IBAN: PS57 ALDN 0402 8052 5900 0200 1000 0'
        
        # Make bank names bold
        for cell in bank_table.rows[0].cells:
            for paragraph in cell.paragraphs:
                for run in paragraph.runs:
                    run.font.bold = True
                    run.font.color.rgb = navy_primary_rgb
        
        word_doc.add_paragraph()  # Spacing
        
        # Thank You Message
        thank_you_para = word_doc.add_paragraph()
        thank_you_para.alignment = WD_ALIGN_PARAGRAPH.CENTER
        thank_you_run = thank_you_para.add_run('Thank you for your business!')
        thank_you_run.font.bold = True
        thank_you_run.font.size = Pt(14)
        thank_you_run.font.color.rgb = RGBColor(255, 255, 255)
        
        # Add teal background to thank you paragraph
        shading_elm = OxmlElement('w:shd')
        shading_elm.set(qn('w:fill'), navy_primary_hex)
        thank_you_para._element.get_or_add_pPr().append(shading_elm)
        
        # Contact footer - Corporate email for B2B with full address
        footer_para0 = word_doc.add_paragraph()
        footer_para0.alignment = WD_ALIGN_PARAGRAPH.CENTER
        footer_run0 = footer_para0.add_run('رام الله – ش.الارسال – عمارة لجنة الزكاة – مقابل مجمع المعراج – بجانب الطريفي مول – ط1')
        footer_run0.font.size = Pt(9)
        footer_run0.font.color.rgb = RGBColor(102, 102, 102)
        
        footer_para = word_doc.add_paragraph()
        footer_para.alignment = WD_ALIGN_PARAGRAPH.CENTER
        footer_run = footer_para.add_run('Tel: +970 2 2956640 | +970 2 2953537 | Fax: +970 2 2951331 | Mob: +970 599 440441 | P.O.Box: 27')
        footer_run.font.size = Pt(9)
        footer_run.font.color.rgb = RGBColor(102, 102, 102)
        
        footer_para2 = word_doc.add_paragraph()
        footer_para2.alignment = WD_ALIGN_PARAGRAPH.CENTER
        footer_run2 = footer_para2.add_run('Corporate Email: Arabi@nowworld.com | Web: www.arabtravel.ps')
        footer_run2.font.size = Pt(9)
        footer_run2.font.bold = True
        footer_run2.font.color.rgb = navy_primary_rgb
        
        # Save to buffer
        buffer = io.BytesIO()
        word_doc.save(buffer)
        buffer.seek(0)
        
        return send_file(
            buffer,
            as_attachment=True,
            download_name=f'Invoice_{invoice.invoice_number}.docx',
            mimetype='application/vnd.openxmlformats-officedocument.wordprocessingml.document'
        )
        
    except Exception as e:
        flash(f'Error generating Word document: {str(e)}', 'danger')
        return redirect(url_for('b2b.invoice_details', invoice_id=invoice_id))


@b2b_bp.route('/invoice/<int:invoice_id>/excel')
@login_required

def download_invoice_excel(invoice_id):
    """Generate and download Excel invoice for an agency"""
    try:
        invoice = AgencyInvoice.query.get_or_404(invoice_id)
        bookings = invoice.get_bookings()
        agency = invoice.agency
        
        # Create Excel workbook
        wb = Workbook()
        ws = wb.active
        ws.title = "Invoice"
        
        # Define styles
        header_fill = PatternFill(start_color="2c5aa0", end_color="2c5aa0", fill_type="solid")
        header_font = Font(color="FFFFFF", bold=True, size=12)
        title_font = Font(bold=True, size=16, color="2c5aa0")
        bold_font = Font(bold=True)
        center_align = Alignment(horizontal="center", vertical="center")
        left_align = Alignment(horizontal="left", vertical="center")
        right_align = Alignment(horizontal="right", vertical="center")
        border = Border(
            left=Side(style='thin'),
            right=Side(style='thin'),
            top=Side(style='thin'),
            bottom=Side(style='thin')
        )
        
        # Add company header
        ws.merge_cells('A1:G1')
        ws['A1'] = 'Arab Travel Group'
        ws['A1'].font = title_font
        ws['A1'].alignment = center_align
        
        ws.merge_cells('A2:G2')
        ws['A2'] = 'INVOICE'
        ws['A2'].font = Font(bold=True, size=14, color="2c5aa0")
        ws['A2'].alignment = center_align
        
        # Invoice number
        ws.merge_cells('A4:G4')
        ws['A4'] = f'Invoice #: {invoice.invoice_number}'
        ws['A4'].font = Font(bold=True, size=12, color="2c5aa0")
        ws['A4'].alignment = center_align
        
        # Agency and invoice info
        row = 6
        ws[f'A{row}'] = 'Bill To:'
        ws[f'A{row}'].font = bold_font
        ws[f'B{row}'] = agency.name
        
        row += 1
        ws[f'B{row}'] = agency.company_name or ''
        
        row += 1
        ws[f'A{row}'] = 'Invoice Date:'
        ws[f'A{row}'].font = bold_font
        ws[f'B{row}'] = invoice.invoice_date.strftime('%B %d, %Y')
        
        row += 1
        ws[f'A{row}'] = 'Period:'
        ws[f'A{row}'].font = bold_font
        ws[f'B{row}'] = f"{invoice.period_start.strftime('%b %d')} - {invoice.period_end.strftime('%b %d, %Y')}"
        
        row += 1
        ws[f'A{row}'] = 'Payment Status:'
        ws[f'A{row}'].font = bold_font
        ws[f'B{row}'] = invoice.payment_status
        
        # Service items table header
        row += 2
        header_row = row
        headers = ['Ref', 'Lead Guest', 'Supplier Ref', 'Service', 'Description', 'Dates', 'Amount']
        for col_num, header in enumerate(headers, 1):
            cell = ws.cell(row=row, column=col_num)
            cell.value = header
            cell.font = header_font
            cell.fill = header_fill
            cell.alignment = center_align
            cell.border = border
        
        # Add service items
        for booking in bookings:
            for item in booking.service_items:
                row += 1
                
                # Extract lead guest, confirmation ref and selling amount from document
                lead_guest = 'N/A'
                supplier_ref = 'N/A'
                selling_amount = item.amount  # Default to service item amount
                
                # Look through documents for confirmation data
                for confirmation_doc in item.documents:
                    if confirmation_doc.document_type == 'CONFIRMATION':
                        # First, use document_number as supplier reference (this is the confirmation number)
                        if confirmation_doc.document_number and supplier_ref == 'N/A':
                            supplier_ref = confirmation_doc.document_number
                        
                        # Parse notes for additional data
                        if confirmation_doc.notes:
                            try:
                                conf_data = json.loads(confirmation_doc.notes) if isinstance(confirmation_doc.notes, str) else confirmation_doc.notes
                                
                                # Extract lead guest based on service type
                                if not lead_guest or lead_guest == 'N/A':
                                    if item.service_type == 'HOTEL' and conf_data.get('rooms'):
                                        lead_guest = conf_data['rooms'][0].get('lead_passenger', conf_data['rooms'][0].get('lead_guest', 'N/A'))
                                    elif item.service_type == 'FLIGHT' and conf_data.get('passenger_names'):
                                        lead_guest = conf_data['passenger_names'][0] if conf_data['passenger_names'] else 'N/A'
                                    elif conf_data.get('applicant_name'):
                                        lead_guest = conf_data['applicant_name']
                                    elif conf_data.get('insured_name'):
                                        lead_guest = conf_data['insured_name']
                                    elif conf_data.get('passenger_name'):
                                        lead_guest = conf_data['passenger_name']
                                
                                # Fallback confirmation reference from notes if not in document_number
                                if supplier_ref == 'N/A':
                                    supplier_ref = (conf_data.get('confirmation_reference') or 
                                                  conf_data.get('confirmation_number') or 
                                                  conf_data.get('booking_reference') or
                                                  conf_data.get('pnr') or
                                                  conf_data.get('supplier_booking_id') or
                                                  'N/A')
                                
                                # Get selling amount from confirmation data if item.amount is 0
                                if selling_amount == 0 and conf_data.get('selling_amount'):
                                    selling_amount = float(conf_data.get('selling_amount', 0))
                                    
                            except Exception as e:
                                print(f"Error parsing confirmation data for item {item.id}: {str(e)}")
                                pass
                
                # Fallback to booking's lead guest name if not found
                if not lead_guest or lead_guest == 'N/A':
                    lead_guest = booking.lead_guest_name or 'N/A'
                
                # Write data
                ws.cell(row=row, column=1).value = booking.reference_number
                ws.cell(row=row, column=2).value = lead_guest
                ws.cell(row=row, column=3).value = supplier_ref
                ws.cell(row=row, column=4).value = item.service_type
                ws.cell(row=row, column=5).value = item.description or ''
                
                dates = ''
                if item.start_date and item.end_date:
                    dates = f"{item.start_date.strftime('%d %b')} - {item.end_date.strftime('%d %b %Y')}"
                ws.cell(row=row, column=6).value = dates
                ws.cell(row=row, column=7).value = f'${selling_amount:.2f}'
                
                # Apply borders
                for col_num in range(1, 8):
                    ws.cell(row=row, column=col_num).border = border
                    ws.cell(row=row, column=col_num).alignment = left_align
                ws.cell(row=row, column=7).alignment = right_align
        
        # Add totals
        row += 1
        ws.cell(row=row, column=6).value = 'TOTAL:'
        ws.cell(row=row, column=6).font = bold_font
        ws.cell(row=row, column=6).alignment = right_align
        ws.cell(row=row, column=7).value = f'${invoice.total_amount:.2f}'
        ws.cell(row=row, column=7).font = bold_font
        ws.cell(row=row, column=7).alignment = right_align
        
        row += 1
        ws.cell(row=row, column=6).value = 'Paid:'
        ws.cell(row=row, column=6).font = bold_font
        ws.cell(row=row, column=6).alignment = right_align
        ws.cell(row=row, column=7).value = f'${invoice.get_total_paid():.2f}'
        ws.cell(row=row, column=7).font = bold_font
        ws.cell(row=row, column=7).alignment = right_align
        
        row += 1
        ws.cell(row=row, column=6).value = 'Balance:'
        ws.cell(row=row, column=6).font = bold_font
        ws.cell(row=row, column=6).alignment = right_align
        ws.cell(row=row, column=7).value = f'${invoice.get_outstanding_balance():.2f}'
        ws.cell(row=row, column=7).font = bold_font
        ws.cell(row=row, column=7).alignment = right_align
        
        # Auto-adjust column widths
        ws.column_dimensions['A'].width = 12
        ws.column_dimensions['B'].width = 20
        ws.column_dimensions['C'].width = 15
        ws.column_dimensions['D'].width = 12
        ws.column_dimensions['E'].width = 40
        ws.column_dimensions['F'].width = 20
        ws.column_dimensions['G'].width = 12
        
        # Save to buffer
        buffer = io.BytesIO()
        wb.save(buffer)
        buffer.seek(0)
        
        return send_file(
            buffer,
            as_attachment=True,
            download_name=f'Invoice_{invoice.invoice_number}.xlsx',
            mimetype='application/vnd.openxmlformats-officedocument.spreadsheetml.sheet'
        )
        
    except Exception as e:
        flash(f'Error generating Excel file: {str(e)}', 'danger')
        return redirect(url_for('b2b.invoice_details', invoice_id=invoice_id))


# ============================================
# PREPAYMENT / CREDIT BALANCE ROUTES
# ============================================

@b2b_bp.route('/agency/<int:agency_id>/prepayments')
@login_required
def agency_prepayments(agency_id):
    """View all prepayments for an agency"""
    agency = Customer.query.get_or_404(agency_id)
    prepayments = AgencyPrepayment.query.filter_by(agency_id=agency_id).order_by(AgencyPrepayment.payment_date.desc()).all()
    
    # Calculate credit balance
    credit_balance = AgencyPrepayment.get_agency_credit_balance(agency_id)
    
    return render_template('b2b/agency_prepayments.html',
                         agency=agency,
                         prepayments=prepayments,
                         credit_balance=credit_balance,
                         today=datetime.now().strftime('%Y-%m-%d'))


@b2b_bp.route('/agency/<int:agency_id>/prepayment/add', methods=['POST'])
@login_required
def add_prepayment(agency_id):
    """Record a new prepayment for an agency"""
    try:
        agency = Customer.query.get_or_404(agency_id)
        
        amount = float(request.form.get('amount', 0))
        payment_date_str = request.form.get('payment_date')
        payment_method = request.form.get('payment_method')
        notes = request.form.get('notes', '')
        
        if amount <= 0:
            flash('Prepayment amount must be greater than 0', 'danger')
            return redirect(url_for('b2b.agency_prepayments', agency_id=agency_id))
        
        # Parse payment date
        payment_date = datetime.strptime(payment_date_str, '%Y-%m-%d').date()
        
        # Generate reference number
        reference_number = AgencyPrepayment.generate_reference_number()
        
        # Create prepayment record
        created_by_id = current_user.id if current_user.is_authenticated else None
        prepayment = AgencyPrepayment(
            agency_id=agency_id,
            amount=amount,
            payment_date=payment_date,
            payment_method=payment_method,
            reference_number=reference_number,
            notes=notes,
            created_by_id=created_by_id
        )
        
        db.session.add(prepayment)
        db.session.commit()
        
        flash(f'Prepayment of ${amount:.2f} recorded successfully! Reference: {reference_number}', 'success')
        return redirect(url_for('b2b.agency_prepayments', agency_id=agency_id))
        
    except Exception as e:
        db.session.rollback()
        flash(f'Error recording prepayment: {str(e)}', 'danger')
        return redirect(url_for('b2b.agency_prepayments', agency_id=agency_id))


def _auto_apply_credits_to_invoice(invoice, payment_date, created_by_id):
    """After any payment, auto-apply all remaining available credits to cover the invoice balance.
    This ensures credits shown in the NET AMOUNT DUE display are formally recorded as allocations,
    so they are consumed and don't carry over to future invoices."""
    remaining = invoice.get_outstanding_balance()
    if remaining <= 0.01:
        return  # Already settled

    # Get all prepayments with available balance, oldest first
    all_prepayments = AgencyPrepayment.query.filter_by(
        agency_id=invoice.agency_id
    ).order_by(AgencyPrepayment.created_at.asc()).all()

    for prepayment in all_prepayments:
        if remaining <= 0.01:
            break
        available = prepayment.get_available_balance()
        if available <= 0.005:
            continue
        apply_amount = round(min(available, remaining), 2)
        credit_payment = AgencyInvoicePayment(
            agency_invoice_id=invoice.id,
            amount=apply_amount,
            payment_date=payment_date,
            payment_method='Credit Applied',
            notes=f'Auto-applied from prepayment {prepayment.reference_number}',
            created_by_id=created_by_id,
            prepayment_id=prepayment.id
        )
        db.session.add(credit_payment)
        remaining -= apply_amount

    invoice.update_payment_status()


@b2b_bp.route('/invoice/<int:invoice_id>/apply-credit', methods=['POST'])
@login_required
def apply_credit_to_invoice(invoice_id):
    """Apply prepayment credit to an invoice"""
    try:
        invoice = AgencyInvoice.query.get_or_404(invoice_id)
        
        prepayment_id = request.form.get('prepayment_id')
        amount = float(request.form.get('amount', 0))
        
        if not prepayment_id:
            flash('Please select a prepayment to apply', 'danger')
            return redirect(url_for('b2b.invoice_details', invoice_id=invoice_id))
        
        prepayment = AgencyPrepayment.query.get_or_404(prepayment_id)
        
        # Validate prepayment belongs to same agency
        if prepayment.agency_id != invoice.agency_id:
            flash('Prepayment does not belong to this agency', 'danger')
            return redirect(url_for('b2b.invoice_details', invoice_id=invoice_id))
        
        # Validate amount
        available_balance = prepayment.get_available_balance()
        invoice_outstanding = invoice.get_outstanding_balance()
        
        # Include previous debits in the total due calculation
        previous_debit = AgencyDebit.get_agency_debit_balance(invoice.agency_id)
        total_due = invoice_outstanding + previous_debit
        
        if amount <= 0:
            flash('Amount must be greater than 0', 'danger')
            return redirect(url_for('b2b.invoice_details', invoice_id=invoice_id))
        
        if amount > available_balance:
            flash(f'Amount exceeds available prepayment balance (${available_balance:.2f})', 'danger')
            return redirect(url_for('b2b.invoice_details', invoice_id=invoice_id))
        
        if amount > total_due:
            flash(f'Amount exceeds total outstanding balance (${total_due:.2f})', 'danger')
            return redirect(url_for('b2b.invoice_details', invoice_id=invoice_id))
        
        # Create payment record linked to prepayment
        created_by_id = current_user.id if current_user.is_authenticated else None
        payment = AgencyInvoicePayment(
            agency_invoice_id=invoice.id,
            amount=amount,
            payment_date=datetime.now().date(),
            payment_method='Credit Applied',
            notes=f'Applied from prepayment {prepayment.reference_number}',
            created_by_id=created_by_id,
            prepayment_id=prepayment.id
        )
        
        db.session.add(payment)
        db.session.flush()  # Persist so get_outstanding_balance() sees it

        # Auto-apply any other available credits to cover remaining balance
        _auto_apply_credits_to_invoice(invoice, datetime.now().date(), created_by_id)

        # Update invoice payment status
        invoice.update_payment_status()

        db.session.commit()

        flash(f'Credit of ${amount:.2f} applied from prepayment {prepayment.reference_number}', 'success')
        return redirect(url_for('b2b.invoice_details', invoice_id=invoice_id))

    except Exception as e:
        db.session.rollback()
        flash(f'Error applying credit: {str(e)}', 'danger')
        return redirect(url_for('b2b.invoice_details', invoice_id=invoice_id))


@b2b_bp.route('/prepayment/<int:prepayment_id>/delete', methods=['POST'])
@login_required
def delete_prepayment(prepayment_id):
    """Delete a prepayment (only if not allocated)"""
    try:
        prepayment = AgencyPrepayment.query.get_or_404(prepayment_id)
        agency_id = prepayment.agency_id
        
        # Check if prepayment has allocations
        if prepayment.get_allocated_amount() > 0:
            flash('Cannot delete prepayment that has been applied to invoices', 'danger')
            return redirect(url_for('b2b.agency_prepayments', agency_id=agency_id))
        
        db.session.delete(prepayment)
        db.session.commit()
        
        flash('Prepayment deleted successfully', 'success')
        return redirect(url_for('b2b.agency_prepayments', agency_id=agency_id))
        
    except Exception as e:
        db.session.rollback()
        flash(f'Error deleting prepayment: {str(e)}', 'danger')
        return redirect(url_for('b2b.agency_prepayments', agency_id=prepayment.agency_id))


# ============================================
# AGENCY DEBIT / OUTSTANDING BALANCE ROUTES
# ============================================

@b2b_bp.route('/agency/<int:agency_id>/debits')
@login_required
def agency_debits(agency_id):
    """View all debits for an agency"""
    agency = Customer.query.get_or_404(agency_id)
    debits = AgencyDebit.query.filter_by(agency_id=agency_id).order_by(AgencyDebit.debit_date.desc()).all()
    
    # Calculate outstanding debit balance
    debit_balance = AgencyDebit.get_agency_debit_balance(agency_id)
    
    return render_template('b2b/agency_debits.html',
                         agency=agency,
                         debits=debits,
                         debit_balance=debit_balance,
                         today=datetime.now().strftime('%Y-%m-%d'))


@b2b_bp.route('/agency/<int:agency_id>/debit/add', methods=['POST'])
@login_required
def add_debit(agency_id):
    """Record a new debit/outstanding balance for an agency"""
    try:
        agency = Customer.query.get_or_404(agency_id)
        
        amount = float(request.form.get('amount', 0))
        debit_date_str = request.form.get('debit_date')
        description = request.form.get('description', '')
        notes = request.form.get('notes', '')
        
        if amount <= 0:
            flash('Debit amount must be greater than 0', 'danger')
            return redirect(url_for('b2b.agency_debits', agency_id=agency_id))
        
        # Parse debit date
        debit_date = datetime.strptime(debit_date_str, '%Y-%m-%d').date()
        
        # Generate reference number
        reference_number = AgencyDebit.generate_reference_number()
        
        # Create debit record
        created_by_id = current_user.id if current_user.is_authenticated else None
        debit = AgencyDebit(
            agency_id=agency_id,
            amount=amount,
            debit_date=debit_date,
            reference_number=reference_number,
            description=description,
            notes=notes,
            created_by_id=created_by_id
        )
        
        db.session.add(debit)
        db.session.commit()
        
        flash(f'Debit of ${amount:.2f} recorded successfully! Reference: {reference_number}', 'success')
        return redirect(url_for('b2b.agency_debits', agency_id=agency_id))
        
    except Exception as e:
        db.session.rollback()
        flash(f'Error recording debit: {str(e)}', 'danger')
        return redirect(url_for('b2b.agency_debits', agency_id=agency_id))


@b2b_bp.route('/debit/<int:debit_id>/payment', methods=['POST'])
@login_required
def record_debit_payment(debit_id):
    """Record a payment against an outstanding debit"""
    try:
        debit = AgencyDebit.query.get_or_404(debit_id)
        
        amount = float(request.form.get('amount', 0))
        payment_date_str = request.form.get('payment_date')
        payment_method = request.form.get('payment_method')
        notes = request.form.get('notes', '')
        
        if amount <= 0:
            flash('Payment amount must be greater than 0', 'danger')
            return redirect(url_for('b2b.agency_debits', agency_id=debit.agency_id))
        
        # Validate amount doesn't exceed outstanding balance
        outstanding = debit.get_outstanding_balance()
        if amount > outstanding:
            flash(f'Payment amount exceeds outstanding balance (${outstanding:.2f})', 'danger')
            return redirect(url_for('b2b.agency_debits', agency_id=debit.agency_id))
        
        # Parse payment date
        payment_date = datetime.strptime(payment_date_str, '%Y-%m-%d').date()
        
        # Create payment record
        created_by_id = current_user.id if current_user.is_authenticated else None
        payment = AgencyDebitPayment(
            agency_debit_id=debit.id,
            amount=amount,
            payment_date=payment_date,
            payment_method=payment_method,
            notes=notes,
            created_by_id=created_by_id
        )
        
        db.session.add(payment)
        db.session.commit()
        
        flash(f'Payment of ${amount:.2f} recorded against debit {debit.reference_number}', 'success')
        return redirect(url_for('b2b.agency_debits', agency_id=debit.agency_id))
        
    except Exception as e:
        db.session.rollback()
        flash(f'Error recording payment: {str(e)}', 'danger')
        return redirect(url_for('b2b.agency_debits', agency_id=debit.agency_id))


@b2b_bp.route('/debit/<int:debit_id>/delete', methods=['POST'])
@login_required
def delete_debit(debit_id):
    """Delete a debit (only if no payments recorded)"""
    try:
        debit = AgencyDebit.query.get_or_404(debit_id)
        agency_id = debit.agency_id
        
        # Check if debit has payments
        if debit.get_paid_amount() > 0:
            flash('Cannot delete debit that has payments recorded', 'danger')
            return redirect(url_for('b2b.agency_debits', agency_id=agency_id))
        
        db.session.delete(debit)
        db.session.commit()
        
        flash('Debit deleted successfully', 'success')
        return redirect(url_for('b2b.agency_debits', agency_id=agency_id))
        
    except Exception as e:
        db.session.rollback()
        flash(f'Error deleting debit: {str(e)}', 'danger')
        return redirect(url_for('b2b.agency_debits', agency_id=debit.agency_id))


@b2b_bp.route('/balance-summary')
@login_required
def balance_summary():
    """Agency Balance Summary Report - shows all agencies with outstanding balances"""
    from sqlalchemy import func
    from sqlalchemy.orm import joinedload
    
    # Get selected period or default to current
    period_id = request.args.get('period_id')
    if period_id:
        current_period = BillingPeriod.query.get_or_404(period_id)
    else:
        current_period = BillingPeriod.get_or_create_current()
    
    # Get all billing periods for dropdown
    billing_periods = BillingPeriod.query.order_by(
        BillingPeriod.year.desc(),
        BillingPeriod.month.desc()
    ).all()
    
    # CORRECT ACCOUNTING: Calculate outstanding PER-INVOICE, then sum
    # This prevents overpayments on one invoice from offsetting underpayments on another
    
    # Get ALL invoices with their payment totals
    invoice_payments = db.session.query(
        AgencyInvoice.id,
        AgencyInvoice.agency_id,
        AgencyInvoice.billing_period_id,
        AgencyInvoice.total_amount,
        func.coalesce(func.sum(AgencyInvoicePayment.amount), 0).label('paid_amount')
    ).outerjoin(
        AgencyInvoicePayment, AgencyInvoice.id == AgencyInvoicePayment.agency_invoice_id
    ).group_by(
        AgencyInvoice.id, AgencyInvoice.agency_id, AgencyInvoice.billing_period_id, AgencyInvoice.total_amount
    ).all()
    
    current_invoice_dict = {}
    agency_ids_with_current_invoices = set()
    
    for row in invoice_payments:
        agency_id = row.agency_id
        invoice_amount = float(row.total_amount or 0)
        paid_amount = float(row.paid_amount or 0)
        outstanding = max(0, invoice_amount - paid_amount)
        
        if row.billing_period_id == current_period.id:
            agency_ids_with_current_invoices.add(agency_id)
            if agency_id not in current_invoice_dict:
                current_invoice_dict[agency_id] = {'invoice_amount': 0, 'paid_amount': 0, 'outstanding': 0}
            current_invoice_dict[agency_id]['invoice_amount'] += invoice_amount
            current_invoice_dict[agency_id]['paid_amount'] += paid_amount
            current_invoice_dict[agency_id]['outstanding'] += outstanding
    
    agencies = Customer.query.filter(
        (Customer.customer_type == 'Agency') | (Customer.customer_type == 'Corporate')
    ).order_by(Customer.first_name).all()

    all_agency_ids = [a.id for a in agencies]

    # Bulk-calculate rolling balances (4 queries total instead of N*4)
    rolling_balances = _calculate_all_rolling_balances(all_agency_ids, current_period)

    # Bulk-calculate credit balances for all agencies (2 queries total)
    credit_rows = db.session.query(
        AgencyPrepayment.agency_id,
        AgencyPrepayment.amount,
        func.coalesce(func.sum(AgencyInvoicePayment.amount), 0).label('allocated')
    ).outerjoin(
        AgencyInvoicePayment, AgencyInvoicePayment.prepayment_id == AgencyPrepayment.id
    ).filter(
        AgencyPrepayment.agency_id.in_(all_agency_ids)
    ).group_by(AgencyPrepayment.id, AgencyPrepayment.agency_id, AgencyPrepayment.amount).all()

    credit_balances = {}
    for r in credit_rows:
        avail = max(0.0, float(r.amount) - float(r.allocated))
        credit_balances[r.agency_id] = credit_balances.get(r.agency_id, 0.0) + avail

    # Bulk-fetch current-period invoices for action buttons
    current_invoices_by_agency = {}
    if agency_ids_with_current_invoices:
        cur_invoices = AgencyInvoice.query.filter(
            AgencyInvoice.agency_id.in_(list(agency_ids_with_current_invoices)),
            AgencyInvoice.billing_period_id == current_period.id
        ).all()
        for inv in cur_invoices:
            current_invoices_by_agency.setdefault(inv.agency_id, []).append(inv)

    summary_data = []
    totals = {
        'invoice_amount': 0,
        'paid_amount': 0,
        'invoice_outstanding': 0,
        'previous_balance': 0,
        'credit_balance': 0,
        'total_due': 0
    }

    for agency in agencies:
        curr_data = current_invoice_dict.get(agency.id, {'invoice_amount': 0, 'paid_amount': 0, 'outstanding': 0})
        invoice_amount = curr_data['invoice_amount']
        paid_amount = curr_data['paid_amount']
        invoice_outstanding = curr_data['outstanding']

        previous_balance = rolling_balances.get(agency.id, 0.0)
        credit_balance = credit_balances.get(agency.id, 0.0)

        total_due = max(0, invoice_outstanding + previous_balance - credit_balance)

        # Include agencies with ANY outstanding balance (current or previous) or credits
        if invoice_amount > 0 or previous_balance > 0 or total_due > 0 or credit_balance > 0:
            invoices = current_invoices_by_agency.get(agency.id, [])

            summary_data.append({
                'agency': agency,
                'invoices': invoices,
                'invoice_amount': invoice_amount,
                'paid_amount': paid_amount,
                'invoice_outstanding': invoice_outstanding,
                'previous_balance': previous_balance,
                'credit_balance': credit_balance,
                'total_due': total_due
            })

            # Update totals
            totals['invoice_amount'] += invoice_amount
            totals['paid_amount'] += paid_amount
            totals['invoice_outstanding'] += invoice_outstanding
            totals['previous_balance'] += previous_balance
            totals['credit_balance'] += credit_balance
            totals['total_due'] += total_due
    
    return render_template('b2b/balance_summary.html',
                         summary_data=summary_data,
                         totals=totals,
                         current_period=current_period,
                         billing_periods=billing_periods,
                         now=datetime.now())


@b2b_bp.route('/balance-summary/pdf')
@login_required
def balance_summary_pdf():
    """Download Agency Balance Summary as PDF"""
    import logging
    import traceback
    from sqlalchemy import func
    try:
        return _balance_summary_pdf_inner()
    except Exception as e:
        logging.error(f"[PDF ERROR] {e}\n{traceback.format_exc()}")
        return f"<pre>PDF generation error:\n{traceback.format_exc()}</pre>", 500

def _balance_summary_pdf_inner():
    from sqlalchemy import func
    # Get selected period
    period_id = request.args.get('period_id')
    if period_id:
        current_period = BillingPeriod.query.get_or_404(period_id)
    else:
        current_period = BillingPeriod.get_or_create_current()
    
    # Get all agencies with their balance data
    agencies = Customer.query.filter(
        (Customer.customer_type == 'Agency') | (Customer.customer_type == 'Corporate')
    ).order_by(Customer.first_name).all()
    
    # CORRECT ACCOUNTING: Calculate outstanding PER-INVOICE to prevent cross-invoice offsetting
    invoice_payments = db.session.query(
        AgencyInvoice.id,
        AgencyInvoice.agency_id,
        AgencyInvoice.billing_period_id,
        AgencyInvoice.total_amount,
        func.coalesce(func.sum(AgencyInvoicePayment.amount), 0).label('paid_amount')
    ).outerjoin(
        AgencyInvoicePayment, AgencyInvoice.id == AgencyInvoicePayment.agency_invoice_id
    ).group_by(
        AgencyInvoice.id, AgencyInvoice.agency_id, AgencyInvoice.billing_period_id, AgencyInvoice.total_amount
    ).all()
    
    current_invoice_dict = {}
    
    for row in invoice_payments:
        agency_id = row.agency_id
        invoice_amount = float(row.total_amount or 0)
        paid_amount = float(row.paid_amount or 0)
        outstanding = max(0, invoice_amount - paid_amount)
        
        if row.billing_period_id == current_period.id:
            if agency_id not in current_invoice_dict:
                current_invoice_dict[agency_id] = {'invoice_amount': 0, 'paid_amount': 0, 'outstanding': 0}
            current_invoice_dict[agency_id]['invoice_amount'] += invoice_amount
            current_invoice_dict[agency_id]['paid_amount'] += paid_amount
            current_invoice_dict[agency_id]['outstanding'] += outstanding
    
    all_agency_ids = [a.id for a in agencies]

    # Bulk calculations (same logic as balance_summary route)
    rolling_balances = _calculate_all_rolling_balances(all_agency_ids, current_period)

    credit_rows = db.session.query(
        AgencyPrepayment.agency_id,
        AgencyPrepayment.amount,
        func.coalesce(func.sum(AgencyInvoicePayment.amount), 0).label('allocated')
    ).outerjoin(
        AgencyInvoicePayment, AgencyInvoicePayment.prepayment_id == AgencyPrepayment.id
    ).filter(
        AgencyPrepayment.agency_id.in_(all_agency_ids)
    ).group_by(AgencyPrepayment.id, AgencyPrepayment.agency_id, AgencyPrepayment.amount).all()

    credit_balances = {}
    for r in credit_rows:
        avail = max(0.0, float(r.amount) - float(r.allocated))
        credit_balances[r.agency_id] = credit_balances.get(r.agency_id, 0.0) + avail

    summary_data = []
    totals = {'invoice_amount': 0, 'paid_amount': 0, 'invoice_outstanding': 0, 'previous_balance': 0, 'credit_balance': 0, 'total_due': 0}

    for agency in agencies:
        curr_data = current_invoice_dict.get(agency.id, {'invoice_amount': 0, 'paid_amount': 0, 'outstanding': 0})
        invoice_amount = curr_data['invoice_amount']
        paid_amount = curr_data['paid_amount']
        invoice_outstanding = curr_data['outstanding']

        previous_balance = rolling_balances.get(agency.id, 0.0)
        credit_balance = credit_balances.get(agency.id, 0.0)
        total_due = max(0, invoice_outstanding + previous_balance - credit_balance)

        if invoice_amount > 0 or previous_balance > 0 or credit_balance > 0 or total_due > 0:
            summary_data.append({
                'agency': agency,
                'invoice_amount': invoice_amount,
                'paid_amount': paid_amount,
                'invoice_outstanding': invoice_outstanding,
                'previous_balance': previous_balance,
                'credit_balance': credit_balance,
                'total_due': total_due
            })
            totals['invoice_amount'] += invoice_amount
            totals['paid_amount'] += paid_amount
            totals['invoice_outstanding'] += invoice_outstanding
            totals['previous_balance'] += previous_balance
            totals['credit_balance'] += credit_balance
            totals['total_due'] += total_due

    # Create PDF
    buffer = io.BytesIO()
    doc = SimpleDocTemplate(buffer, pagesize=landscape(letter), topMargin=0.5*inch, bottomMargin=0.5*inch,
                           leftMargin=0.4*inch, rightMargin=0.4*inch)
    styles = getSampleStyleSheet()
    story = []
    
    page_width = 10.2*inch
    navy_primary = colors.HexColor('#0B1F3B')
    navy_dark = colors.HexColor('#1E3A5F')
    light_gray = colors.HexColor('#F3F4F6')
    green_color = colors.HexColor('#198754')
    orange_color = colors.HexColor('#E85D3D')
    total_orange = colors.HexColor('#F56B2A')
    
    logo_path = os.path.join(os.path.dirname(__file__), '../static/arabilogo.jpg')
    try:
        if os.path.exists(logo_path):
            logo = Image(logo_path, width=1.2*inch, height=1.2*inch)
            company_para = Paragraph('<para align="center"><b><font size="18" color="white">Arab Travel Group</font></b><br/><font size="14" color="white">AGENCY BALANCE SUMMARY</font></para>', styles['Normal'])
            header_data = [[logo, company_para]]
            header_table = Table(header_data, colWidths=[1.5*inch, page_width - 1.5*inch])
            header_table.setStyle(TableStyle([
                ('BACKGROUND', (0, 0), (-1, -1), navy_primary),
                ('ALIGN', (0, 0), (0, 0), 'CENTER'),
                ('ALIGN', (1, 0), (1, 0), 'CENTER'),
                ('VALIGN', (0, 0), (-1, -1), 'MIDDLE'),
                ('TOPPADDING', (0, 0), (-1, -1), 15),
                ('BOTTOMPADDING', (0, 0), (-1, -1), 15),
            ]))
        else:
            header_data = [['Arab Travel Group'], ['AGENCY BALANCE SUMMARY']]
            header_table = Table(header_data, colWidths=[page_width])
            header_table.setStyle(TableStyle([
                ('BACKGROUND', (0, 0), (-1, -1), navy_primary),
                ('TEXTCOLOR', (0, 0), (-1, -1), colors.white),
                ('ALIGN', (0, 0), (-1, -1), 'CENTER'),
                ('FONTNAME', (0, 0), (0, 0), 'Helvetica-Bold'),
                ('FONTSIZE', (0, 0), (0, 0), 18),
            ]))
    except:
        header_data = [['Arab Travel Group'], ['AGENCY BALANCE SUMMARY']]
        header_table = Table(header_data, colWidths=[page_width])
        header_table.setStyle(TableStyle([
            ('BACKGROUND', (0, 0), (-1, -1), navy_primary),
            ('TEXTCOLOR', (0, 0), (-1, -1), colors.white),
            ('ALIGN', (0, 0), (-1, -1), 'CENTER'),
        ]))
    
    story.append(header_table)
    story.append(Spacer(1, 0.3*inch))
    
    period_data = [[f'Period: {current_period.period_name}', f'Generated: {datetime.now().strftime("%B %d, %Y")}']]
    period_table = Table(period_data, colWidths=[page_width*0.5, page_width*0.5])
    period_table.setStyle(TableStyle([
        ('BACKGROUND', (0, 0), (-1, -1), light_gray),
        ('TEXTCOLOR', (0, 0), (-1, -1), navy_primary),
        ('ALIGN', (0, 0), (0, 0), 'LEFT'),
        ('ALIGN', (1, 0), (1, 0), 'RIGHT'),
        ('FONTNAME', (0, 0), (-1, -1), 'Helvetica-Bold'),
        ('FONTSIZE', (0, 0), (-1, -1), 11),
        ('TOPPADDING', (0, 0), (-1, -1), 8),
        ('BOTTOMPADDING', (0, 0), (-1, -1), 8),
        ('LEFTPADDING', (0, 0), (-1, -1), 10),
        ('RIGHTPADDING', (0, 0), (-1, -1), 10),
    ]))
    story.append(period_table)
    story.append(Spacer(1, 0.3*inch))
    
    col_widths = [2.6*inch, 1.3*inch, 1.1*inch, 1.1*inch, 1.3*inch, 1.3*inch, 1.5*inch]
    
    table_data = [['Agency', 'Invoice Amount', 'Paid', 'Credits', 'Outstanding', 'Prev. Bal.', 'Total Due']]
    
    for item in summary_data:
        table_data.append([
            item['agency'].name,
            f"${item['invoice_amount']:,.2f}",
            f"${item['paid_amount']:,.2f}",
            f"${item['credit_balance']:,.2f}" if item.get('credit_balance', 0) > 0 else '-',
            f"${item['invoice_outstanding']:,.2f}",
            f"${item['previous_balance']:,.2f}" if item['previous_balance'] > 0 else '-',
            f"${item['total_due']:,.2f}"
        ])
    
    table_data.append([
        'TOTALS',
        f"${totals['invoice_amount']:,.2f}",
        f"${totals['paid_amount']:,.2f}",
        f"${totals.get('credit_balance', 0):,.2f}" if totals.get('credit_balance', 0) > 0 else '-',
        f"${totals['invoice_outstanding']:,.2f}",
        f"${totals['previous_balance']:,.2f}",
        f"${totals['total_due']:,.2f}"
    ])
    
    data_table = Table(table_data, colWidths=col_widths)
    
    style_commands = [
        ('BACKGROUND', (0, 0), (-1, 0), navy_primary),
        ('TEXTCOLOR', (0, 0), (-1, 0), colors.white),
        ('ALIGN', (0, 0), (-1, 0), 'CENTER'),
        ('FONTNAME', (0, 0), (-1, 0), 'Helvetica-Bold'),
        ('FONTSIZE', (0, 0), (-1, 0), 10),
        ('BOTTOMPADDING', (0, 0), (-1, 0), 10),
        ('TOPPADDING', (0, 0), (-1, 0), 10),
        ('GRID', (0, 0), (-1, -1), 0.5, colors.HexColor('#DEE2E6')),
        ('LINEBELOW', (0, 0), (-1, 0), 1.5, navy_primary),
        ('FONTSIZE', (0, 1), (-1, -1), 9),
        ('FONTNAME', (0, 1), (-1, -2), 'Helvetica'),
        ('ALIGN', (1, 1), (-1, -1), 'RIGHT'),
        ('ALIGN', (0, 1), (0, -1), 'LEFT'),
        ('LEFTPADDING', (0, 0), (-1, -1), 6),
        ('RIGHTPADDING', (0, 0), (-1, -1), 6),
        ('TOPPADDING', (0, 1), (-1, -1), 6),
        ('BOTTOMPADDING', (0, 1), (-1, -1), 6),
        ('BACKGROUND', (0, -1), (-1, -1), light_gray),
        ('FONTNAME', (0, -1), (-1, -1), 'Helvetica-Bold'),
        ('TEXTCOLOR', (0, -1), (-1, -1), navy_primary),
        ('LINEABOVE', (0, -1), (-1, -1), 1.5, navy_primary),
    ]
    
    for row_idx in range(1, len(table_data) - 1):
        if row_idx % 2 == 0:
            style_commands.append(('BACKGROUND', (0, row_idx), (-1, row_idx), colors.HexColor('#F8F9FA')))
        style_commands.append(('TEXTCOLOR', (2, row_idx), (2, row_idx), green_color))
        style_commands.append(('TEXTCOLOR', (4, row_idx), (4, row_idx), orange_color))
        style_commands.append(('TEXTCOLOR', (6, row_idx), (6, row_idx), navy_primary))
        style_commands.append(('FONTNAME', (6, row_idx), (6, row_idx), 'Helvetica-Bold'))
    
    data_table.setStyle(TableStyle(style_commands))
    story.append(data_table)
    story.append(Spacer(1, 0.3*inch))
    
    footer_text = Paragraph(
        '<para align="center"><font size="8" color="#666666">'
        'For any inquiries, please contact us at info@arabtravelgroup.com'
        '</font></para>',
        styles['Normal']
    )
    story.append(footer_text)
    
    doc.build(story)
    buffer.seek(0)
    
    filename = f'Balance_Summary_{current_period.period_name.replace(" ", "_")}.pdf'
    return send_file(buffer, as_attachment=True, download_name=filename, mimetype='application/pdf')


@b2b_bp.route('/balance-summary/excel')
@login_required
def balance_summary_excel():
    """Download Agency Balance Summary as Excel"""
    from sqlalchemy import func
    
    # Get selected period
    period_id = request.args.get('period_id')
    if period_id:
        current_period = BillingPeriod.query.get_or_404(period_id)
    else:
        current_period = BillingPeriod.get_or_create_current()
    
    # Get all agencies with their balance data
    agencies = Customer.query.filter(
        (Customer.customer_type == 'Agency') | (Customer.customer_type == 'Corporate')
    ).order_by(Customer.first_name).all()
    
    # CORRECT ACCOUNTING: Calculate outstanding PER-INVOICE to prevent cross-invoice offsetting
    invoice_payments = db.session.query(
        AgencyInvoice.id,
        AgencyInvoice.agency_id,
        AgencyInvoice.billing_period_id,
        AgencyInvoice.total_amount,
        func.coalesce(func.sum(AgencyInvoicePayment.amount), 0).label('paid_amount')
    ).outerjoin(
        AgencyInvoicePayment, AgencyInvoice.id == AgencyInvoicePayment.agency_invoice_id
    ).group_by(
        AgencyInvoice.id, AgencyInvoice.agency_id, AgencyInvoice.billing_period_id, AgencyInvoice.total_amount
    ).all()
    
    current_invoice_dict = {}
    
    for row in invoice_payments:
        agency_id = row.agency_id
        invoice_amount = float(row.total_amount or 0)
        paid_amount = float(row.paid_amount or 0)
        outstanding = max(0, invoice_amount - paid_amount)
        
        if row.billing_period_id == current_period.id:
            if agency_id not in current_invoice_dict:
                current_invoice_dict[agency_id] = {'invoice_amount': 0, 'paid_amount': 0, 'outstanding': 0}
            current_invoice_dict[agency_id]['invoice_amount'] += invoice_amount
            current_invoice_dict[agency_id]['paid_amount'] += paid_amount
            current_invoice_dict[agency_id]['outstanding'] += outstanding
    
    summary_data = []
    totals = {'invoice_amount': 0, 'paid_amount': 0, 'invoice_outstanding': 0, 'previous_balance': 0, 'credit_balance': 0, 'total_due': 0}
    
    for agency in agencies:
        curr_data = current_invoice_dict.get(agency.id, {'invoice_amount': 0, 'paid_amount': 0, 'outstanding': 0})
        invoice_amount = curr_data['invoice_amount']
        paid_amount = curr_data['paid_amount']
        invoice_outstanding = curr_data['outstanding']
        
        previous_balance = _get_rolling_balance_for_period(agency.id, current_period)
        
        credit_balance = AgencyPrepayment.get_agency_credit_balance(agency.id)
        total_due = max(0, invoice_outstanding + previous_balance - credit_balance)
        
        if invoice_amount > 0 or previous_balance > 0 or credit_balance > 0 or total_due > 0:
            summary_data.append({
                'agency': agency,
                'invoice_amount': invoice_amount,
                'paid_amount': paid_amount,
                'invoice_outstanding': invoice_outstanding,
                'previous_balance': previous_balance,
                'credit_balance': credit_balance,
                'total_due': total_due
            })
            totals['invoice_amount'] += invoice_amount
            totals['paid_amount'] += paid_amount
            totals['invoice_outstanding'] += invoice_outstanding
            totals['previous_balance'] += previous_balance
            totals['credit_balance'] += credit_balance
            totals['total_due'] += total_due
    
    # Create Excel workbook
    wb = Workbook()
    ws = wb.active
    ws.title = "Balance Summary"
    
    # Styles - Navy theme
    navy_fill = PatternFill(start_color="0B1F3B", end_color="0B1F3B", fill_type="solid")
    light_gray_fill = PatternFill(start_color="F3F4F6", end_color="F3F4F6", fill_type="solid")
    header_font = Font(bold=True, color="FFFFFF", size=11)
    title_font = Font(bold=True, size=14)
    totals_font = Font(bold=True, color="0B1F3B")
    thin_border = Border(
        left=Side(style='thin'),
        right=Side(style='thin'),
        top=Side(style='thin'),
        bottom=Side(style='thin')
    )
    
    # Title
    ws.merge_cells('A1:G1')
    ws['A1'] = f"Agency Balance Summary - {current_period.period_name}"
    ws['A1'].font = title_font
    ws['A1'].alignment = Alignment(horizontal='center')
    
    ws.merge_cells('A2:G2')
    ws['A2'] = f"Generated: {datetime.now().strftime('%B %d, %Y')}"
    ws['A2'].alignment = Alignment(horizontal='center')
    
    headers = ['Agency', 'Invoice Amount', 'Paid', 'Credits', 'Outstanding', 'Previous Balance', 'Total Due']
    for col, header in enumerate(headers, 1):
        cell = ws.cell(row=4, column=col, value=header)
        cell.fill = navy_fill
        cell.font = header_font
        cell.alignment = Alignment(horizontal='center')
        cell.border = thin_border
    
    row = 5
    for item in summary_data:
        ws.cell(row=row, column=1, value=item['agency'].name).border = thin_border
        ws.cell(row=row, column=2, value=item['invoice_amount']).border = thin_border
        ws.cell(row=row, column=2).number_format = '$#,##0.00'
        ws.cell(row=row, column=3, value=item['paid_amount']).border = thin_border
        ws.cell(row=row, column=3).number_format = '$#,##0.00'
        ws.cell(row=row, column=4, value=item.get('credit_balance', 0) if item.get('credit_balance', 0) > 0 else 0).border = thin_border
        ws.cell(row=row, column=4).number_format = '$#,##0.00'
        ws.cell(row=row, column=5, value=item['invoice_outstanding']).border = thin_border
        ws.cell(row=row, column=5).number_format = '$#,##0.00'
        ws.cell(row=row, column=6, value=item['previous_balance'] if item['previous_balance'] > 0 else 0).border = thin_border
        ws.cell(row=row, column=6).number_format = '$#,##0.00'
        ws.cell(row=row, column=7, value=item['total_due']).border = thin_border
        ws.cell(row=row, column=7).number_format = '$#,##0.00'
        row += 1
    
    totals_row = row
    ws.cell(row=totals_row, column=1, value='TOTALS').font = totals_font
    ws.cell(row=totals_row, column=1).fill = light_gray_fill
    ws.cell(row=totals_row, column=1).border = thin_border
    
    for col, key in enumerate(['invoice_amount', 'paid_amount', 'credit_balance', 'invoice_outstanding', 'previous_balance', 'total_due'], 2):
        cell = ws.cell(row=totals_row, column=col, value=totals[key])
        cell.font = totals_font
        cell.fill = light_gray_fill
        cell.border = thin_border
        cell.number_format = '$#,##0.00'
    
    ws.column_dimensions['A'].width = 25
    for col in ['B', 'C', 'D', 'E', 'F', 'G']:
        ws.column_dimensions[col].width = 15
    
    # Save to buffer
    buffer = io.BytesIO()
    wb.save(buffer)
    buffer.seek(0)
    
    filename = f'Balance_Summary_{current_period.period_name.replace(" ", "_")}.xlsx'
    return send_file(buffer, as_attachment=True, download_name=filename, 
                    mimetype='application/vnd.openxmlformats-officedocument.spreadsheetml.sheet')


@b2b_bp.route('/balance-summary/word')
@login_required
def balance_summary_word():
    """Download Agency Balance Summary as Word Document"""
    from docx import Document
    from docx.shared import Inches, Pt, RGBColor
    from docx.enum.text import WD_ALIGN_PARAGRAPH
    from docx.enum.table import WD_TABLE_ALIGNMENT
    from docx.oxml.ns import nsdecls
    from docx.oxml import parse_xml
    from sqlalchemy import func
    
    # Get selected period
    period_id = request.args.get('period_id')
    if period_id:
        current_period = BillingPeriod.query.get_or_404(period_id)
    else:
        current_period = BillingPeriod.get_or_create_current()
    
    # Get all agencies with their balance data
    agencies = Customer.query.filter(
        (Customer.customer_type == 'Agency') | (Customer.customer_type == 'Corporate')
    ).order_by(Customer.first_name).all()
    
    # CORRECT ACCOUNTING: Calculate outstanding PER-INVOICE to prevent cross-invoice offsetting
    invoice_payments = db.session.query(
        AgencyInvoice.id,
        AgencyInvoice.agency_id,
        AgencyInvoice.billing_period_id,
        AgencyInvoice.total_amount,
        func.coalesce(func.sum(AgencyInvoicePayment.amount), 0).label('paid_amount')
    ).outerjoin(
        AgencyInvoicePayment, AgencyInvoice.id == AgencyInvoicePayment.agency_invoice_id
    ).group_by(
        AgencyInvoice.id, AgencyInvoice.agency_id, AgencyInvoice.billing_period_id, AgencyInvoice.total_amount
    ).all()
    
    current_invoice_dict = {}
    
    for row in invoice_payments:
        agency_id = row.agency_id
        invoice_amount = float(row.total_amount or 0)
        paid_amount = float(row.paid_amount or 0)
        outstanding = max(0, invoice_amount - paid_amount)
        
        if row.billing_period_id == current_period.id:
            if agency_id not in current_invoice_dict:
                current_invoice_dict[agency_id] = {'invoice_amount': 0, 'paid_amount': 0, 'outstanding': 0}
            current_invoice_dict[agency_id]['invoice_amount'] += invoice_amount
            current_invoice_dict[agency_id]['paid_amount'] += paid_amount
            current_invoice_dict[agency_id]['outstanding'] += outstanding
    
    summary_data = []
    totals = {'invoice_amount': 0, 'paid_amount': 0, 'invoice_outstanding': 0, 'previous_balance': 0, 'credit_balance': 0, 'total_due': 0}
    
    for agency in agencies:
        curr_data = current_invoice_dict.get(agency.id, {'invoice_amount': 0, 'paid_amount': 0, 'outstanding': 0})
        invoice_amount = curr_data['invoice_amount']
        paid_amount = curr_data['paid_amount']
        invoice_outstanding = curr_data['outstanding']
        
        previous_balance = _get_rolling_balance_for_period(agency.id, current_period)
        
        credit_balance = AgencyPrepayment.get_agency_credit_balance(agency.id)
        total_due = max(0, invoice_outstanding + previous_balance - credit_balance)
        
        if invoice_amount > 0 or previous_balance > 0 or credit_balance > 0 or total_due > 0:
            summary_data.append({
                'agency': agency,
                'invoice_amount': invoice_amount,
                'paid_amount': paid_amount,
                'invoice_outstanding': invoice_outstanding,
                'previous_balance': previous_balance,
                'credit_balance': credit_balance,
                'total_due': total_due
            })
            totals['invoice_amount'] += invoice_amount
            totals['paid_amount'] += paid_amount
            totals['invoice_outstanding'] += invoice_outstanding
            totals['previous_balance'] += previous_balance
            totals['credit_balance'] += credit_balance
            totals['total_due'] += total_due
    
    # Create Word document
    doc = Document()
    
    # Set document margins
    for section in doc.sections:
        section.left_margin = Inches(0.75)
        section.right_margin = Inches(0.75)
        section.top_margin = Inches(0.5)
        section.bottom_margin = Inches(0.5)
    
    # Add logo if exists
    logo_path = os.path.join(os.path.dirname(__file__), '../static/arabilogo.jpg')
    if os.path.exists(logo_path):
        logo_para = doc.add_paragraph()
        logo_para.alignment = WD_ALIGN_PARAGRAPH.CENTER
        run = logo_para.add_run()
        run.add_picture(logo_path, width=Inches(1.2))
    
    # Title
    title = doc.add_paragraph()
    title.alignment = WD_ALIGN_PARAGRAPH.CENTER
    title_run = title.add_run('Arab Travel Group')
    title_run.bold = True
    title_run.font.size = Pt(18)
    title_run.font.color.rgb = RGBColor(0x1E, 0x3A, 0x5F)  # Dark blue
    
    # Subtitle
    subtitle = doc.add_paragraph()
    subtitle.alignment = WD_ALIGN_PARAGRAPH.CENTER
    subtitle_run = subtitle.add_run('AGENCY BALANCE SUMMARY')
    subtitle_run.bold = True
    subtitle_run.font.size = Pt(14)
    subtitle_run.font.color.rgb = RGBColor(0xF5, 0x8C, 0x3D)  # Light orange
    
    # Period info
    period_para = doc.add_paragraph()
    period_para.alignment = WD_ALIGN_PARAGRAPH.CENTER
    period_run = period_para.add_run(f'Period: {current_period.period_name}')
    period_run.font.size = Pt(11)
    
    date_para = doc.add_paragraph()
    date_para.alignment = WD_ALIGN_PARAGRAPH.CENTER
    date_run = date_para.add_run(f'Generated: {datetime.now().strftime("%B %d, %Y")}')
    date_run.font.size = Pt(10)
    date_run.font.color.rgb = RGBColor(0x66, 0x66, 0x66)
    
    doc.add_paragraph()
    
    table = doc.add_table(rows=1, cols=7)
    table.alignment = WD_TABLE_ALIGNMENT.CENTER
    
    headers = ['Agency', 'Invoice Amount', 'Paid', 'Credits', 'Outstanding', 'Previous Balance', 'Total Due']
    header_cells = table.rows[0].cells
    for i, header in enumerate(headers):
        cell = header_cells[i]
        cell.text = header
        cell.paragraphs[0].runs[0].bold = True
        cell.paragraphs[0].runs[0].font.color.rgb = RGBColor(0xFF, 0xFF, 0xFF)
        cell.paragraphs[0].runs[0].font.size = Pt(10)
        cell.paragraphs[0].alignment = WD_ALIGN_PARAGRAPH.CENTER
        shading_elm = parse_xml(r'<w:shd {} w:fill="1E3A5F"/>'.format(nsdecls('w')))
        cell._tc.get_or_add_tcPr().append(shading_elm)
    
    for item in summary_data:
        row_cells = table.add_row().cells
        row_cells[0].text = item['agency'].name
        row_cells[1].text = f"${item['invoice_amount']:,.2f}"
        row_cells[2].text = f"${item['paid_amount']:,.2f}"
        row_cells[3].text = f"${item.get('credit_balance', 0):,.2f}" if item.get('credit_balance', 0) > 0 else "-"
        row_cells[4].text = f"${item['invoice_outstanding']:,.2f}"
        row_cells[5].text = f"${item['previous_balance']:,.2f}" if item['previous_balance'] > 0 else "-"
        row_cells[6].text = f"${item['total_due']:,.2f}"
        
        for j, cell in enumerate(row_cells):
            for para in cell.paragraphs:
                for run in para.runs:
                    run.font.size = Pt(10)
                if j > 0:
                    para.alignment = WD_ALIGN_PARAGRAPH.RIGHT
        
        for run in row_cells[4].paragraphs[0].runs:
            run.font.color.rgb = RGBColor(0xE8, 0x5D, 0x3D)
        
        for run in row_cells[6].paragraphs[0].runs:
            run.font.color.rgb = RGBColor(0xF5, 0x6B, 0x2A)
            run.bold = True
    
    totals_row = table.add_row().cells
    totals_row[0].text = 'TOTALS'
    totals_row[1].text = f"${totals['invoice_amount']:,.2f}"
    totals_row[2].text = f"${totals['paid_amount']:,.2f}"
    totals_row[3].text = f"${totals['credit_balance']:,.2f}" if totals['credit_balance'] > 0 else "-"
    totals_row[4].text = f"${totals['invoice_outstanding']:,.2f}"
    totals_row[5].text = f"${totals['previous_balance']:,.2f}"
    totals_row[6].text = f"${totals['total_due']:,.2f}"
    
    for j, cell in enumerate(totals_row):
        shading_elm = parse_xml(r'<w:shd {} w:fill="FFE4C4"/>'.format(nsdecls('w')))
        cell._tc.get_or_add_tcPr().append(shading_elm)
        for para in cell.paragraphs:
            for run in para.runs:
                run.bold = True
                run.font.size = Pt(10)
                run.font.color.rgb = RGBColor(0x1E, 0x3A, 0x5F)
            if j > 0:
                para.alignment = WD_ALIGN_PARAGRAPH.RIGHT
    
    # Add footer
    doc.add_paragraph()
    footer = doc.add_paragraph()
    footer.alignment = WD_ALIGN_PARAGRAPH.CENTER
    footer_run = footer.add_run('For any inquiries, please contact us at info@arabtravelgroup.com')
    footer_run.font.size = Pt(8)
    footer_run.font.color.rgb = RGBColor(0x1E, 0x3A, 0x5F)  # Dark blue
    
    # Save to buffer
    buffer = io.BytesIO()
    doc.save(buffer)
    buffer.seek(0)
    
    filename = f'Balance_Summary_{current_period.period_name.replace(" ", "_")}.docx'
    return send_file(buffer, as_attachment=True, download_name=filename, 
                    mimetype='application/vnd.openxmlformats-officedocument.wordprocessingml.document')


@b2b_bp.route('/cancel_service/<int:item_id>', methods=['POST'])
@login_required
def cancel_b2b_service(item_id):
    """Cancel a B2B service item with full refund support and credit memo generation"""
    import sys
    print(f"B2B CANCEL SERVICE: Starting cancellation for item_id={item_id}", file=sys.stderr)
    
    try:
        service_item = ServiceItem.query.get_or_404(item_id)
        booking = service_item.booking
        print(f"B2B CANCEL SERVICE: Found service item {item_id} for booking {booking.id}", file=sys.stderr)
    except Exception as e:
        print(f"B2B CANCEL SERVICE ERROR: Failed to get service item {item_id}: {e}", file=sys.stderr)
        flash('Service item not found', 'error')
        return redirect(url_for('b2b.dashboard'))
    
    # Authorization check - verify user has B2B permission
    if not current_user.has_permission('b2b'):
        flash('You do not have permission to cancel B2B services', 'error')
        return redirect(url_for('b2b.dashboard'))
    
    # Check if this is a B2B booking - it should have a billing_period_id
    if not booking.billing_period_id:
        flash('This booking is not part of a B2B billing period', 'error')
        return redirect(url_for('b2b.dashboard'))
    
    # Get the billing period
    billing_period = BillingPeriod.query.get(booking.billing_period_id)
    if not billing_period:
        flash('Billing period not found', 'error')
        return redirect(url_for('b2b.dashboard'))
    
    # Get the invoice if it exists (may be None for non-invoiced bookings)
    invoice = None
    if booking.agency_invoice_id:
        invoice = AgencyInvoice.query.get(booking.agency_invoice_id)
    
    # Check if this item can be cancelled
    if service_item.is_cancelled:
        flash('This service item has already been cancelled', 'warning')
        if invoice:
            return redirect(url_for('b2b.invoice_details', invoice_id=invoice.id))
        return redirect(url_for('b2b.agency_detail', agency_id=billing_period.agency_id))
    
    # Process cancellation
    reason = request.form.get('cancel_reason', '')
    print(f"B2B CANCEL SERVICE: Form data - reason='{reason}'", file=sys.stderr)
    
    # Store original amounts before validation
    original_selling = float(service_item.amount or 0)
    
    try:
        # Get cancellation amounts from form
        new_customer_amount_str = request.form.get('new_customer_amount', '0')
        new_customer_amount = float(new_customer_amount_str) if new_customer_amount_str else 0
        
        supplier_fee_str = request.form.get('supplier_cancellation_fee', '0')
        supplier_cancellation_fee = float(supplier_fee_str) if supplier_fee_str else 0
        
        # Server-side validation - amounts must be non-negative
        if new_customer_amount < 0:
            new_customer_amount = 0
        if supplier_cancellation_fee < 0:
            supplier_cancellation_fee = 0
        
        # Validate new_customer_amount does not exceed original amount
        if new_customer_amount > original_selling:
            flash(f'Cancellation fee cannot exceed original amount (${original_selling:.2f})', 'error')
            return redirect(url_for('b2b.invoice_details', invoice_id=invoice.id))
        
        print(f"B2B CANCEL SERVICE: New customer amount = {new_customer_amount}, Supplier fee = {supplier_cancellation_fee}", file=sys.stderr)
    except (ValueError, TypeError) as e:
        print(f"B2B CANCEL SERVICE ERROR: Failed to parse amounts: {e}", file=sys.stderr)
        flash('Invalid amounts entered', 'error')
        return redirect(url_for('b2b.invoice_details', invoice_id=invoice.id))
    
    # Store original amounts before cancellation
    original_selling = service_item.amount or 0
    original_cost = service_item.cost_price or 0
    if service_item.confirmation and service_item.confirmation.cost_amount is not None:
        original_cost = service_item.confirmation.cost_amount
    
    service_item.original_selling_amount = original_selling
    service_item.original_cost_amount = original_cost
    
    # Store cancellation details
    service_item.cancellation_date = datetime.utcnow()
    service_item.cancellation_reason = reason
    service_item.supplier_cancellation_fee = supplier_cancellation_fee
    service_item.customer_cancellation_fee = new_customer_amount
    service_item.refund_amount = original_selling - new_customer_amount
    
    # Mark item as cancelled
    service_item.is_cancelled = True
    
    # Update the service item amounts
    service_item.amount = new_customer_amount
    service_item.cost_price = supplier_cancellation_fee
    if service_item.confirmation:
        service_item.confirmation.cost_amount = supplier_cancellation_fee
        service_item.confirmation.selling_amount = new_customer_amount
    
    # Check if this is part of an agency invoice - create credit memo
    credit_memo_number = None
    if booking.agency_invoice_id:
        # Generate a credit memo for B2B invoice
        from app.models.b2b_credit_memo import B2BCreditMemo
        
        # Generate credit memo number
        today = datetime.utcnow()
        prefix = f"CM-B2B-{today.strftime('%Y%m')}"
        existing_count = B2BCreditMemo.query.filter(
            B2BCreditMemo.credit_memo_number.like(f"{prefix}%")
        ).count()
        credit_memo_number = f"{prefix}-{existing_count + 1:04d}"
        
        # Calculate credit amount (what agency gets credited)
        credit_amount = original_selling - new_customer_amount
        
        # Create credit memo record
        credit_memo = B2BCreditMemo(
            credit_memo_number=credit_memo_number,
            agency_invoice_id=booking.agency_invoice_id,
            service_item_id=item_id,
            booking_id=booking.id,
            original_amount=original_selling,
            credit_amount=credit_amount,
            cancellation_fee=new_customer_amount,
            supplier_fee=supplier_cancellation_fee,
            reason=reason,
            created_at=datetime.utcnow()
        )
        db.session.add(credit_memo)
        
        # Store credit memo number on service item
        service_item.credit_memo_number = credit_memo_number
        
        print(f"B2B CANCEL SERVICE: Created credit memo {credit_memo_number} for ${credit_amount}", file=sys.stderr)
    
    # Recalculate booking total
    booking.total_amount = sum(float(item.amount or 0) for item in booking.service_items)
    
    # Recalculate agency invoice total if there's an invoice
    if invoice:
        invoice_total = 0
        for inv_booking in Booking.query.filter_by(agency_invoice_id=invoice.id).all():
            invoice_total += sum(float(item.amount or 0) for item in inv_booking.service_items)
        
        invoice.total_amount = invoice_total
        print(f"B2B CANCEL SERVICE: Updated invoice {invoice.id} total to ${invoice_total:.2f}", file=sys.stderr)
    
    # Commit changes
    try:
        db.session.commit()
        print(f"B2B CANCEL SERVICE: Database commit successful", file=sys.stderr)
        
        refund_amt = service_item.refund_amount or 0
        if credit_memo_number:
            flash(f'Service cancelled. Credit memo {credit_memo_number} created for ${refund_amt:.2f}. Invoice total updated.', 'success')
        else:
            flash(f'Service cancelled successfully. Refund amount: ${refund_amt:.2f}', 'success')
    except Exception as e:
        print(f"B2B CANCEL SERVICE ERROR: Database commit failed: {e}", file=sys.stderr)
        db.session.rollback()
        flash('Failed to cancel service due to database error', 'error')
    
    # Redirect back - invoice details if invoiced, agency detail if not
    if invoice:
        return redirect(url_for('b2b.invoice_details', invoice_id=invoice.id))
    return redirect(url_for('b2b.agency_detail', agency_id=billing_period.agency_id))
