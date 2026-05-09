from app import db
from datetime import datetime
from app.models import STATUS_REQUEST, STATUS_BOOKED, STATUS_IN_PROGRESS, STATUS_CONFIRMED, STATUS_COMPLETED

# Payment status constants
PAYMENT_NONE = 'NONE'
PAYMENT_PARTIAL = 'PARTIAL'
PAYMENT_FULL = 'FULL'

class Booking(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    reference_number = db.Column(db.String(20), unique=True, nullable=False)
    user_id = db.Column(db.Integer, db.ForeignKey('user.id'), nullable=False)
    customer_id = db.Column(db.Integer, db.ForeignKey('customer.id'), nullable=True)  # Link to customer
    status = db.Column(db.String(20), default=STATUS_REQUEST)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    updated_at = db.Column(db.DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)
    total_amount = db.Column(db.Float, default=0.0)
    is_package_pricing = db.Column(db.Boolean, default=False)  # Flag for package pricing vs itemized
    
    # B2B fields
    booking_source = db.Column(db.String(20), default='Retail')  # Retail or B2B
    lead_guest_first_name = db.Column(db.String(100), nullable=True)
    lead_guest_last_name = db.Column(db.String(100), nullable=True)
    lead_guest_email = db.Column(db.String(120), nullable=True)
    lead_guest_phone = db.Column(db.String(20), nullable=True)
    billing_period_id = db.Column(db.Integer, db.ForeignKey('billing_period.id'), nullable=True)  # Links to billing period
    agency_invoice_id = db.Column(db.Integer, db.ForeignKey('agency_invoice.id'), nullable=True)  # Links to monthly agency invoice
    billing_agency_id = db.Column(db.Integer, db.ForeignKey('customer.id'), nullable=True)  # Agency that handles payment for this retail booking
    
    # Accounting date — defaults to created_at, can be overridden per booking
    # Drives customer statement filtering and B2B billing period assignment
    accounting_date = db.Column(db.Date, nullable=True)

    # Payment tracking
    deposit_amount = db.Column(db.Float, default=0.0)
    payment_status = db.Column(db.String(20), default=PAYMENT_NONE)
    invoice_number = db.Column(db.String(20), nullable=True)
    invoice_date = db.Column(db.DateTime, nullable=True)
    payment_date = db.Column(db.DateTime, nullable=True)
    
    # Relationships - both requester and customer are created via backrefs from User.bookings and Customer.bookings
    service_items = db.relationship('ServiceItem', backref='booking', lazy=True, cascade="all, delete-orphan")
    payments = db.relationship('Payment', backref='booking', lazy=True, cascade="all, delete-orphan")
    billing_agency = db.relationship('Customer', foreign_keys=[billing_agency_id], backref='agency_billed_bookings', lazy=True)
    
    def __repr__(self):
        return f'<Booking {self.reference_number}>'
    
    @property
    def effective_accounting_date(self):
        """Returns accounting_date if set, else falls back to created_at date."""
        if self.accounting_date:
            return self.accounting_date
        if self.created_at:
            return self.created_at.date()
        return None

    def calculate_total(self):
        """Calculate the total amount for this booking"""
        total = sum(item.amount for item in self.service_items if self.service_items)
        self.total_amount = total
        return total
    
    def can_complete(self):
        """Check if all service items are confirmed"""
        if not self.service_items:
            return False
        
        return all(item.status == STATUS_CONFIRMED for item in self.service_items if self.service_items)
    
    def update_payment_status(self):
        """Update payment status based on payments received, accounting for credit memos and refunds"""
        # Calculate payments (positive) and refunds (negative) separately
        payments_applied = sum(p.amount for p in self.payments if p.amount > 0) if self.payments else 0
        refunds_issued = sum(abs(p.amount) for p in self.payments if p.amount < 0) if self.payments else 0
        
        # Get credit/debit memo adjustments
        total_credits = self.get_total_credits()
        total_debits = self.get_total_debits()
        
        # Calculate the adjusted invoice total (after credit/debit memos)
        invoice_total = self.total_amount + total_debits - total_credits
        
        # Calculate net balance due: invoice_total - payments + refunds
        balance_due = invoice_total - payments_applied + refunds_issued
        
        if balance_due <= 0:
            self.payment_status = PAYMENT_FULL
            # If payment is complete and status is BOOKED, automatically move to IN_PROGRESS
            if self.status == STATUS_BOOKED:
                self.status = STATUS_IN_PROGRESS
        elif payments_applied > 0:
            self.payment_status = PAYMENT_PARTIAL
        else:
            self.payment_status = PAYMENT_NONE
        
        return self.payment_status
    
    def generate_invoice_number(self):
        """Generate a unique invoice number"""
        if not self.invoice_number:
            prefix = "INV"
            year = datetime.utcnow().strftime("%y")
            # Use the booking ID to ensure uniqueness
            self.invoice_number = f"{prefix}-{year}-{self.id:04d}"
            self.invoice_date = datetime.utcnow()
        return self.invoice_number
    
    # Credit memo generation moved to Invoice model - no need for duplicate tracking
    
    def get_total_credits(self):
        """Get total credit memo amount for this booking"""
        from app.models.invoice import Invoice
        credit_memos = Invoice.query.filter_by(booking_id=self.id, is_credit_memo=True).all()
        return sum(abs(memo.total_amount) for memo in credit_memos)
    
    def get_credit_memos(self):
        """Get all credit memos for this booking"""
        from app.models.invoice import Invoice
        return Invoice.query.filter_by(booking_id=self.id, is_credit_memo=True).all()
    
    def generate_credit_memo_number(self):
        """Generate a unique credit memo number"""
        from datetime import datetime
        year = datetime.now().year % 100  # Last two digits of year
        booking_id = str(self.id).zfill(4)  # Pad booking ID to 4 digits
        random_suffix = str(hash(f"{self.id}-{datetime.now().isoformat()}"))[-6:]
        return f"CM-{year}-{booking_id}-{random_suffix}"
    
    def generate_debit_memo_number(self):
        """Generate a unique debit memo number"""
        from datetime import datetime
        year = datetime.now().year % 100  # Last two digits of year
        booking_id = str(self.id).zfill(4)  # Pad booking ID to 4 digits
        random_suffix = str(hash(f"{self.id}-{datetime.now().isoformat()}"))[-6:]
        return f"DM-{year}-{booking_id}-{random_suffix}"
    
    def get_debit_memos(self):
        """Get all debit memos for this booking"""
        from app.models.invoice import Invoice
        return Invoice.query.filter_by(booking_id=self.id, is_debit_memo=True).all()
    
    def get_total_debits(self):
        """Get total debit memo amount for this booking"""
        from app.models.invoice import Invoice
        debit_memos = Invoice.query.filter_by(booking_id=self.id, is_debit_memo=True).all()
        return sum(memo.total_amount for memo in debit_memos)
    
    def get_total_cost(self):
        """Get total cost from all confirmed service items (what we pay suppliers)"""
        import json
        from app.models.service import ServiceConfirmation
        total_cost = 0
        for item in self.service_items:
            # First try ServiceConfirmation record
            if item.confirmation and item.confirmation.cost_amount:
                total_cost += item.confirmation.cost_amount
            # Fallback: check service_item.cost_price
            elif item.cost_price and item.cost_price > 0:
                total_cost += item.cost_price
            # Fallback: check document notes for cost_amount
            else:
                for doc in item.documents:
                    if doc.document_type == 'CONFIRMATION' and doc.notes:
                        try:
                            conf_data = json.loads(doc.notes) if isinstance(doc.notes, str) else doc.notes
                            if conf_data and conf_data.get('cost_amount'):
                                total_cost += float(conf_data.get('cost_amount', 0))
                                break  # Only count once per service item
                        except:
                            pass
        return total_cost
    
    def get_total_selling(self):
        """Get total selling amount (what we charge the customer)"""
        return self.total_amount
    
    def get_total_profit(self):
        """Get total profit (selling price - cost)"""
        return self.get_total_selling() - self.get_total_cost()
    
    def get_profit_margin_percentage(self):
        """Get profit margin as percentage of selling price"""
        selling = self.get_total_selling()
        if selling > 0:
            return (self.get_total_profit() / selling) * 100
        return 0
    
    def get_cost_breakdown(self):
        """Get detailed cost breakdown by service item"""
        breakdown = []
        for item in self.service_items:
            item_data = {
                'service_type': item.service_type,
                'selling_amount': item.amount,
                'cost_amount': 0,
                'profit': item.amount,
                'supplier_name': None,
                'has_confirmation': False
            }
            if item.confirmation:
                item_data['cost_amount'] = item.confirmation.cost_amount or 0
                item_data['profit'] = item.amount - (item.confirmation.cost_amount or 0)
                item_data['has_confirmation'] = True
                if item.confirmation.supplier_id:
                    from app.models.supplier import Supplier
                    supplier = Supplier.query.get(item.confirmation.supplier_id)
                    if supplier:
                        item_data['supplier_name'] = supplier.name
            breakdown.append(item_data)
        return breakdown
    
    @property
    def lead_guest_name(self):
        """Get full lead guest name for B2B bookings"""
        if self.lead_guest_first_name and self.lead_guest_last_name:
            return f"{self.lead_guest_first_name} {self.lead_guest_last_name}"
        elif self.lead_guest_first_name:
            return self.lead_guest_first_name
        return None
    
    @staticmethod
    def generate_b2b_reference_number():
        """Generate B2B booking reference in format B-MONTH-Serial (e.g., B-NOV-001)"""
        from datetime import datetime
        from sqlalchemy import func
        import re
        
        month = datetime.now().strftime('%b').upper()  # NOV, DEC, etc.
        prefix = f'B-{month}-'
        
        # Find the highest existing serial number for this month
        existing_refs = Booking.query.filter(
            Booking.reference_number.like(f'{prefix}%')
        ).with_entities(Booking.reference_number).all()
        
        max_serial = 0
        for ref_tuple in existing_refs:
            ref = ref_tuple[0]
            # Extract the serial number from the reference (e.g., B-NOV-025 -> 25)
            match = re.search(r'B-[A-Z]+-(\d+)$', ref)
            if match:
                serial_num = int(match.group(1))
                if serial_num > max_serial:
                    max_serial = serial_num
        
        # Use the next serial number
        next_serial = str(max_serial + 1).zfill(3)
        return f"{prefix}{next_serial}"


class Payment(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    booking_id = db.Column(db.Integer, db.ForeignKey('booking.id'), nullable=False)
    amount = db.Column(db.Float, nullable=False)
    payment_date = db.Column(db.DateTime, default=datetime.utcnow)
    payment_method = db.Column(db.String(50), nullable=False)
    transaction_id = db.Column(db.String(100), nullable=True)
    notes = db.Column(db.Text, nullable=True)
    
    def __repr__(self):
        return f'<Payment {self.id} for Booking {self.booking_id}>'