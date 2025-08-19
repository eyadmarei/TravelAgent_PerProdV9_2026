#!/usr/bin/env python3
"""Rebuild SQLite database with all tables"""

import os
from werkzeug.security import generate_password_hash
from datetime import datetime, date

# Force SQLite before any imports
os.environ['DATABASE_URL'] = 'sqlite:///app.db'

from app import create_app

app = create_app()

with app.app_context():
    from app import db
    from app.models.user import User, Agent
    from app.models.customer import Customer
    from app.models.booking import Booking, Payment
    from app.models.service import ServiceItem, Document
    from app.models.supplier import Supplier, SupplierService, SupplierPayment, SupplierPrepaymentLine
    from app.models.invoice import Invoice
    from app.models.finance import Expense, ExpenseCategory
    from app.models.oauth import OAuthUser
    from models import STATUS_REQUEST, STATUS_BOOKED, SERVICE_HOTEL
    
    # Drop and recreate all tables
    db.drop_all()
    db.create_all()
    
    # Create test user
    test_user = User(
        username='admin',
        email='admin@travel.com',
        password_hash=generate_password_hash('admin123'),
        first_name='Admin',
        last_name='User',
        role='admin',
        active=True
    )
    db.session.add(test_user)
    db.session.commit()
    
    # Create test customer
    test_customer = Customer(
        full_name='John Smith',
        email='john@example.com',
        phone='+1234567890'
    )
    db.session.add(test_customer)
    db.session.commit()
    
    # Create test booking with hotel service
    test_booking = Booking(
        customer_id=test_customer.id,
        reference_number='BK001',
        status=STATUS_BOOKED,
        total_amount=1000.0,
        user_id=test_user.id
    )
    db.session.add(test_booking)
    db.session.commit()
    
    # Create hotel service item
    hotel_service = ServiceItem(
        booking_id=test_booking.id,
        service_type=SERVICE_HOTEL,
        start_date=date.today(),
        end_date=date.today(),
        description='Hotel Accommodation - Test',
        amount=500.0,
        status=STATUS_REQUEST
    )
    db.session.add(hotel_service)
    db.session.commit()
    
    print("✅ Database rebuilt successfully with all tables!")
    print(f"✅ Test user created: admin / admin123")
    print(f"✅ Test booking created: ID {test_booking.id}")
    print(f"✅ Hotel service created: ID {hotel_service.id}")
    print(f"📝 Hotel room table URL: /booking/confirm_service/{hotel_service.id}")

if __name__ == '__main__':
    pass