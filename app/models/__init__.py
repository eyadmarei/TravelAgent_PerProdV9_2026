# Define constants for service types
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

# Define constants for status
STATUS_REQUEST = 'REQUEST'
STATUS_BOOKED = 'BOOKED'  # Keep for backward compatibility but no longer used in new workflow
STATUS_IN_PROGRESS = 'IN_PROGRESS'
STATUS_CONFIRMED = 'CONFIRMED'
STATUS_COMPLETED = 'COMPLETED'  # Keep for backward compatibility

# Import models
from app.models.user import User, Agent, create_test_data
from app.models.booking import Booking, Payment, PAYMENT_NONE, PAYMENT_PARTIAL, PAYMENT_FULL
from app.models.supplier import Supplier, SupplierService, SupplierPayment, SupplierPrepaymentLine
from app.models.customer import Customer, CustomerDocument
from app.models.service import ServiceConfirmation, ServiceItem, Document
from app.models.oauth import OAuth  # Add OAuth model

# Import finance models
from app.models.finance import (
    ExpenseCategory, Expense, ExpenseAttachment, FinancialMetric,
    EXPENSE_CATEGORY_RENT, EXPENSE_CATEGORY_UTILITIES, EXPENSE_CATEGORY_SALARIES,
    EXPENSE_CATEGORY_MARKETING, EXPENSE_CATEGORY_INSURANCE, EXPENSE_CATEGORY_SUPPLIES,
    EXPENSE_CATEGORY_TRAVEL, EXPENSE_CATEGORY_TAXES, EXPENSE_CATEGORY_SOFTWARE,
    EXPENSE_CATEGORY_TELECOM, EXPENSE_CATEGORY_MAINTENANCE, EXPENSE_CATEGORY_OTHER,
    PAYMENT_METHOD_CASH, PAYMENT_METHOD_CREDIT_CARD, PAYMENT_METHOD_BANK_TRANSFER,
    PAYMENT_METHOD_CHECK, PAYMENT_METHOD_PAYPAL, PAYMENT_METHOD_OTHER,
    RECURRENCE_NONE, RECURRENCE_DAILY, RECURRENCE_WEEKLY, RECURRENCE_MONTHLY,
    RECURRENCE_QUARTERLY, RECURRENCE_YEARLY
)

# Import B2B models
from app.models.billing_period import BillingPeriod
from app.models.invoice import Invoice, AgencyInvoice, AgencyInvoicePayment
from app.models.b2b_credit_memo import B2BCreditMemo