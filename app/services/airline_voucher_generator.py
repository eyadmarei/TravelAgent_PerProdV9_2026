"""
Airline-style voucher generator matching the exact template provided
"""

import os
import csv
import json
import logging
from datetime import datetime
from io import BytesIO
import base64

class AirlineVoucherGenerator:
    def __init__(self, booking, service_item=None, selected_rooms=None, custom_data=None):
        self.booking = booking
        self.service_item = service_item
        self.selected_rooms = selected_rooms or []
        self.custom_data = custom_data or {}
        self.hotels_data = self._load_hotels_data()
    
    def _load_hotels_data(self):
        """Load hotels data from CSV"""
        hotels_data = {}
        try:
            csv_path = os.path.join(os.path.dirname(__file__), '../../attached_assets/hotelconswithaddress_1751201464690.csv')
            if os.path.exists(csv_path):
                with open(csv_path, 'r', encoding='utf-8') as file:
                    reader = csv.DictReader(file)
                    for row in reader:
                        hotel_name = row.get('Hotel Name', '').lower().strip()
                        if hotel_name:
                            hotels_data[hotel_name] = {
                                'address': row.get('Address', ''),
                                'phone': row.get('address 4', '') or row.get('Address line4', '') or row.get('phone', '')
                            }
        except Exception as e:
            logging.error(f"Error loading hotels data: {e}")
        
        return hotels_data
    
    def extract_voucher_data(self):
        """Extract structured voucher data for editable preview - reuses existing working logic"""
        try:
            
            # Use the existing working flight and hotel extraction methods
            service_items = list(self.booking.service_items)
            
            # Extract flights using existing working method
            flight_data = self._extract_flight_data(service_items)
            flights = []
            
            if flight_data and hasattr(flight_data, 'get'):
                # flight_data is a dict with segments
                segments = flight_data.get('segments', [])
                
                for i, segment in enumerate(segments):
                    flight_dict = {
                        'flight_number': f"{segment.get('airline', '')} {segment.get('flight_number', '')}".strip(),
                        'route': f"{segment.get('departure_city', '')} - {segment.get('arrival_city', '')}".strip(' -'),
                        'pnr': segment.get('pnr', ''),
                        'eticket': segment.get('ticket_number', ''),
                        'departure': f"{segment.get('flight_date', '')} {segment.get('departure_time', '')}".strip(),
                        'arrival': f"{segment.get('flight_date', '')} {segment.get('arrival_time', '')}".strip(),
                        'class': segment.get('travel_class', 'Economy'),
                        'aircraft': segment.get('aircraft_type', ''),
                        'baggage': flight_data.get('baggage_allowance', '20KG'),
                        'passengers': segment.get('passenger_names', flight_data.get('passenger_names', []))
                    }
                    flights.append(flight_dict)
            
            # Extract hotels using existing working method  
            hotel_data = self._extract_hotel_data(service_items)
            hotels = []
            
            
            if hotel_data and isinstance(hotel_data, dict):
                # Handle the actual hotel data structure: {'multiple_hotels': [...]}
                hotel_list = hotel_data.get('multiple_hotels', [])
                
                for i, hotel in enumerate(hotel_list):
                    if isinstance(hotel, dict):
                        hotel_dict = {
                            'name': hotel.get('name', ''),
                            'confirmation_reference': hotel.get('confirmation_reference', ''),
                            'address': hotel.get('address', ''),
                            'phone': hotel.get('phone', ''),
                            'checkin_date': hotel.get('checkin_date', ''),
                            'checkout_date': hotel.get('checkout_date', ''),
                            'nights': str(hotel.get('nights', '')),
                            'room_type': hotel.get('room_type', 'Double'),
                            'meal_plan': hotel.get('meal_plan', 'Room Only'),
                            'total_room_count': hotel.get('total_room_count', 1),
                            'lead_passengers': hotel.get('lead_passengers', [])
                        }
                        hotels.append(hotel_dict)
            
            result = {
                'flights': flights,
                'hotels': hotels,
                'customer': self.booking.customer if hasattr(self.booking, 'customer') else None
            }
            
            logging.info(f"EXTRACT DEBUG: Final result: {len(flights)} flights, {len(hotels)} hotels")
            return result
            
        except Exception as e:
            logging.error(f"Error extracting voucher data: {e}")
            import traceback
            logging.error(f"Traceback: {traceback.format_exc()}")
            return {'flights': [], 'hotels': [], 'customer': None}
    
    def _extract_single_flight_data(self, service_item):
        """Extract flight data from a single service item"""
        try:
            flight_data = {
                'flight_number': '',
                'route': f"{service_item.origin} - {service_item.destination}" if service_item.origin and service_item.destination else '',
                'pnr': '',
                'eticket': '',
                'departure': service_item.start_date.strftime('%Y-%m-%d') if service_item.start_date else '',
                'arrival': service_item.end_date.strftime('%Y-%m-%d') if service_item.end_date else '',
                'class': 'Economy',
                'aircraft': '',
                'baggage': '20KG',
                'passengers': []
            }
            
            # Try to extract data from documents
            for doc in service_item.documents:
                if doc.document_type == 'TICKET' and doc.notes:
                    try:
                        ticket_data = json.loads(doc.notes)
                        flight_data.update({
                            'flight_number': ticket_data.get('flight_number', ''),
                            'pnr': ticket_data.get('pnr', ''),
                            'eticket': ticket_data.get('eticket_number', ''),
                            'class': ticket_data.get('class', 'Economy'),
                            'aircraft': ticket_data.get('aircraft_type', ''),
                            'passengers': ticket_data.get('passengers', [])
                        })
                    except (json.JSONDecodeError, KeyError):
                        pass
            
            return flight_data
        except Exception as e:
            logging.error(f"Error extracting flight data: {e}")
            return None
    
    def _extract_single_hotel_data(self, service_item):
        """Extract hotel data from a single service item"""
        try:
            hotel_data = {
                'name': service_item.description or '',
                'confirmation_reference': '',
                'address': '',
                'phone': '',
                'checkin_date': service_item.start_date.strftime('%Y-%m-%d') if service_item.start_date else '',
                'checkout_date': service_item.end_date.strftime('%Y-%m-%d') if service_item.end_date else '',
                'nights': '',
                'room_type': 'Double',
                'meal_plan': 'Room Only',
                'total_room_count': 1,
                'lead_passengers': [],
                'description': ''
            }
            
            # Calculate nights
            if service_item.start_date and service_item.end_date:
                nights = (service_item.end_date - service_item.start_date).days
                hotel_data['nights'] = str(nights)
            
            # Try to extract data from documents
            for doc in service_item.documents:
                if doc.document_type == 'CONFIRMATION' and doc.notes:
                    try:
                        confirmation_data = json.loads(doc.notes)
                        hotel_data.update({
                            'name': confirmation_data.get('hotel_name', service_item.description),
                            'confirmation_reference': confirmation_data.get('confirmation_reference', ''),
                            'room_type': confirmation_data.get('room_type', 'Double'),
                            'meal_plan': confirmation_data.get('meal_plan', 'Room Only')
                        })
                        
                        # Extract room information
                        rooms = confirmation_data.get('rooms', [])
                        if rooms and isinstance(rooms, list):
                            hotel_data['total_room_count'] = len(rooms)
                            hotel_data['lead_passengers'] = [room.get('lead_passenger', '') for room in rooms if room.get('lead_passenger')]
                        
                    except (json.JSONDecodeError, KeyError):
                        pass
            
            # Try to get hotel address from CSV data
            hotel_name_lower = hotel_data['name'].lower().strip()
            if hotel_name_lower in self.hotels_data:
                hotel_data['address'] = self.hotels_data[hotel_name_lower]['address']
                hotel_data['phone'] = self.hotels_data[hotel_name_lower]['phone']
            
            return hotel_data
        except Exception as e:
            logging.error(f"Error extracting hotel data: {e}")
            return None
    
    def _get_logo_path(self):
        """Get the correct logo path for PDF generation"""
        logo_path = os.path.abspath('static/arab_travel_logo.png')
        return f"file:///{logo_path}"
    
    def generate_html(self):
        """Generate voucher HTML matching the exact template layout"""
        # Use specific service item if provided, otherwise use all service items
        if self.service_item:
            service_items = [self.service_item]
        else:
            service_items = list(self.booking.service_items)
        
        customer = self.booking.customer if hasattr(self.booking, 'customer') else None
        
        # Use normalized data that matches the preview
        voucher_data = self.extract_voucher_data()
        flights = voucher_data.get('flights', [])
        hotels = voucher_data.get('hotels', [])
        
        # Prepare customer info (dict) and passenger list (list)
        customer = voucher_data.get('customer')
        if customer:
            customer_info = {
                'name': f"{customer.first_name} {customer.last_name}" if hasattr(customer, 'first_name') else getattr(customer, 'name', ''),
                'email': getattr(customer, 'email', ''),
                'phone': getattr(customer, 'phone', ''),
                'address': getattr(customer, 'address', '')
            }
        else:
            customer_info = {'name': '', 'email': '', 'phone': '', 'address': ''}
        
        # **APPLY SESSION-STORED EDITS** - This fixes the "edits not taking effect" issue
        from flask import session
        session_key = f'voucher_updates_{self.booking.id}'
        if session_key in session:
            voucher_updates = session[session_key]
            logging.info(f"EDIT APPLY: Found session edits for booking {self.booking.id}: {voucher_updates}")
            
            # Apply customer edits
            if 'customer' in voucher_updates:
                customer_edits = voucher_updates['customer']
                customer_info.update(customer_edits)
            
            # Apply flight edits
            if 'flights' in voucher_updates:
                for i, flight_edit in enumerate(voucher_updates['flights']):
                    if i < len(flights):
                        flights[i].update(flight_edit)
            
            # Apply hotel edits
            if 'hotels' in voucher_updates:
                for i, hotel_edit in enumerate(voucher_updates['hotels']):
                    if i < len(hotels):
                        hotels[i].update(hotel_edit)
        else:
            logging.info(f"EDIT APPLY: No session edits found for booking {self.booking.id}")
        
        # Build passengers list from flights AFTER applying edits so edits show up in PDF
        passengers_list = []
        added_passengers = set()
        for flight in flights:
            passengers = flight.get('passengers', [])
            for passenger in passengers:
                if isinstance(passenger, str):
                    passenger_name = passenger.strip()
                elif isinstance(passenger, dict):
                    passenger_name = passenger.get('name', '').strip()
                else:
                    continue
                    
                if passenger_name and passenger_name not in added_passengers:
                    passengers_list.append({
                        'name': passenger_name,
                        'type': 'Adult',
                        'ticket_number': flight.get('eticket', '')
                    })
                    added_passengers.add(passenger_name)
        
        logo_url = self._get_logo_path()
        
        # Generate HTML exactly matching the template
        html_content = f"""<!DOCTYPE html>
<html lang="en">
<head>
    <meta charset="UTF-8">
    <meta name="viewport" content="width=device-width, initial-scale=1.0">
    <title>Travel Voucher - {self.booking.reference_number}</title>
    <style>
        body {{
            font-family: 'Georgia', serif;
            margin: 0;
            padding: 20px;
            background-color: #f5f5f5;
            color: #333;
        }}
        .voucher-container {{
            max-width: 900px;
            margin: 0 auto;
            background: white;
            border: 1px solid #ddd;
        }}
        .company-header {{
            background: #ffffff;
            padding: 20px;
            color: #2c3e50;
            display: flex;
            align-items: center;
            justify-content: space-between;
            border-bottom: 3px solid #2E5A87;
        }}
        .company-logo {{
            height: 120px;
            width: auto;
        }}
        .company-info {{
            text-align: center;
            flex-grow: 1;
        }}
        .company-name {{
            font-size: 26px;
            font-weight: 600;
            margin: 0;
            font-family: 'Segoe UI', 'Helvetica Neue', Arial, sans-serif;
            color: #2E5A87;
            display: inline-block;
        }}
        .company-tagline {{
            font-size: 14px;
            margin: 8px 0 0 0;
            font-family: 'Segoe UI', 'Helvetica Neue', Arial, sans-serif;
            color: #2E5A87;
            font-weight: 600;
            display: block;
            text-align: center;
        }}
        .tagline-underline {{
            width: 200px;
            height: 3px;
            background: linear-gradient(135deg, #FFD700, #FFA500);
            margin: 5px auto 0 auto;
            border-radius: 2px;
        }}
        .section {{
            padding: 20px;
        }}
        .section-title {{
            font-size: 10px;
            font-weight: bold;
            color: #2E5A87;
            margin-bottom: 15px;
            border-bottom: 1px solid #ddd;
            padding-bottom: 5px;
            font-family: 'Georgia', serif;
        }}
        .info-table {{
            width: 100%;
            border-collapse: collapse;
            margin-bottom: 20px;
            font-family: 'Georgia', serif;
        }}
        .info-table td {{
            padding: 8px 10px;
            border-bottom: 1px solid #eee;
            font-size: 10px;
        }}
        .info-table .label {{
            font-weight: bold;
            width: 150px;
            background-color: #f8f9fa;
        }}
        .passenger-table {{
            width: 100%;
            border-collapse: collapse;
            margin-top: 5px;
            border: 1px solid #ddd;
        }}
        .passenger-table th {{
            background-color: #f8f9fa;
            padding: 6px 8px;
            text-align: left;
            font-weight: bold;
            border: 1px solid #ddd;
            font-size: 10px;
        }}
        .passenger-table td {{
            padding: 5px 8px;
            border: 1px solid #ddd;
            text-align: left;
            font-size: 10px;
        }}
        .flight-segment {{
            border: 1px solid #ddd;
            margin: 5px 0;
            padding: 8px;
            background-color: #f9f9f9;
        }}
        .passenger-ticket-info {{
            margin-top: 6px;
            padding: 4px 0;
            border-top: 1px solid #e0e0e0;
            background-color: #fff;
            border-radius: 3px;
        }}
        .passenger-trip-row {{
            display: flex;
            align-items: flex-start;
            gap: 20px;
        }}
        .trip-info-left {{
            color: #000;
            font-size: 11px;
            margin-bottom: 3px;
            font-family: 'Georgia', serif;
            flex: 1;
        }}
        .passenger-details-right {{
            flex: 1;
        }}
        .passenger-names {{
            color: #2E5A87;
            font-size: 10px;
            margin-bottom: 2px;
            font-family: 'Georgia', serif;
        }}
        .pnr-number {{
            color: #2E5A87;
            font-size: 10px;
            margin-bottom: 2px;
            background-color: #F0F8FF;
            padding: 1px 3px;
            border-radius: 2px;
            display: inline-block;
            font-family: 'Georgia', serif;
        }}
        .eticket-number {{
            color: #FFD700;
            background-color: #2E5A87;
            padding: 1px 3px;
            border-radius: 2px;
            font-size: 10px;
            display: inline-block;
            font-family: 'Georgia', serif;
        }}

        .flight-details {{
            display: flex;
            justify-content: space-between;
            align-items: center;
            background-color: white;
            padding: 10px;
            border-radius: 4px;
        }}
        .departure-section, .arrival-section {{
            flex: 1;
            text-align: center;
        }}
        .flight-middle {{
            flex: 1;
            text-align: center;
            padding: 0 10px;
        }}
        .section-label {{
            font-weight: bold;
            color: #666;
            margin-bottom: 3px;
            font-size: 10px;
            font-family: 'Georgia', serif;
        }}
        .airport-time {{
            font-size: 10px;
            font-weight: bold;
            margin-bottom: 3px;
            font-family: 'Georgia', serif;
        }}
        .flight-date {{
            color: #666;
            margin-bottom: 3px;
            font-size: 10px;
            font-family: 'Georgia', serif;
        }}
        .airport-code {{
            color: #666;
            font-size: 10px;
            font-family: 'Georgia', serif;
        }}
        .flight-type {{
            font-weight: bold;
            margin-bottom: 5px;
            font-size: 10px;
            font-family: 'Georgia', serif;
        }}
        .aircraft-icon {{
            font-size: 18px;
            margin: 10px 0;
        }}
        .baggage {{
            background-color: #333;
            color: white;
            padding: 5px 10px;
            border-radius: 3px;
            font-size: 10px;
            font-family: 'Georgia', serif;
        }}
        .hotel-header {{
            background-color: #f8f9fa;
            padding: 15px;
            border-radius: 5px;
            margin-bottom: 15px;
            border-left: 4px solid #2E5A87;
        }}
        .hotel-main-name {{
            font-size: 11px;
            font-weight: bold;
            color: #2E5A87;
            margin-bottom: 5px;
            font-family: 'Georgia', serif;
        }}
        .hotel-main-address {{
            font-size: 14px;
            color: #2E5A87;
            margin-bottom: 3px;
            font-family: 'Georgia', serif;
        }}
        .hotel-main-phone {{
            font-size: 12px;
            color: #666;
            font-family: 'Georgia', serif;
        }}
        .hotel-details-table {{
            width: 100%;
            border-collapse: collapse;
            margin-bottom: 20px;
            font-family: 'Georgia', serif;
        }}
        .hotel-details-table th, .hotel-details-table td {{
            border: 1px solid #ddd;
            padding: 8px;
            text-align: left;
            font-size: 12px;
            font-family: 'Georgia', serif;
        }}
        .hotel-details-table th {{
            background-color: #f5f5f5;
            font-weight: bold;
            font-size: 12px;
        }}
        .footer {{
            text-align: center;
            padding: 8px;
            background-color: #f8f9fa;
            border-top: 1px solid #ddd;
            font-family: 'Georgia', serif;
            font-size: 10px;
        }}
        .footer-title {{
            font-weight: bold;
            color: #2E5A87;
            margin-bottom: 5px;
            font-family: 'Georgia', serif;
            font-size: 12px;
        }}
        @media print {{
            body {{ background: white; padding: 0; }}
            .voucher-container {{ border: none; }}
        }}
    </style>
</head>
<body>
    <div class="voucher-container">
        <!-- Company Header with Arab Travel Group Branding -->
        <div class="company-header">
            <img src="{logo_url}" alt="Arabi Travel" class="company-logo">
            <div class="company-info">
                <h1 class="company-name">ARABI TRAVEL</h1>
                <p class="company-tagline">Travel Voucher</p>
                <div class="tagline-underline"></div>
            </div>
            <div style="width: 50px;"></div> <!-- Spacer for balance -->
        </div>
        
        <!-- Compact Booking Information Header -->
        <div style="background-color: #f8f9fa; padding: 8px; border: 1px solid #ddd; margin-bottom: 10px; font-size: 9px; font-family: 'Georgia', serif; display: flex; justify-content: space-between; align-items: center; flex-wrap: wrap;">
            <span><strong>ID:</strong> {self.booking.reference_number}</span>
            <span><strong>Date:</strong> {self.booking.created_at.strftime('%d-%m-%Y') if self.booking.created_at else 'N/A'}</span>
            <span><strong>PNR:</strong> XVSQ4V</span>
            <span><strong>Tel:</strong> {customer.phone if customer and customer.phone else '+97022956640'}</span>
            <span><strong>Email:</strong> {customer.email if customer and customer.email else 'info@arabtravel.ps'}</span>
        </div>
        
        <!-- Passenger List Section -->
        <div class="section">
            <div class="section-title">Passenger List</div>
            <table class="passenger-table">
                <thead>
                    <tr>
                        <th>Name</th>
                        <th>Type</th>
                        <th>Ticket No</th>
                    </tr>
                </thead>
                <tbody>"""
        
        # Add passenger rows using passengers list
        if passengers_list:
            for i, passenger in enumerate(passengers_list):
                html_content += f"""
                    <tr>
                        <td>{passenger['name']}</td>
                        <td>{passenger['type']}</td>
                        <td>{passenger.get('ticket_number', 'TBD')}</td>
                    </tr>"""
        else:
            html_content += """
                    <tr>
                        <td>No passenger data available</td>
                        <td>-</td>
                        <td>-</td>
                    </tr>"""
        
        html_content += """
                </tbody>
            </table>
        </div>"""
        
        # Flights Section (if flights exist)
        if flights:
            html_content += """
        <div class="section">
            <div class="section-title">Flights</div>"""
            
            # Process each flight from the normalized data
            for i, flight in enumerate(flights):
                trip_number = i + 1
                # Extract flight data from normalized structure
                flight_number = str(flight.get('flight_number', '')).strip()
                pnr = str(flight.get('pnr', '')).strip()
                departure = str(flight.get('departure', '')).strip()
                arrival = str(flight.get('arrival', '')).strip()
                aircraft = str(flight.get('aircraft', '')).strip()
                travel_class = str(flight.get('class', 'Economy')).strip()
                passengers = flight.get('passengers', [])
                eticket = str(flight.get('eticket', '')).strip()
                
                html_content += f"""
            <div class="flight-segment">
                <h4>Flight {trip_number}: {flight_number}</h4>
                <div class="flight-details">
                    <div><strong>PNR:</strong> {pnr}</div>
                    <div><strong>Departure:</strong> {departure}</div>
                    <div><strong>Arrival:</strong> {arrival}</div>
                    <div><strong>Class:</strong> {travel_class}</div>
                    <div><strong>Aircraft:</strong> {aircraft}</div>
                    <div><strong>E-Ticket:</strong> {eticket}</div>
                    <div><strong>Passengers:</strong> {', '.join(passengers) if passengers else 'N/A'}</div>
                </div>
            </div>"""
            
            html_content += """
        </div>"""
        
        # Hotels Section (if hotels exist)
        if hotels:
            html_content += """
        <div class="section">
            <div class="section-title">Hotels</div>"""
            
            for i, hotel in enumerate(hotels):
                hotel_number = i + 1
                name = str(hotel.get('name', '')).strip()
                confirmation_ref = str(hotel.get('confirmation_reference', '')).strip()
                address = str(hotel.get('address', '')).strip()
                phone = str(hotel.get('phone', '')).strip()
                checkin_date = str(hotel.get('checkin_date', '')).strip()
                checkout_date = str(hotel.get('checkout_date', '')).strip()
                nights = str(hotel.get('nights', '')).strip()
                room_type = str(hotel.get('room_type', '')).strip()
                meal_plan = str(hotel.get('meal_plan', '')).strip()
                total_rooms = str(hotel.get('total_room_count', '')).strip()
                lead_passengers = hotel.get('lead_passengers', [])
                
                html_content += f"""
            <div class="hotel-segment">
                <h4>Hotel {hotel_number}: {name}</h4>
                <div class="hotel-details">
                    <div><strong>Address:</strong> {address}</div>
                    <div><strong>Phone:</strong> {phone}</div>
                    <div><strong>Confirmation:</strong> {confirmation_ref}</div>
                    <div><strong>Check-in:</strong> {checkin_date}</div>
                    <div><strong>Check-out:</strong> {checkout_date}</div>
                    <div><strong>Nights:</strong> {nights}</div>
                    <div><strong>Room Type:</strong> {room_type}</div>
                    <div><strong>Meal Plan:</strong> {meal_plan}</div>
                    <div><strong>Rooms:</strong> {total_rooms}</div>
                    <div><strong>Guests:</strong> {', '.join(lead_passengers) if lead_passengers else 'N/A'}</div>
                </div>
            </div>"""
            
            html_content += """
        </div>"""
        
        # Footer
        html_content += f"""
        <div class="section">
            <div class="section-title">Important Information</div>
            <p>Please ensure all travel documents are valid for the duration of your trip.</p>
            <p>This voucher serves as confirmation of your booking with Arab Travel Group.</p>
            <p>For assistance, contact us at sales@arabtravel.ps | +97022956640</p>
        </div>
    </div>
</body>
</html>"""
        
        return html_content
    
    def _generate_pdf_reportlab(self):
        """Fallback PDF generation using reportlab"""
        from reportlab.lib.pagesizes import A4
        from reportlab.platypus import SimpleDocTemplate, Paragraph, Spacer, Table, TableStyle
        from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
        from reportlab.lib.units import inch
        from reportlab.lib import colors
        from reportlab.lib.enums import TA_CENTER, TA_LEFT
        
        buffer = BytesIO()
        doc = SimpleDocTemplate(buffer, pagesize=A4, rightMargin=72, leftMargin=72, topMargin=72, bottomMargin=18)
        
        # Get styles
        styles = getSampleStyleSheet()
        title_style = ParagraphStyle(
            'CustomTitle',
            parent=styles['Heading1'],
            fontSize=18,
            textColor=colors.HexColor('#2E5A87'),
            alignment=TA_CENTER,
            spaceAfter=20
        )
        
        # Build content
        content = []
        
        # Header
        content.append(Paragraph("Arab Travel Group", title_style))
        content.append(Paragraph(f"Travel Voucher - {self.booking.reference_number}", styles['Heading2']))
        content.append(Spacer(1, 20))
        
        # Customer info
        if hasattr(self.booking, 'customer') and self.booking.customer:
            customer = self.booking.customer
            content.append(Paragraph(f"<b>Customer:</b> {customer.first_name} {customer.last_name}", styles['Normal']))
            if customer.email:
                content.append(Paragraph(f"<b>Email:</b> {customer.email}", styles['Normal']))
            if customer.phone:
                content.append(Paragraph(f"<b>Phone:</b> {customer.phone}", styles['Normal']))
            content.append(Spacer(1, 20))
        
        # Services
        for service in self.booking.service_items:
            if service.status == 'CONFIRMED':
                content.append(Paragraph(f"<b>{service.service_type}:</b> {service.description}", styles['Normal']))
                content.append(Paragraph(f"Dates: {service.start_date} to {service.end_date}", styles['Normal']))
                content.append(Spacer(1, 10))
        
        # Footer
        content.append(Spacer(1, 30))
        content.append(Paragraph("Arab Travel Group - Professional Travel Services", styles['Normal']))
        content.append(Paragraph("sales@arabtravel.ps | www.arabtravel.ps | +97022956640", styles['Normal']))
        
        # Build PDF
        doc.build(content)
        buffer.seek(0)
        return buffer
