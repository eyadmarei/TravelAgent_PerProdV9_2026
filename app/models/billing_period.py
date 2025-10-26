from datetime import datetime
from app import db

class BillingPeriod(db.Model):
    """Billing periods for B2B agency invoicing"""
    __tablename__ = 'billing_period'
    
    id = db.Column(db.Integer, primary_key=True)
    month = db.Column(db.Integer, nullable=False)  # 1-12
    year = db.Column(db.Integer, nullable=False)
    status = db.Column(db.String(20), default='OPEN')  # OPEN or CLOSED
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    closed_at = db.Column(db.DateTime, nullable=True)
    
    # Relationships
    bookings = db.relationship('Booking', backref='billing_period', lazy=True)
    
    # Unique constraint on month-year combination
    __table_args__ = (
        db.UniqueConstraint('month', 'year', name='unique_month_year'),
    )
    
    def __repr__(self):
        return f'<BillingPeriod {self.year}-{self.month:02d} ({self.status})>'
    
    @property
    def period_name(self):
        """Returns formatted period name like 'November 2025'"""
        from calendar import month_name
        return f"{month_name[self.month]} {self.year}"
    
    @property
    def period_code(self):
        """Returns period code like 'NOV-2025'"""
        from calendar import month_abbr
        return f"{month_abbr[self.month].upper()}-{self.year}"
    
    @staticmethod
    def get_or_create_current():
        """Get or create the current month's billing period"""
        now = datetime.utcnow()
        period = BillingPeriod.query.filter_by(
            month=now.month,
            year=now.year
        ).first()
        
        if not period:
            period = BillingPeriod(
                month=now.month,
                year=now.year,
                status='OPEN'
            )
            db.session.add(period)
            db.session.commit()
        
        return period
    
    @staticmethod
    def get_open_periods():
        """Get all open billing periods"""
        return BillingPeriod.query.filter_by(status='OPEN').order_by(
            BillingPeriod.year.desc(),
            BillingPeriod.month.desc()
        ).all()
