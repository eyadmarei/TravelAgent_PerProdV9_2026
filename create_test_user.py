#!/usr/bin/env python3
"""Create a test user account"""

import os
from werkzeug.security import generate_password_hash

# Force SQLite before any imports
os.environ['DATABASE_URL'] = 'sqlite:///app.db'

from app import create_app

app = create_app()

with app.app_context():
    from app import db
    from app.models.user import User
    
    # Check if user already exists
    existing_user = User.query.filter_by(username='admin').first()
    if existing_user:
        print("✅ Test user 'admin' already exists")
    else:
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
        
        print("✅ Test user created successfully!")
    
    print("\n📝 Login Credentials:")
    print("Username: admin")
    print("Password: admin123")
    print("URL: http://0.0.0.0:5000/auth/login")

if __name__ == '__main__':
    pass