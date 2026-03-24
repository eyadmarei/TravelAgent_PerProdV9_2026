from flask import Blueprint, request, jsonify
from flask_login import login_required, current_user
import os
import re
from datetime import datetime, timedelta
from openai import OpenAI
from app import db
from app.models.booking import Booking
from app.models.customer import Customer

chat_api = Blueprint('chat_api', __name__)

_client = None

def get_openai_client():
    global _client
    api_key = os.environ.get("OPENAI_API_KEY")
    if not api_key:
        return None
    if _client is None:
        _client = OpenAI(api_key=api_key)
    return _client


# ── Database helpers ──────────────────────────────────────────────────────────

def search_bookings_by_ref(ref):
    ref = ref.strip().upper()
    return Booking.query.filter(Booking.reference_number.ilike(f'%{ref}%')).limit(10).all()

def search_bookings_by_customer_name(name):
    customers = Customer.query.filter(Customer.name.ilike(f'%{name}%')).all()
    if not customers:
        return []
    customer_ids = [c.id for c in customers]
    return Booking.query.filter(Booking.customer_id.in_(customer_ids)).order_by(Booking.created_at.desc()).limit(15).all()

def get_recent_bookings(limit=10):
    return Booking.query.order_by(Booking.created_at.desc()).limit(limit).all()

def get_bookings_by_status(status):
    return Booking.query.filter_by(status=status).order_by(Booking.created_at.desc()).limit(15).all()

def get_today_bookings():
    today = datetime.utcnow().date()
    return Booking.query.filter(
        db.func.date(Booking.created_at) == today
    ).order_by(Booking.created_at.desc()).all()

def get_unpaid_bookings():
    return Booking.query.filter(Booking.payment_status == 'NONE').order_by(Booking.created_at.desc()).limit(15).all()

def get_pending_bookings():
    return Booking.query.filter(Booking.status.in_(['REQUEST', 'BOOKED'])).order_by(Booking.created_at.desc()).limit(15).all()

def format_booking_list(bookings):
    result = []
    for b in bookings:
        customer_name = b.customer.name if b.customer else 'N/A'
        result.append({
            'id': b.id,
            'reference': b.reference_number,
            'customer': customer_name,
            'status': b.status,
            'payment_status': b.payment_status,
            'amount': float(b.total_amount) if b.total_amount else 0,
            'created': b.created_at.strftime('%d %b %Y') if b.created_at else '',
            'url': f'/booking/{b.id}'
        })
    return result

def format_booking_detail(b):
    customer_name = b.customer.name if b.customer else 'N/A'
    customer_email = b.customer.email if b.customer else ''
    customer_phone = b.customer.phone if b.customer else ''
    services = []
    for item in (b.service_items or []):
        services.append(f"{item.service_type.title().replace('_',' ')} – {item.description[:60]}")
    return {
        'id': b.id,
        'reference': b.reference_number,
        'customer': customer_name,
        'email': customer_email,
        'phone': customer_phone,
        'status': b.status,
        'payment_status': b.payment_status,
        'amount': float(b.total_amount) if b.total_amount else 0,
        'invoice_number': b.invoice_number or '',
        'created': b.created_at.strftime('%d %b %Y') if b.created_at else '',
        'services': services,
        'url': f'/booking/{b.id}'
    }


# ── Intent detection ──────────────────────────────────────────────────────────

def detect_intent(query):
    q = query.lower().strip()

    # Booking reference pattern (e.g. IR-ABC123, B-XYZ)
    ref_pattern = re.search(r'\b([a-z]{1,3}-[a-z0-9]+)\b', q, re.IGNORECASE)
    if ref_pattern:
        return 'find_by_ref', ref_pattern.group(1)

    if re.search(r'(find|search|look up|show|get).{0,20}booking.{0,20}(for|by|named?|called?)\s+(.+)', q):
        m = re.search(r'(find|search|look up|show|get).{0,20}booking.{0,20}(?:for|by|named?|called?)\s+(.+)', q)
        if m:
            return 'find_by_customer', m.group(2).strip()

    if re.search(r'(search|find|look up|show).{0,10}(customer|client|passenger)\s+(.+)', q):
        m = re.search(r'(search|find|look up|show).{0,10}(?:customer|client|passenger)\s+(.+)', q)
        if m:
            return 'find_by_customer', m.group(2).strip()

    if re.search(r'search\s+for\s+(.+)', q):
        m = re.search(r'search\s+for\s+(.+)', q)
        if m:
            return 'find_by_customer', m.group(1).strip()

    if re.search(r'(recent|latest|last|new)\s*(booking|reservation)', q):
        return 'recent_bookings', None

    if re.search(r'today', q):
        return 'today_bookings', None

    if re.search(r'(unpaid|outstanding|overdue|not paid)', q):
        return 'unpaid_bookings', None

    if re.search(r'(pending|waiting|in progress|confirmed|request)', q):
        for status in ['CONFIRMED', 'IN-PROGRESS', 'BOOKED', 'REQUEST']:
            if status.lower().replace('-', ' ') in q or status.lower() in q:
                return 'status_bookings', status
        return 'pending_bookings', None

    if re.search(r'(how many|count|total|number of)\s*(booking|customer)', q):
        return 'stats', None

    if re.search(r'(create|new|add|make)\s*(booking|reservation)', q):
        return 'navigate_new_booking', None

    if re.search(r'(customer|client)\s*(list|page|section)', q):
        return 'navigate_customers', None

    if re.search(r'(supplier|vendor)', q):
        return 'navigate_suppliers', None

    if re.search(r'(finance|payment|invoice)', q):
        return 'navigate_finance', None

    if re.search(r'(dashboard|home|main)', q):
        return 'navigate_dashboard', None

    if re.search(r'(hello|hi|hey|help|what can you)', q):
        return 'greeting', None

    return 'unknown', None


# ── Response builders ─────────────────────────────────────────────────────────

def build_response(intent, param, query):
    nav = None

    if intent == 'find_by_ref':
        bookings = search_bookings_by_ref(param)
        if not bookings:
            return f"No booking found with reference **{param}**. Please check the reference number and try again.", None, None
        if len(bookings) == 1:
            b = format_booking_detail(bookings[0])
            services_text = '\n'.join(f'  • {s}' for s in b['services']) if b['services'] else '  • No services'
            text = (
                f"**Booking {b['reference']}**\n"
                f"Customer: {b['customer']}"
                + (f" | {b['phone']}" if b['phone'] else "")
                + f"\nStatus: {b['status']} | Payment: {b['payment_status']}"
                + f"\nAmount: ${b['amount']:,.2f}"
                + (f" | Invoice: {b['invoice_number']}" if b['invoice_number'] else "")
                + f"\nCreated: {b['created']}"
                + (f"\nServices:\n{services_text}" if b['services'] else "")
                + f"\n\n[Open Booking]({b['url']})"
            )
            return text, format_booking_list(bookings), None
        text = f"Found {len(bookings)} booking(s) matching **{param}**:"
        return text, format_booking_list(bookings), None

    elif intent == 'find_by_customer':
        bookings = search_bookings_by_customer_name(param)
        if not bookings:
            return f"No bookings found for customer **{param}**. Try a different spelling.", None, None
        text = f"Found {len(bookings)} booking(s) for **{param}**:"
        return text, format_booking_list(bookings), None

    elif intent == 'recent_bookings':
        bookings = get_recent_bookings(10)
        text = f"Here are the {len(bookings)} most recent bookings:"
        return text, format_booking_list(bookings), None

    elif intent == 'today_bookings':
        bookings = get_today_bookings()
        if not bookings:
            return "No bookings were created today.", None, None
        text = f"Today's bookings ({len(bookings)} total):"
        return text, format_booking_list(bookings), None

    elif intent == 'unpaid_bookings':
        bookings = get_unpaid_bookings()
        if not bookings:
            return "Great news — there are no unpaid bookings!", None, None
        total = sum(float(b.total_amount or 0) for b in bookings)
        text = f"**{len(bookings)} unpaid booking(s)** totalling **${total:,.2f}**:"
        return text, format_booking_list(bookings), None

    elif intent == 'pending_bookings':
        bookings = get_pending_bookings()
        if not bookings:
            return "No pending bookings at the moment.", None, None
        text = f"**{len(bookings)} pending booking(s)** (Request / Booked):"
        return text, format_booking_list(bookings), None

    elif intent == 'status_bookings':
        bookings = get_bookings_by_status(param)
        if not bookings:
            return f"No bookings with status **{param}**.", None, None
        text = f"**{len(bookings)} booking(s)** with status **{param}**:"
        return text, format_booking_list(bookings), None

    elif intent == 'stats':
        total = Booking.query.count()
        confirmed = Booking.query.filter_by(status='CONFIRMED').count()
        pending = Booking.query.filter(Booking.status.in_(['REQUEST', 'BOOKED'])).count()
        unpaid = Booking.query.filter_by(payment_status='NONE').count()
        customers = Customer.query.count()
        text = (
            f"**System Overview**\n"
            f"• Total bookings: **{total}**\n"
            f"• Confirmed: **{confirmed}**\n"
            f"• Pending: **{pending}**\n"
            f"• Unpaid: **{unpaid}**\n"
            f"• Total customers: **{customers}**"
        )
        return text, None, None

    elif intent == 'navigate_new_booking':
        nav = {'should_navigate': True, 'url': '/booking/new/detail', 'action': 'navigate'}
        return "Taking you to create a new booking...", None, nav

    elif intent == 'navigate_customers':
        nav = {'should_navigate': True, 'url': '/customers/', 'action': 'navigate'}
        return "Taking you to the customers page...", None, nav

    elif intent == 'navigate_suppliers':
        nav = {'should_navigate': True, 'url': '/suppliers/', 'action': 'navigate'}
        return "Taking you to the suppliers page...", None, nav

    elif intent == 'navigate_finance':
        nav = {'should_navigate': True, 'url': '/finance', 'action': 'navigate'}
        return "Taking you to the finance page...", None, nav

    elif intent == 'navigate_dashboard':
        nav = {'should_navigate': True, 'url': '/hub', 'action': 'navigate'}
        return "Taking you to the dashboard...", None, nav

    elif intent == 'greeting':
        return (
            "Hello! I'm your travel assistant. I can help you:\n"
            "• **Find bookings** — try 'Find booking IR-XXXXX' or 'Show bookings for John Smith'\n"
            "• **Check status** — try 'Show pending bookings' or 'Show unpaid bookings'\n"
            "• **View stats** — try 'How many bookings do we have?'\n"
            "• **Navigate** — try 'Go to customers' or 'Create new booking'"
        ), None, None

    else:
        # Try OpenAI if available for unknown queries
        client = get_openai_client()
        if client:
            try:
                total = Booking.query.count()
                recent = get_recent_bookings(5)
                recent_text = '\n'.join(
                    f"  - {b.reference_number}: {b.customer.name if b.customer else 'N/A'} ({b.status})"
                    for b in recent
                )
                resp = client.chat.completions.create(
                    model="gpt-4o",
                    messages=[
                        {"role": "system", "content": (
                            f"You are a helpful travel agency assistant. The system has {total} bookings. "
                            f"Recent bookings:\n{recent_text}\n"
                            "Help the user with travel and booking questions. Be concise."
                        )},
                        {"role": "user", "content": query}
                    ],
                    max_tokens=400,
                    temperature=0.7
                )
                return resp.choices[0].message.content, None, None
            except Exception:
                pass

        return (
            "I'm not sure what you're looking for. Try:\n"
            "• 'Find booking IR-XXXXX'\n"
            "• 'Show bookings for [customer name]'\n"
            "• 'Show recent bookings'\n"
            "• 'Show unpaid bookings'\n"
            "• 'How many bookings do we have?'"
        ), None, None


# ── Routes ────────────────────────────────────────────────────────────────────

@chat_api.route('/api/chat', methods=['POST'])
@login_required
def ai_chat():
    try:
        data = request.get_json()
        user_query = data.get('message', '').strip()

        if not user_query:
            return jsonify({'error': 'Message is required'}), 400

        intent, param = detect_intent(user_query)
        text, booking_list, nav = build_response(intent, param, user_query)

        response_data = {
            'success': True,
            'response': text,
            'booking_data': {'bookings': booking_list} if booking_list else {},
            'intent': {'type': intent},
            'timestamp': str(data.get('timestamp', ''))
        }

        if nav:
            response_data['navigation'] = nav

        return jsonify(response_data)

    except Exception as e:
        import traceback
        traceback.print_exc()
        return jsonify({
            'success': False,
            'error': str(e),
            'response': "I encountered an error. Please try again."
        }), 500


@chat_api.route('/api/chat/booking/<int:booking_id>')
@login_required
def get_booking_summary(booking_id):
    try:
        booking = Booking.query.get_or_404(booking_id)
        detail = format_booking_detail(booking)
        services_text = '\n'.join(f'  • {s}' for s in detail['services']) if detail['services'] else ''
        text = (
            f"**Booking {detail['reference']}**\n"
            f"Customer: {detail['customer']}\n"
            f"Status: {detail['status']} | Payment: {detail['payment_status']}\n"
            f"Amount: ${detail['amount']:,.2f}"
            + (f"\nServices:\n{services_text}" if services_text else "")
        )
        return jsonify({'success': True, 'response': text, 'booking_data': detail})
    except Exception as e:
        return jsonify({'success': False, 'error': str(e)}), 500


@chat_api.route('/api/chat/contextual', methods=['POST'])
@login_required
def contextual_ai_chat():
    return ai_chat()


@chat_api.route('/api/chat/test', methods=['GET'])
def test_chat_api():
    return jsonify({'success': True, 'message': 'Chat API is working', 'status': 'online'})
