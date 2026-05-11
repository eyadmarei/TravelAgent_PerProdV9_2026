import os
from flask import Flask, request
from flask_sqlalchemy import SQLAlchemy
from flask_session import Session
from sqlalchemy.orm import DeclarativeBase
from flask_login import LoginManager
from flask_wtf.csrf import CSRFProtect
from werkzeug.middleware.proxy_fix import ProxyFix
from app.api_exemptions import is_csrf_exempt

# Create the db instance with a model class inheriting from DeclarativeBase
class Base(DeclarativeBase):
    pass

db = SQLAlchemy(model_class=Base)
login_manager = LoginManager()
csrf = CSRFProtect()

def create_app():
    """Application factory function"""
    # Create the Flask app
    app = Flask(__name__)
    
    # Apply ProxyFix for Replit's reverse proxy (needed for proper cookie handling)
    app.wsgi_app = ProxyFix(app.wsgi_app, x_for=1, x_proto=1, x_host=1, x_prefix=1)
    
    # Configure secret key and database URI
    app.secret_key = os.environ.get("SESSION_SECRET", "dev-key-for-testing")

    # Cache static files aggressively (1 year) — filenames have v= cache-busters
    app.config["SEND_FILE_MAX_AGE_DEFAULT"] = 31536000

    app.config["SQLALCHEMY_DATABASE_URI"] = os.environ.get("DATABASE_URL")
    app.config["SQLALCHEMY_ENGINE_OPTIONS"] = {
        "pool_recycle": 300,
        "pool_pre_ping": True,
    }
    
    # Server-side session configuration (stores session data in filesystem)
    app.config["SESSION_TYPE"] = "filesystem"
    app.config["SESSION_FILE_DIR"] = "/tmp/flask_session"
    app.config["SESSION_PERMANENT"] = True
    app.config["SESSION_USE_SIGNER"] = True
    app.config["PERMANENT_SESSION_LIFETIME"] = 86400 * 30  # 30 days
    
    # Cookie settings - SameSite=None + Secure=True required for cross-origin iframe (Replit canvas)
    app.config["SESSION_COOKIE_SECURE"] = True
    app.config["SESSION_COOKIE_HTTPONLY"] = True
    app.config["SESSION_COOKIE_SAMESITE"] = "None"
    app.config["SESSION_COOKIE_NAME"] = "session"
    
    # Remember me cookie settings
    app.config["REMEMBER_COOKIE_SECURE"] = True
    app.config["REMEMBER_COOKIE_HTTPONLY"] = True
    app.config["REMEMBER_COOKIE_SAMESITE"] = "None"
    
    # Ensure preferred URL scheme is https for Replit
    app.config["PREFERRED_URL_SCHEME"] = "https"
    
    # Initialize extensions
    db.init_app(app)
    Session(app)  # Initialize server-side session
    login_manager.init_app(app)
    login_manager.login_view = 'auth.login'
    login_manager.login_message = 'Please log in to access this page'
    login_manager.login_message_category = 'warning'
    
    # Initialize CSRF protection
    csrf.init_app(app)
    
    # Override CSRF protection to allow exemptions
    original_protect = csrf.protect
    def custom_protect():
        if is_csrf_exempt(request):
            return  # Skip CSRF protection for exempt routes
        return original_protect()
    csrf.protect = custom_protect
    
    # Register custom Jinja2 filters
    @app.template_filter('from_json')
    def from_json_filter(value):
        import json
        try:
            return json.loads(value)
        except (ValueError, TypeError):
            return {}
            
    @app.template_filter('pprint')
    def pprint_filter(value):
        import pprint
        return pprint.pformat(value)

    @app.template_filter('next_date')
    def next_date_filter(date_str):
        """Return the next calendar day for a YYYY-MM-DD string."""
        from datetime import datetime, timedelta
        try:
            dt = datetime.strptime(str(date_str), '%Y-%m-%d')
            return (dt + timedelta(days=1)).strftime('%Y-%m-%d')
        except (ValueError, TypeError):
            return date_str
    
    with app.app_context():
        # Import essential models to ensure they are registered with SQLAlchemy
        try:
            from app.models import User
            from app.models.user import Agent
            from app.models.customer import Customer
            from app.models.booking import Booking, Payment
            from app.models.service import ServiceItem, Document
            from app.models.supplier import Supplier, SupplierService, SupplierPayment, SupplierPrepaymentLine
            from app.models.invoice import Invoice, AgencyInvoice
            from app.models.finance import Expense, ExpenseCategory
            from app.models.oauth import OAuth
        except ImportError as e:
            print(f"Warning: Could not import some models: {e}")
        
        # Create all database tables
        try:
            db.create_all()
            print("Database tables created successfully")
        except Exception as e:
            print(f"Database creation error: {e}")
        
        # Register blueprints
        from app.routes.main import main_bp
        app.register_blueprint(main_bp)
        
        from app.routes.booking import booking_bp
        app.register_blueprint(booking_bp, url_prefix='/booking')
        csrf.exempt(booking_bp)
        
        # Register supplier and customer blueprints
        from app.routes.supplier import supplier_bp
        app.register_blueprint(supplier_bp)
        csrf.exempt(supplier_bp)
        
        from app.routes.customer import customer_bp
        app.register_blueprint(customer_bp)
        csrf.exempt(customer_bp)
        
        # Register confirmation blueprint
        from app.routes.confirmation import confirmation_bp
        app.register_blueprint(confirmation_bp)
        
        # Register voucher blueprint
        from app.routes.voucher import voucher_bp
        app.register_blueprint(voucher_bp)
        csrf.exempt(voucher_bp)
        
        # Register main API blueprint with CSRF exemption for passport scanning
        from app.routes.api import api_bp
        app.register_blueprint(api_bp)
        csrf.exempt(api_bp)
        
        # Register other API modules if they exist
        try:
            from app.routes.api.search import search_api
            app.register_blueprint(search_api, url_prefix='')
        except ImportError:
            pass
            
        try:
            from app.routes.api.chat import chat_api
            app.register_blueprint(chat_api, url_prefix='')
        except ImportError:
            pass
            
        try:
            from app.routes.api.invoice import invoice_api
            app.register_blueprint(invoice_api, url_prefix='')
        except ImportError:
            pass
        
        # Register finance blueprint with CSRF exemption
        from app.routes.finance import finance
        app.register_blueprint(finance)
        csrf.exempt(finance)
        
        # Register auth blueprint with CSRF exemption for login
        from app.routes.auth import auth_bp
        app.register_blueprint(auth_bp, url_prefix='/auth')
        csrf.exempt(auth_bp)
        
        # Register tools blueprint
        from app.routes.tools import tools_bp
        app.register_blueprint(tools_bp)
        csrf.exempt(tools_bp)
        
        # Register B2B blueprint with CSRF exemption
        from app.routes.b2b import b2b_bp
        app.register_blueprint(b2b_bp)
        csrf.exempt(b2b_bp)
        
        # Set up login manager
        from app.models import User
        @login_manager.user_loader
        def load_user(user_id):
            return User.query.get(int(user_id))
        
        # Create database tables
        try:
            db.create_all()
        except Exception as e:
            app.logger.error(f"Database table creation error: {e}")
        
        # Test data creation moved to separate initialization script
        # Run `python init_db.py` manually if needed
        
    return app