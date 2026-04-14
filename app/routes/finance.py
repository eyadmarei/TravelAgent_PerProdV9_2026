import os
import sys
import csv
from datetime import datetime, date, timedelta
from dateutil.relativedelta import relativedelta
from io import StringIO
from calendar import monthrange
from sqlalchemy import extract, func, case, and_, or_
from sqlalchemy.orm import joinedload
from flask import (
    Blueprint, render_template, request, redirect, url_for, 
    flash, jsonify, current_app, send_file, Response
)
from flask_login import login_required, current_user

from app import db
from app.models import (
    ExpenseCategory, Expense, ExpenseAttachment, FinancialMetric, 
    ServiceItem, Payment, User, Document,
    EXPENSE_CATEGORY_RENT, EXPENSE_CATEGORY_UTILITIES
)
from app.models.booking import Booking
from app.models.supplier import SupplierPayment, Supplier, SupplierPrepaymentLine
from app.utils.date_filters import dt_between_inclusive_days, date_between_inclusive, month_bounds
from app.forms.expense import (
    ExpenseCategoryForm, ExpenseForm, ExpenseFilterForm,
    ExpenseAttachmentForm, FinancialReportFilterForm
)

finance = Blueprint('finance', __name__, url_prefix='/finance')

@finance.route('/')
@login_required
def index():
    """Finance module home — redirect to reports page"""
    if not current_user.can_access_finance():
        flash('Access denied. Finance dashboard requires admin privileges.', 'error')
        return redirect(url_for('main.dashboard'))
    return redirect(url_for('finance.reports'))

@finance.route('/dashboard')
@login_required
def dashboard():
    """Finance dashboard with financial KPIs"""
    if not current_user.can_access_finance():
        flash('Access denied. Finance dashboard requires admin privileges.', 'error')
        return redirect(url_for('main.dashboard'))
    # Get selected month from query parameter or default to current
    today = date.today()
    selected_month = request.args.get('month', 'current')
    
    # Determine date range based on selected month
    if selected_month == 'current':
        first_day = date(today.year, today.month, 1)
        last_day = date(today.year, today.month, monthrange(today.year, today.month)[1])
    elif selected_month == 'all':
        # All time data - use a wide range
        first_day = date(2020, 1, 1)  # Far in the past
        last_day = today
    else:
        # Handle relative months (-1, -2, -3)
        try:
            months_offset = int(selected_month)
            target_date = today + relativedelta(months=months_offset)
            first_day = date(target_date.year, target_date.month, 1)
            last_day = date(target_date.year, target_date.month, 
                          monthrange(target_date.year, target_date.month)[1])
        except (ValueError, TypeError):
            # Default to current month if invalid value
            first_day = date(today.year, today.month, 1)
            last_day = date(today.year, today.month, monthrange(today.year, today.month)[1])
    
    # Get previous period for comparison (always one month before the selected period)
    prev_month = first_day - timedelta(days=1)
    prev_first = date(prev_month.year, prev_month.month, 1)
    prev_last = date(prev_month.year, prev_month.month, monthrange(prev_month.year, prev_month.month)[1])
    
    # Calculate KPIs
    # 1. Revenue - based on B2B Agency Invoices (authoritative source for billing)
    
    from app.models.invoice import Invoice, AgencyInvoice, AgencyInvoicePayment
    from app.models.booking import Booking
    from app.models.b2b_credit_memo import B2BCreditMemo
    
    next_day = last_day + timedelta(days=1)
    prev_next_day = prev_last + timedelta(days=1)
    
    # Current month revenue from Agency Invoices
    current_month_agency_revenue = float(db.session.query(func.sum(AgencyInvoice.total_amount)).filter(
        AgencyInvoice.invoice_date >= first_day,
        AgencyInvoice.invoice_date < next_day,
        AgencyInvoice.total_amount > 0
    ).scalar() or 0)
    
    # Subtract B2B credit memos aligned with their related invoice period
    current_month_b2b_credits = float(db.session.query(func.sum(B2BCreditMemo.credit_amount)).join(
        AgencyInvoice, B2BCreditMemo.agency_invoice_id == AgencyInvoice.id
    ).filter(
        AgencyInvoice.invoice_date >= first_day,
        AgencyInvoice.invoice_date < next_day
    ).scalar() or 0)
    
    current_month_revenue = current_month_agency_revenue - current_month_b2b_credits
    
    # Previous month revenue from Agency Invoices
    prev_month_agency_revenue = float(db.session.query(func.sum(AgencyInvoice.total_amount)).filter(
        AgencyInvoice.invoice_date >= prev_first,
        AgencyInvoice.invoice_date < prev_next_day,
        AgencyInvoice.total_amount > 0
    ).scalar() or 0)
    
    prev_month_b2b_credits = float(db.session.query(func.sum(B2BCreditMemo.credit_amount)).join(
        AgencyInvoice, B2BCreditMemo.agency_invoice_id == AgencyInvoice.id
    ).filter(
        AgencyInvoice.invoice_date >= prev_first,
        AgencyInvoice.invoice_date < prev_next_day
    ).scalar() or 0)
    
    prev_month_revenue = prev_month_agency_revenue - prev_month_b2b_credits
    
    # 2. Expenses - with error handling to prevent SSL connection issues
    try:
        current_month_expenses = float(db.session.query(func.sum(Expense.amount)).filter(
            Expense.date_incurred >= first_day,
            Expense.date_incurred <= last_day
        ).scalar() or 0)
    except Exception as e:
        # Import current_app for logging
        from flask import current_app
        current_app.logger.error(f"Error fetching current month expenses: {str(e)}")
        current_month_expenses = 0.0
    
    try:
        prev_month_expenses = float(db.session.query(func.sum(Expense.amount)).filter(
            Expense.date_incurred >= prev_first,
            Expense.date_incurred <= prev_last
        ).scalar() or 0)
    except Exception as e:
        from flask import current_app
        current_app.logger.error(f"Error fetching previous month expenses: {str(e)}")
        prev_month_expenses = 0.0
    
    # 3. Supplier Costs - use SupplierPrepaymentLine as the authoritative source
    # Import SupplierPrepaymentLine for supplier cost calculations
    from app.models.supplier import SupplierPrepaymentLine
    # Fix date filtering: use exclusive upper bound to include full last day
    current_month_supplier_costs = float(db.session.query(func.sum(SupplierPrepaymentLine.amount)).filter(
        SupplierPrepaymentLine.created_at >= first_day,
        SupplierPrepaymentLine.created_at < next_day
    ).scalar() or 0)
    
    # Count of supplier prepayment lines for the current month
    supplier_confirmations_count = db.session.query(func.count(SupplierPrepaymentLine.id)).filter(
        SupplierPrepaymentLine.created_at >= first_day,
        SupplierPrepaymentLine.created_at < next_day
    ).scalar() or 0
    
    prev_month_supplier_costs = float(db.session.query(func.sum(SupplierPrepaymentLine.amount)).filter(
        SupplierPrepaymentLine.created_at >= prev_first,
        SupplierPrepaymentLine.created_at < prev_next_day
    ).scalar() or 0)
    
    # 4. Cash Flow - All payments received (retail + B2B agency) minus supplier costs
    current_month_retail_payments = float(db.session.query(func.sum(Payment.amount)).filter(
        Payment.payment_date >= first_day,
        Payment.payment_date <= last_day
    ).scalar() or 0)
    
    current_month_agency_payments = float(db.session.query(func.sum(AgencyInvoicePayment.amount)).filter(
        AgencyInvoicePayment.payment_date >= first_day,
        AgencyInvoicePayment.payment_date <= last_day
    ).scalar() or 0)
    
    current_month_customer_payments = current_month_retail_payments + current_month_agency_payments
    
    prev_month_retail_payments = float(db.session.query(func.sum(Payment.amount)).filter(
        Payment.payment_date >= prev_first,
        Payment.payment_date <= prev_last
    ).scalar() or 0)
    
    prev_month_agency_payments = float(db.session.query(func.sum(AgencyInvoicePayment.amount)).filter(
        AgencyInvoicePayment.payment_date >= prev_first,
        AgencyInvoicePayment.payment_date <= prev_last
    ).scalar() or 0)
    
    prev_month_customer_payments = prev_month_retail_payments + prev_month_agency_payments
    
    current_month_cash_flow = current_month_customer_payments - current_month_supplier_costs
    prev_month_cash_flow = prev_month_customer_payments - prev_month_supplier_costs
    
    # 5. Profit calculation
    current_month_profit = current_month_revenue - current_month_expenses - current_month_supplier_costs
    prev_month_profit = prev_month_revenue - prev_month_expenses - prev_month_supplier_costs
    
    # Calculate percentage changes
    revenue_change_pct = ((current_month_revenue / prev_month_revenue) - 1) * 100 if prev_month_revenue > 0 else 0
    expenses_change_pct = ((current_month_expenses / prev_month_expenses) - 1) * 100 if prev_month_expenses > 0 else 0
    cash_flow_change_pct = ((current_month_cash_flow / prev_month_cash_flow) - 1) * 100 if prev_month_cash_flow != 0 else 0
    profit_change_pct = ((current_month_profit / prev_month_profit) - 1) * 100 if prev_month_profit > 0 else 0
    
    # Get expense breakdown by category for current month
    expense_by_category = db.session.query(
        ExpenseCategory.name, 
        func.sum(Expense.amount).label('total')
    ).join(
        Expense, Expense.category_id == ExpenseCategory.id
    ).filter(
        Expense.date_incurred >= first_day,
        Expense.date_incurred <= last_day
    ).group_by(
        ExpenseCategory.name
    ).all()
    
    # Get monthly data for last 12 months for trend chart
    
    # Get detailed expenses for the selected period
    expenses_query = Expense.query.filter(
        Expense.date_incurred >= first_day,
        Expense.date_incurred <= last_day
    ).order_by(Expense.date_incurred.desc())
    detailed_expenses = expenses_query.all()
    
    # Get detailed supplier payments for the selected period
    supplier_payments_query = db.session.query(
        SupplierPayment, Supplier
    ).join(
        Supplier, SupplierPayment.supplier_id == Supplier.id
    ).filter(
        SupplierPayment.payment_date >= first_day,
        SupplierPayment.payment_date <= last_day
    ).order_by(SupplierPayment.payment_date.desc())
    detailed_supplier_payments = supplier_payments_query.all()
    
    # Get revenue invoices for the selected period - Agency Invoice-based approach
    from datetime import datetime
    from app.models.customer import Customer
    
    # Base query - get agency invoices for accurate revenue display
    invoice_query = db.session.query(AgencyInvoice).join(
        Customer, AgencyInvoice.agency_id == Customer.id
    ).filter(
        AgencyInvoice.total_amount > 0
    )
    
    # Apply date range filters from the main date selector
    invoice_query = invoice_query.filter(
        AgencyInvoice.invoice_date >= first_day,
        AgencyInvoice.invoice_date < next_day
    )
    
    # Apply reference number filter if provided (search in invoice number or agency name)
    if request.args.get('booking_reference'):
        ref_filter = request.args.get('booking_reference')
        invoice_query = invoice_query.filter(
            or_(
                AgencyInvoice.invoice_number.ilike(f'%{ref_filter}%'),
                Customer.username.ilike(f'%{ref_filter}%')
            )
        )
    
    # Apply custom date range filters if provided
    if request.args.get('date_from'):
        try:
            date_from = datetime.strptime(request.args.get('date_from'), '%Y-%m-%d').date()
            invoice_query = invoice_query.filter(AgencyInvoice.invoice_date >= date_from)
        except (ValueError, TypeError):
            pass
    
    if request.args.get('date_to'):
        try:
            date_to = datetime.strptime(request.args.get('date_to'), '%Y-%m-%d').date()
            invoice_query = invoice_query.filter(AgencyInvoice.invoice_date <= date_to)
        except (ValueError, TypeError):
            pass
    
    # Get the filtered results - these are agency invoices
    revenue_invoices = invoice_query.order_by(AgencyInvoice.total_amount.desc()).all()
    last_12_months = []
    for i in range(11, -1, -1):
        month_date = date.today() - relativedelta(months=i)
        month_first = date(month_date.year, month_date.month, 1)
        month_last = date(month_date.year, month_date.month, monthrange(month_date.year, month_date.month)[1])
        
        month_next_day = month_last + timedelta(days=1)
        month_agency_rev = float(db.session.query(func.sum(AgencyInvoice.total_amount)).filter(
            AgencyInvoice.invoice_date >= month_first,
            AgencyInvoice.invoice_date < month_next_day,
            AgencyInvoice.total_amount > 0
        ).scalar() or 0)
        
        month_b2b_credits = float(db.session.query(func.sum(B2BCreditMemo.credit_amount)).join(
            AgencyInvoice, B2BCreditMemo.agency_invoice_id == AgencyInvoice.id
        ).filter(
            AgencyInvoice.invoice_date >= month_first,
            AgencyInvoice.invoice_date < month_next_day
        ).scalar() or 0)
        
        month_revenue = month_agency_rev - month_b2b_credits
        
        month_expenses = float(db.session.query(func.sum(Expense.amount)).filter(
            Expense.date_incurred >= month_first,
            Expense.date_incurred <= month_last
        ).scalar() or 0)
        
        month_supplier_costs = float(db.session.query(func.sum(SupplierPrepaymentLine.amount)).filter(
            SupplierPrepaymentLine.created_at >= month_first,
            SupplierPrepaymentLine.created_at < month_next_day
        ).scalar() or 0)
        
        month_profit = month_revenue - month_expenses - month_supplier_costs
        
        last_12_months.append({
            'month': month_date.strftime('%b %Y'),
            'revenue': month_revenue,
            'expenses': month_expenses + month_supplier_costs,
            'profit': month_profit
        })
    
    # Get recent expenses
    recent_expenses = Expense.query.order_by(Expense.date_incurred.desc()).limit(5).all()
    
    # Get recent supplier payments (last 30 days)
    recent_supplier_payments = SupplierPayment.query.filter(
        SupplierPayment.payment_date >= today - timedelta(days=30)
    ).order_by(SupplierPayment.payment_date.desc()).limit(5).all()
    
    # Get supplier payments for the selected period for the breakdown modal
    from app.models.service import ServiceConfirmation
    # Supplier and SupplierPrepaymentLine already imported at top of file
    # Booking already imported at top of file
    
    # Use joinedload to preload all related data in a single query
    # We need to use class-bound attributes instead of strings for SQLAlchemy relationships
    from app.models.service import ServiceItem
    
    # SQLAlchemy in newer versions doesn't accept string relationship names
    supplier_payments = SupplierPayment.query.options(
        # Use basic queries without joinedloads to avoid errors
        joinedload(SupplierPayment.prepayment_lines),
        joinedload(SupplierPayment.service_confirmation)
    ).filter(
        SupplierPayment.payment_date >= first_day,
        SupplierPayment.payment_date <= last_day
    ).order_by(SupplierPayment.payment_date.desc()).all()
    
    # Remove debug prints - use proper logging if needed
    # Supplier payments are properly loaded via the query above

    # Get display name for the selected period
    if selected_month == 'current':
        period_display = today.strftime('%B %Y')
    elif selected_month == 'all':
        period_display = 'All Time'
    else:
        try:
            months_offset = int(selected_month)
            target_date = today + relativedelta(months=months_offset)
            period_display = target_date.strftime('%B %Y')
        except (ValueError, TypeError):
            period_display = today.strftime('%B %Y')
    
    return render_template(
        'finance/index.html',
        today=today,
        current_month=period_display,
        prev_month=prev_month.strftime('%B %Y'),
        current_month_revenue=current_month_revenue,
        prev_month_revenue=prev_month_revenue,
        revenue_change_pct=revenue_change_pct,
        current_month_expenses=current_month_expenses,
        prev_month_expenses=prev_month_expenses,
        expenses_change_pct=expenses_change_pct,
        current_month_supplier_costs=current_month_supplier_costs,
        prev_month_supplier_costs=prev_month_supplier_costs,
        supplier_confirmations_count=supplier_confirmations_count,
        current_month_cash_flow=current_month_cash_flow,
        prev_month_cash_flow=prev_month_cash_flow,
        cash_flow_change_pct=cash_flow_change_pct,
        current_month_profit=current_month_profit,
        prev_month_profit=prev_month_profit,
        profit_change_pct=profit_change_pct,
        expense_by_category=expense_by_category,
        last_12_months=last_12_months,
        recent_expenses=recent_expenses,
        recent_supplier_payments=recent_supplier_payments,
        supplier_payments=supplier_payments,
        selected_month=selected_month,
        revenue_invoices=revenue_invoices,
        detailed_expenses=detailed_expenses,
        detailed_supplier_payments=detailed_supplier_payments
    )

@finance.route('/expenses')
@login_required

def expenses():
    """List and manage expenses"""
    filter_form = ExpenseFilterForm()
    
    # Populate category dropdown
    categories = ExpenseCategory.query.filter_by(is_active=True).all()
    filter_form.category_id.choices = [(0, 'All Categories')] + [(c.id, c.name) for c in categories]
    
    # Apply filters if submitted
    query = Expense.query
    
    if request.args.get('date_from'):
        date_from = datetime.strptime(request.args.get('date_from'), '%Y-%m-%d').date()
        query = query.filter(Expense.date_incurred >= date_from)
        filter_form.date_from.data = date_from
    
    if request.args.get('date_to'):
        date_to = datetime.strptime(request.args.get('date_to'), '%Y-%m-%d').date()
        query = query.filter(Expense.date_incurred <= date_to)
        filter_form.date_to.data = date_to
    
    if request.args.get('category_id') and int(request.args.get('category_id')) > 0:
        category_id = int(request.args.get('category_id'))
        query = query.filter(Expense.category_id == category_id)
        filter_form.category_id.data = category_id
    
    if request.args.get('payment_status'):
        status = request.args.get('payment_status')
        if status == 'paid':
            query = query.filter(Expense.is_paid == True)
        elif status == 'unpaid':
            query = query.filter(Expense.is_paid == False)
        filter_form.payment_status.data = status
    
    if request.args.get('vendor_name'):
        vendor_name = request.args.get('vendor_name')
        query = query.filter(Expense.vendor_name.like(f'%{vendor_name}%'))
        filter_form.vendor_name.data = vendor_name
    
    if request.args.get('min_amount'):
        min_amount = float(request.args.get('min_amount'))
        query = query.filter(Expense.amount >= min_amount)
        filter_form.min_amount.data = min_amount
    
    if request.args.get('max_amount'):
        max_amount = float(request.args.get('max_amount'))
        query = query.filter(Expense.amount <= max_amount)
        filter_form.max_amount.data = max_amount
    
    # Order expenses by date (most recent first)
    expenses = query.order_by(Expense.date_incurred.desc()).all()
    
    # Calculate totals
    total_amount = sum(expense.amount for expense in expenses)
    paid_amount = sum(expense.amount for expense in expenses if expense.is_paid)
    unpaid_amount = total_amount - paid_amount
    
    # Handle export if requested
    if request.args.get('export'):
        return export_expenses_csv(expenses)
    
    return render_template(
        'finance/expenses.html',
        expenses=expenses,
        filter_form=filter_form,
        total_amount=total_amount,
        paid_amount=paid_amount, 
        unpaid_amount=unpaid_amount
    )

@finance.route('/cash-flow')
@login_required

def cash_flow():
    """Cash flow dashboard showing payments in and out"""
    try:
        today = date.today()
        selected_period = request.args.get('period', 'this_month')

        if selected_period == 'this_month':
            first_day = date(today.year, today.month, 1)
            last_day  = date(today.year, today.month, monthrange(today.year, today.month)[1])
            period_display = today.strftime('%B %Y')
        elif selected_period == 'last_month':
            lm = today - relativedelta(months=1)
            first_day = date(lm.year, lm.month, 1)
            last_day  = date(lm.year, lm.month, monthrange(lm.year, lm.month)[1])
            period_display = lm.strftime('%B %Y')
        elif selected_period == 'this_quarter':
            q = (today.month - 1) // 3 + 1
            first_day = date(today.year, (q - 1) * 3 + 1, 1)
            em = q * 3
            last_day  = date(today.year, em, monthrange(today.year, em)[1])
            period_display = f'Q{q} {today.year}'
        elif selected_period == 'this_year':
            first_day = date(today.year, 1, 1)
            last_day  = date(today.year, 12, 31)
            period_display = str(today.year)
        elif selected_period == 'custom':
            try:
                first_day = datetime.strptime(request.args.get('date_from'), '%Y-%m-%d').date()
                last_day  = datetime.strptime(request.args.get('date_to'),   '%Y-%m-%d').date()
                period_display = f"{first_day.strftime('%b %d')} – {last_day.strftime('%b %d, %Y')}"
            except (ValueError, TypeError):
                first_day = date(today.year, today.month, 1)
                last_day  = date(today.year, today.month, monthrange(today.year, today.month)[1])
                period_display = today.strftime('%B %Y')
        else:
            first_day = date(today.year, today.month, 1)
            last_day  = date(today.year, today.month, monthrange(today.year, today.month)[1])
            period_display = today.strftime('%B %Y')

        # Cash IN — actual customer payments received in the period
        payments_in = db.session.query(
            Payment.payment_date,
            Payment.amount,
            Payment.payment_method,
            Booking.reference_number,
            Payment.notes
        ).join(Booking).filter(
            Payment.payment_date >= first_day,
            Payment.payment_date <= last_day
        ).order_by(Payment.payment_date.desc()).all()

        # Cash OUT — actual payments made to suppliers in the period
        payments_out = db.session.query(
            SupplierPayment.payment_date,
            SupplierPayment.amount,
            SupplierPayment.payment_method,
            Supplier.name.label('supplier_name'),
            SupplierPayment.notes
        ).join(Supplier).filter(
            SupplierPayment.payment_date >= first_day,
            SupplierPayment.payment_date <= last_day,
            SupplierPayment.status == 'PAID'
        ).order_by(SupplierPayment.payment_date.desc()).all()

        # Totals — sum over the full period (not just the 50-row detail lists)
        total_in = db.session.query(func.sum(Payment.amount)).filter(
            Payment.payment_date >= first_day,
            Payment.payment_date <= last_day
        ).scalar() or 0

        total_out = db.session.query(func.sum(SupplierPayment.amount)).filter(
            SupplierPayment.payment_date >= first_day,
            SupplierPayment.payment_date <= last_day,
            SupplierPayment.status == 'PAID'
        ).scalar() or 0

        net_cash_flow = total_in - total_out

        return render_template('finance/cash_flow.html',
            payments_in=payments_in,
            payments_out=payments_out,
            total_in=total_in,
            total_out=total_out,
            net_cash_flow=net_cash_flow,
            period_display=period_display,
            selected_period=selected_period
        )
    except Exception as e:
        current_app.logger.error(f"Error loading cash flow: {str(e)}")
        flash('Error loading cash flow data.', 'error')
        return redirect(url_for('finance.index'))

@finance.route('/expenses/new', methods=['GET', 'POST'])
@login_required

def new_expense():
    """Create a new expense"""
    form = ExpenseForm()
    
    # Populate category dropdown
    categories = ExpenseCategory.query.filter_by(is_active=True).all()
    form.category_id.choices = [(c.id, c.name) for c in categories]
    
    if form.validate_on_submit():
        expense = Expense(
            title=form.title.data,
            description=form.description.data,
            amount=form.amount.data,
            category_id=form.category_id.data,
            date_incurred=form.date_incurred.data,
            payment_date=form.payment_date.data,
            payment_method=form.payment_method.data,
            reference_number=form.reference_number.data,
            vendor_name=form.vendor_name.data,
            is_paid=form.is_paid.data,
            is_recurring=form.is_recurring.data,
            recurrence_type=form.recurrence_type.data,
            recurrence_ends=form.recurrence_ends.data
        )
        
        db.session.add(expense)
        db.session.commit()
        
        flash('Expense created successfully.', 'success')
        return redirect(url_for('finance.expenses'))
    
    return render_template('finance/expense_form.html', form=form, expense=None)

@finance.route('/expenses/<int:expense_id>/edit', methods=['GET', 'POST'])
@login_required

def edit_expense(expense_id):
    """Edit an existing expense"""
    expense = Expense.query.get_or_404(expense_id)
    form = ExpenseForm(obj=expense)
    
    # Populate category dropdown
    categories = ExpenseCategory.query.filter_by(is_active=True).all()
    form.category_id.choices = [(c.id, c.name) for c in categories]
    
    if form.validate_on_submit():
        form.populate_obj(expense)
        db.session.commit()
        
        flash('Expense updated successfully.', 'success')
        return redirect(url_for('finance.expenses'))
    
    return render_template('finance/expense_form.html', form=form, expense=expense)

@finance.route('/expenses/<int:expense_id>/delete', methods=['POST'])
@login_required

def delete_expense(expense_id):
    """Delete an expense"""
    expense = Expense.query.get_or_404(expense_id)
    
    db.session.delete(expense)
    db.session.commit()
    
    flash('Expense deleted successfully.', 'success')
    return redirect(url_for('finance.expenses'))

@finance.route('/expenses/<int:expense_id>/attachments/upload', methods=['POST'])
@login_required

def upload_attachment(expense_id):
    """Upload attachment for an expense"""
    expense = Expense.query.get_or_404(expense_id)
    form = ExpenseAttachmentForm()
    
    if form.validate_on_submit():
        file = form.file.data
        filename = file.filename
        
        # Create upload directory if it doesn't exist
        upload_dir = os.path.join(current_app.root_path, 'static', 'uploads', 'expenses', str(expense_id))
        os.makedirs(upload_dir, exist_ok=True)
        
        # Save the file
        file_path = os.path.join(upload_dir, filename)
        file.save(file_path)
        
        # Store relative path in database
        rel_path = os.path.join('uploads', 'expenses', str(expense_id), filename)
        
        attachment = ExpenseAttachment(
            expense_id=expense_id,
            file_name=filename,
            file_path=rel_path,
            file_type=file.content_type,
            file_size=os.path.getsize(file_path)
        )
        
        db.session.add(attachment)
        db.session.commit()
        
        flash('Attachment uploaded successfully.', 'success')
    
    return redirect(url_for('finance.edit_expense', expense_id=expense_id))

@finance.route('/categories')
@login_required

def expense_categories():
    """List and manage expense categories"""
    categories = ExpenseCategory.query.all()
    return render_template('finance/categories.html', categories=categories)

@finance.route('/categories/new', methods=['GET', 'POST'])
@login_required

def new_category():
    """Create a new expense category"""
    form = ExpenseCategoryForm()
    
    if form.validate_on_submit():
        category = ExpenseCategory(
            name=form.name.data,
            code=form.code.data,
            description=form.description.data,
            is_active=form.is_active.data
        )
        
        db.session.add(category)
        db.session.commit()
        
        flash('Category created successfully.', 'success')
        return redirect(url_for('finance.expense_categories'))
    
    return render_template('finance/category_form.html', form=form, category=None)

@finance.route('/categories/<int:category_id>/edit', methods=['GET', 'POST'])
@login_required

def edit_category(category_id):
    """Edit an existing expense category"""
    category = ExpenseCategory.query.get_or_404(category_id)
    form = ExpenseCategoryForm(obj=category)
    
    if form.validate_on_submit():
        form.populate_obj(category)
        db.session.commit()
        
        flash('Category updated successfully.', 'success')
        return redirect(url_for('finance.expense_categories'))
    
    return render_template('finance/category_form.html', form=form, category=category)

# Helper functions for card summaries
def get_revenue_card_summary(start_date, end_date):
    """Get revenue summary for card display"""
    from app.models.invoice import Invoice
    
    # Calculate revenue (booking invoices minus credit memos)
    total_invoices = db.session.query(func.sum(Booking.total_amount)).filter(
        Booking.invoice_date >= start_date,
        Booking.invoice_date <= end_date,
        Booking.invoice_number.isnot(None),
        Booking.total_amount > 0
    ).scalar() or 0.0
    
    total_credits = db.session.query(func.sum(func.abs(Invoice.total_amount))).filter(
        Invoice.invoice_date >= start_date,
        Invoice.invoice_date <= end_date,
        Invoice.is_credit_memo == True
    ).scalar() or 0.0
    
    net_revenue = total_invoices - total_credits
    invoice_count = db.session.query(func.count(Booking.id)).filter(
        Booking.invoice_date >= start_date,
        Booking.invoice_date <= end_date,
        Booking.invoice_number.isnot(None)
    ).scalar() or 0
    
    return {
        'total_revenue': net_revenue,
        'invoice_count': invoice_count,
        'credit_count': db.session.query(func.count(Invoice.id)).filter(
            Invoice.invoice_date >= start_date,
            Invoice.invoice_date <= end_date,
            Invoice.is_credit_memo == True
        ).scalar() or 0
    }

def get_expense_card_summary(start_date, end_date):
    """Get expense summary for card display"""
    from app.models.finance import Expense
    
    total_expenses = db.session.query(func.sum(Expense.amount)).filter(
        Expense.date_incurred >= start_date,
        Expense.date_incurred <= end_date
    ).scalar() or 0.0
    
    expense_count = db.session.query(func.count(Expense.id)).filter(
        Expense.date_incurred >= start_date,
        Expense.date_incurred <= end_date
    ).scalar() or 0
    
    return {
        'total_expenses': total_expenses,
        'expense_count': expense_count
    }

def get_supplier_card_summary(start_date, end_date):
    """Get supplier cost summary for card display using prepayment lines"""
    from app.models.supplier import SupplierPrepaymentLine
    
    # Use proper DateTime filtering for created_at field
    dt_filters = dt_between_inclusive_days(SupplierPrepaymentLine.created_at, start_date, end_date)
    
    total_costs = db.session.query(func.sum(SupplierPrepaymentLine.amount)).filter(
        *dt_filters
    ).scalar() or 0.0
    
    confirmation_count = db.session.query(func.count(SupplierPrepaymentLine.id)).filter(
        *dt_filters
    ).scalar() or 0
    
    return {
        'total_payments': total_costs,  # Keep same key name for template compatibility
        'payment_count': confirmation_count  # Keep same key name for template compatibility
    }

def get_profit_loss_card_summary(start_date, end_date):
    """Get profit & loss summary for card display"""
    revenue_summary = get_revenue_card_summary(start_date, end_date)
    expense_summary = get_expense_card_summary(start_date, end_date) 
    supplier_summary = get_supplier_card_summary(start_date, end_date)
    
    net_profit = revenue_summary['total_revenue'] - expense_summary['total_expenses'] - supplier_summary['total_payments']
    
    return {
        'net_profit': net_profit,
        'total_revenue': revenue_summary['total_revenue'],
        'total_expenses': expense_summary['total_expenses'] + supplier_summary['total_payments'],
        'profit_margin': (net_profit / revenue_summary['total_revenue'] * 100) if revenue_summary['total_revenue'] > 0 else 0
    }

def get_cash_flow_card_summary(start_date, end_date):
    """Get cash flow summary for card display — actual money in vs money out"""
    # Cash IN: actual customer payments received in the period
    total_in = db.session.query(func.sum(Payment.amount)).filter(
        Payment.payment_date >= start_date,
        Payment.payment_date <= end_date
    ).scalar() or 0.0

    payment_count = db.session.query(func.count(Payment.id)).filter(
        Payment.payment_date >= start_date,
        Payment.payment_date <= end_date
    ).scalar() or 0

    # Cash OUT: actual payments made to suppliers in the period
    total_out = db.session.query(func.sum(SupplierPayment.amount)).filter(
        SupplierPayment.payment_date >= start_date,
        SupplierPayment.payment_date <= end_date,
        SupplierPayment.status == 'PAID'
    ).scalar() or 0.0

    return {
        'total_in': total_in,
        'total_out': total_out,
        'net': total_in - total_out,
        'payment_count': payment_count
    }

@finance.route('/reports')
@login_required

def reports():
    """Financial reports landing page"""
    form = FinancialReportFilterForm()
    
    # Get selected period from query parameter or default to current month
    today = date.today()
    selected_period = request.args.get('period', 'this_month')
    
    # Determine date range based on selected period
    if selected_period == 'this_month':
        first_day = date(today.year, today.month, 1)
        last_day = date(today.year, today.month, monthrange(today.year, today.month)[1])
        period_display = today.strftime('%B %Y')
    elif selected_period == 'last_month':
        last_month = today - relativedelta(months=1)
        first_day = date(last_month.year, last_month.month, 1)
        last_day = date(last_month.year, last_month.month, monthrange(last_month.year, last_month.month)[1])
        period_display = last_month.strftime('%B %Y')
    elif selected_period == 'this_quarter':
        quarter = (today.month - 1) // 3 + 1
        first_day = date(today.year, (quarter - 1) * 3 + 1, 1)
        end_month = quarter * 3
        last_day = date(today.year, end_month, monthrange(today.year, end_month)[1])
        period_display = f'Q{quarter} {today.year}'
    elif selected_period == 'last_quarter':
        current_quarter = (today.month - 1) // 3 + 1
        if current_quarter == 1:
            last_quarter = 4
            last_quarter_year = today.year - 1
        else:
            last_quarter = current_quarter - 1
            last_quarter_year = today.year
        first_day = date(last_quarter_year, (last_quarter - 1) * 3 + 1, 1)
        end_month = last_quarter * 3
        last_day = date(last_quarter_year, end_month, monthrange(last_quarter_year, end_month)[1])
        period_display = f'Q{last_quarter} {last_quarter_year}'
    elif selected_period == 'this_year':
        first_day = date(today.year, 1, 1)
        last_day = date(today.year, 12, 31)
        period_display = str(today.year)
    elif selected_period == 'custom':
        # Handle custom date range from query parameters
        try:
            first_day = datetime.strptime(request.args.get('date_from'), '%Y-%m-%d').date()
            last_day = datetime.strptime(request.args.get('date_to'), '%Y-%m-%d').date()
            period_display = f"{first_day.strftime('%b %d')} - {last_day.strftime('%b %d, %Y')}"
        except (ValueError, TypeError):
            # Default to this month if custom dates are invalid
            first_day = date(today.year, today.month, 1)
            last_day = date(today.year, today.month, monthrange(today.year, today.month)[1])
            period_display = today.strftime('%B %Y')
            selected_period = 'this_month'
    else:
        # Default to this month for any invalid period
        first_day = date(today.year, today.month, 1)
        last_day = date(today.year, today.month, monthrange(today.year, today.month)[1])
        period_display = today.strftime('%B %Y')
        selected_period = 'this_month'
    
    form.date_from.data = first_day
    form.date_to.data = last_day
    
    # Get summary data for each report card
    card_summaries = {
        'profit_loss': get_profit_loss_card_summary(first_day, last_day),
        'expense_summary': get_expense_card_summary(first_day, last_day), 
        'revenue_summary': get_revenue_card_summary(first_day, last_day),
        'supplier_payments': get_supplier_card_summary(first_day, last_day),
        'cash_flow': get_cash_flow_card_summary(first_day, last_day)
    }
    
    # Calculate cash flow data for dashboard section
    # Customer payments received in the period
    current_month_customer_payments = db.session.query(func.sum(Payment.amount)).filter(
        Payment.payment_date >= first_day,
        Payment.payment_date <= last_day
    ).scalar() or 0
    
    # Supplier costs from prepayment lines in the period
    current_month_supplier_costs = db.session.query(func.sum(SupplierPrepaymentLine.amount)).filter(
        SupplierPrepaymentLine.created_at >= first_day,
        SupplierPrepaymentLine.created_at <= last_day
    ).scalar() or 0
    
    # Net cash flow (payments in minus payments out)
    cash_flow_amount = current_month_customer_payments - current_month_supplier_costs
    
    # Get expense breakdown by category for the period
    expense_by_category = db.session.query(
        ExpenseCategory.name, 
        func.sum(Expense.amount).label('total')
    ).join(
        Expense, Expense.category_id == ExpenseCategory.id
    ).filter(
        Expense.date_incurred >= first_day,
        Expense.date_incurred <= last_day
    ).group_by(
        ExpenseCategory.name
    ).all()
    
    # Count of expenses in the period
    expense_count = db.session.query(func.count(Expense.id)).filter(
        Expense.date_incurred >= first_day,
        Expense.date_incurred <= last_day
    ).scalar() or 0
    
    # Dashboard data for new sections
    dashboard_data = {
        'cash_flow': {
            'amount': cash_flow_amount,
            'payments_in': current_month_customer_payments,
            'payments_out': current_month_supplier_costs
        },
        'expenses': {
            'total_amount': card_summaries['expense_summary']['total_expenses'],
            'count': expense_count,
            'categories': [{'name': cat.name, 'amount': cat.total} for cat in expense_by_category]
        }
    }
    
    return render_template('finance/reports.html', 
                         form=form, 
                         card_summaries=card_summaries,
                         dashboard_data=dashboard_data,
                         selected_period=selected_period,
                         period_display=period_display,
                         start_date=first_day,
                         end_date=last_day)

@finance.route('/reports/generate', methods=['GET', 'POST'])
@login_required

def generate_report():
    """Generate financial reports based on filters"""
    form = FinancialReportFilterForm()
    
    if form.validate_on_submit() or request.method == 'GET':
        # Process date range — support both GET params (card click) and POST form
        today = date.today()
        date_range = (request.args.get('date_range') if request.method == 'GET'
                      else form.date_range.data) or 'this_month'

        if date_range == 'this_month':
            start_date = date(today.year, today.month, 1)
            end_date = date(today.year, today.month, monthrange(today.year, today.month)[1])
        elif date_range == 'last_month':
            last_month = today - relativedelta(months=1)
            start_date = date(last_month.year, last_month.month, 1)
            end_date = date(last_month.year, last_month.month, monthrange(last_month.year, last_month.month)[1])
        elif date_range == 'this_quarter':
            quarter = (today.month - 1) // 3 + 1
            start_date = date(today.year, (quarter - 1) * 3 + 1, 1)
            end_month = quarter * 3
            end_date = date(today.year, end_month, monthrange(today.year, end_month)[1])
        elif date_range == 'last_quarter':
            last_quarter_end = today - relativedelta(months=((today.month - 1) % 3) + 1)
            last_quarter_start = date(last_quarter_end.year, last_quarter_end.month - 2, 1)
            start_date = last_quarter_start
            end_date = date(last_quarter_end.year, last_quarter_end.month, monthrange(last_quarter_end.year, last_quarter_end.month)[1])
        elif date_range == 'this_year':
            start_date = date(today.year, 1, 1)
            end_date = date(today.year, 12, 31)
        elif date_range == 'last_year':
            start_date = date(today.year - 1, 1, 1)
            end_date = date(today.year - 1, 12, 31)
        elif date_range == 'custom':
            date_from_str = request.args.get('date_from') if request.method == 'GET' else None
            date_to_str   = request.args.get('date_to')   if request.method == 'GET' else None
            if request.method == 'GET' and date_from_str and date_to_str:
                start_date = date.fromisoformat(date_from_str)
                end_date   = date.fromisoformat(date_to_str)
            else:
                start_date = form.date_from.data
                end_date   = form.date_to.data
        else:
            # Default to this month
            start_date = date(today.year, today.month, 1)
            end_date = date(today.year, today.month, monthrange(today.year, today.month)[1])
        
        # Set form date fields
        form.date_from.data = start_date
        form.date_to.data = end_date
        
        # Generate the appropriate report
        report_type = request.args.get('report_type', form.report_type.data)
        
        if report_type == 'profit_loss':
            report_data = generate_profit_loss_report(start_date, end_date, form.group_by.data)
            template = 'finance/reports/profit_loss.html'
        elif report_type == 'expense_summary':
            report_data = generate_expense_summary_report(start_date, end_date, form.group_by.data, form.include_details.data)
            template = 'finance/reports/expense_summary.html'
        elif report_type == 'revenue_summary':
            report_data = generate_revenue_summary_report(start_date, end_date, form.group_by.data)
            template = 'finance/reports/revenue_summary.html'
        elif report_type == 'supplier_payments':
            report_data = generate_supplier_payments_report(start_date, end_date)
            template = 'finance/reports/supplier_payments.html'
        else:
            flash('Invalid report type specified.', 'error')
            return redirect(url_for('finance.reports'))
        
        # Check if export requested
        if form.export.data:
            if report_type == 'profit_loss':
                return export_profit_loss_csv(report_data, start_date, end_date)
            elif report_type == 'expense_summary':
                return export_expense_summary_csv(report_data, start_date, end_date)
            elif report_type == 'revenue_summary':
                return export_revenue_summary_csv(report_data, start_date, end_date)
            elif report_type == 'supplier_payments':
                return export_supplier_payments_csv(report_data, start_date, end_date)
        
        return render_template(
            template,
            form=form,
            data=report_data,
            report_data=report_data,
            start_date=start_date,
            end_date=end_date,
            now=datetime.now
        )
    
    return render_template('finance/reports.html', form=form)

# Helper functions for report generation
def generate_profit_loss_report(start_date, end_date, group_by='month'):
    """Generate profit and loss report data"""
    from app.models.invoice import Invoice
    from app.models.finance import Expense
    from app.models.supplier import SupplierPayment
    
    # Calculate total revenue - from BOOKING table (where actual invoices are stored)
    from app.models.booking import Booking
    total_invoices = db.session.query(func.sum(Booking.total_amount)).filter(
        Booking.invoice_date >= start_date,
        Booking.invoice_date <= end_date,
        Booking.invoice_number.isnot(None),
        Booking.total_amount > 0
    ).scalar() or 0.0
    
    # Sum credit memos from Invoice table
    total_credits = db.session.query(func.sum(func.abs(Invoice.total_amount))).filter(
        Invoice.invoice_date >= start_date,
        Invoice.invoice_date <= end_date,
        Invoice.is_credit_memo == True
    ).scalar() or 0.0
    
    total_revenue = total_invoices - total_credits
    
    # Calculate total expenses
    total_expenses = db.session.query(func.sum(Expense.amount)).filter(
        Expense.date_incurred >= start_date,
        Expense.date_incurred <= end_date
    ).scalar() or 0.0
    
    # Calculate total supplier costs from prepayment lines
    total_supplier_costs = db.session.query(func.sum(SupplierPrepaymentLine.amount)).filter(
        SupplierPrepaymentLine.created_at >= start_date,
        SupplierPrepaymentLine.created_at <= end_date
    ).scalar() or 0.0
    
    # Calculate profit metrics
    gross_profit = total_revenue - total_supplier_costs
    net_profit = total_revenue - total_expenses - total_supplier_costs
    
    # Period-by-period breakdown
    periods = []
    
    if group_by == 'month':
        # Generate month-by-month breakdown
        current_date = start_date.replace(day=1)  # Start of month
        
        while current_date <= end_date:
            # Calculate last day of current month
            if current_date.month == 12:
                next_month = current_date.replace(year=current_date.year + 1, month=1)
            else:
                next_month = current_date.replace(month=current_date.month + 1)
            
            month_end = (next_month - timedelta(days=1))
            period_end = min(month_end, end_date)
            
            # Revenue for this month - from BOOKING table
            month_invoices = db.session.query(func.sum(Booking.total_amount)).filter(
                Booking.invoice_date >= current_date,
                Booking.invoice_date <= period_end,
                Booking.invoice_number.isnot(None),
                Booking.total_amount > 0
            ).scalar() or 0.0
            
            month_credits = db.session.query(func.sum(func.abs(Invoice.total_amount))).filter(
                Invoice.invoice_date >= current_date,
                Invoice.invoice_date <= period_end,
                Invoice.is_credit_memo == True
            ).scalar() or 0.0
            
            month_revenue = month_invoices - month_credits
            
            # Expenses for this month
            month_expenses = db.session.query(func.sum(Expense.amount)).filter(
                Expense.date_incurred >= current_date,
                Expense.date_incurred <= period_end
            ).scalar() or 0.0
            
            # Supplier costs for this month from prepayment lines
            month_supplier_costs = db.session.query(func.sum(SupplierPrepaymentLine.amount)).filter(
                SupplierPrepaymentLine.created_at >= current_date,
                SupplierPrepaymentLine.created_at <= period_end
            ).scalar() or 0.0
            
            # Calculate period profits
            period_gross_profit = month_revenue - month_supplier_costs
            period_net_profit = month_revenue - month_expenses - month_supplier_costs
            
            periods.append({
                'label': current_date.strftime('%B %Y'),
                'start_date': current_date,
                'end_date': period_end,
                'revenue': month_revenue,
                'expenses': month_expenses,
                'supplier_costs': month_supplier_costs,
                'gross_profit': period_gross_profit,
                'net_profit': period_net_profit,
                'margin': (period_net_profit / month_revenue * 100) if month_revenue > 0 else 0
            })
            
            # Move to next month
            current_date = next_month
            if current_date > end_date:
                break
    
    elif group_by == 'quarter':
        # Generate quarterly breakdown
        year = start_date.year
        quarter = (start_date.month - 1) // 3 + 1
        
        while True:
            # Define quarter start and end dates
            quarter_start = date(year, (quarter - 1) * 3 + 1, 1)
            if quarter == 4:
                quarter_end = date(year, 12, 31)
            else:
                quarter_end = date(year, quarter * 3, monthrange(year, quarter * 3)[1])
            
            # Adjust for report date range
            period_start = max(quarter_start, start_date)
            period_end = min(quarter_end, end_date)
            
            if period_start > end_date:
                break
                
            # Calculate quarter metrics - from BOOKING table
            quarter_invoices = db.session.query(func.sum(Booking.total_amount)).filter(
                Booking.invoice_date >= period_start,
                Booking.invoice_date <= period_end,
                Booking.invoice_number.isnot(None),
                Booking.total_amount > 0
            ).scalar() or 0.0
            
            quarter_credits = db.session.query(func.sum(func.abs(Invoice.total_amount))).filter(
                Invoice.invoice_date >= period_start,
                Invoice.invoice_date <= period_end,
                Invoice.is_credit_memo == True
            ).scalar() or 0.0
            
            quarter_revenue = quarter_invoices - quarter_credits
            
            quarter_expenses = db.session.query(func.sum(Expense.amount)).filter(
                Expense.date_incurred >= period_start,
                Expense.date_incurred <= period_end
            ).scalar() or 0.0
            
            quarter_supplier_costs = db.session.query(func.sum(SupplierPrepaymentLine.amount)).filter(
                SupplierPrepaymentLine.created_at >= period_start,
                SupplierPrepaymentLine.created_at <= period_end
            ).scalar() or 0.0
            
            quarter_gross_profit = quarter_revenue - quarter_supplier_costs
            quarter_net_profit = quarter_revenue - quarter_expenses - quarter_supplier_costs
            
            periods.append({
                'label': f'Q{quarter} {year}',
                'start_date': period_start,
                'end_date': period_end,
                'revenue': quarter_revenue,
                'expenses': quarter_expenses,
                'supplier_costs': quarter_supplier_costs,
                'gross_profit': quarter_gross_profit,
                'net_profit': quarter_net_profit,
                'profit_margin': (quarter_net_profit / quarter_revenue * 100) if quarter_revenue > 0 else 0
            })
            
            # Move to next quarter
            quarter += 1
            if quarter > 4:
                quarter = 1
                year += 1
    
    elif group_by == 'year':
        # Generate yearly breakdown
        current_year = start_date.year
        
        while current_year <= end_date.year:
            year_start = max(date(current_year, 1, 1), start_date)
            year_end = min(date(current_year, 12, 31), end_date)
            
            # Calculate year metrics - from BOOKING table
            year_invoices = db.session.query(func.sum(Booking.total_amount)).filter(
                Booking.invoice_date >= year_start,
                Booking.invoice_date <= year_end,
                Booking.invoice_number.isnot(None),
                Booking.total_amount > 0
            ).scalar() or 0.0
            
            year_credits = db.session.query(func.sum(func.abs(Invoice.total_amount))).filter(
                Invoice.invoice_date >= year_start,
                Invoice.invoice_date <= year_end,
                Invoice.is_credit_memo == True
            ).scalar() or 0.0
            
            year_revenue = year_invoices - year_credits
            
            year_expenses = db.session.query(func.sum(Expense.amount)).filter(
                Expense.date_incurred >= year_start,
                Expense.date_incurred <= year_end
            ).scalar() or 0.0
            
            year_supplier_costs = db.session.query(func.sum(SupplierPrepaymentLine.amount)).filter(
                SupplierPrepaymentLine.created_at >= year_start,
                SupplierPrepaymentLine.created_at <= year_end
            ).scalar() or 0.0
            
            year_gross_profit = year_revenue - year_supplier_costs
            year_net_profit = year_revenue - year_expenses - year_supplier_costs
            
            periods.append({
                'label': str(current_year),
                'start_date': year_start,
                'end_date': year_end,
                'revenue': year_revenue,
                'expenses': year_expenses,
                'supplier_costs': year_supplier_costs,
                'gross_profit': year_gross_profit,
                'net_profit': year_net_profit,
                'profit_margin': (year_net_profit / year_revenue * 100) if year_revenue > 0 else 0
            })
            
            current_year += 1
    
    report_data = {
        'summary': {
            'total_revenue': total_revenue,
            'total_expenses': total_expenses,
            'total_supplier_costs': total_supplier_costs,
            'gross_profit': gross_profit,
            'net_profit': net_profit,
            'profit_margin': (net_profit / total_revenue * 100) if total_revenue > 0 else 0,
            'expense_ratio': (total_expenses / total_revenue * 100) if total_revenue > 0 else 0,
            'supplier_cost_ratio': (total_supplier_costs / total_revenue * 100) if total_revenue > 0 else 0
        },
        'periods': periods
    }
    
    return report_data

def generate_expense_summary_report(start_date, end_date, group_by='month', include_details=False):
    """Generate expense summary report data"""
    from app.models.finance import Expense, ExpenseCategory
    
    # Get all expenses in the date range
    expenses_query = db.session.query(Expense, ExpenseCategory).join(
        ExpenseCategory, Expense.category_id == ExpenseCategory.id
    ).filter(
        Expense.date_incurred >= start_date,
        Expense.date_incurred <= end_date
    ).order_by(Expense.date_incurred.desc())
    
    expense_records = expenses_query.all()
    
    # Calculate total expenses
    total_expenses = sum(record.Expense.amount for record in expense_records)
    
    # Group by category
    category_totals = {}
    for expense_record in expense_records:
        expense = expense_record.Expense
        category = expense_record.ExpenseCategory
        
        if category.id not in category_totals:
            category_totals[category.id] = {
                'category_id': category.id,
                'category_name': category.name,
                'category_code': category.code,
                'total_amount': 0.0,
                'expense_count': 0,
                'expenses': [] if include_details else None
            }
        
        category_totals[category.id]['total_amount'] += expense.amount
        category_totals[category.id]['expense_count'] += 1
        
        # Add expense details if requested
        if include_details:
            category_totals[category.id]['expenses'].append({
                'id': expense.id,
                'title': expense.title,
                'description': expense.description,
                'amount': expense.amount,
                'date_incurred': expense.date_incurred,
                'payment_date': expense.payment_date,
                'payment_method': expense.payment_method,
                'reference_number': expense.reference_number,
                'vendor_name': expense.vendor_name,
                'is_paid': expense.is_paid
            })
    
    # Convert to list and sort by total amount descending
    by_category = list(category_totals.values())
    by_category.sort(key=lambda x: x['total_amount'], reverse=True)
    
    # Add percentage calculations
    for category_data in by_category:
        if total_expenses > 0:
            category_data['percentage'] = (category_data['total_amount'] / total_expenses) * 100
        else:
            category_data['percentage'] = 0.0
    
    # Period breakdown
    periods = []
    
    if group_by == 'month':
        # Group by month
        current_date = start_date.replace(day=1)
        
        while current_date <= end_date:
            # Calculate last day of current month
            if current_date.month == 12:
                next_month = current_date.replace(year=current_date.year + 1, month=1)
            else:
                next_month = current_date.replace(month=current_date.month + 1)
            
            month_end = (next_month - timedelta(days=1))
            period_end = min(month_end, end_date)
            
            # Get expenses for this month
            month_expenses = db.session.query(Expense, ExpenseCategory).join(
                ExpenseCategory, Expense.category_id == ExpenseCategory.id
            ).filter(
                Expense.date_incurred >= current_date,
                Expense.date_incurred <= period_end
            ).all()
            
            month_total = sum(record.Expense.amount for record in month_expenses)
            
            # Group month expenses by category
            month_by_category = {}
            for expense_record in month_expenses:
                expense = expense_record.Expense
                category = expense_record.ExpenseCategory
                
                if category.name not in month_by_category:
                    month_by_category[category.name] = 0.0
                month_by_category[category.name] += expense.amount
            
            periods.append({
                'label': current_date.strftime('%B %Y'),
                'start_date': current_date,
                'end_date': period_end,
                'total_expenses': month_total,
                'expense_count': len(month_expenses),
                'by_category': month_by_category
            })
            
            # Move to next month
            current_date = next_month
            if current_date > end_date:
                break
    
    elif group_by == 'quarter':
        # Group by quarter
        year = start_date.year
        quarter = (start_date.month - 1) // 3 + 1
        
        while True:
            # Define quarter start and end dates
            quarter_start = date(year, (quarter - 1) * 3 + 1, 1)
            if quarter == 4:
                quarter_end = date(year, 12, 31)
            else:
                quarter_end = date(year, quarter * 3, monthrange(year, quarter * 3)[1])
            
            # Adjust for report date range
            period_start = max(quarter_start, start_date)
            period_end = min(quarter_end, end_date)
            
            if period_start > end_date:
                break
            
            # Get expenses for this quarter
            quarter_expenses = db.session.query(Expense, ExpenseCategory).join(
                ExpenseCategory, Expense.category_id == ExpenseCategory.id
            ).filter(
                Expense.date_incurred >= period_start,
                Expense.date_incurred <= period_end
            ).all()
            
            quarter_total = sum(record.Expense.amount for record in quarter_expenses)
            
            # Group quarter expenses by category
            quarter_by_category = {}
            for expense_record in quarter_expenses:
                expense = expense_record.Expense
                category = expense_record.ExpenseCategory
                
                if category.name not in quarter_by_category:
                    quarter_by_category[category.name] = 0.0
                quarter_by_category[category.name] += expense.amount
            
            periods.append({
                'label': f'Q{quarter} {year}',
                'start_date': period_start,
                'end_date': period_end,
                'total_expenses': quarter_total,
                'expense_count': len(quarter_expenses),
                'by_category': quarter_by_category
            })
            
            # Move to next quarter
            quarter += 1
            if quarter > 4:
                quarter = 1
                year += 1
    
    elif group_by == 'year':
        # Group by year
        current_year = start_date.year
        
        while current_year <= end_date.year:
            year_start = max(date(current_year, 1, 1), start_date)
            year_end = min(date(current_year, 12, 31), end_date)
            
            # Get expenses for this year
            year_expenses = db.session.query(Expense, ExpenseCategory).join(
                ExpenseCategory, Expense.category_id == ExpenseCategory.id
            ).filter(
                Expense.date_incurred >= year_start,
                Expense.date_incurred <= year_end
            ).all()
            
            year_total = sum(record.Expense.amount for record in year_expenses)
            
            # Group year expenses by category
            year_by_category = {}
            for expense_record in year_expenses:
                expense = expense_record.Expense
                category = expense_record.ExpenseCategory
                
                if category.name not in year_by_category:
                    year_by_category[category.name] = 0.0
                year_by_category[category.name] += expense.amount
            
            periods.append({
                'label': str(current_year),
                'start_date': year_start,
                'end_date': year_end,
                'total_expenses': year_total,
                'expense_count': len(year_expenses),
                'by_category': year_by_category
            })
            
            current_year += 1
    
    # Payment status summary
    paid_total = sum(record.Expense.amount for record in expense_records if record.Expense.is_paid)
    unpaid_total = sum(record.Expense.amount for record in expense_records if not record.Expense.is_paid)
    
    # Payment method summary
    method_totals = {}
    for expense_record in expense_records:
        expense = expense_record.Expense
        method = expense.payment_method or 'UNPAID'
        if method not in method_totals:
            method_totals[method] = {'count': 0, 'amount': 0.0}
        method_totals[method]['count'] += 1
        method_totals[method]['amount'] += expense.amount
    
    report_data = {
        'summary': {
            'total_expenses': total_expenses,
            'expense_count': len(expense_records),
            'category_count': len(by_category),
            'paid_amount': paid_total,
            'unpaid_amount': unpaid_total,
            'by_category': by_category,
            'by_payment_method': method_totals
        },
        'periods': periods
    }
    
    return report_data

def generate_revenue_summary_report(start_date, end_date, group_by='month'):
    """Generate revenue summary report data"""
    from app.models.invoice import Invoice
    from app.models.service import ServiceItem
    from app.models.booking import Booking
    from app.models import (
        SERVICE_FLIGHT, SERVICE_HOTEL, SERVICE_TRANSPORT, 
        SERVICE_VISA, SERVICE_INSURANCE
    )
    
    # Get separate invoice and credit memo totals
    # Sum all invoices from BOOKING table (where actual invoices are stored)
    from app.models.booking import Booking
    total_invoices = db.session.query(func.sum(Booking.total_amount)).filter(
        Booking.invoice_date >= start_date,
        Booking.invoice_date <= end_date,
        Booking.invoice_number.isnot(None),
        Booking.total_amount > 0
    ).scalar() or 0.0
    
    # Sum credit memos from Invoice table  
    total_credits = db.session.query(func.sum(func.abs(Invoice.total_amount))).filter(
        Invoice.invoice_date >= start_date,
        Invoice.invoice_date <= end_date,
        Invoice.is_credit_memo == True
    ).scalar() or 0.0
    
    # Calculate NET revenue
    total_revenue = total_invoices - total_credits
    
    # Get all bookings with invoices for service type distribution
    invoiced_bookings = db.session.query(Booking).filter(
        Booking.invoice_date >= start_date,
        Booking.invoice_date <= end_date,
        Booking.invoice_number.isnot(None)
    ).all()
    
    # Get credit memos for period calculations
    credit_memos = db.session.query(Invoice).filter(
        Invoice.invoice_date >= start_date,
        Invoice.invoice_date <= end_date,
        Invoice.is_credit_memo == True
    ).all()
    
    # Group revenue by service type by examining service items for each booking
    service_type_revenue = {}
    service_types = [SERVICE_FLIGHT, SERVICE_HOTEL, SERVICE_TRANSPORT, SERVICE_VISA, SERVICE_INSURANCE]
    
    # Initialize service type totals
    for service_type in service_types:
        service_type_revenue[service_type] = 0.0
    
    # For each invoiced booking, get the service items and distribute revenue proportionally
    for booking in invoiced_bookings:
        booking_service_items = booking.service_items
        
        if booking_service_items:
            # Calculate total service item amount to determine proportional distribution
            total_service_amount = sum(item.amount for item in booking_service_items if item.amount > 0)
            
            if total_service_amount > 0:
                # Distribute invoice amount proportionally based on service item amounts
                for service_item in booking_service_items:
                    if service_item.amount > 0:
                        proportion = service_item.amount / total_service_amount
                        # Use booking total amount for revenue allocation
                        allocated_revenue = booking.total_amount * proportion
                        service_type_revenue[service_item.service_type] += allocated_revenue
            else:
                # If no service item amounts, distribute equally among service types
                revenue_per_service = booking.total_amount / len(booking_service_items)
                for service_item in booking_service_items:
                    service_type_revenue[service_item.service_type] += revenue_per_service
        else:
            # If no service items found, attribute to 'OTHER' category
            if 'OTHER' not in service_type_revenue:
                service_type_revenue['OTHER'] = 0.0
            service_type_revenue['OTHER'] += booking.total_amount
    
    # Format service type breakdown
    by_service_type = []
    for service_type, revenue in service_type_revenue.items():
        if revenue > 0:  # Only include service types with revenue
            percentage = (revenue / total_revenue * 100) if total_revenue > 0 else 0
            by_service_type.append({
                'service_type': service_type,
                'total_revenue': revenue,
                'percentage': percentage
            })
    
    # Sort by revenue descending
    by_service_type.sort(key=lambda x: x['total_revenue'], reverse=True)
    
    # Group by periods
    periods = []
    
    if group_by == 'month':
        # Group by month - combine bookings and credit memos
        monthly_revenue = {}
        
        # Add revenue from invoiced bookings
        for booking in invoiced_bookings:
            if booking.invoice_date:
                month_key = booking.invoice_date.strftime('%Y-%m')
                if month_key not in monthly_revenue:
                    monthly_revenue[month_key] = 0.0
                monthly_revenue[month_key] += booking.total_amount
        
        # Subtract credit memos
        for credit_memo in credit_memos:
            if credit_memo.invoice_date:
                month_key = credit_memo.invoice_date.strftime('%Y-%m')
                if month_key not in monthly_revenue:
                    monthly_revenue[month_key] = 0.0
                monthly_revenue[month_key] -= abs(credit_memo.total_amount)
        
        # Convert to list and format
        for month_key in sorted(monthly_revenue.keys()):
            month_date = datetime.strptime(month_key, '%Y-%m').date()
            periods.append({
                'label': month_date.strftime('%B %Y'),
                'revenue': monthly_revenue[month_key],
                'start_date': month_date,
                'end_date': month_date.replace(day=monthrange(month_date.year, month_date.month)[1])
            })
    
    elif group_by == 'quarter':
        # Group by quarter - combine bookings and credit memos
        quarterly_revenue = {}
        
        # Add revenue from invoiced bookings
        for booking in invoiced_bookings:
            if booking.invoice_date:
                quarter = (booking.invoice_date.month - 1) // 3 + 1
                quarter_key = f"{booking.invoice_date.year}-Q{quarter}"
                if quarter_key not in quarterly_revenue:
                    quarterly_revenue[quarter_key] = 0.0
                quarterly_revenue[quarter_key] += booking.total_amount
        
        # Subtract credit memos
        for credit_memo in credit_memos:
            if credit_memo.invoice_date:
                quarter = (credit_memo.invoice_date.month - 1) // 3 + 1
                quarter_key = f"{credit_memo.invoice_date.year}-Q{quarter}"
                if quarter_key not in quarterly_revenue:
                    quarterly_revenue[quarter_key] = 0.0
                quarterly_revenue[quarter_key] -= abs(credit_memo.total_amount)
        
        # Convert to list and format
        for quarter_key in sorted(quarterly_revenue.keys()):
            year, quarter = quarter_key.split('-Q')
            periods.append({
                'label': f"Q{quarter} {year}",
                'revenue': quarterly_revenue[quarter_key],
                'period_key': quarter_key
            })
    
    elif group_by == 'year':
        # Group by year - combine bookings and credit memos
        yearly_revenue = {}
        
        # Add revenue from invoiced bookings
        for booking in invoiced_bookings:
            if booking.invoice_date:
                year_key = str(booking.invoice_date.year)
                if year_key not in yearly_revenue:
                    yearly_revenue[year_key] = 0.0
                yearly_revenue[year_key] += booking.total_amount
        
        # Subtract credit memos
        for credit_memo in credit_memos:
            if credit_memo.invoice_date:
                year_key = str(credit_memo.invoice_date.year)
                if year_key not in yearly_revenue:
                    yearly_revenue[year_key] = 0.0
                yearly_revenue[year_key] -= abs(credit_memo.total_amount)
        
        # Convert to list and format
        for year_key in sorted(yearly_revenue.keys()):
            periods.append({
                'label': year_key,
                'revenue': yearly_revenue[year_key],
                'year': int(year_key)
            })
    
    # Create detailed invoice list
    invoice_list = []
    
    # Add regular invoices from bookings
    for booking in invoiced_bookings:
        from app.models.customer import Customer
        customer = db.session.query(Customer).filter(Customer.id == booking.customer_id).first()
        
        invoice_list.append({
            'invoice_number': booking.invoice_number,
            'invoice_date': booking.invoice_date,
            'booking_reference': booking.reference_number,
            'booking_id': booking.id,
            'customer_name': f"{customer.first_name} {customer.last_name}" if customer else "N/A",
            'amount': booking.total_amount,
            'payment_status': booking.payment_status,
            'type': 'Invoice'
        })
    
    # Add credit memos from Invoice table
    for credit_memo in credit_memos:
        booking = db.session.query(Booking).filter(Booking.id == credit_memo.booking_id).first()
        customer = None
        if booking:
            customer = db.session.query(Customer).filter(Customer.id == booking.customer_id).first()
        
        invoice_list.append({
            'invoice_number': credit_memo.invoice_number,
            'invoice_date': credit_memo.invoice_date,
            'booking_reference': booking.reference_number if booking else "N/A",
            'booking_id': booking.id if booking else None,
            'customer_name': f"{customer.first_name} {customer.last_name}" if customer else "N/A",
            'amount': credit_memo.total_amount,  # This will be negative
            'payment_status': 'REFUNDED',
            'type': 'Credit Memo'
        })
    
    # Sort by invoice date (newest first)
    invoice_list.sort(key=lambda x: x['invoice_date'], reverse=True)
    
    report_data = {
        'summary': {
            'total_revenue': total_revenue,
            'by_service_type': by_service_type,
            'invoice_count': len(invoiced_bookings),
            'credit_memo_count': len(credit_memos),
            'total_invoices': total_invoices,
            'total_credits': total_credits
        },
        'periods': periods,
        'invoices': invoice_list
    }
    
    return report_data

def generate_supplier_payments_report(start_date, end_date):
    """Generate supplier payments report data using the same logic as supplier detail page but for all suppliers"""
    from app.models.supplier import SupplierPrepaymentLine, Supplier
    from app.models.booking import Booking
    
    # Get all prepayment lines in the date range - this is the same logic as the working supplier detail page
    prepayment_lines = SupplierPrepaymentLine.query.filter(
        SupplierPrepaymentLine.created_at >= start_date,
        SupplierPrepaymentLine.created_at <= end_date
    ).options(
        db.joinedload(SupplierPrepaymentLine.service_item)
    ).order_by(
        SupplierPrepaymentLine.created_at.desc()
    ).all()
    
    # Calculate total costs
    total_payments = sum(line.amount for line in prepayment_lines)
    
    # Group by supplier - using the same logic as supplier detail page
    supplier_totals = {}
    for line in prepayment_lines:
        supplier_name = line.supplier_name or 'Unknown'
        
        if supplier_name not in supplier_totals:
            supplier_totals[supplier_name] = {
                'supplier_name': supplier_name,
                'supplier_code': '',  # Will be filled if we find the supplier
                'supplier_type': 'General',
                'total_amount': 0.0,
                'payment_count': 0,
                'payments': []
            }
        
        supplier_totals[supplier_name]['total_amount'] += line.amount
        supplier_totals[supplier_name]['payment_count'] += 1
        
        # Get booking reference - same as working supplier detail page
        booking_ref = "Unknown"
        booking_id = None
        try:
            booking = Booking.query.get(line.booking_id)
            if booking:
                booking_ref = booking.reference_number
                booking_id = booking.id
        except Exception:
            pass
        
        # Add prepayment line details
        supplier_totals[supplier_name]['payments'].append({
            'id': line.id,
            'amount': line.amount,
            'payment_date': line.created_at.date(),  # Using created_at as date
            'payment_method': 'BANK_TRANSFER',  # Default method
            'status': line.payment_status or 'PENDING',
            'reference_number': line.confirmation_reference or '-',
            'notes': '',
            'booking_reference': booking_ref,
            'booking_id': booking_id,
            'service_type': line.service_type or 'General'
        })
    
    # Convert to list and sort by total amount descending
    by_supplier = list(supplier_totals.values())
    by_supplier.sort(key=lambda x: x['total_amount'], reverse=True)
    
    # Add percentage calculations
    for supplier_data in by_supplier:
        if total_payments > 0:
            supplier_data['percentage'] = (supplier_data['total_amount'] / total_payments) * 100
        else:
            supplier_data['percentage'] = 0.0
    
    # Create detailed payments list - using prepayment lines
    payments_list = []
    for line in prepayment_lines:
        # Get booking info - same as working supplier detail page
        booking_ref = "Unknown"
        booking_id = None
        customer_name = 'N/A'
        try:
            booking = Booking.query.get(line.booking_id)
            if booking:
                booking_ref = booking.reference_number
                booking_id = booking.id
                if booking.customer:
                    customer_name = f"{booking.customer.first_name} {booking.customer.last_name}"
        except Exception:
            pass
        
        payment_info = {
            'id': line.id,
            'supplier_name': line.supplier_name or 'Unknown',
            'supplier_code': '',  # Could be filled from supplier lookup
            'supplier_type': 'General',
            'amount': line.amount,
            'payment_date': line.created_at.date(),
            'payment_method': 'BANK_TRANSFER',  # Default
            'status': line.payment_status or 'PENDING',
            'reference_number': line.confirmation_reference or '-',
            'notes': '',
            'booking_reference': booking_ref,
            'booking_id': booking_id,
            'service_type': line.service_type or 'General',
            'customer_name': customer_name
        }
        
        payments_list.append(payment_info)
    
    # Payment status summary using prepayment lines
    status_counts = {}
    for line in prepayment_lines:
        status = line.payment_status or 'PENDING'
        if status not in status_counts:
            status_counts[status] = {'count': 0, 'amount': 0.0}
        status_counts[status]['count'] += 1
        status_counts[status]['amount'] += line.amount
    
    # Service type summary - this is available in prepayment lines
    service_type_counts = {}
    for line in prepayment_lines:
        service_type = line.service_type or 'General'
        if service_type not in service_type_counts:
            service_type_counts[service_type] = {'count': 0, 'amount': 0.0}
        service_type_counts[service_type]['count'] += 1
        service_type_counts[service_type]['amount'] += line.amount
    
    report_data = {
        'summary': {
            'total_payments': total_payments,
            'payment_count': len(prepayment_lines),
            'supplier_count': len(by_supplier),
            'by_supplier': by_supplier,
            'by_status': status_counts,
            'by_service_type': service_type_counts  # Now we have service types
        },
        'payments': payments_list
    }
    
    return report_data

# Helper functions for CSV exports
def export_expenses_csv(expenses):
    """Export expenses to CSV file"""
    output = StringIO()
    writer = csv.writer(output)
    
    # Write header row
    writer.writerow([
        'Title', 'Description', 'Category', 'Amount', 'Date Incurred', 
        'Payment Date', 'Payment Method', 'Reference Number', 
        'Vendor/Supplier', 'Paid Status'
    ])
    
    # Write data rows
    for expense in expenses:
        category = ExpenseCategory.query.get(expense.category_id)
        writer.writerow([
            expense.title,
            expense.description,
            category.name if category else '',
            f"${expense.amount:.2f}",
            expense.date_incurred.strftime('%Y-%m-%d'),
            expense.payment_date.strftime('%Y-%m-%d') if expense.payment_date else '',
            expense.payment_method,
            expense.reference_number,
            expense.vendor_name,
            'Paid' if expense.is_paid else 'Unpaid'
        ])
    
    # Create response
    output.seek(0)
    return Response(
        output,
        mimetype='text/csv',
        headers={'Content-Disposition': f'attachment;filename=expenses_{date.today().strftime("%Y%m%d")}.csv'}
    )

def export_profit_loss_csv(report_data, start_date, end_date):
    """Export profit and loss report to CSV"""
    # Placeholder - implement actual CSV export for profit and loss report
    pass

def export_expense_summary_csv(report_data, start_date, end_date):
    """Export expense summary report to CSV"""
    # Placeholder - implement actual CSV export for expense summary report
    pass

def export_revenue_summary_csv(report_data, start_date, end_date):
    """Export revenue summary report to CSV"""
    # Placeholder - implement actual CSV export for revenue summary report
    pass

def export_supplier_payments_csv(report_data, start_date, end_date):
    """Export supplier payments report to CSV"""
    # Placeholder - implement actual CSV export for supplier payments report
    pass

@finance.route('/suppliers')
@login_required

def list_suppliers():
    """List all suppliers with prepayment data - same as supplier costs"""
    # Get all prepayment lines with supplier info
    prepayment_query = db.session.query(
        SupplierPrepaymentLine,
        SupplierPayment,
        Supplier
    ).join(
        SupplierPayment, SupplierPrepaymentLine.supplier_payment_id == SupplierPayment.id
    ).join(
        Supplier, SupplierPayment.supplier_id == Supplier.id
    ).order_by(Supplier.name)
    
    prepayment_data = prepayment_query.all()
    
    # Group by supplier and calculate totals
    supplier_stats = {}
    for line, payment, supplier in prepayment_data:
        if supplier.id not in supplier_stats:
            supplier_stats[supplier.id] = {
                'supplier': supplier,
                'total_payments': 0,
                'active_services': 0,
                'prepayment_lines': []
            }
        
        supplier_stats[supplier.id]['total_payments'] += line.amount
        supplier_stats[supplier.id]['prepayment_lines'].append({
            'line': line,
            'payment': payment
        })
        
        # Count as active service if not cancelled
        if line.service_item and line.service_item.status != 'CANCELLED':
            supplier_stats[supplier.id]['active_services'] += 1
    
    # Convert to list and include suppliers with no prepayments
    all_suppliers = Supplier.query.order_by(Supplier.name).all()
    final_stats = []
    
    for supplier in all_suppliers:
        if supplier.id in supplier_stats:
            final_stats.append(supplier_stats[supplier.id])
        else:
            final_stats.append({
                'supplier': supplier,
                'total_payments': 0,
                'active_services': 0,
                'prepayment_lines': []
            })
    
    return render_template('finance/suppliers_simple.html', supplier_stats=final_stats)

@finance.route('/new-supplier', methods=['GET', 'POST'])
@login_required

def new_supplier():
    """Create a new supplier"""
    from app.forms.supplier import SupplierForm, SUPPLIER_TYPE_CHOICES
    from app.models.supplier import Supplier, SupplierService
    from app.models.customer import Customer
    from flask import request as _req
    
    form = SupplierForm()
    customers = Customer.query.order_by(Customer.first_name).all()
    form.linked_customer_id.choices = [(0, '-- None --')] + [
        (c.id, f"{c.name} ({c.customer_type})") for c in customers
    ]
    
    if form.validate_on_submit():
        try:
            selected_types = _req.form.getlist('supplier_types')
            supplier = Supplier(
                name=form.name.data,
                code=form.code.data,
                supplier_type=','.join(selected_types) if selected_types else None,
                contact_person=form.contact_person.data,
                email=form.email.data,
                phone=form.phone.data,
                website=form.website.data,
                address=form.address.data,
                city=form.city.data,
                country=form.country.data,
                payment_terms=form.payment_terms.data,
                default_currency=form.default_currency.data,
                bank_name=form.bank_name.data,
                bank_account=form.bank_account.data,
                tax_number=form.tax_number.data,
                notes=form.notes.data,
                linked_customer_id=form.linked_customer_id.data or None,
            )
            
            db.session.add(supplier)
            db.session.flush()
            
            # Create SupplierService records for each selected type
            default_rates = {
                'AIRLINE': 8.0, 'HOTEL': 15.0, 'TRANSPORT': 12.0, 'BUS': 12.0,
                'TRAIN': 10.0, 'VISA': 10.0, 'INSURANCE': 25.0,
                'SPORTS_TICKET': 10.0, 'TOUR_OPERATOR': 10.0,
                'CAR_RENTAL': 12.0, 'CRUISE': 10.0,
            }
            for stype in selected_types:
                db.session.add(SupplierService(
                    supplier_id=supplier.id,
                    service_type=stype,
                    service_name=f"{stype.replace('_', ' ').title()} Services",
                    commission_rate=default_rates.get(stype, 10.0)
                ))
            
            db.session.commit()
            flash(f'Supplier {supplier.name} created successfully!', 'success')
            return redirect(url_for('supplier.view_supplier', supplier_id=supplier.id))
            
        except Exception as e:
            db.session.rollback()
            flash(f'Error creating supplier: {str(e)}', 'error')
    
    return render_template('finance/new_supplier.html', form=form, is_new=True,
                           supplier_type_choices=SUPPLIER_TYPE_CHOICES,
                           selected_types=[])

@finance.route('/supplier-costs')
@login_required

def supplier_costs():
    """Supplier costs view - shows prepayment lines across all suppliers"""
    # Get filter parameters
    supplier_id = request.args.get('supplier_id')
    service_type = request.args.get('service_type')
    payment_status = request.args.get('payment_status')
    from_date = request.args.get('from_date')
    to_date = request.args.get('to_date')
    
    # Build query
    query = SupplierPrepaymentLine.query
    
    # Apply filters
    if supplier_id:
        # Find prepayment lines for supplier payments from this supplier
        from app.models.supplier import SupplierPayment
        supplier_payments = SupplierPayment.query.filter_by(supplier_id=int(supplier_id)).all()
        payment_ids = [payment.id for payment in supplier_payments]
        if payment_ids:
            query = query.filter(SupplierPrepaymentLine.supplier_payment_id.in_(payment_ids))
    if service_type:
        query = query.filter(SupplierPrepaymentLine.service_type == service_type)
    if payment_status:
        query = query.filter(SupplierPrepaymentLine.payment_status == payment_status)
    if from_date:
        try:
            from_date_obj = datetime.strptime(from_date, '%Y-%m-%d').date()
            query = query.filter(SupplierPrepaymentLine.created_at >= from_date_obj)
        except (ValueError, TypeError):
            flash('Invalid from date format', 'warning')
    if to_date:
        try:
            to_date_obj = datetime.strptime(to_date, '%Y-%m-%d').date()
            to_date_obj = datetime.combine(to_date_obj, datetime.max.time())
            query = query.filter(SupplierPrepaymentLine.created_at <= to_date_obj)
        except (ValueError, TypeError):
            flash('Invalid to date format', 'warning')
    
    # Order by date descending
    prepayment_lines = query.order_by(SupplierPrepaymentLine.created_at.desc()).all()
    
    # Calculate total amount
    total_amount = sum(line.amount for line in prepayment_lines)
    
    # Get all suppliers for the filter dropdown
    suppliers = Supplier.query.order_by(Supplier.name).all()
    
    return render_template(
        'finance/supplier_costs.html', 
        prepayment_lines=prepayment_lines,
        total_amount=total_amount,
        suppliers=suppliers
    )

@finance.route('/supplier/<int:supplier_id>')
@login_required

def supplier_details(supplier_id):
    """Show supplier details and payment history"""
    from app.models.supplier import Supplier, SupplierPrepaymentLine
    
    supplier = Supplier.query.get_or_404(supplier_id)
    
    # Get prepayment lines for this supplier
    # This is our new approach - show costs directly from prepayment lines
    prepayment_lines = SupplierPrepaymentLine.query.filter(
        SupplierPrepaymentLine.supplier_name == supplier.name
    ).options(
        db.joinedload(SupplierPrepaymentLine.service_item)
    ).order_by(
        SupplierPrepaymentLine.created_at.desc()
    ).all()
    
    # Also get legacy supplier payments for this supplier
    supplier_payments = SupplierPayment.query.filter_by(
        supplier_id=supplier_id
    ).options(
        db.joinedload(SupplierPayment.prepayment_lines)
    ).all()
    
    # Debug output
    print(f"Loaded {len(prepayment_lines)} supplier prepayment lines for supplier {supplier_id}", file=sys.stderr)
    for line in prepayment_lines:
        booking_ref = "Unknown"
        try:
            # Get booking reference from the booking relationship
            # Booking already imported at top of file
            booking = Booking.query.get(line.booking_id)
            if booking:
                booking_ref = booking.reference_number
        except Exception as e:
            print(f"Error getting booking: {str(e)}", file=sys.stderr)
            
        print(f"Prepayment line ID {line.id}: {line.service_type} for booking {booking_ref}", file=sys.stderr)
    
    # Calculate financial metrics
    total_paid = sum(payment.amount for payment in supplier_payments if payment.status == 'PAID')
    total_due = sum(line.amount for line in prepayment_lines if line.payment_status != 'PAID')
    total_confirmed = len(prepayment_lines)
    
    return render_template(
        'finance/supplier_details_new.html',
        supplier=supplier,
        prepayment_lines=prepayment_lines,
        supplier_payments=supplier_payments,
        total_paid=total_paid,
        total_due=total_due,
        total_confirmed=total_confirmed
    )