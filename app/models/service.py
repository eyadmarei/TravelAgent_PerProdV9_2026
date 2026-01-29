from datetime import datetime
from app import db

# Constants for service item status
STATUS_REQUEST = 'REQUEST'
STATUS_BOOKED = 'BOOKED'
STATUS_IN_PROGRESS = 'IN_PROGRESS'
STATUS_CONFIRMED = 'CONFIRMED'  # New standard term
STATUS_COMPLETED = 'COMPLETED'  # Consider deprecating in favor of STATUS_CONFIRMED

# Service types
SERVICE_FLIGHT = 'FLIGHT'
SERVICE_HOTEL = 'HOTEL'
SERVICE_TRANSPORT = 'TRANSPORT'
SERVICE_VISA = 'VISA'
SERVICE_INSURANCE = 'INSURANCE'
SERVICE_SPORTS_TICKET = 'SPORTS_TICKET'
SERVICE_BUS = 'BUS'
SERVICE_TRAIN = 'TRAIN'
SERVICE_CAR_RENTAL = 'CAR_RENTAL'
SERVICE_CRUISE = 'CRUISE'
SERVICE_TOUR = 'TOUR'
SERVICE_OTHER = 'OTHER'

# All available service types
ALL_SERVICE_TYPES = [
    SERVICE_FLIGHT, SERVICE_HOTEL, SERVICE_TRANSPORT, SERVICE_BUS, SERVICE_TRAIN,
    SERVICE_CAR_RENTAL, SERVICE_CRUISE, SERVICE_TOUR, SERVICE_VISA,
    SERVICE_INSURANCE, SERVICE_SPORTS_TICKET, SERVICE_OTHER
]

class ServiceItem(db.Model):
    """Service items for bookings"""
    id = db.Column(db.Integer, primary_key=True)
    booking_id = db.Column(db.Integer, db.ForeignKey('booking.id'), nullable=False)
    service_type = db.Column(db.String(50), nullable=False)
    start_date = db.Column(db.Date, nullable=True)
    end_date = db.Column(db.Date, nullable=True)
    description = db.Column(db.String(200))
    amount = db.Column(db.Float, default=0.0)
    status = db.Column(db.String(20), default=STATUS_REQUEST)
    agent_id = db.Column(db.Integer, db.ForeignKey('agent.id'), nullable=True)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    updated_at = db.Column(db.DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)
    
    # Invoice related fields
    invoice_number = db.Column(db.String(20), nullable=True)
    invoice_date = db.Column(db.DateTime, nullable=True)
    is_invoiced = db.Column(db.Boolean, default=False)
    is_cancelled = db.Column(db.Boolean, default=False)
    credit_memo_number = db.Column(db.String(20), nullable=True)
    
    # Cancellation tracking fields
    cancellation_date = db.Column(db.DateTime, nullable=True)
    cancellation_reason = db.Column(db.Text, nullable=True)
    original_selling_amount = db.Column(db.Float, nullable=True)  # Original price before cancellation
    original_cost_amount = db.Column(db.Float, nullable=True)  # Original cost before cancellation
    supplier_cancellation_fee = db.Column(db.Float, nullable=True)  # What supplier charges for cancellation
    customer_cancellation_fee = db.Column(db.Float, nullable=True)  # What we charge customer for cancellation
    refund_amount = db.Column(db.Float, nullable=True)  # Amount refunded to customer
    cost_price = db.Column(db.Float, nullable=True)  # Current cost price for profit calculation
    
    # Documents/confirmations for this service item
    documents = db.relationship('Document', backref='service_item', lazy=True, cascade="all, delete-orphan")
    
    def __repr__(self):
        return f'<ServiceItem {self.service_type} for Booking {self.booking_id}>'
    
    def get_confirmation_data(self):
        """Get confirmation data from the associated document"""
        import json
        for doc in self.documents:
            if doc.notes:
                try:
                    return json.loads(doc.notes)
                except:
                    pass
        return None

class Document(db.Model):
    """Document attachments for service items"""
    id = db.Column(db.Integer, primary_key=True)
    service_item_id = db.Column(db.Integer, db.ForeignKey('service_item.id'), nullable=False)
    document_type = db.Column(db.String(50), nullable=False)  # e.g., ticket, confirmation, visa
    file_path = db.Column(db.String(255))
    document_number = db.Column(db.String(100))  # e.g., ticket number, confirmation code
    upload_date = db.Column(db.DateTime, default=datetime.utcnow)
    notes = db.Column(db.Text)
    
    def __repr__(self):
        return f'<Document {self.document_type} for ServiceItem {self.service_item_id}>'

class ServiceConfirmation(db.Model):
    """Confirmation records for service bookings with supplier details and costs"""
    id = db.Column(db.Integer, primary_key=True)
    service_item_id = db.Column(db.Integer, db.ForeignKey('service_item.id'), nullable=False)
    supplier_id = db.Column(db.Integer, db.ForeignKey('supplier.id'), nullable=False)
    confirmation_reference = db.Column(db.String(100), nullable=False)  # Supplier booking reference
    
    # Cost information (what we pay to the supplier)
    cost_amount = db.Column(db.Float, nullable=False)
    cost_currency = db.Column(db.String(3), default='USD')
    payment_due_date = db.Column(db.Date)
    is_paid = db.Column(db.Boolean, default=False)
    payment_date = db.Column(db.Date)
    
    # Internal information
    selling_amount = db.Column(db.Float, nullable=True)  # Service item amount (what we charge the customer)
    selling_currency = db.Column(db.String(3), default='USD')
    confirmation_date = db.Column(db.DateTime, default=datetime.utcnow)
    notes = db.Column(db.Text)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    updated_at = db.Column(db.DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)
    
    # Relationship to service item
    service_item = db.relationship('ServiceItem', backref=db.backref('confirmation', uselist=False), lazy='joined')
    
    def __repr__(self):
        return f'<ServiceConfirmation {self.confirmation_reference} for service #{self.service_item_id}>'
    
    @property
    def margin(self):
        """Calculate margin between selling price and cost"""
        if self.cost_amount and self.cost_amount > 0 and self.selling_amount:
            return self.selling_amount - self.cost_amount
        return 0
    
    @property
    def margin_percentage(self):
        """Calculate margin as percentage of cost"""
        if self.cost_amount and self.cost_amount > 0 and self.selling_amount:
            return ((self.selling_amount - self.cost_amount) / self.cost_amount) * 100
        return 0
    
    @property
    def payment_status_text(self):
        """Return human-readable payment status"""
        if self.is_paid:
            return f"Paid on {self.payment_date.strftime('%d %b %Y')}"
        elif self.payment_due_date:
            days_to_due = (self.payment_due_date - datetime.utcnow().date()).days
            if days_to_due < 0:
                return f"Overdue by {abs(days_to_due)} days"
            elif days_to_due == 0:
                return "Due today"
            else:
                return f"Due in {days_to_due} days"
        else:
            return "Not paid"