import os
import logging

# Use PostgreSQL from environment (Replit's persistent database)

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

    # Configure the database - Use PostgreSQL
    app.config["SQLALCHEMY_DATABASE_URI"] = os.environ.get("DATABASE_URL")
    app.config["SQLALCHEMY_ENGINE_OPTIONS"] = {
        "pool_recycle": 300,
        "pool_pre_ping": True,
    }
    app.config["SQLALCHEMY_TRACK_MODIFICATIONS"] = False
    
    # Allow session cookies to work inside cross-site iframes (Replit canvas preview)
    app.config["SESSION_COOKIE_SAMESITE"] = "None"
    app.config["SESSION_COOKIE_SECURE"] = True

    # Configure CSRF protection with longer timeout (24 hours)
    app.config["WTF_CSRF_TIME_LIMIT"] = None  # Disable CSRF token expiration
    app.config["WTF_CSRF_SSL_STRICT"] = False  # Allow CSRF in development

    # Initialize the app with extensions
    db.init_app(app)
    csrf.init_app(app)

    with app.app_context():
        # Import models to ensure tables are created
        try:
            import models  # noqa: F401
            # Only create tables if they don't exist (for initial setup)
            from sqlalchemy import inspect
            inspector = inspect(db.engine)
            if not inspector.get_table_names():
                db.create_all()
                app.logger.info("Database tables created successfully (initial setup)")
            else:
                app.logger.info("Database tables already exist, skipping creation")
        except Exception as e:
            app.logger.error(f"Database connection error: {e}")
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
