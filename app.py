import os
import logging

# Force SQLite by overriding DATABASE_URL before any Flask imports
os.environ['DATABASE_URL'] = 'sqlite:///travel_booking.db'

from flask import Flask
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

def create_app():
    """Application factory pattern"""
    app = Flask(__name__)
    app.secret_key = os.environ.get("SESSION_SECRET", "dev-secret-key")

    # Configure the database - Use SQLite
    app.config["SQLALCHEMY_DATABASE_URI"] = os.environ.get("DATABASE_URL", "sqlite:///travel_booking.db")
    app.config["SQLALCHEMY_ENGINE_OPTIONS"] = {
        "pool_recycle": 300,
        "pool_pre_ping": True,
    }
    app.config["SQLALCHEMY_TRACK_MODIFICATIONS"] = False

    # Initialize the app with extensions
    db.init_app(app)
    csrf.init_app(app)

    with app.app_context():
        # Import models to ensure tables are created
        try:
            import models  # noqa: F401
            # Create all tables
            db.create_all()
            app.logger.info("Database tables created successfully")
        except Exception as e:
            app.logger.error(f"Database table creation error: {e}")
            # Continue without database for demo purposes

        # Register blueprints
        try:
            from app.routes.voucher import voucher_bp
            from app.routes.booking import booking_bp
            app.register_blueprint(voucher_bp)
            app.register_blueprint(booking_bp, url_prefix='/booking')
        except ImportError:
            app.logger.warning("Could not import some blueprints")

        # Import main routes after app is configured
        try:
            from routes import *  # noqa: F401,F403
        except ImportError:
            app.logger.warning("Could not import routes")

    return app

# Create app instance for backward compatibility
app = create_app()
