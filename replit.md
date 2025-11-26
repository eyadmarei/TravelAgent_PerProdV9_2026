# TravelBookPro - Comprehensive Travel Management System

## Overview

TravelBookPro is a Flask-based web application for travel agencies, managing booking operations, customer requests, service confirmations, and financial tracking. It streamlines the entire workflow from initial customer inquiry to service confirmation and financial reconciliation, aiming to be a complete solution for modern travel management. The system is designed to enhance efficiency, reduce manual errors, and provide comprehensive insights into agency operations.

## User Preferences

Preferred communication style: Simple, everyday language.

## System Architecture

### Backend Architecture
- **Framework**: Flask (Python 3.11)
- **Database**: PostgreSQL 16 with SQLAlchemy ORM
- **Authentication**: Flask-Login with OAuth support (Replit Auth integration)
- **Forms**: Flask-WTF for form handling and CSRF protection
- **Deployment**: Gunicorn WSGI server on Replit with autoscale deployment

### Frontend Architecture
- **Template Engine**: Jinja2 templates
- **Styling**: Bootstrap 5 with custom CSS
- **JavaScript**: Vanilla JS for interactive features
- **Icons**: FontAwesome 6
- **UI Components**: Bootstrap modals, tabs, and responsive design, featuring a consistent company yellow/orange branding for status badges and a professional dark blue and gold color scheme for vouchers.

### Database Design
- **ORM**: SQLAlchemy with declarative base model
- **Migration Strategy**: Direct SQL migrations for schema updates
- **Connection Pooling**: Configured with pool recycling and pre-ping

### Key Features
- **User Management**: Comprehensive user, agent, and OAuth models.
- **Booking System**: Manages booking lifecycle (REQUEST → BOOKED → IN-PROGRESS → CONFIRMED) with support for various service types (Flight, Hotel, Transport, Visa, Insurance, Sports Ticket).
- **Customer Management**: Includes customer and document management.
- **Supplier Management**: Tracks suppliers, their services, payments, and prepayments, supporting multi-service suppliers.
- **Financial Tracking**: Handles invoice generation, payment tracking, expense management, and financial metrics.
- **Customer Statements**: Advanced queryable statement of account with date range and booking status filtering, accurate opening balance calculation, cross-period transaction handling, and professional PDF export (October 2025).
- **Document Management**: Supports file uploads, AI-powered data extraction from tickets and passports, and document categorization.
- **Voucher Generation**: Professional, customizable travel vouchers for flights and hotels with dynamic content, consistent branding, and PDF generation capabilities.
- **AI Integration**: Utilizes OpenAI for advanced document scanning (tickets, passports, hotel confirmations) for automated data extraction and form population.
- **Communication**: Integrates with Twilio for SMS notifications and WhatsApp sharing with automatic PDF download.
- **Workflow Automation**: Automates status updates, prevents service additions to invoiced bookings, and ensures sequential mapping of data from scanned documents.
- **Modern Dashboard**: Rebuilt dashboard with smart search across multiple booking fields, status filtering, card/table views, and professional Bootstrap design (August 2025).

## External Dependencies

- **Flask Ecosystem**: Flask, SQLAlchemy, Flask-Login, Flask-WTF, Flask-Dance
- **Database**: psycopg2-binary (PostgreSQL adapter)
- **AI/ML**: OpenAI (for AI chat and document scanning)
- **Document Processing**: pdf2image, pypdf2, Pillow (for image and PDF handling), reportlab, WeasyPrint (for PDF generation)
- **Communication**: Twilio (for SMS)
- **Frontend Libraries**: Bootstrap 5, FontAwesome, Chart.js (for data visualization)
- **Development Environment**: Nix packages (system-level dependencies like PostgreSQL, image processing libraries)