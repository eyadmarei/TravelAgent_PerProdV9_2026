#!/usr/bin/env python3
"""Simple database rebuild"""

import os
from werkzeug.security import generate_password_hash
from datetime import datetime, date

# Force SQLite before any imports
os.environ['DATABASE_URL'] = 'sqlite:///app.db'

from app import create_app

app = create_app()

with app.app_context():
    from app import db
    from app.models.user import User
    from app.models.customer import Customer
    from app.models.booking import Booking
    from models import STATUS_REQUEST, STATUS_BOOKED, SERVICE_HOTEL
    
    # Create test user
    existing_user = User.query.filter_by(username='admin').first()
    if not existing_user:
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
        print("✅ Test user created")
    else:
        test_user = existing_user
        print("✅ Test user exists")
    
    # Create test customer
    existing_customer = Customer.query.filter_by(email='john@example.com').first()
    if not existing_customer:
        test_customer = Customer(
            full_name='John Smith',
            email='john@example.com',
            phone='+1234567890'
        )
        db.session.add(test_customer)
        db.session.commit()
        print("✅ Test customer created")
    else:
        test_customer = existing_customer
        print("✅ Test customer exists")
    
    # Create test booking
    existing_booking = Booking.query.filter_by(reference_number='BK001').first()
    if not existing_booking:
        test_booking = Booking(
            customer_id=test_customer.id,
            reference_number='BK001',
            status=STATUS_BOOKED,
            total_amount=1000.0,
            user_id=test_user.id
        )
        db.session.add(test_booking)
        db.session.commit()
        print(f"✅ Test booking created: ID {test_booking.id}")
    else:
        test_booking = existing_booking
        print(f"✅ Test booking exists: ID {test_booking.id}")
    
    print(f"\n📝 Access URL: /booking/{test_booking.id}")
    print(f"📝 Login: admin / admin123")

if __name__ == '__main__':
    pass