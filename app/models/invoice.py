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
    total_amount = db.Column(db.Float, default=0.0)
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
        month = datetime.now().strftime('%b').upper()  # NOV, DEC, etc.
        
        # Get the count of agency invoices this month
        count = AgencyInvoice.query.filter(
            AgencyInvoice.invoice_number.like(f'B-{month}-%')
        ).count()
        
        serial = str(count + 1).zfill(3)  # 001, 002, etc.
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
    
    # Relationships
    agency_invoice = db.relationship('AgencyInvoice', backref='payments', foreign_keys=[agency_invoice_id])
    
    def __repr__(self):
        return f'<AgencyInvoicePayment {self.id} - ${self.amount} for Invoice {self.agency_invoice_id}>'