import os
import sys
import json
import io
import csv
from datetime import datetime, date
from flask import (
    Blueprint, render_template, request, redirect, 
    url_for, flash, jsonify, current_app, send_file, Response
)
from flask_login import login_required, current_user
from weasyprint import HTML

from sqlalchemy import or_

from app import db
from app.models.supplier import Supplier, SupplierPayment, SupplierPrepaymentLine, SupplierService
from app.models.booking import Booking
from app.models.service import ServiceItem, Document, ServiceConfirmation
from app.models.customer import Customer
from app.forms.supplier import SupplierForm, SupplierPaymentForm, SupplierStatementForm, SupplierDocumentForm, SUPPLIER_TYPE_CHOICES


def _get_prepayment_lines(supplier, date_from=None, date_to=None, status_filter=None):
    """
    Comprehensive query for SupplierPrepaymentLine records belonging to a supplier.
    Matches by supplier_name (string) OR by being linked to a SupplierPayment for this supplier.
    This ensures no records are missed even when supplier_name is null on older rows.
    """
    payment_ids_q = db.session.query(SupplierPayment.id).filter(
        SupplierPayment.supplier_id == supplier.id
    )
    query = SupplierPrepaymentLine.query.filter(
        or_(
            SupplierPrepaymentLine.supplier_name == supplier.name,
            SupplierPrepaymentLine.supplier_payment_id.in_(payment_ids_q)
        )
    )
    if date_from:
        query = query.filter(SupplierPrepaymentLine.created_at >= date_from)
    if date_to:
        from datetime import datetime as _dt
        query = query.filter(SupplierPrepaymentLine.created_at <= _dt.combine(date_to, _dt.max.time()))
    if status_filter and status_filter != 'ALL':
        if status_filter == 'PAID':
            query = query.filter(SupplierPrepaymentLine.payment_status == 'PAID')
        elif status_filter == 'UNPAID':
            query = query.filter(SupplierPrepaymentLine.payment_status != 'PAID')
    return query.order_by(SupplierPrepaymentLine.created_at).all()

supplier_bp = Blueprint('supplier', __name__, url_prefix='/suppliers')


@supplier_bp.route('/')
@login_required
def list_suppliers():
    """List all suppliers with financial summary"""
    query_str     = request.args.get('query', '').strip()
    supplier_type = request.args.get('supplier_type', '')
    balance_filter = request.args.get('balance_filter', 'all')   # all | owed | settled
    show_inactive  = request.args.get('show_inactive', '0') == '1'

    # Base query
    q = Supplier.query
    if not show_inactive:
        q = q.filter_by(is_active=True)
    if query_str:
        like = f'%{query_str}%'
        q = q.filter(
            db.or_(
                Supplier.name.ilike(like),
                Supplier.code.ilike(like),
                Supplier.email.ilike(like),
                Supplier.contact_person.ilike(like),
                Supplier.country.ilike(like),
            )
        )
    if supplier_type:
        q = q.filter(Supplier.supplier_type.ilike(f'%{supplier_type}%'))

    suppliers = q.order_by(Supplier.name).all()

    # ── BULK QUERIES: 4 queries total regardless of supplier count ──────────
    supplier_stats = []
    if suppliers:
        supplier_ids   = [s.id   for s in suppliers]
        supplier_names = [s.name for s in suppliers]

        # 1. All PAID payments for these suppliers
        all_paid_payments = SupplierPayment.query.filter(
            SupplierPayment.supplier_id.in_(supplier_ids),
            SupplierPayment.status == 'PAID'
        ).all()
        paid_by_supplier = {}
        all_payment_ids  = []
        for p in all_paid_payments:
            paid_by_supplier[p.supplier_id] = paid_by_supplier.get(p.supplier_id, 0.0) + p.amount
            all_payment_ids.append(p.id)

        # 2. All prepayment lines for these suppliers (by payment FK or supplier_name string)
        prep_filter = []
        if all_payment_ids:
            prep_filter.append(SupplierPrepaymentLine.supplier_payment_id.in_(all_payment_ids))
        if supplier_names:
            prep_filter.append(SupplierPrepaymentLine.supplier_name.in_(supplier_names))
        all_prep_lines = (
            SupplierPrepaymentLine.query.filter(or_(*prep_filter)).all()
            if prep_filter else []
        )
        payment_to_supplier = {p.id: p.supplier_id for p in all_paid_payments}
        name_to_sid         = {s.name: s.id for s in suppliers}
        prep_by_supplier: dict = {}
        for line in all_prep_lines:
            sid = None
            if line.supplier_payment_id and line.supplier_payment_id in payment_to_supplier:
                sid = payment_to_supplier[line.supplier_payment_id]
            elif line.supplier_name and line.supplier_name in name_to_sid:
                sid = name_to_sid[line.supplier_name]
            if sid:
                prep_by_supplier.setdefault(sid, []).append(line)

        # 3. All service confirmations for these suppliers
        all_confs = ServiceConfirmation.query.filter(
            ServiceConfirmation.supplier_id.in_(supplier_ids)
        ).all()
        confs_by_supplier: dict = {}
        for conf in all_confs:
            confs_by_supplier.setdefault(conf.supplier_id, []).append(conf)

        # ── Compute per-supplier stats entirely in Python ───────────────────
        for supplier in suppliers:
            prepayment_lines      = prep_by_supplier.get(supplier.id, [])
            service_confirmations = confs_by_supplier.get(supplier.id, [])

            prepayment_service_item_ids = {
                line.service_item_id for line in prepayment_lines if line.service_item_id
            }

            prepayment_cost   = sum(line.amount for line in prepayment_lines)
            confirmation_cost = sum(
                conf.cost_amount or 0 for conf in service_confirmations
                if conf.service_item_id not in prepayment_service_item_ids
            )
            total_cost  = prepayment_cost + confirmation_cost
            total_paid  = paid_by_supplier.get(supplier.id, 0.0)
            outstanding = total_cost - total_paid

            supplier_stats.append({
                'supplier':           supplier,
                'total_cost':         total_cost,
                'total_paid':         total_paid,
                'outstanding':        outstanding,
                'confirmation_count': len(service_confirmations),
            })

    # Apply balance filter after computing balances
    if balance_filter == 'owed':
        supplier_stats = [s for s in supplier_stats if s['outstanding'] > 0.005]
    elif balance_filter == 'settled':
        supplier_stats = [s for s in supplier_stats if s['outstanding'] <= 0.005]

    # Aggregate totals for summary cards
    all_stats = supplier_stats  # already filtered
    total_suppliers   = len(all_stats)
    total_outstanding = sum(s['outstanding'] for s in all_stats if s['outstanding'] > 0)
    total_paid_all    = sum(s['total_paid'] for s in all_stats)
    suppliers_with_balance = sum(1 for s in all_stats if s['outstanding'] > 0.005)

    inactive_count = Supplier.query.filter_by(is_active=False).count()

    return render_template(
        'supplier/list.html',
        supplier_stats=supplier_stats,
        query=query_str,
        supplier_type=supplier_type,
        balance_filter=balance_filter,
        show_inactive=show_inactive,
        inactive_count=inactive_count,
        total_suppliers=total_suppliers,
        total_outstanding=total_outstanding,
        total_paid_all=total_paid_all,
        suppliers_with_balance=suppliers_with_balance,
    )


@supplier_bp.route('/<int:supplier_id>')
@login_required
def view_supplier(supplier_id):
    """View supplier details and confirmations"""
    supplier = Supplier.query.get_or_404(supplier_id)
    
    prepayment_lines = _get_prepayment_lines(supplier)
    
    service_confirmations = ServiceConfirmation.query.filter(
        ServiceConfirmation.supplier_id == supplier_id
    ).all()
    
    prepayment_service_item_ids = set(line.service_item_id for line in prepayment_lines if line.service_item_id)
    
    supplier_payments = SupplierPayment.query.filter_by(
        supplier_id=supplier_id
    ).order_by(SupplierPayment.payment_date.desc()).all()
    
    # ServiceConfirmation costs NOT already covered by a SupplierPrepaymentLine
    standalone_confirmations = [
        conf for conf in service_confirmations
        if conf.service_item_id not in prepayment_service_item_ids
    ]

    # Deduplicate prepayment lines by service_item_id — keep the highest amount per item
    seen_svc_ids = {}
    deduped_prepayment_lines = []
    for line in prepayment_lines:
        if line.service_item_id:
            if line.service_item_id not in seen_svc_ids:
                seen_svc_ids[line.service_item_id] = line
                deduped_prepayment_lines.append(line)
            else:
                # Keep the one with the higher amount (or the one with a payment link)
                existing = seen_svc_ids[line.service_item_id]
                if (line.amount or 0) > (existing.amount or 0):
                    deduped_prepayment_lines.remove(existing)
                    deduped_prepayment_lines.append(line)
                    seen_svc_ids[line.service_item_id] = line
        else:
            deduped_prepayment_lines.append(line)

    prepayment_cost = sum(line.amount for line in deduped_prepayment_lines)
    confirmation_cost = sum(conf.cost_amount or 0 for conf in standalone_confirmations)
    total_cost = prepayment_cost + confirmation_cost
    total_paid = sum(payment.amount for payment in supplier_payments if payment.status == 'PAID')
    unpaid_balance = total_cost - total_paid

    confirmations = []
    for line in prepayment_lines:
        booking = Booking.query.get(line.booking_id) if line.booking_id else None
        confirmations.append({
            'line': line,
            'booking': booking,
            'booking_ref': booking.reference_number if booking else 'N/A'
        })

    # ── Rich linked-services list ──
    # Source 1: ServiceConfirmation records with supplier_id
    linked_services = []
    conf_service_item_ids = set()
    for conf in service_confirmations:
        si = conf.service_item
        bk = si.booking if si else None
        customer = bk.customer if bk else None
        selling = conf.selling_amount or (si.amount if si else 0) or 0
        cost    = conf.cost_amount or 0
        if si:
            conf_service_item_ids.add(si.id)
        linked_services.append({
            'conf_id':            conf.id,
            'confirmation_ref':   conf.confirmation_reference,
            'booking_id':         bk.id if bk else None,
            'booking_ref':        bk.reference_number if bk else '—',
            'booking_source':     bk.booking_source if bk else '—',
            'booking_status':     bk.status if bk else '—',
            'customer_name':      customer.name if customer else '—',
            'customer_company':   getattr(customer, 'company_name', None) if customer else None,
            'service_type':       si.service_type if si else '—',
            'description':        si.description if si else '',
            'start_date':         si.start_date if si else None,
            'end_date':           si.end_date if si else None,
            'selling_amount':     selling,
            'cost_amount':        cost,
            'margin':             selling - cost,
            'is_paid':            conf.is_paid,
            'payment_due_date':   conf.payment_due_date,
            'payment_date':       conf.payment_date,
            'service_status':     si.status if si else '—',
            'is_invoiced':        si.is_invoiced if si else False,
            'is_cancelled':       si.is_cancelled if si else False,
            'confirmation_date':  conf.confirmation_date,
        })

    # Source 2: SupplierPrepaymentLine records whose service_item is NOT already included above
    for line in deduped_prepayment_lines:
        if not line.service_item_id or line.service_item_id in conf_service_item_ids:
            continue
        si = ServiceItem.query.get(line.service_item_id)
        if not si:
            continue
        bk = si.booking
        customer = bk.customer if bk else None
        selling = si.amount or 0
        cost    = line.amount or 0
        linked_services.append({
            'conf_id':            None,
            'confirmation_ref':   line.confirmation_reference or '—',
            'booking_id':         bk.id if bk else None,
            'booking_ref':        bk.reference_number if bk else '—',
            'booking_source':     bk.booking_source if bk else '—',
            'booking_status':     bk.status if bk else '—',
            'customer_name':      customer.name if customer else '—',
            'customer_company':   getattr(customer, 'company_name', None) if customer else None,
            'service_type':       si.service_type or '—',
            'description':        si.description or '',
            'start_date':         si.start_date,
            'end_date':           si.end_date,
            'selling_amount':     selling,
            'cost_amount':        cost,
            'margin':             selling - cost,
            'is_paid':            line.payment_status == 'PAID',
            'payment_due_date':   None,
            'payment_date':       None,
            'service_status':     si.status or '—',
            'is_invoiced':        si.is_invoiced or False,
            'is_cancelled':       si.is_cancelled or False,
            'confirmation_date':  line.created_at,
        })
        conf_service_item_ids.add(si.id)

    linked_services.sort(
        key=lambda x: x['confirmation_date'] or datetime.min,
        reverse=True
    )

    # ── Accounting reconciliation ──
    credit_lines = [pl for pl in prepayment_lines if (pl.payment_status or '') == 'CANCELLED']
    credit_notes_total = sum(pl.amount for pl in credit_lines)
    # Balance = Total Cost – Total Paid – Credit Notes
    net_balance = total_cost - total_paid - credit_notes_total
    
    # Group prepayment lines by invoice_reference to show generated invoices
    invoices = {}
    for line in prepayment_lines:
        if line.invoice_reference:
            if line.invoice_reference not in invoices:
                invoices[line.invoice_reference] = {
                    'reference': line.invoice_reference,
                    'lines': [],
                    'total': 0,
                    'created_at': line.created_at
                }
            invoices[line.invoice_reference]['lines'].append(line)
            invoices[line.invoice_reference]['total'] += line.amount
    
    # Convert to list sorted by date (newest first)
    supplier_invoices = sorted(invoices.values(), key=lambda x: x['created_at'], reverse=True)
    
    payment_form = SupplierPaymentForm()
    payment_form.supplier_id.data = supplier_id
    payment_form.service_confirmation_id.choices = [(0, 'Select Confirmation')] + [
        (line.id, f"{line.confirmation_reference or 'N/A'} - ${line.amount:.2f}")
        for line in prepayment_lines
    ]
    
    statement_form = SupplierStatementForm()
    statement_form.supplier_id.choices = [(supplier_id, supplier.name)]
    statement_form.supplier_id.data = supplier_id
    
    document_form = SupplierDocumentForm()
    
    # ── Uploaded documents (filesystem) ──
    import glob as glob_mod
    upload_dir = os.path.join('uploads', 'suppliers', str(supplier_id))
    uploaded_files = []
    if os.path.isdir(upload_dir):
        for fp in sorted(glob_mod.glob(os.path.join(upload_dir, '*')), reverse=True):
            fname = os.path.basename(fp)
            size_kb = os.path.getsize(fp) // 1024
            # Strip timestamp prefix if present (YYYYMMDDHHmmss_)
            display_name = fname[15:] if len(fname) > 15 and fname[14] == '_' else fname
            uploaded_files.append({
                'filename': fname,
                'display_name': display_name,
                'path': fp.replace('\\', '/'),
                'size_kb': size_kb,
            })

    return render_template(
        'supplier/view.html',
        supplier=supplier,
        confirmations=confirmations,
        standalone_confirmations=standalone_confirmations,
        linked_services=linked_services,
        supplier_payments=supplier_payments,
        unpaid_balance=unpaid_balance,
        total_cost=total_cost,
        total_paid=total_paid,
        total_supplier_costs=total_cost,
        credit_notes_total=credit_notes_total,
        credit_lines=credit_lines,
        net_balance=net_balance,
        payment_form=payment_form,
        statement_form=statement_form,
        document_form=document_form,
        supplier_invoices=supplier_invoices,
        prepayment_lines=prepayment_lines,
        uploaded_files=uploaded_files,
        today=date.today(),
    )


@supplier_bp.route('/<int:supplier_id>/edit', methods=['GET', 'POST'])
@login_required
def edit_supplier(supplier_id):
    """Edit supplier details"""
    supplier = Supplier.query.get_or_404(supplier_id)
    form = SupplierForm(obj=supplier)
    
    customers = Customer.query.order_by(Customer.first_name).all()
    form.linked_customer_id.choices = [(0, '-- None --')] + [
        (c.id, f"{c.name} ({c.customer_type})") for c in customers
    ]
    
    if form.validate_on_submit():
        try:
            linked_val = form.linked_customer_id.data
            form.linked_customer_id.data = None
            form.populate_obj(supplier)
            supplier.linked_customer_id = linked_val if linked_val else None
            # Handle multi-type checkboxes (not in WTForms obj)
            selected_types = request.form.getlist('supplier_types')
            supplier.supplier_type = ','.join(selected_types) if selected_types else None
            supplier.updated_at = datetime.utcnow()
            db.session.commit()
            flash(f'Supplier {supplier.name} updated successfully', 'success')
            return redirect(url_for('supplier.view_supplier', supplier_id=supplier.id))
        except Exception as e:
            db.session.rollback()
            flash(f'Error updating supplier: {str(e)}', 'error')
    
    if not form.is_submitted():
        form.linked_customer_id.data = supplier.linked_customer_id or 0
    
    # Parse existing types for checkbox pre-selection
    selected_types = [t.strip() for t in (supplier.supplier_type or '').split(',') if t.strip()]
    
    return render_template('supplier/edit.html', form=form, supplier=supplier, is_new=False,
                           supplier_type_choices=SUPPLIER_TYPE_CHOICES,
                           selected_types=selected_types)


@supplier_bp.route('/<int:supplier_id>/statement')
@login_required
def supplier_statement(supplier_id):
    """Generate supplier statement of account with filtering"""
    supplier = Supplier.query.get_or_404(supplier_id)
    
    from_date_str = request.args.get('from_date')
    to_date_str = request.args.get('to_date')
    status = request.args.get('status', 'ALL')
    
    from_date = None
    to_date = None
    
    if from_date_str:
        try:
            from_date = datetime.strptime(from_date_str, '%Y-%m-%d').date()
        except ValueError:
            pass
    
    if to_date_str:
        try:
            to_date = datetime.strptime(to_date_str, '%Y-%m-%d').date()
        except ValueError:
            pass
    
    prepayment_lines = _get_prepayment_lines(supplier, date_from=from_date, date_to=to_date, status_filter=status)
    
    # Also get ServiceConfirmation records for this supplier (includes B2B bookings)
    confirmation_query = ServiceConfirmation.query.filter(
        ServiceConfirmation.supplier_id == supplier_id
    )
    if from_date:
        confirmation_query = confirmation_query.filter(ServiceConfirmation.created_at >= from_date)
    if to_date:
        to_date_end = datetime.combine(to_date, datetime.max.time())
        confirmation_query = confirmation_query.filter(ServiceConfirmation.created_at <= to_date_end)
    if status and status != 'ALL':
        if status == 'PAID':
            confirmation_query = confirmation_query.filter(ServiceConfirmation.is_paid == True)
        elif status == 'UNPAID':
            confirmation_query = confirmation_query.filter(ServiceConfirmation.is_paid == False)
    
    service_confirmations = confirmation_query.order_by(ServiceConfirmation.created_at).all()
    
    # ── Dedup sets — only from lines that carry a real cost ──
    # $0 lines are excluded so they don't silently block ServiceConfirmation entries
    _non_zero_pl = [l for l in prepayment_lines if l.amount]
    # 1. exact service_item_id
    prepayment_service_item_ids = set(
        line.service_item_id for line in _non_zero_pl if line.service_item_id
    )
    # 2. (booking_id, service_type) — catches NULL service_item_id prepayment lines
    prepayment_booking_svc_keys = set()
    for _pl in _non_zero_pl:
        if _pl.booking_id and _pl.service_type:
            prepayment_booking_svc_keys.add((_pl.booking_id, (_pl.service_type or '').upper()))
    # 3. confirmation_reference — direct ref match
    prepayment_conf_refs = set(
        line.confirmation_reference for line in _non_zero_pl if line.confirmation_reference
    )
    
    supplier_payments_query = SupplierPayment.query.filter_by(supplier_id=supplier_id)
    if from_date:
        supplier_payments_query = supplier_payments_query.filter(SupplierPayment.payment_date >= from_date)
    if to_date:
        supplier_payments_query = supplier_payments_query.filter(SupplierPayment.payment_date <= to_date)
    
    supplier_payments = supplier_payments_query.order_by(SupplierPayment.payment_date).all()
    
    opening_balance = 0
    if from_date:
        _prior_payment_ids = db.session.query(SupplierPayment.id).filter(
            SupplierPayment.supplier_id == supplier_id
        )
        prior_costs = SupplierPrepaymentLine.query.filter(
            or_(
                SupplierPrepaymentLine.supplier_name == supplier.name,
                SupplierPrepaymentLine.supplier_payment_id.in_(_prior_payment_ids)
            ),
            SupplierPrepaymentLine.created_at < from_date
        ).all()
        # Also include prior ServiceConfirmation costs
        prior_confirmations = ServiceConfirmation.query.filter(
            ServiceConfirmation.supplier_id == supplier_id,
            ServiceConfirmation.created_at < from_date
        ).all()
        prior_confirmation_service_item_ids = set(line.service_item_id for line in prior_costs if line.service_item_id)
        prior_confirmation_costs = sum(
            conf.cost_amount or 0 for conf in prior_confirmations 
            if conf.service_item_id not in prior_confirmation_service_item_ids
        )
        prior_payments = SupplierPayment.query.filter(
            SupplierPayment.supplier_id == supplier_id,
            SupplierPayment.payment_date < from_date,
            SupplierPayment.status == 'PAID'
        ).all()
        
        opening_balance = sum(line.amount for line in prior_costs) + prior_confirmation_costs - sum(p.amount for p in prior_payments)
    
    transactions = []
    _seen_pl_keys = set()  # dedup same charge recorded twice

    for line in prepayment_lines:
        if not line.amount:          # skip $0 / null cost lines
            continue
        # Dedup key: same booking + same ref + same amount = duplicate entry
        _pl_ref = line.confirmation_reference or str(line.service_item_id) or str(line.id)
        _pl_key = (line.booking_id, _pl_ref, round(line.amount, 2))
        if _pl_key in _seen_pl_keys:
            continue
        _seen_pl_keys.add(_pl_key)

        booking = Booking.query.get(line.booking_id) if line.booking_id else None
        _lg = (booking.lead_guest_name or f"{booking.lead_guest_first_name or ''} {booking.lead_guest_last_name or ''}".strip()) if booking else ''
        _lg_svc_item = ServiceItem.query.get(line.service_item_id) if line.service_item_id else None
        _lg_svc_desc = (_lg_svc_item.description or '').strip() if _lg_svc_item else ''
        _lg_desc = _lg_svc_desc or f"{(line.service_type or 'Service').title()} — {booking.reference_number if booking else 'General'}"
        transactions.append({
            'type': 'cost',
            'date': line.created_at.date() if line.created_at else date.today(),
            'reference': line.confirmation_reference or line.invoice_reference or '',
            'booking_ref': booking.reference_number if booking else '',
            'booking_id': booking.id if booking else None,
            'service_type': line.service_type or 'SERVICE',
            'description': _lg_desc,
            'amount': line.amount,
            'payment_status': line.payment_status,
            'lead_passenger': _lg,
        })

    # Add ServiceConfirmation records not already covered by a prepayment line
    for conf in service_confirmations:
        service_item = conf.service_item
        booking = service_item.booking if service_item else None
        # ── Three-layer deduplication ──
        if conf.service_item_id and conf.service_item_id in prepayment_service_item_ids:
            continue
        if conf.confirmation_reference and conf.confirmation_reference in prepayment_conf_refs:
            continue
        if booking and service_item:
            _key = (booking.id, (service_item.service_type or '').upper())
            if _key in prepayment_booking_svc_keys:
                continue
        # Skip zero-cost lines — cost not recorded on this confirmation
        if not conf.cost_amount:
            continue
        _lg2 = (booking.lead_guest_name or f"{booking.lead_guest_first_name or ''} {booking.lead_guest_last_name or ''}".strip()) if booking else ''
        _lg2_svc_desc = (service_item.description or '').strip() if service_item else ''
        _lg2_desc = _lg2_svc_desc or f"{(service_item.service_type if service_item else 'Service').title()} — {booking.reference_number if booking else 'General'}"
        transactions.append({
            'type': 'cost',
            'date': conf.created_at.date() if conf.created_at else date.today(),
            'reference': conf.confirmation_reference or '',
            'booking_ref': booking.reference_number if booking else '',
            'booking_id': booking.id if booking else None,
            'service_type': service_item.service_type if service_item else 'SERVICE',
            'description': _lg2_desc,
            'amount': conf.cost_amount,
            'payment_status': 'PAID' if conf.is_paid else 'PENDING',
            'lead_passenger': _lg2,
        })

    for payment in supplier_payments:
        if payment.status == 'PAID':
            transactions.append({
                'type': 'payment',
                'date': payment.payment_date,
                'reference': payment.payment_reference or payment.invoice_number or '',
                'booking_ref': '',
                'booking_id': None,
                'service_type': 'PAYMENT',
                'description': f"Payment via {payment.payment_method or 'Transfer'}",
                'amount': payment.amount,
                'lead_passenger': '',
                'payment_status': 'PAID',
            })
    
    transactions.sort(key=lambda x: x['date'])
    
    running_balance = opening_balance
    for txn in transactions:
        if txn['type'] == 'cost':
            running_balance += txn['amount']
        else:
            running_balance -= txn['amount']
        txn['balance'] = running_balance
    
    # Totals computed directly from the deduped transaction list — guaranteed to match display
    total_costs = sum(t['amount'] for t in transactions if t['type'] == 'cost')
    total_payments = sum(p.amount for p in supplier_payments if p.status == 'PAID')
    balance_due = opening_balance + total_costs - total_payments

    return render_template(
        'supplier/statement.html',
        supplier=supplier,
        transactions=transactions,
        opening_balance=opening_balance,
        total_costs=total_costs,
        total_payments=total_payments,
        balance_due=balance_due,
        from_date=from_date,
        to_date=to_date,
        status=status,
        statement_date=datetime.utcnow(),
        today=date.today()
    )


@supplier_bp.route('/<int:supplier_id>/statement/pdf')
@login_required
def supplier_statement_pdf(supplier_id):
    """Generate and download supplier statement as PDF"""
    supplier = Supplier.query.get_or_404(supplier_id)
    
    from_date_str = request.args.get('from_date')
    to_date_str = request.args.get('to_date')
    status = request.args.get('status', 'ALL')
    
    from_date = None
    to_date = None
    
    if from_date_str:
        try:
            from_date = datetime.strptime(from_date_str, '%Y-%m-%d').date()
        except ValueError:
            pass
    
    if to_date_str:
        try:
            to_date = datetime.strptime(to_date_str, '%Y-%m-%d').date()
        except ValueError:
            pass
    
    prepayment_lines = _get_prepayment_lines(supplier, date_from=from_date, date_to=to_date, status_filter=status)
    
    # Also get ServiceConfirmation records for this supplier (includes B2B bookings)
    confirmation_query = ServiceConfirmation.query.filter(
        ServiceConfirmation.supplier_id == supplier_id
    )
    if from_date:
        confirmation_query = confirmation_query.filter(ServiceConfirmation.created_at >= from_date)
    if to_date:
        to_date_end = datetime.combine(to_date, datetime.max.time())
        confirmation_query = confirmation_query.filter(ServiceConfirmation.created_at <= to_date_end)
    if status and status != 'ALL':
        if status == 'PAID':
            confirmation_query = confirmation_query.filter(ServiceConfirmation.is_paid == True)
        elif status == 'UNPAID':
            confirmation_query = confirmation_query.filter(ServiceConfirmation.is_paid == False)
    
    service_confirmations = confirmation_query.order_by(ServiceConfirmation.created_at).all()
    
    # ── Dedup sets — only from lines that carry a real cost ──
    # $0 lines are excluded so they don't silently block ServiceConfirmation entries
    _non_zero_pl = [l for l in prepayment_lines if l.amount]
    # 1. exact service_item_id
    prepayment_service_item_ids = set(
        line.service_item_id for line in _non_zero_pl if line.service_item_id
    )
    # 2. (booking_id, service_type) — catches NULL service_item_id prepayment lines
    prepayment_booking_svc_keys = set()
    for _pl in _non_zero_pl:
        if _pl.booking_id and _pl.service_type:
            prepayment_booking_svc_keys.add((_pl.booking_id, (_pl.service_type or '').upper()))
    # 3. confirmation_reference — direct ref match
    prepayment_conf_refs = set(
        line.confirmation_reference for line in _non_zero_pl if line.confirmation_reference
    )
    
    supplier_payments_query = SupplierPayment.query.filter_by(supplier_id=supplier_id)
    if from_date:
        supplier_payments_query = supplier_payments_query.filter(SupplierPayment.payment_date >= from_date)
    if to_date:
        supplier_payments_query = supplier_payments_query.filter(SupplierPayment.payment_date <= to_date)
    
    supplier_payments = supplier_payments_query.order_by(SupplierPayment.payment_date).all()
    
    opening_balance = 0
    if from_date:
        _prior_payment_ids = db.session.query(SupplierPayment.id).filter(
            SupplierPayment.supplier_id == supplier_id
        )
        prior_costs = SupplierPrepaymentLine.query.filter(
            or_(
                SupplierPrepaymentLine.supplier_name == supplier.name,
                SupplierPrepaymentLine.supplier_payment_id.in_(_prior_payment_ids)
            ),
            SupplierPrepaymentLine.created_at < from_date
        ).all()
        # Also include prior ServiceConfirmation costs
        prior_confirmations = ServiceConfirmation.query.filter(
            ServiceConfirmation.supplier_id == supplier_id,
            ServiceConfirmation.created_at < from_date
        ).all()
        prior_confirmation_service_item_ids = set(line.service_item_id for line in prior_costs if line.service_item_id)
        prior_confirmation_costs = sum(
            conf.cost_amount or 0 for conf in prior_confirmations 
            if conf.service_item_id not in prior_confirmation_service_item_ids
        )
        prior_payments = SupplierPayment.query.filter(
            SupplierPayment.supplier_id == supplier_id,
            SupplierPayment.payment_date < from_date,
            SupplierPayment.status == 'PAID'
        ).all()
        
        opening_balance = sum(line.amount for line in prior_costs) + prior_confirmation_costs - sum(p.amount for p in prior_payments)
    
    transactions = []
    _seen_pl_keys = set()  # dedup same charge recorded twice

    for line in prepayment_lines:
        if not line.amount:          # skip $0 / null cost lines
            continue
        _pl_ref = line.confirmation_reference or str(line.service_item_id) or str(line.id)
        _pl_key = (line.booking_id, _pl_ref, round(line.amount, 2))
        if _pl_key in _seen_pl_keys:
            continue
        _seen_pl_keys.add(_pl_key)

        booking = Booking.query.get(line.booking_id) if line.booking_id else None
        _plg = (booking.lead_guest_name or f"{booking.lead_guest_first_name or ''} {booking.lead_guest_last_name or ''}".strip()) if booking else ''
        _pl_svc_item = ServiceItem.query.get(line.service_item_id) if line.service_item_id else None
        _pl_svc_desc = (_pl_svc_item.description or '').strip() if _pl_svc_item else ''
        _pl_desc = _pl_svc_desc or f"{(line.service_type or 'Service').title()} — {booking.reference_number if booking else 'General'}"
        transactions.append({
            'type': 'cost',
            'date': line.created_at.date() if line.created_at else date.today(),
            'reference': line.confirmation_reference or line.invoice_reference or '',
            'booking_ref': booking.reference_number if booking else '',
            'service_type': line.service_type or 'SERVICE',
            'description': _pl_desc,
            'amount': line.amount,
            'payment_status': line.payment_status,
            'lead_passenger': _plg,
        })

    # Add ServiceConfirmation records not already covered by a prepayment line
    for conf in service_confirmations:
        service_item = conf.service_item
        booking = service_item.booking if service_item else None
        # ── Three-layer deduplication ──
        if conf.service_item_id and conf.service_item_id in prepayment_service_item_ids:
            continue
        if conf.confirmation_reference and conf.confirmation_reference in prepayment_conf_refs:
            continue
        if booking and service_item:
            _key = (booking.id, (service_item.service_type or '').upper())
            if _key in prepayment_booking_svc_keys:
                continue
        # Skip zero-cost lines — cost was not recorded on this confirmation
        if not conf.cost_amount:
            continue
        _clg = (booking.lead_guest_name or f"{booking.lead_guest_first_name or ''} {booking.lead_guest_last_name or ''}".strip()) if booking else ''
        _c_svc_desc = (service_item.description or '').strip() if service_item else ''
        _c_desc = _c_svc_desc or f"{(service_item.service_type if service_item else 'Service').title()} — {booking.reference_number if booking else 'General'}"
        transactions.append({
            'type': 'cost',
            'date': conf.created_at.date() if conf.created_at else date.today(),
            'reference': conf.confirmation_reference or '',
            'booking_ref': booking.reference_number if booking else '',
            'service_type': service_item.service_type if service_item else 'SERVICE',
            'description': _c_desc,
            'amount': conf.cost_amount,
            'payment_status': 'PAID' if conf.is_paid else 'PENDING',
            'lead_passenger': _clg,
        })

    for payment in supplier_payments:
        if payment.status == 'PAID':
            transactions.append({
                'type': 'payment',
                'date': payment.payment_date,
                'reference': payment.payment_reference or payment.invoice_number or '',
                'booking_ref': '',
                'service_type': 'PAYMENT',
                'description': f"Payment via {payment.payment_method or 'Transfer'}",
                'amount': payment.amount,
                'payment_status': 'PAID',
                'lead_passenger': '',
            })
    
    transactions.sort(key=lambda x: x['date'])
    
    running_balance = opening_balance
    for txn in transactions:
        if txn['type'] == 'cost':
            running_balance += txn['amount']
        else:
            running_balance -= txn['amount']
        txn['balance'] = running_balance
    
    # Calculate total costs including prepayment lines and ServiceConfirmation records
    # Totals from the deduped transaction list — matches what's displayed
    total_costs = sum(t['amount'] for t in transactions if t['type'] == 'cost')
    total_payments = sum(p.amount for p in supplier_payments if p.status == 'PAID')
    balance_due = opening_balance + total_costs - total_payments
    
    import base64, os as _os
    logo_b64 = ''
    for _lp in [
        _os.path.join(_os.getcwd(), 'app', 'static', 'arabilogo.jpg'),
        _os.path.join(_os.getcwd(), 'static', 'arabilogo.jpg'),
        _os.path.join(_os.path.dirname(__file__), '..', 'static', 'arabilogo.jpg'),
    ]:
        _lp = _os.path.normpath(_lp)
        if _os.path.exists(_lp):
            with open(_lp, 'rb') as _f:
                logo_b64 = 'data:image/jpeg;base64,' + base64.b64encode(_f.read()).decode()
            break

    html_content = render_template(
        'supplier/statement_pdf.html',
        supplier=supplier,
        transactions=transactions,
        opening_balance=opening_balance,
        total_costs=total_costs,
        total_payments=total_payments,
        balance_due=balance_due,
        from_date=from_date,
        to_date=to_date,
        status=status,
        statement_date=datetime.utcnow(),
        logo_b64=logo_b64
    )

    pdf = HTML(string=html_content, base_url=request.host_url).write_pdf()
    
    buffer = io.BytesIO(pdf)
    buffer.seek(0)
    
    filename = f"Supplier_Statement_{supplier.code}_{datetime.now().strftime('%Y%m%d')}.pdf"
    
    return send_file(
        buffer,
        as_attachment=True,
        download_name=filename,
        mimetype='application/pdf'
    )


@supplier_bp.route('/<int:supplier_id>/statement/excel')
@login_required
def supplier_statement_excel(supplier_id):
    """Generate and download supplier statement as Excel"""
    from openpyxl import Workbook
    from openpyxl.styles import Font, PatternFill, Alignment, Border, Side
    
    supplier = Supplier.query.get_or_404(supplier_id)
    
    from_date_str = request.args.get('from_date')
    to_date_str = request.args.get('to_date')
    status = request.args.get('status', 'ALL')
    
    from_date = None
    to_date = None
    
    if from_date_str:
        try:
            from_date = datetime.strptime(from_date_str, '%Y-%m-%d').date()
        except ValueError:
            pass
    
    if to_date_str:
        try:
            to_date = datetime.strptime(to_date_str, '%Y-%m-%d').date()
        except ValueError:
            pass
    
    prepayment_lines = _get_prepayment_lines(supplier, date_from=from_date, date_to=to_date, status_filter=status)
    
    # Also get ServiceConfirmation records for this supplier (includes B2B bookings)
    confirmation_query = ServiceConfirmation.query.filter(
        ServiceConfirmation.supplier_id == supplier_id
    )
    if from_date:
        confirmation_query = confirmation_query.filter(ServiceConfirmation.created_at >= from_date)
    if to_date:
        to_date_end = datetime.combine(to_date, datetime.max.time())
        confirmation_query = confirmation_query.filter(ServiceConfirmation.created_at <= to_date_end)
    if status and status != 'ALL':
        if status == 'PAID':
            confirmation_query = confirmation_query.filter(ServiceConfirmation.is_paid == True)
        elif status == 'UNPAID':
            confirmation_query = confirmation_query.filter(ServiceConfirmation.is_paid == False)
    
    service_confirmations = confirmation_query.order_by(ServiceConfirmation.created_at).all()
    
    # ── Dedup sets — only from lines that carry a real cost ──
    # $0 lines are excluded so they don't silently block ServiceConfirmation entries
    _non_zero_pl = [l for l in prepayment_lines if l.amount]
    # 1. exact service_item_id
    prepayment_service_item_ids = set(
        line.service_item_id for line in _non_zero_pl if line.service_item_id
    )
    # 2. (booking_id, service_type) — catches NULL service_item_id prepayment lines
    prepayment_booking_svc_keys = set()
    for _pl in _non_zero_pl:
        if _pl.booking_id and _pl.service_type:
            prepayment_booking_svc_keys.add((_pl.booking_id, (_pl.service_type or '').upper()))
    # 3. confirmation_reference — direct ref match
    prepayment_conf_refs = set(
        line.confirmation_reference for line in _non_zero_pl if line.confirmation_reference
    )
    
    supplier_payments_query = SupplierPayment.query.filter_by(supplier_id=supplier_id)
    if from_date:
        supplier_payments_query = supplier_payments_query.filter(SupplierPayment.payment_date >= from_date)
    if to_date:
        supplier_payments_query = supplier_payments_query.filter(SupplierPayment.payment_date <= to_date)
    
    supplier_payments = supplier_payments_query.order_by(SupplierPayment.payment_date).all()
    
    opening_balance = 0
    if from_date:
        _prior_payment_ids = db.session.query(SupplierPayment.id).filter(
            SupplierPayment.supplier_id == supplier_id
        )
        prior_costs = SupplierPrepaymentLine.query.filter(
            or_(
                SupplierPrepaymentLine.supplier_name == supplier.name,
                SupplierPrepaymentLine.supplier_payment_id.in_(_prior_payment_ids)
            ),
            SupplierPrepaymentLine.created_at < from_date
        ).all()
        # Also include prior ServiceConfirmation costs
        prior_confirmations = ServiceConfirmation.query.filter(
            ServiceConfirmation.supplier_id == supplier_id,
            ServiceConfirmation.created_at < from_date
        ).all()
        prior_confirmation_service_item_ids = set(line.service_item_id for line in prior_costs if line.service_item_id)
        prior_confirmation_costs = sum(
            conf.cost_amount or 0 for conf in prior_confirmations 
            if conf.service_item_id not in prior_confirmation_service_item_ids
        )
        prior_payments = SupplierPayment.query.filter(
            SupplierPayment.supplier_id == supplier_id,
            SupplierPayment.payment_date < from_date,
            SupplierPayment.status == 'PAID'
        ).all()
        
        opening_balance = sum(line.amount for line in prior_costs) + prior_confirmation_costs - sum(p.amount for p in prior_payments)
    
    transactions = []
    _seen_pl_keys = set()  # dedup same charge recorded twice

    for line in prepayment_lines:
        if not line.amount:          # skip $0 / null cost lines
            continue
        _pl_ref = line.confirmation_reference or str(line.service_item_id) or str(line.id)
        _pl_key = (line.booking_id, _pl_ref, round(line.amount, 2))
        if _pl_key in _seen_pl_keys:
            continue
        _seen_pl_keys.add(_pl_key)

        booking = Booking.query.get(line.booking_id) if line.booking_id else None
        _plg = (booking.lead_guest_name or f"{booking.lead_guest_first_name or ''} {booking.lead_guest_last_name or ''}".strip()) if booking else ''
        _pl_svc_item = ServiceItem.query.get(line.service_item_id) if line.service_item_id else None
        _pl_svc_desc = (_pl_svc_item.description or '').strip() if _pl_svc_item else ''
        _pl_desc = _pl_svc_desc or f"{(line.service_type or 'Service').title()} — {booking.reference_number if booking else 'General'}"
        transactions.append({
            'type': 'cost',
            'date': line.created_at.date() if line.created_at else date.today(),
            'reference': line.confirmation_reference or line.invoice_reference or '',
            'booking_ref': booking.reference_number if booking else '',
            'service_type': line.service_type or 'SERVICE',
            'description': _pl_desc,
            'amount': line.amount,
            'payment_status': line.payment_status,
            'lead_passenger': _plg,
        })

    # Add ServiceConfirmation records not already covered by a prepayment line
    for conf in service_confirmations:
        service_item = conf.service_item
        booking = service_item.booking if service_item else None
        # ── Three-layer deduplication ──
        if conf.service_item_id and conf.service_item_id in prepayment_service_item_ids:
            continue
        if conf.confirmation_reference and conf.confirmation_reference in prepayment_conf_refs:
            continue
        if booking and service_item:
            _key = (booking.id, (service_item.service_type or '').upper())
            if _key in prepayment_booking_svc_keys:
                continue
        # Skip zero-cost lines — cost was not recorded on this confirmation
        if not conf.cost_amount:
            continue
        _clg = (booking.lead_guest_name or f"{booking.lead_guest_first_name or ''} {booking.lead_guest_last_name or ''}".strip()) if booking else ''
        _c_svc_desc = (service_item.description or '').strip() if service_item else ''
        _c_desc = _c_svc_desc or f"{(service_item.service_type if service_item else 'Service').title()} — {booking.reference_number if booking else 'General'}"
        transactions.append({
            'type': 'cost',
            'date': conf.created_at.date() if conf.created_at else date.today(),
            'reference': conf.confirmation_reference or '',
            'booking_ref': booking.reference_number if booking else '',
            'service_type': service_item.service_type if service_item else 'SERVICE',
            'description': _c_desc,
            'amount': conf.cost_amount,
            'payment_status': 'PAID' if conf.is_paid else 'PENDING',
            'lead_passenger': _clg,
        })

    for payment in supplier_payments:
        if payment.status == 'PAID':
            transactions.append({
                'type': 'payment',
                'date': payment.payment_date,
                'reference': payment.payment_reference or payment.invoice_number or '',
                'booking_ref': '',
                'service_type': 'PAYMENT',
                'description': f"Payment via {payment.payment_method or 'Transfer'}",
                'amount': payment.amount,
                'payment_status': 'PAID',
                'lead_passenger': '',
            })
    
    transactions.sort(key=lambda x: x['date'])
    
    running_balance = opening_balance
    for txn in transactions:
        if txn['type'] == 'cost':
            running_balance += txn['amount']
        else:
            running_balance -= txn['amount']
        txn['balance'] = running_balance
    
    # Calculate total costs including prepayment lines and ServiceConfirmation records
    # Totals from the deduped transaction list — matches what's displayed
    total_costs = sum(t['amount'] for t in transactions if t['type'] == 'cost')
    total_payments = sum(p.amount for p in supplier_payments if p.status == 'PAID')
    balance_due = opening_balance + total_costs - total_payments
    
    wb = Workbook()
    ws = wb.active
    ws.title = "Statement of Account"
    
    header_fill = PatternFill(start_color="1e293b", end_color="1e293b", fill_type="solid")
    header_font = Font(color="FFFFFF", bold=True, size=11)
    title_font = Font(bold=True, size=16, color="1e293b")
    bold_font = Font(bold=True)
    border = Border(
        left=Side(style='thin'),
        right=Side(style='thin'),
        top=Side(style='thin'),
        bottom=Side(style='thin')
    )
    
    ws.merge_cells('A1:G1')
    ws['A1'] = 'Arab Travel Group'
    ws['A1'].font = title_font
    
    ws.merge_cells('A2:G2')
    ws['A2'] = 'SUPPLIER STATEMENT OF ACCOUNT'
    ws['A2'].font = Font(bold=True, size=14)
    
    ws['A4'] = 'Supplier:'
    ws['A4'].font = bold_font
    ws['B4'] = f"{supplier.name} ({supplier.code})"
    
    ws['A5'] = 'Statement Date:'
    ws['A5'].font = bold_font
    ws['B5'] = datetime.now().strftime('%B %d, %Y')
    
    if from_date or to_date:
        ws['A6'] = 'Period:'
        ws['A6'].font = bold_font
        period_str = ""
        if from_date:
            period_str += f"From {from_date.strftime('%b %d, %Y')}"
        if to_date:
            period_str += f" To {to_date.strftime('%b %d, %Y')}"
        ws['B6'] = period_str.strip()
    
    headers = ['Date', 'Reference', 'Booking Ref', 'Service Type', 'Description', 'Costs', 'Payments', 'Balance']
    header_row = 9
    
    for col, header in enumerate(headers, 1):
        cell = ws.cell(row=header_row, column=col, value=header)
        cell.fill = header_fill
        cell.font = header_font
        cell.border = border
        cell.alignment = Alignment(horizontal='center')
    
    current_row = header_row + 1
    
    if opening_balance != 0:
        ws.cell(row=current_row, column=1, value='Opening Balance').font = bold_font
        ws.cell(row=current_row, column=8, value=opening_balance).font = bold_font
        for col in range(1, 9):
            ws.cell(row=current_row, column=col).border = border
        current_row += 1
    
    for txn in transactions:
        ws.cell(row=current_row, column=1, value=txn['date'].strftime('%b %d, %Y'))
        ws.cell(row=current_row, column=2, value=txn['reference'])
        ws.cell(row=current_row, column=3, value=txn['booking_ref'])
        ws.cell(row=current_row, column=4, value=txn['service_type'])
        ws.cell(row=current_row, column=5, value=txn['description'])
        
        if txn['type'] == 'cost':
            ws.cell(row=current_row, column=6, value=txn['amount'])
            ws.cell(row=current_row, column=7, value='-')
        else:
            ws.cell(row=current_row, column=6, value='-')
            ws.cell(row=current_row, column=7, value=txn['amount'])
        
        ws.cell(row=current_row, column=8, value=txn['balance'])
        
        for col in range(1, 9):
            ws.cell(row=current_row, column=col).border = border
        
        current_row += 1
    
    current_row += 1
    
    summary_fill = PatternFill(start_color="f8f9fa", end_color="f8f9fa", fill_type="solid")
    
    ws.cell(row=current_row, column=6, value='Total Costs:').font = bold_font
    ws.cell(row=current_row, column=7, value=total_costs).font = bold_font
    current_row += 1
    
    ws.cell(row=current_row, column=6, value='Total Payments:').font = bold_font
    ws.cell(row=current_row, column=7, value=total_payments).font = bold_font
    current_row += 1
    
    ws.cell(row=current_row, column=6, value='Balance Due:').font = Font(bold=True, size=12)
    balance_cell = ws.cell(row=current_row, column=7, value=balance_due)
    balance_cell.font = Font(bold=True, size=12, color="DC3545" if balance_due > 0 else "28A745")
    
    ws.column_dimensions['A'].width = 15
    ws.column_dimensions['B'].width = 18
    ws.column_dimensions['C'].width = 15
    ws.column_dimensions['D'].width = 15
    ws.column_dimensions['E'].width = 35
    ws.column_dimensions['F'].width = 12
    ws.column_dimensions['G'].width = 12
    ws.column_dimensions['H'].width = 15
    
    buffer = io.BytesIO()
    wb.save(buffer)
    buffer.seek(0)
    
    filename = f"Supplier_Statement_{supplier.code}_{datetime.now().strftime('%Y%m%d')}.xlsx"
    
    return send_file(
        buffer,
        as_attachment=True,
        download_name=filename,
        mimetype='application/vnd.openxmlformats-officedocument.spreadsheetml.sheet'
    )


@supplier_bp.route('/<int:supplier_id>/payment', methods=['GET', 'POST'])
@login_required
def add_payment(supplier_id):
    """Record a payment to supplier — handles both the modal quick-form and the dedicated payment page."""
    supplier = Supplier.query.get_or_404(supplier_id)

    if request.method == 'POST':
        # Parse values directly from request.form so we work for both
        # the view-page modal (raw HTML) and the dedicated payment form.
        try:
            raw_amount = request.form.get('amount', '0')
            amount = float(raw_amount) if raw_amount else 0.0

            raw_date = request.form.get('payment_date', '')
            from datetime import date as _date
            try:
                payment_date = _date.fromisoformat(raw_date) if raw_date else _date.today()
            except ValueError:
                payment_date = _date.today()

            raw_inv_date = request.form.get('invoice_date', '')
            invoice_date = None
            try:
                invoice_date = _date.fromisoformat(raw_inv_date) if raw_inv_date else None
            except ValueError:
                pass

            raw_due_date = request.form.get('due_date', '')
            due_date = None
            try:
                due_date = _date.fromisoformat(raw_due_date) if raw_due_date else None
            except ValueError:
                pass

            raw_conf_id = request.form.get('service_confirmation_id', '')
            conf_id = int(raw_conf_id) if raw_conf_id and raw_conf_id.isdigit() else None

            payment_method = request.form.get('payment_method', '') or None

            if amount <= 0:
                flash('Payment amount must be greater than zero.', 'error')
                return redirect(url_for('supplier.view_supplier', supplier_id=supplier_id))

            payment = SupplierPayment(
                supplier_id=supplier_id,
                service_confirmation_id=conf_id,
                amount=amount,
                payment_date=payment_date,
                payment_reference=request.form.get('payment_reference', '') or None,
                payment_method=payment_method,
                invoice_number=request.form.get('invoice_number', '') or None,
                invoice_date=invoice_date,
                due_date=due_date,
                notes=request.form.get('notes', '') or None,
                status='PAID'
            )
            db.session.add(payment)

            # If linked from a prepayment line, mark it paid too
            document_id = request.args.get('document_id')
            if document_id:
                pl = SupplierPrepaymentLine.query.get(document_id)
                if pl:
                    pl.payment_status = 'PAID'

            db.session.commit()
            flash(f'Payment of ${amount:.2f} recorded successfully', 'success')

        except Exception as e:
            db.session.rollback()
            flash(f'Error recording payment: {str(e)}', 'error')

        return redirect(url_for('supplier.view_supplier', supplier_id=supplier_id))

    # GET — render the dedicated payment page
    form = SupplierPaymentForm()
    confirmations = ServiceConfirmation.query.filter_by(supplier_id=supplier_id).all()

    document_id = request.args.get('document_id')
    prepayment_line = None
    if document_id:
        prepayment_line = SupplierPrepaymentLine.query.get(document_id)

    return render_template(
        'supplier/create_payment.html',
        form=form,
        supplier=supplier,
        prepayment_line=prepayment_line,
        confirmations=confirmations,
        confirmation=None
    )


@supplier_bp.route('/<int:supplier_id>/update-status', methods=['POST'])
@login_required
def update_prepayment_status(supplier_id):
    """Update prepayment line status"""
    supplier = Supplier.query.get_or_404(supplier_id)
    prepayment_id = request.form.get('prepayment_id')
    new_status = request.form.get('status')
    notes = request.form.get('notes', '')
    
    if not prepayment_id or not new_status:
        flash('Missing required fields', 'error')
        return redirect(url_for('supplier.view_supplier', supplier_id=supplier_id))
    
    try:
        prepayment_line = SupplierPrepaymentLine.query.get(prepayment_id)
        if prepayment_line:
            prepayment_line.payment_status = new_status
            if notes:
                prepayment_line.notes = (prepayment_line.notes or '') + f'\n[Status Update: {new_status}] {notes}'
            db.session.commit()
            flash(f'Payment status updated to {new_status}', 'success')
        else:
            flash('Prepayment line not found', 'error')
    except Exception as e:
        db.session.rollback()
        flash(f'Error updating status: {str(e)}', 'error')
    
    return redirect(url_for('supplier.view_supplier', supplier_id=supplier_id))


@supplier_bp.route('/<int:supplier_id>/cancel-prepayment', methods=['POST'])
@login_required
def cancel_prepayment(supplier_id):
    """Cancel a prepayment line"""
    supplier = Supplier.query.get_or_404(supplier_id)
    prepayment_id = request.form.get('prepayment_id')
    cancellation_fee = request.form.get('cancellation_fee', 0)
    cancellation_reason = request.form.get('cancellation_reason', '')
    
    if not prepayment_id:
        flash('Missing prepayment ID', 'error')
        return redirect(url_for('supplier.view_supplier', supplier_id=supplier_id))
    
    try:
        prepayment_line = SupplierPrepaymentLine.query.get(prepayment_id)
        if prepayment_line:
            prepayment_line.payment_status = 'CANCELLED'
            prepayment_line.notes = (prepayment_line.notes or '') + f'\n[CANCELLED] Fee: ${cancellation_fee} - {cancellation_reason}'
            db.session.commit()
            flash('Prepayment cancelled successfully', 'success')
        else:
            flash('Prepayment line not found', 'error')
    except Exception as e:
        db.session.rollback()
        flash(f'Error cancelling prepayment: {str(e)}', 'error')
    
    return redirect(url_for('supplier.view_supplier', supplier_id=supplier_id))


@supplier_bp.route('/<int:supplier_id>/generate-invoice', methods=['POST'])
@login_required
def generate_invoice(supplier_id):
    """Generate invoice for unpaid supplier costs"""
    supplier = Supplier.query.get_or_404(supplier_id)
    
    try:
        unpaid_lines = SupplierPrepaymentLine.query.filter(
            SupplierPrepaymentLine.supplier_name == supplier.name,
            SupplierPrepaymentLine.payment_status != 'PAID'
        ).all()
        
        if not unpaid_lines:
            flash('No unpaid costs to invoice', 'warning')
            return redirect(url_for('supplier.view_supplier', supplier_id=supplier_id))
        
        total_amount = sum(line.amount for line in unpaid_lines)
        invoice_ref = f"SUP-INV-{supplier.code}-{datetime.now().strftime('%Y%m%d%H%M%S')}"
        
        for line in unpaid_lines:
            line.invoice_reference = invoice_ref
        
        db.session.commit()
        flash(f'Invoice {invoice_ref} generated for ${total_amount:.2f}', 'success')
        
    except Exception as e:
        db.session.rollback()
        flash(f'Error generating invoice: {str(e)}', 'error')
    
    return redirect(url_for('supplier.view_supplier', supplier_id=supplier_id))


@supplier_bp.route('/<int:supplier_id>/upload-document', methods=['POST'])
@login_required
def upload_document(supplier_id):
    """Upload document for supplier"""
    supplier = Supplier.query.get_or_404(supplier_id)
    
    file = request.files.get('file') or request.files.get('document')
    if not file:
        flash('No file uploaded', 'error')
        return redirect(url_for('supplier.view_supplier', supplier_id=supplier_id))
    if file.filename == '':
        flash('No file selected', 'error')
        return redirect(url_for('supplier.view_supplier', supplier_id=supplier_id))
    
    try:
        import os
        from werkzeug.utils import secure_filename
        
        upload_folder = os.path.join('uploads', 'suppliers', str(supplier_id))
        os.makedirs(upload_folder, exist_ok=True)
        
        filename = secure_filename(file.filename)
        timestamp = datetime.now().strftime('%Y%m%d%H%M%S')
        doc_type   = request.form.get('document_type', '')
        doc_number = secure_filename(request.form.get('document_number', '').strip()[:30])
        prefix_parts = [p for p in [doc_type, doc_number] if p]
        prefix = ('_'.join(prefix_parts) + '_') if prefix_parts else ''
        saved_filename = f"{timestamp}_{prefix}{filename}"
        file_path = os.path.join(upload_folder, saved_filename)
        file.save(file_path)
        
        flash(f'Document "{filename}" uploaded successfully.', 'success')
        
    except Exception as e:
        flash(f'Error uploading document: {str(e)}', 'error')
    
    return redirect(url_for('supplier.view_supplier', supplier_id=supplier_id))


@supplier_bp.route('/<int:supplier_id>/invoice/<invoice_ref>')
@login_required
def print_invoice(supplier_id, invoice_ref):
    """View/Print a supplier invoice"""
    supplier = Supplier.query.get_or_404(supplier_id)
    
    # Get all prepayment lines with this invoice reference
    invoice_lines = SupplierPrepaymentLine.query.filter(
        SupplierPrepaymentLine.supplier_name == supplier.name,
        SupplierPrepaymentLine.invoice_reference == invoice_ref
    ).options(
        db.joinedload(SupplierPrepaymentLine.service_item),
        db.joinedload(SupplierPrepaymentLine.booking)
    ).all()
    
    if not invoice_lines:
        flash('Invoice not found', 'error')
        return redirect(url_for('supplier.view_supplier', supplier_id=supplier_id))
    
    total_amount = sum(line.amount for line in invoice_lines)
    invoice_date = invoice_lines[0].created_at if invoice_lines else datetime.now()
    
    return render_template(
        'supplier/invoice_print.html',
        supplier=supplier,
        invoice_ref=invoice_ref,
        invoice_lines=invoice_lines,
        total_amount=total_amount,
        invoice_date=invoice_date
    )


@supplier_bp.route('/<int:supplier_id>/invoice/<invoice_ref>/pdf')
@login_required
def invoice_pdf(supplier_id, invoice_ref):
    """Generate PDF for supplier invoice"""
    supplier = Supplier.query.get_or_404(supplier_id)
    
    invoice_lines = SupplierPrepaymentLine.query.filter(
        SupplierPrepaymentLine.supplier_name == supplier.name,
        SupplierPrepaymentLine.invoice_reference == invoice_ref
    ).options(
        db.joinedload(SupplierPrepaymentLine.service_item),
        db.joinedload(SupplierPrepaymentLine.booking)
    ).all()
    
    if not invoice_lines:
        flash('Invoice not found', 'error')
        return redirect(url_for('supplier.view_supplier', supplier_id=supplier_id))
    
    total_amount = sum(line.amount for line in invoice_lines)
    invoice_date = invoice_lines[0].created_at if invoice_lines else datetime.now()
    
    html_content = render_template(
        'supplier/invoice_print.html',
        supplier=supplier,
        invoice_ref=invoice_ref,
        invoice_lines=invoice_lines,
        total_amount=total_amount,
        invoice_date=invoice_date,
        is_pdf=True
    )
    
    pdf = HTML(string=html_content).write_pdf()
    
    return send_file(
        io.BytesIO(pdf),
        mimetype='application/pdf',
        as_attachment=False,
        download_name=f'{invoice_ref}.pdf'
    )


@supplier_bp.route('/<int:supplier_id>/toggle-active', methods=['POST'])
@login_required
def toggle_active(supplier_id):
    """Activate or deactivate a supplier"""
    supplier = Supplier.query.get_or_404(supplier_id)
    try:
        supplier.is_active = not supplier.is_active
        supplier.updated_at = datetime.utcnow()
        db.session.commit()
        status = 'activated' if supplier.is_active else 'deactivated'
        flash(f'Supplier "{supplier.name}" {status} successfully.', 'success')
    except Exception as e:
        db.session.rollback()
        flash(f'Error updating supplier status: {str(e)}', 'error')
    return redirect(request.referrer or url_for('supplier.list_suppliers'))


@supplier_bp.route('/export')
@login_required
def export_suppliers():
    """Export supplier list as CSV"""
    query_str     = request.args.get('query', '').strip()
    supplier_type = request.args.get('supplier_type', '')
    balance_filter= request.args.get('balance_filter', 'all')
    show_inactive = request.args.get('show_inactive', '0') == '1'

    q = Supplier.query
    if not show_inactive:
        q = q.filter_by(is_active=True)
    if query_str:
        like = f'%{query_str}%'
        q = q.filter(or_(
            Supplier.name.ilike(like),
            Supplier.code.ilike(like),
            Supplier.email.ilike(like),
            Supplier.contact_person.ilike(like),
        ))
    if supplier_type:
        q = q.filter(Supplier.supplier_type.ilike(f'%{supplier_type}%'))

    suppliers = q.order_by(Supplier.name).all()

    def generate():
        output = io.StringIO()
        writer = csv.writer(output)
        writer.writerow([
            'Name', 'Code', 'Type', 'Contact Person', 'Email', 'Phone',
            'Country', 'City', 'Payment Terms', 'Bank', 'Bank Account',
            'Tax Number', 'Status', 'Total Cost ($)', 'Total Paid ($)', 'Outstanding ($)',
            'Services Count', 'Notes',
        ])
        for s in suppliers:
            prepayment_lines = _get_prepayment_lines(s)
            service_confirmations = ServiceConfirmation.query.filter_by(supplier_id=s.id).all()
            prepayment_service_item_ids = set(
                pl.service_item_id for pl in prepayment_lines if pl.service_item_id
            )
            supplier_payments = SupplierPayment.query.filter_by(supplier_id=s.id, status='PAID').all()
            prepayment_cost   = sum(pl.amount for pl in prepayment_lines)
            confirmation_cost = sum(
                c.cost_amount or 0 for c in service_confirmations
                if c.service_item_id not in prepayment_service_item_ids
            )
            total_cost  = prepayment_cost + confirmation_cost
            total_paid  = sum(p.amount for p in supplier_payments)
            outstanding = total_cost - total_paid
            services_count = ServiceConfirmation.query.filter_by(supplier_id=s.id).count()
            writer.writerow([
                s.name, s.code, s.supplier_type or '',
                s.contact_person or '', s.email or '', s.phone or '',
                s.country or '', s.city or '',
                s.payment_terms or '', s.bank_name or '', s.bank_account or '',
                s.tax_number or '',
                'Active' if s.is_active else 'Inactive',
                f'{total_cost:.2f}', f'{total_paid:.2f}', f'{outstanding:.2f}',
                services_count, (s.notes or '').replace('\n', ' '),
            ])
        output.seek(0)
        return output.read()

    filename = f'suppliers_{datetime.utcnow().strftime("%Y%m%d")}.csv'
    return Response(
        generate(),
        mimetype='text/csv',
        headers={'Content-Disposition': f'attachment; filename={filename}'}
    )
