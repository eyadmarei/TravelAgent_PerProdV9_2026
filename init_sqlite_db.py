#!/usr/bin/env python3
"""Initialize SQLite database with proper schema"""

import os
# Force SQLite before any imports
os.environ['DATABASE_URL'] = 'sqlite:///app.db'

from app import create_app

app = create_app()

with app.app_context():
    from app import db
    
    # Drop all tables and recreate
    db.drop_all()
    db.create_all()
    
    print("✅ SQLite database initialized successfully!")
    print("Database file: app.db")

if __name__ == '__main__':
    pass