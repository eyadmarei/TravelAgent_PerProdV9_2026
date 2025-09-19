"""
Date filtering utilities for consistent date range queries across the application.

This module provides helper functions to handle the common issue of comparing
DateTime fields with Date objects, ensuring proper inclusive/exclusive bounds
to avoid missing records on boundary dates.
"""

from datetime import date, timedelta
from sqlalchemy import and_


def dt_between_inclusive_days(field, start_date: date, end_date: date):
    """
    Create SQLAlchemy filter for DateTime fields with inclusive day boundaries.
    
    Uses half-open interval [start_date, end_date + 1 day) to include all records
    from the start date through the entire end date (including 23:59:59).
    
    Args:
        field: SQLAlchemy DateTime column (e.g., Invoice.invoice_date, SupplierPrepaymentLine.created_at)
        start_date: Start date (inclusive)
        end_date: End date (inclusive - all day)
        
    Returns:
        SQLAlchemy filter condition
        
    Example:
        # Include all invoices from Jan 1 through Jan 31 (full day)
        filters = dt_between_inclusive_days(Invoice.invoice_date, date(2024,1,1), date(2024,1,31))
        invoices = query.filter(*filters).all()
    """
    next_day = end_date + timedelta(days=1)
    return [
        field >= start_date,
        field < next_day
    ]


def date_between_inclusive(field, start_date: date, end_date: date):
    """
    Create SQLAlchemy filter for Date fields with inclusive boundaries.
    
    Uses standard inclusive interval [start_date, end_date] for Date columns
    where both boundaries should be included.
    
    Args:
        field: SQLAlchemy Date column (e.g., Expense.date_incurred, Payment.payment_date)
        start_date: Start date (inclusive)
        end_date: End date (inclusive)
        
    Returns:
        SQLAlchemy filter condition
        
    Example:
        # Include all expenses from Jan 1 through Jan 31
        filters = date_between_inclusive(Expense.date_incurred, date(2024,1,1), date(2024,1,31))
        expenses = query.filter(*filters).all()
    """
    return [
        field >= start_date,
        field <= end_date
    ]


def month_bounds(year: int, month: int):
    """
    Calculate the first day of the month and first day of next month.
    
    Useful for creating half-open monthly intervals for DateTime fields.
    
    Args:
        year: Year (e.g., 2024)
        month: Month (1-12)
        
    Returns:
        tuple: (first_day_of_month, first_day_of_next_month)
        
    Example:
        first, next_first = month_bounds(2024, 1)
        # first = date(2024, 1, 1)
        # next_first = date(2024, 2, 1)
        monthly_invoices = query.filter(
            Invoice.invoice_date >= first,
            Invoice.invoice_date < next_first
        ).all()
    """
    from calendar import monthrange
    
    first_day = date(year, month, 1)
    
    # Calculate next month
    if month == 12:
        next_month_year = year + 1
        next_month = 1
    else:
        next_month_year = year
        next_month = month + 1
        
    next_first = date(next_month_year, next_month, 1)
    
    return first_day, next_first