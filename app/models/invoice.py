from app import db
from datetime import datetime

class Invoice(db.Model):
    """Invoice model to store regular invoices, credit memos, and debit memos"""
    id = db.Column(db.Integer, primary_key=True)
    booking_id = db.Column(db.Integer, db.ForeignKey('booking.id'), nullable=False)
    invoice_number = db.Column(db.String(30), unique=True, nullable=False)
    invoice_date = db.Column(db.DateTime, default=datetime.utcnow)
    total_amount = db.Column(db.Float, nullable=False)
    notes = db.Column(db.Text, nullable=True)
    is_credit_memo = db.Column(db.Boolean, default=False)
    is_debit_memo = db.Column(db.Boolean, default=False)
    referenced_invoice = db.Column(db.String(30), nullable=True)
    
    # Relationships
    booking = db.relationship('Booking', backref='invoices', foreign_keys=[booking_id])
    
    def __repr__(self):
        if self.is_credit_memo:
            return f'<Credit Memo {self.invoice_number}>'
        elif self.is_debit_memo:
            return f'<Debit Memo {self.invoice_number}>'
        else:
            return f'<Invoice {self.invoice_number}>'


class AgencyInvoice(db.Model):
    """Monthly consolidated invoice for B2B agencies"""
    __tablename__ = 'agency_invoice'
    
    id = db.Column(db.Integer, primary_key=True)
    invoice_number = db.Column(db.String(30), unique=True, nullable=False)  # B-MONTH-Serial format
    agency_id = db.Column(db.Integer, db.ForeignKey('customer.id'), nullable=False)  # Links to Customer with type=Agency
    billing_period_id = db.Column(db.Integer, db.ForeignKey('billing_period.id'), nullable=True)  # Link to billing period
    invoice_date = db.Column(db.DateTime, default=datetime.utcnow)
    period_start = db.Column(db.Date, nullable=False)
    period_end = db.Column(db.Date, nullable=False)
    total_amount = db.Column(db.Float, default=0.0)  # Current period charges only
    opening_balance = db.Column(db.Float, default=0.0)  # Previous balance brought forward (debits - credits)
    payment_status = db.Column(db.String(20), default='UNPAID')  # UNPAID, PARTIAL, PAID
    notes = db.Column(db.Text, nullable=True)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    
    # Relationships
    agency = db.relationship('Customer', backref='agency_invoices', foreign_keys=[agency_id])
    billing_period = db.relationship('BillingPeriod', backref='invoices', foreign_keys=[billing_period_id])
    
    def __repr__(self):
        return f'<AgencyInvoice {self.invoice_number} for Agency {self.agency_id}>'
    
    @staticmethod
    def generate_invoice_number():
        """Generate agency invoice reference in format B-MONTH-Serial (e.g., B-NOV-001)"""
        import re
        month = datetime.now().strftime('%b').upper()  # NOV, DEC, etc.
        
        # Find the highest serial number for this month (not count, to handle deletions)
        existing_invoices = AgencyInvoice.query.filter(
            AgencyInvoice.invoice_number.like(f'B-{month}-%')
        ).all()
        
        max_serial = 0
        for inv in existing_invoices:
            # Extract serial number from invoice_number (e.g., B-DEC-011 -> 11)
            match = re.search(r'B-[A-Z]+-(\d+)$', inv.invoice_number)
            if match:
                serial_num = int(match.group(1))
                if serial_num > max_serial:
                    max_serial = serial_num
        
        serial = str(max_serial + 1).zfill(3)  # 001, 002, etc.
        return f"B-{month}-{serial}"
    
    def get_bookings(self):
        """Get all bookings included in this agency invoice"""
        from app.models.booking import Booking
        return Booking.query.filter_by(agency_invoice_id=self.id).all()
    
    def calculate_total(self):
        """Calculate total from all linked bookings"""
        bookings = self.get_bookings()
        self.total_amount = sum(booking.total_amount for booking in bookings)
        return self.total_amount
    
    def get_total_paid(self):
        """Calculate total amount paid from all payment records"""
        payments = AgencyInvoicePayment.query.filter_by(agency_invoice_id=self.id).all()
        return sum(payment.amount for payment in payments)
    
    def get_outstanding_balance(self):
        """Calculate outstanding balance"""
        return self.total_amount - self.get_total_paid()
    
    def update_payment_status(self):
        """Update payment status based on total payments"""
        total_paid = self.get_total_paid()
        
        if total_paid <= 0:
            self.payment_status = 'UNPAID'
        elif total_paid >= self.total_amount:
            self.payment_status = 'PAID'
        else:
            self.payment_status = 'PARTIAL'
        
        return self.payment_status


class AgencyInvoicePayment(db.Model):
    """Payment records for agency invoices"""
    __tablename__ = 'agency_invoice_payment'
    
    id = db.Column(db.Integer, primary_key=True)
    agency_invoice_id = db.Column(db.Integer, db.ForeignKey('agency_invoice.id'), nullable=False)
    amount = db.Column(db.Float, nullable=False)
    payment_date = db.Column(db.Date, nullable=False)
    payment_method = db.Column(db.String(50), nullable=False)
    notes = db.Column(db.Text, nullable=True)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    created_by_id = db.Column(db.Integer, db.ForeignKey('user.id'), nullable=True)
    prepayment_id = db.Column(db.Integer, db.ForeignKey('agency_prepayment.id'), nullable=True)
    
    # Relationships
    agency_invoice = db.relationship('AgencyInvoice', backref='payments', foreign_keys=[agency_invoice_id])
    prepayment = db.relationship('AgencyPrepayment', backref='allocations', foreign_keys=[prepayment_id])
    
    def __repr__(self):
        return f'<AgencyInvoicePayment {self.id} - ${self.amount} for Invoice {self.agency_invoice_id}>'


class AgencyPrepayment(db.Model):
    """Prepayments/credits received from agencies before invoices are created, or surplus from overpayments"""
    __tablename__ = 'agency_prepayment'
    
    id = db.Column(db.Integer, primary_key=True)
    agency_id = db.Column(db.Integer, db.ForeignKey('customer.id'), nullable=False)
    amount = db.Column(db.Float, nullable=False)
    payment_date = db.Column(db.Date, nullable=False)
    payment_method = db.Column(db.String(50), nullable=False)
    reference_number = db.Column(db.String(50), nullable=True)
    notes = db.Column(db.Text, nullable=True)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    created_by_id = db.Column(db.Integer, db.ForeignKey('user.id'), nullable=True)
    source_payment_id = db.Column(db.Integer, db.ForeignKey('agency_invoice_payment.id'), nullable=True)
    source_invoice_id = db.Column(db.Integer, db.ForeignKey('agency_invoice.id'), nullable=True)
    
    # Relationships
    agency = db.relationship('Customer', backref='prepayments', foreign_keys=[agency_id])
    source_payment = db.relationship('AgencyInvoicePayment', backref='surplus_credits', foreign_keys=[source_payment_id])
    source_invoice = db.relationship('AgencyInvoice', backref='surplus_credits', foreign_keys=[source_invoice_id])
    
    def __repr__(self):
        return f'<AgencyPrepayment {self.id} - ${self.amount} for Agency {self.agency_id}>'
    
    @staticmethod
    def generate_reference_number():
        """Generate prepayment reference in format PP-MONTH-Serial (e.g., PP-DEC-001)"""
        import re
        month = datetime.now().strftime('%b').upper()
        prefix = f'PP-{month}-'
        
        existing_refs = AgencyPrepayment.query.filter(
            AgencyPrepayment.reference_number.like(f'{prefix}%')
        ).with_entities(AgencyPrepayment.reference_number).all()
        
        max_serial = 0
        for ref_tuple in existing_refs:
            ref = ref_tuple[0]
            if ref:
                match = re.search(r'PP-[A-Z]+-(\d+)$', ref)
                if match:
                    serial_num = int(match.group(1))
                    if serial_num > max_serial:
                        max_serial = serial_num
        
        next_serial = str(max_serial + 1).zfill(3)
        return f"{prefix}{next_serial}"
    
    def get_allocated_amount(self):
        """Get total amount allocated to invoices"""
        return sum(allocation.amount for allocation in self.allocations) if self.allocations else 0
    
    def get_available_balance(self):
        """Get remaining unallocated balance"""
        return self.amount - self.get_allocated_amount()
    
    def is_fully_allocated(self):
        """Check if prepayment is fully allocated"""
        return self.get_available_balance() <= 0
    
    @staticmethod
    def get_agency_credit_balance(agency_id):
        """Get total available credit balance for an agency"""
        prepayments = AgencyPrepayment.query.filter_by(agency_id=agency_id).all()
        return sum(p.get_available_balance() for p in prepayments)
    
    @staticmethod
    def get_agency_prepayments_with_balance(agency_id):
        """Get all prepayments with available balance for an agency"""
        prepayments = AgencyPrepayment.query.filter_by(agency_id=agency_id).all()
        return [p for p in prepayments if p.get_available_balance() > 0]


class AgencyDebit(db.Model):
    """Outstanding debits/balances owed by agencies from previous periods"""
    __tablename__ = 'agency_debit'
    
    id = db.Column(db.Integer, primary_key=True)
    agency_id = db.Column(db.Integer, db.ForeignKey('customer.id'), nullable=False)
    amount = db.Column(db.Float, nullable=False)
    debit_date = db.Column(db.Date, nullable=False)
    reference_number = db.Column(db.String(50), nullable=True)
    description = db.Column(db.String(200), nullable=True)  # e.g., "Opening Balance - Oct 2025"
    notes = db.Column(db.Text, nullable=True)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    created_by_id = db.Column(db.Integer, db.ForeignKey('user.id'), nullable=True)
    
    # Relationships
    agency = db.relationship('Customer', backref='debits', foreign_keys=[agency_id])
    
    def __repr__(self):
        return f'<AgencyDebit {self.id} - ${self.amount} for Agency {self.agency_id}>'
    
    @staticmethod
    def generate_reference_number():
        """Generate debit reference in format DB-MONTH-Serial (e.g., DB-DEC-001)"""
        import re
        month = datetime.now().strftime('%b').upper()
        prefix = f'DB-{month}-'
        
        existing_refs = AgencyDebit.query.filter(
            AgencyDebit.reference_number.like(f'{prefix}%')
        ).with_entities(AgencyDebit.reference_number).all()
        
        max_serial = 0
        for ref_tuple in existing_refs:
            ref = ref_tuple[0]
            if ref:
                match = re.search(r'DB-[A-Z]+-(\d+)$', ref)
                if match:
                    serial_num = int(match.group(1))
                    if serial_num > max_serial:
                        max_serial = serial_num
        
        next_serial = str(max_serial + 1).zfill(3)
        return f"{prefix}{next_serial}"
    
    def get_paid_amount(self):
        """Get total amount paid toward this debit"""
        return sum(payment.amount for payment in self.payments) if self.payments else 0
    
    def get_outstanding_balance(self):
        """Get remaining unpaid balance"""
        return self.amount - self.get_paid_amount()
    
    def is_fully_paid(self):
        """Check if debit is fully paid"""
        return self.get_outstanding_balance() <= 0
    
    @staticmethod
    def get_agency_debit_balance(agency_id):
        """Get total outstanding debit balance for an agency"""
        debits = AgencyDebit.query.filter_by(agency_id=agency_id).all()
        return sum(d.get_outstanding_balance() for d in debits)
    
    @staticmethod
    def get_agency_debits_with_balance(agency_id):
        """Get all debits with outstanding balance for an agency"""
        debits = AgencyDebit.query.filter_by(agency_id=agency_id).all()
        return [d for d in debits if d.get_outstanding_balance() > 0]


class AgencyDebitPayment(db.Model):
    """Payment records for agency debits"""
    __tablename__ = 'agency_debit_payment'
    
    id = db.Column(db.Integer, primary_key=True)
    agency_debit_id = db.Column(db.Integer, db.ForeignKey('agency_debit.id'), nullable=False)
    amount = db.Column(db.Float, nullable=False)
    payment_date = db.Column(db.Date, nullable=False)
    payment_method = db.Column(db.String(50), nullable=False)
    notes = db.Column(db.Text, nullable=True)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    created_by_id = db.Column(db.Integer, db.ForeignKey('user.id'), nullable=True)
    
    # Relationships
    agency_debit = db.relationship('AgencyDebit', backref='payments', foreign_keys=[agency_debit_id])
    
    def __repr__(self):
        return f'<AgencyDebitPayment {self.id} - ${self.amount} for Debit {self.agency_debit_id}>'


class PaymentReceipt(db.Model):
    """Payment receipts issued when agencies pay invoices"""
    __tablename__ = 'payment_receipt'
    
    id = db.Column(db.Integer, primary_key=True)
    receipt_number = db.Column(db.String(30), unique=True, nullable=False)
    payment_id = db.Column(db.Integer, db.ForeignKey('agency_invoice_payment.id'), nullable=False, unique=True)
    agency_id = db.Column(db.Integer, db.ForeignKey('customer.id'), nullable=False)
    invoice_id = db.Column(db.Integer, db.ForeignKey('agency_invoice.id'), nullable=False)
    
    amount_received = db.Column(db.Float, nullable=False)
    payment_date = db.Column(db.Date, nullable=False)
    payment_method = db.Column(db.String(50), nullable=False)
    
    balance_before = db.Column(db.Float, nullable=False)
    balance_after = db.Column(db.Float, nullable=False)
    
    issued_at = db.Column(db.DateTime, default=datetime.utcnow)
    issued_by_id = db.Column(db.Integer, db.ForeignKey('user.id'), nullable=True)
    notes = db.Column(db.Text, nullable=True)
    
    # Relationships - one-to-one with payment (uselist=False)
    payment = db.relationship('AgencyInvoicePayment', backref=db.backref('receipt', uselist=False), foreign_keys=[payment_id])
    agency = db.relationship('Customer', backref='payment_receipts', foreign_keys=[agency_id])
    invoice = db.relationship('AgencyInvoice', backref='receipts', foreign_keys=[invoice_id])
    
    def __repr__(self):
        return f'<PaymentReceipt {self.receipt_number} - ${self.amount_received}>'
    
    @staticmethod
    def generate_receipt_number():
        """Generate receipt number in format REC-MONTH-Serial (e.g., REC-JAN-001)"""
        import re
        month = datetime.now().strftime('%b').upper()
        prefix = f'REC-{month}-'
        
        existing_receipts = PaymentReceipt.query.filter(
            PaymentReceipt.receipt_number.like(f'{prefix}%')
        ).all()
        
        max_serial = 0
        for receipt in existing_receipts:
            match = re.search(r'REC-[A-Z]+-(\d+)$', receipt.receipt_number)
            if match:
                serial_num = int(match.group(1))
                if serial_num > max_serial:
                    max_serial = serial_num
        
        serial = str(max_serial + 1).zfill(3)
        return f"{prefix}{serial}"
    
    @staticmethod
    def create_for_payment(payment, balance_before, issued_by_id=None):
        """Create a receipt for an agency invoice payment
        
        Args:
            payment: The AgencyInvoicePayment object
            balance_before: The outstanding balance BEFORE this payment was applied (must be computed before adding payment)
            issued_by_id: User ID of person issuing the receipt
        """
        invoice = payment.agency_invoice
        agency = invoice.agency
        
        balance_after = max(0, balance_before - payment.amount)
        
        receipt = PaymentReceipt(
            receipt_number=PaymentReceipt.generate_receipt_number(),
            payment_id=payment.id,
            agency_id=agency.id,
            invoice_id=invoice.id,
            amount_received=payment.amount,
            payment_date=payment.payment_date,
            payment_method=payment.payment_method,
            balance_before=balance_before,
            balance_after=balance_after,
            issued_by_id=issued_by_id,
            notes=payment.notes
        )
        
        return receipt