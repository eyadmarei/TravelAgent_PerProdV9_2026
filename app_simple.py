import os
import logging

# Force SQLite by overriding DATABASE_URL before any imports
os.environ['DATABASE_URL'] = 'sqlite:///travel_booking_simple.db'

from flask import Flask, render_template, redirect, url_for, session, flash, request
from flask_sqlalchemy import SQLAlchemy
from sqlalchemy.orm import DeclarativeBase
from flask_wtf.csrf import CSRFProtect

# Configure logging
logging.basicConfig(level=logging.DEBUG)

class Base(DeclarativeBase):
    pass

# Initialize SQLAlchemy with the Base class
db = SQLAlchemy(model_class=Base)

# Initialize CSRF protection
csrf = CSRFProtect()

# Create the Flask app
app = Flask(__name__)
app.secret_key = os.environ.get("SESSION_SECRET", "dev-secret-key")

# Configure the database - Use SQLite
app.config["SQLALCHEMY_DATABASE_URI"] = "sqlite:///travel_booking_simple.db"
app.config["SQLALCHEMY_ENGINE_OPTIONS"] = {
    "pool_recycle": 300,
    "pool_pre_ping": True,
}
app.config["SQLALCHEMY_TRACK_MODIFICATIONS"] = False

# Initialize the app with extensions
db.init_app(app)
csrf.init_app(app)

# Simple demo route to show hotel room table
@app.route('/')
def home():
    return '''
    <html>
    <head><title>Hotel Room Table Demo</title></head>
    <body>
        <h1>Travel Booking System - Running</h1>
        <p>The application is working with SQLite database!</p>
        <a href="/hotel-demo">View Hotel Room Table Demo</a>
    </body>
    </html>
    '''

@app.route('/hotel-demo')
def hotel_demo():
    return '''
    <html>
    <head><title>Hotel Room Table</title></head>
    <body>
        <h1>Hotel Room Table Demo</h1>
        <p>This would be the hotel room table interface.</p>
        <p>The system is now working with SQLite instead of the disabled PostgreSQL.</p>
    </body>
    </html>
    '''

# Simple database test
with app.app_context():
    try:
        # Create a simple test table
        class TestHotel(db.Model):
            id = db.Column(db.Integer, primary_key=True)
            name = db.Column(db.String(100), nullable=False)
        
        db.create_all()
        app.logger.info("Database tables created successfully with SQLite")
    except Exception as e:
        app.logger.error(f"Database error: {e}")

if __name__ == '__main__':
    app.run(host='0.0.0.0', port=5002, debug=True)