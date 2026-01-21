from app import db
from datetime import datetime


class B2BCreditMemo(db.Model):
    """Credit memo for cancelled B2B agency services"""
    __tablename__ = 'b2b_credit_memos'
    
    id = db.Column(db.Integer, primary_key=True)
    credit_memo_number = db.Column(db.String(50), unique=True, nullable=False)
    agency_invoice_id = db.Column(db.Integer, db.ForeignKey('agency_invoice.id'), nullable=False)
    service_item_id = db.Column(db.Integer, db.ForeignKey('service_item.id'), nullable=False)
    booking_id = db.Column(db.Integer, db.ForeignKey('booking.id'), nullable=False)
    
    original_amount = db.Column(db.Numeric(10, 2), default=0)
    credit_amount = db.Column(db.Numeric(10, 2), default=0)
    cancellation_fee = db.Column(db.Numeric(10, 2), default=0)
    supplier_fee = db.Column(db.Numeric(10, 2), default=0)
    
    reason = db.Column(db.Text)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    
    # Relationships
    agency_invoice = db.relationship('AgencyInvoice', backref='credit_memos')
    service_item = db.relationship('ServiceItem', backref='b2b_credit_memo')
    booking = db.relationship('Booking', backref='b2b_credit_memos')
    
    def __repr__(self):
        return f'<B2BCreditMemo {self.credit_memo_number}>'
