from flask_wtf import FlaskForm
from wtforms import FloatField, StringField, TextAreaField, SubmitField, SelectField, DateField
from wtforms.validators import DataRequired, Optional

class GenerateInvoiceForm(FlaskForm):
    """Form for generating an invoice"""
    total_amount = FloatField('Total Amount', validators=[DataRequired()])
    notes = TextAreaField('Invoice Notes', validators=[Optional()])
    submit = SubmitField('Generate Invoice')

class PaymentForm(FlaskForm):
    """Form for processing payments and refunds"""
    payment_type = SelectField('Payment Type', choices=[
        ('PAYMENT', 'Payment Received'),
        ('REFUND', 'Refund to Customer')
    ], validators=[DataRequired()])
    amount = FloatField('Amount', validators=[DataRequired()])
    payment_method = SelectField('Payment Method', choices=[
        ('CREDIT_CARD', 'Credit Card'),
        ('BANK_TRANSFER', 'Bank Transfer'),
        ('PAYPAL', 'PayPal'),
        ('CASH', 'Cash'),
        ('OTHER', 'Other')
    ], validators=[DataRequired()])
    transaction_id = StringField('Transaction ID', validators=[Optional()])
    payment_date = DateField('Payment Date', validators=[DataRequired()], format='%Y-%m-%d')
    notes = TextAreaField('Payment Notes', validators=[Optional()])
    submit = SubmitField('Process Payment')
    
    def validate_amount(self, field):
        """Validate payment amount - allow refunds (will be stored as negative)"""
        from flask import request
        from app.models.booking import Booking
        
        if request.method == 'POST':
            payment_type = request.form.get('payment_type', 'PAYMENT')
            
            # For refunds, just ensure amount is positive (will be negated when saved)
            if payment_type == 'REFUND':
                if field.data <= 0:
                    from wtforms.validators import ValidationError
                    raise ValidationError('Refund amount must be greater than zero.')
                return
            
            # For regular payments, check against remaining balance
            booking_id = request.view_args.get('booking_id')
            if booking_id:
                booking = Booking.query.get(booking_id)
                if booking:
                    total_paid = sum(payment.amount for payment in booking.payments)
                    remaining = booking.total_amount - total_paid
                    
                    if field.data > remaining:
                        from wtforms.validators import ValidationError
                        raise ValidationError(f'Payment amount cannot exceed remaining balance (${remaining:.2f}).')