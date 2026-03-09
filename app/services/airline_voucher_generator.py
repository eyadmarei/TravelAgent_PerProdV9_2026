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
from docx import Document
from docx.shared import Inches, Pt
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.enum.table import WD_TABLE_ALIGNMENT
from docx.oxml.parser import OxmlElement
from docx.oxml.ns import qn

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
                    departure_airport = segment.get('departure_airport', '')
                    arrival_airport = segment.get('arrival_airport', '')
                    
                    # Get all passenger data for this segment
                    passenger_names = segment.get('passenger_names', flight_data.get('passenger_names', []))
                    passenger_types = segment.get('passenger_types', flight_data.get('passenger_types', []))
                    ticket_numbers = segment.get('ticket_numbers', flight_data.get('ticket_numbers', []))
                    
                    # Build passenger list with names, types, and ticket numbers
                    passengers_with_tickets = []
                    for idx, name in enumerate(passenger_names):
                        passenger_type = passenger_types[idx] if idx < len(passenger_types) else 'Adult'
                        ticket_number = ticket_numbers[idx] if idx < len(ticket_numbers) else ''
                        passengers_with_tickets.append({
                            'name': name,
                            'type': passenger_type,
                            'ticket_number': ticket_number
                        })
                    
                    # For backward compatibility, also keep first ticket as eticket
                    first_ticket = ticket_numbers[0] if ticket_numbers else ''
                    
                    flight_dict = {
                        'flight_number': f"{segment.get('airline', '')} {segment.get('flight_number', '')}".strip(),
                        'route': f"{departure_airport} → {arrival_airport}".strip(' →'),
                        'departure_airport': departure_airport,
                        'arrival_airport': arrival_airport,
                        'departure_terminal': segment.get('departure_terminal', ''),
                        'arrival_terminal': segment.get('arrival_terminal', ''),
                        'pnr': segment.get('pnr', ''),
                        'eticket': first_ticket,
                        'ticket_number': first_ticket,
                        'departure': f"{segment.get('flight_date', '')} {segment.get('departure_time', '')}".strip(),
                        'arrival': f"{segment.get('flight_date', '')} {segment.get('arrival_time', '')}".strip(),
                        'class': segment.get('travel_class', 'Economy'),
                        'aircraft': segment.get('aircraft_type', ''),
                        'baggage': segment.get('baggage_allowance') or flight_data.get('baggage_allowance', ''),
                        'passengers': passengers_with_tickets,  # Now includes ticket numbers
                        'notes': flight_data.get('notes', '')  # Flight notes/special instructions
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
                            'lead_passengers': hotel.get('lead_passengers', []),
                            'rooms': hotel.get('rooms', []),
                            'notes': hotel.get('notes', '')
                        }
                        hotels.append(hotel_dict)
            
            # Extract transport data
            transport_data = self._extract_transport_data(service_items)
            transports = []
            
            if transport_data and isinstance(transport_data, list):
                transports = transport_data
            
            # Extract visa data
            visa_data = self._extract_visa_data(service_items)
            visas = []
            
            if visa_data and isinstance(visa_data, list):
                visas = visa_data
            
            result = {
                'flights': flights,
                'hotels': hotels,
                'transports': transports,
                'visas': visas,
                'customer': self.booking.customer if hasattr(self.booking, 'customer') else None
            }
            
            logging.info(f"EXTRACT DEBUG: Final result: {len(flights)} flights, {len(hotels)} hotels, {len(transports)} transports, {len(visas)} visas")
            return result
            
        except Exception as e:
            logging.error(f"Error extracting voucher data: {e}")
            import traceback
            logging.error(f"Traceback: {traceback.format_exc()}")
            return {'flights': [], 'hotels': [], 'transports': [], 'visas': [], 'customer': None}
    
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
                'checkin_date': service_item.start_date.strftime('%d %b %Y') if service_item.start_date else '',
                'checkout_date': service_item.end_date.strftime('%d %b %Y') if service_item.end_date else '',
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
        """Get the correct logo path for PDF generation (absolute file path for WeasyPrint)"""
        import os
        static_dir = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), 'static')
        logo_path = os.path.join(static_dir, 'arab_travel_logo.png')
        if os.path.exists(logo_path):
            return f'file://{logo_path}'
        return "/static/arab_travel_logo.png"
    
    def generate_html(self):
        """Generate voucher HTML matching the exact template layout"""
        # Use specific service item if provided, otherwise use all service items
        if self.service_item:
            service_items = [self.service_item]
        else:
            service_items = list(self.booking.service_items)
        
        customer = self.booking.customer if hasattr(self.booking, 'customer') else None
        
        # Extract actual booking data
        flight_data = self._extract_flight_data(service_items)
        hotel_data = self._extract_hotel_data(service_items)
        passenger_data = self._prepare_passenger_data(customer)
        
        # Initialize header customer info from the actual customer
        header_customer_name = customer.name.title() if customer and customer.name else "Customer Name"
        header_customer_email = customer.email if customer else "customer@email.com"  
        header_customer_phone = customer.phone if customer else "+970000000"
        
        # **APPLY SESSION-STORED EDITS** - This fixes the "edits not taking effect" issue
        from flask import session
        session_key = f'voucher_updates_{self.booking.id}'
        if session_key in session:
            voucher_updates = session[session_key]
            
            # Apply customer edits from nested structure
            if 'customer' in voucher_updates:
                customer_edits = voucher_updates['customer']
                if 'name' in customer_edits:
                    header_customer_name = customer_edits['name']
                if 'email' in customer_edits:
                    header_customer_email = customer_edits['email']
                if 'phone' in customer_edits:
                    header_customer_phone = customer_edits['phone']
            
            # Apply flight edits from nested structure
            if 'flights' in voucher_updates and flight_data:
                # flight_data structure: {'segments': [...]}
                if 'segments' in flight_data and flight_data['segments']:
                    for i, flight_edit in enumerate(voucher_updates['flights']):
                        if i < len(flight_data['segments']):
                            # Apply each flight field from the edits to the segments
                            for field, value in flight_edit.items():
                                if field in flight_data['segments'][i]:
                                    flight_data['segments'][i][field] = value
            
            # Apply hotel edits from nested structure
            if 'hotels' in voucher_updates and hotel_data:
                # hotel_data structure: {'multiple_hotels': [...]}
                if 'multiple_hotels' in hotel_data and hotel_data['multiple_hotels']:
                    for i, hotel_edit in enumerate(voucher_updates['hotels']):
                        if i < len(hotel_data['multiple_hotels']):
                            # Apply each hotel field from the edits to the multiple_hotels
                            for field, value in hotel_edit.items():
                                if field in hotel_data['multiple_hotels'][i]:
                                    hotel_data['multiple_hotels'][i][field] = value
        else:
            logging.info(f"EDIT APPLY: No session edits found for booking {self.booking.id}")
        
        logo_url = self._get_logo_path()
        
        # Get company configuration
        from app.config import CompanyConfig
        company_config = CompanyConfig.get_all_config()
        company_name = company_config['name']
        company_tagline = company_config['tagline']
        banking_info = company_config['banking_info']
        contact_info = f"{company_config['email']} | {company_config['website']} | {company_config['phone']} | {company_config['address']}"
        
        # Generate HTML exactly matching the template
        html_content = f"""<!DOCTYPE html>
<html lang="en">
<head>
    <meta charset="UTF-8">
    <meta name="viewport" content="width=device-width, initial-scale=1.0">
    <title>Travel Voucher - {self.booking.reference_number}</title>
    <style>
        * {{
            margin: 0;
            padding: 0;
            box-sizing: border-box;
        }}
        body {{
            font-family: 'Inter', 'Segoe UI', -apple-system, sans-serif;
            margin: 0;
            padding: 12mm;
            background-color: #F7F8FA;
            color: #111827;
            font-size: 11px;
            line-height: 1.5;
        }}
        .voucher-container {{
            max-width: 210mm;
            margin: 0 auto;
            background: #ffffff;
            border: 1px solid #E5E7EB;
        }}
        .voucher-header {{
            background: #0B1F3B;
            padding: 20px 24px;
            display: flex;
            justify-content: space-between;
            align-items: center;
        }}
        .header-left {{
            display: flex;
            align-items: center;
            gap: 16px;
        }}
        .company-logo {{
            height: 50px;
            width: auto;
            background: white;
            padding: 6px 10px;
            border-radius: 4px;
        }}
        .company-details {{
            color: #ffffff;
        }}
        .company-name {{
            font-size: 18px;
            font-weight: 700;
            margin: 0 0 4px 0;
            color: #ffffff;
        }}
        .company-contact {{
            font-size: 10px;
            color: rgba(255,255,255,0.8);
        }}
        .header-right {{
            text-align: right;
            color: #ffffff;
        }}
        .voucher-number {{
            font-size: 13px;
            font-weight: 700;
            margin-bottom: 4px;
        }}
        .voucher-meta {{
            font-size: 10px;
            color: rgba(255,255,255,0.8);
        }}
        .status-badge {{
            display: inline-block;
            padding: 4px 12px;
            border-radius: 20px;
            font-size: 10px;
            font-weight: 600;
            text-transform: uppercase;
            letter-spacing: 0.5px;
            margin-top: 8px;
        }}
        .status-confirmed {{
            background: #16A34A;
            color: #ffffff;
        }}
        .status-pending {{
            background: #F59E0B;
            color: #ffffff;
        }}
        .status-cancelled {{
            background: #DC2626;
            color: #ffffff;
        }}
        .section {{
            padding: 16px 24px;
            border-bottom: 1px solid #E5E7EB;
        }}
        .section:last-of-type {{
            border-bottom: none;
        }}
        .section-title {{
            font-size: 13px;
            font-weight: 700;
            color: #0B1F3B;
            margin-bottom: 12px;
            padding-bottom: 6px;
            border-bottom: 2px solid #E5E7EB;
            text-transform: uppercase;
            letter-spacing: 0.5px;
        }}
        .card {{
            background: #F7F8FA;
            border: 1px solid #E5E7EB;
            border-radius: 6px;
            padding: 16px;
            margin-bottom: 12px;
        }}
        .card:last-child {{
            margin-bottom: 0;
        }}
        .card-title {{
            font-size: 12px;
            font-weight: 700;
            color: #0B1F3B;
            margin-bottom: 8px;
        }}
        .info-grid {{
            display: grid;
            grid-template-columns: repeat(auto-fit, minmax(180px, 1fr));
            gap: 12px;
        }}
        .info-item {{
            display: flex;
            flex-direction: column;
            gap: 2px;
        }}
        .info-label {{
            font-size: 10px;
            color: #6B7280;
            text-transform: uppercase;
            letter-spacing: 0.3px;
        }}
        .info-value {{
            font-size: 11px;
            color: #111827;
            font-weight: 500;
        }}
        .data-table {{
            width: 100%;
            border-collapse: collapse;
            font-size: 10.5px;
        }}
        .data-table th {{
            background: #F3F4F6;
            color: #0B1F3B;
            padding: 10px 12px;
            text-align: left;
            font-weight: 600;
            font-size: 10px;
            text-transform: uppercase;
            letter-spacing: 0.3px;
            border-bottom: 1px solid #E5E7EB;
        }}
        .data-table td {{
            padding: 10px 12px;
            border-bottom: 1px solid #E5E7EB;
            vertical-align: top;
        }}
        .data-table tr:nth-child(odd) td {{
            background: #ffffff;
        }}
        .data-table tr:nth-child(even) td {{
            background: #FAFAFA;
        }}
        .data-table tr:last-child td {{
            border-bottom: none;
        }}
        .text-right {{
            text-align: right;
        }}
        .text-center {{
            text-align: center;
        }}
        .flight-card {{
            background: #ffffff;
            border: 1px solid #E5E7EB;
            border-radius: 6px;
            margin-bottom: 12px;
            overflow: hidden;
        }}
        .flight-card-header {{
            background: #F3F4F6;
            padding: 10px 16px;
            display: flex;
            justify-content: space-between;
            align-items: center;
            border-bottom: 1px solid #E5E7EB;
        }}
        .flight-info {{
            font-size: 12px;
            font-weight: 600;
            color: #0B1F3B;
        }}
        .pnr-badge {{
            background: #0B1F3B;
            color: #ffffff;
            padding: 4px 10px;
            border-radius: 4px;
            font-size: 10px;
            font-weight: 600;
        }}
        .flight-route {{
            padding: 16px;
            display: flex;
            align-items: center;
            justify-content: space-between;
        }}
        .route-point {{
            text-align: center;
            flex: 1;
        }}
        .route-time {{
            font-size: 18px;
            font-weight: 700;
            color: #0B1F3B;
        }}
        .route-date {{
            font-size: 10px;
            color: #6B7280;
            margin-top: 2px;
        }}
        .route-airport {{
            font-size: 11px;
            color: #111827;
            margin-top: 4px;
        }}
        .route-connector {{
            flex: 2;
            text-align: center;
            padding: 0 20px;
        }}
        .route-line {{
            display: flex;
            align-items: center;
            justify-content: center;
            gap: 8px;
        }}
        .route-line-bar {{
            flex: 1;
            height: 2px;
            background: #E5E7EB;
        }}
        .route-plane {{
            color: #F36B21;
            font-size: 16px;
        }}
        .route-duration {{
            font-size: 10px;
            color: #6B7280;
            margin-top: 4px;
        }}
        .flight-details-row {{
            background: #F7F8FA;
            padding: 10px 16px;
            display: flex;
            gap: 24px;
            flex-wrap: wrap;
            font-size: 10px;
            color: #6B7280;
            border-top: 1px solid #E5E7EB;
        }}
        .flight-detail-item {{
            display: flex;
            gap: 6px;
        }}
        .flight-detail-item strong {{
            color: #111827;
        }}
        .flight-segment {{
            background: #ffffff;
            border: 1px solid #E5E7EB;
            border-radius: 8px;
            margin-bottom: 16px;
            padding: 16px;
        }}
        .flight-details {{
            display: flex;
            justify-content: space-between;
            align-items: flex-start;
            gap: 20px;
        }}
        .departure-section, .arrival-section {{
            flex: 1;
            text-align: center;
        }}
        .flight-middle {{
            flex: 1;
            text-align: center;
            display: flex;
            flex-direction: column;
            align-items: center;
            gap: 4px;
        }}
        .section-label {{
            font-size: 10px;
            color: #6B7280;
            text-transform: uppercase;
            font-weight: 600;
            margin-bottom: 4px;
        }}
        .airport-time {{
            font-size: 16px;
            font-weight: 700;
            color: #0B1F3B;
        }}
        .airport-code {{
            font-size: 10px;
            color: #6B7280;
            margin-top: 2px;
        }}
        .terminal-info {{
            font-size: 9px;
            color: #F36B21;
            font-weight: 600;
            margin-top: 4px;
        }}
        .flight-type {{
            font-size: 10px;
            color: #6B7280;
        }}
        .aircraft-icon {{
            font-size: 24px;
            color: #F36B21;
        }}
        .flight-airline {{
            font-size: 12px;
            font-weight: 700;
            color: #0B1F3B;
        }}
        .aircraft-info {{
            font-size: 9px;
            color: #6B7280;
        }}
        .baggage {{
            font-size: 10px;
            color: #16A34A;
            font-weight: 600;
        }}
        .travel-class {{
            font-size: 10px;
            color: #0B1F3B;
            font-weight: 500;
        }}
        .duration-info {{
            font-size: 9px;
            color: #6B7280;
        }}
        .passenger-ticket-info {{
            margin-top: 12px;
            padding-top: 12px;
            border-top: 1px solid #E5E7EB;
            font-size: 11px;
        }}
        .passenger-trip-row {{
            display: flex;
            justify-content: space-between;
            gap: 20px;
        }}
        .trip-info-left {{
            flex: 1;
            font-size: 11px;
            color: #111827;
        }}
        .passenger-details-right {{
            flex: 2;
            text-align: right;
        }}
        .passenger-names {{
            font-size: 10px;
            color: #374151;
            line-height: 1.6;
        }}
        .pnr-number {{
            font-size: 11px;
            color: #0B1F3B;
            margin-top: 8px;
        }}
        .hotel-card {{
            background: #ffffff;
            border: 1px solid #E5E7EB;
            border-radius: 6px;
            margin-bottom: 12px;
            overflow: hidden;
        }}
        .hotel-card-header {{
            padding: 14px 16px;
            border-bottom: 1px solid #E5E7EB;
        }}
        .hotel-name {{
            font-size: 14px;
            font-weight: 700;
            color: #0B1F3B;
            margin-bottom: 4px;
        }}
        .hotel-address {{
            font-size: 10px;
            color: #6B7280;
        }}
        .hotel-details-grid {{
            padding: 14px 16px;
            display: grid;
            grid-template-columns: repeat(auto-fit, minmax(120px, 1fr));
            gap: 12px;
        }}
        .notes-box {{
            background: #FEF3C7;
            border: 1px solid #F59E0B;
            border-radius: 6px;
            padding: 12px 16px;
            margin-top: 12px;
        }}
        .notes-title {{
            font-size: 11px;
            font-weight: 600;
            color: #92400E;
            margin-bottom: 6px;
        }}
        .notes-content {{
            font-size: 10px;
            color: #78350F;
            line-height: 1.5;
        }}
        .policy-box {{
            background: #F3F4F6;
            border: 1px solid #E5E7EB;
            border-radius: 6px;
            padding: 12px 16px;
            margin-top: 12px;
        }}
        .policy-title {{
            font-size: 11px;
            font-weight: 600;
            color: #374151;
            margin-bottom: 6px;
        }}
        .policy-content {{
            font-size: 10px;
            color: #6B7280;
            line-height: 1.5;
        }}
        .voucher-footer {{
            background: #F7F8FA;
            padding: 16px 24px;
            border-top: 1px solid #E5E7EB;
            text-align: center;
        }}
        .footer-company {{
            font-size: 12px;
            font-weight: 600;
            color: #0B1F3B;
            margin-bottom: 4px;
        }}
        .footer-contact {{
            font-size: 10px;
            color: #6B7280;
        }}
        .highlight-orange {{
            color: #F36B21;
            font-weight: 600;
        }}
        @media print {{
            body {{
                background: white;
                padding: 0;
                margin: 12mm;
                overflow: visible !important;
            }}
            .voucher-container {{
                box-shadow: none;
                border: none;
                overflow: visible !important;
                height: auto !important;
                max-height: none !important;
            }}
            .section {{
                page-break-inside: avoid;
                overflow: visible !important;
            }}
            .flight-card, .hotel-card {{
                overflow: visible !important;
                page-break-inside: avoid;
            }}
            .data-table {{
                page-break-inside: auto;
            }}
            .data-table tr {{
                page-break-inside: avoid;
            }}
            .data-table thead {{
                display: table-header-group;
            }}
            * {{
                -webkit-print-color-adjust: exact !important;
                print-color-adjust: exact !important;
            }}
        }}
    </style>
</head>
<body>
    <div class="voucher-container">
        <!-- Voucher Header -->
        <div class="voucher-header">
            <div class="header-left">
                <img src="{logo_url}" alt="Company Logo" class="company-logo">
                <div class="company-details">
                    <h1 class="company-name">{company_name}</h1>
                    <div class="company-contact">{contact_info}</div>
                </div>
            </div>
            <div class="header-right">
                <div class="voucher-number">Voucher #{self.booking.reference_number}</div>
                <div class="voucher-meta">Issue Date: {self.booking.created_at.strftime('%d %b %Y') if self.booking.created_at else 'N/A'}</div>
                <span class="status-badge status-confirmed">Confirmed</span>
            </div>
        </div>
        
        <!-- Guest Details Section -->
        <div class="section">
            <div class="section-title">Guest Details</div>
            <div class="card">
                <div class="info-grid">
                    <div class="info-item">
                        <span class="info-label">Guest Name</span>
                        <span class="info-value">{header_customer_name}</span>
                    </div>
                    <div class="info-item">
                        <span class="info-label">Contact</span>
                        <span class="info-value">{header_customer_phone}</span>
                    </div>
                    <div class="info-item">
                        <span class="info-label">Email</span>
                        <span class="info-value">{header_customer_email}</span>
                    </div>
                </div>
            </div>
        </div>
        
        <!-- Passenger List Section -->
        <div class="section">
            <div class="section-title">Passengers</div>
            <table class="data-table">
                <thead>
                    <tr>
                        <th>Name</th>
                        <th>Type</th>
                        <th>Ticket Number</th>
                    </tr>
                </thead>
                <tbody>"""
        
        # Add passenger rows using real data from confirmations
        if passenger_data:
            for i, passenger in enumerate(passenger_data):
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
        
        # Flights Section (if flight data exists)
        if flight_data:
            html_content += f"""
        <div class="section">
            <div class="section-title">Flights</div>"""
            
            # Handle multi-segment flight data with the new format
            if 'segments' in flight_data and flight_data['segments']:
                # Process each flight segment in the reference format
                for i, segment in enumerate(flight_data['segments']):
                    trip_number = i + 1
                    # Extract and ensure we have valid airport data
                    departure_airport = str(segment.get('departure_airport', '')).strip()
                    arrival_airport = str(segment.get('arrival_airport', '')).strip()
                    pnr = str(segment.get('pnr', '')).strip()
                    airline = str(segment.get('airline', '')).strip()
                    flight_number = str(segment.get('flight_number', '')).strip()
                    flight_date = str(segment.get('flight_date', '')).strip()
                    departure_time = str(segment.get('departure_time', '')).strip()
                    arrival_time = str(segment.get('arrival_time', '')).strip()
                    
                    # Get airport codes for display - extract 3-letter codes properly
                    dep_code = ''
                    arr_code = ''
                    
                    # For departure airport
                    if 'Queen Alia' in departure_airport or 'Amman' in departure_airport:
                        dep_code = 'AMM'
                    elif 'Abu Dhabi' in departure_airport or 'Dhabi' in departure_airport:
                        dep_code = 'AUH'
                    elif 'Doha' in departure_airport or 'Hamad' in departure_airport:
                        dep_code = 'DOH'
                    elif 'Dubai' in departure_airport:
                        dep_code = 'DXB'
                    elif 'Cairo' in departure_airport:
                        dep_code = 'CAI'
                    elif 'Istanbul' in departure_airport:
                        dep_code = 'IST'
                    elif 'London' in departure_airport:
                        dep_code = 'LHR'
                    elif 'Antalya' in departure_airport:
                        dep_code = 'AYT'
                    elif 'Trabzon' in departure_airport:
                        dep_code = 'TZX'
                    elif 'Bodrum' in departure_airport:
                        dep_code = 'BJV'
                    elif 'Dalaman' in departure_airport:
                        dep_code = 'DLM'
                    elif 'Izmir' in departure_airport:
                        dep_code = 'ADB'
                    elif 'Ankara' in departure_airport:
                        dep_code = 'ESB'
                    elif 'Gaziantep' in departure_airport:
                        dep_code = 'GZT'
                    elif 'Kayseri' in departure_airport:
                        dep_code = 'ASR'
                    elif 'Adana' in departure_airport:
                        dep_code = 'ADA'
                    elif 'Riyadh' in departure_airport:
                        dep_code = 'RUH'
                    elif 'Jeddah' in departure_airport:
                        dep_code = 'JED'
                    elif 'Kuwait' in departure_airport:
                        dep_code = 'KWI'
                    elif 'Bahrain' in departure_airport:
                        dep_code = 'BAH'
                    elif 'Muscat' in departure_airport:
                        dep_code = 'MCT'
                    else:
                        # Fallback: look for 3-letter uppercase codes in the text
                        import re
                        codes = re.findall(r'\b[A-Z]{3}\b', departure_airport)
                        dep_code = codes[0] if codes else departure_airport[:3].upper()
                    
                    # For arrival airport
                    if 'Queen Alia' in arrival_airport or 'Amman' in arrival_airport:
                        arr_code = 'AMM'
                    elif 'Abu Dhabi' in arrival_airport or 'Dhabi' in arrival_airport:
                        arr_code = 'AUH'
                    elif 'Doha' in arrival_airport or 'Hamad' in arrival_airport:
                        arr_code = 'DOH'
                    elif 'Dubai' in arrival_airport:
                        arr_code = 'DXB'
                    elif 'Cairo' in arrival_airport:
                        arr_code = 'CAI'
                    elif 'Istanbul' in arrival_airport:
                        arr_code = 'IST'
                    elif 'London' in arrival_airport:
                        arr_code = 'LHR'
                    elif 'Antalya' in arrival_airport:
                        arr_code = 'AYT'
                    elif 'Trabzon' in arrival_airport:
                        arr_code = 'TZX'
                    elif 'Bodrum' in arrival_airport:
                        arr_code = 'BJV'
                    elif 'Dalaman' in arrival_airport:
                        arr_code = 'DLM'
                    elif 'Izmir' in arrival_airport:
                        arr_code = 'ADB'
                    elif 'Ankara' in arrival_airport:
                        arr_code = 'ESB'
                    elif 'Gaziantep' in arrival_airport:
                        arr_code = 'GZT'
                    elif 'Kayseri' in arrival_airport:
                        arr_code = 'ASR'
                    elif 'Adana' in arrival_airport:
                        arr_code = 'ADA'
                    elif 'Riyadh' in arrival_airport:
                        arr_code = 'RUH'
                    elif 'Jeddah' in arrival_airport:
                        arr_code = 'JED'
                    elif 'Kuwait' in arrival_airport:
                        arr_code = 'KWI'
                    elif 'Bahrain' in arrival_airport:
                        arr_code = 'BAH'
                    elif 'Muscat' in arrival_airport:
                        arr_code = 'MCT'
                    else:
                        # Fallback: look for 3-letter uppercase codes in the text
                        import re
                        codes = re.findall(r'\b[A-Z]{3}\b', arrival_airport)
                        arr_code = codes[0] if codes else arrival_airport[:3].upper()
                    
                    # Get passenger names, ticket numbers array, and PNR for this specific segment
                    segment_passengers = segment.get('passenger_names', [])
                    segment_ticket_numbers = segment.get('ticket_numbers', [])
                    segment_pnr = segment.get('pnr', '')
                    
                    # Build passenger and ticket info display with trip information on the left
                    passenger_ticket_info = ""
                    if segment_passengers or segment_ticket_numbers or segment_pnr:
                        passenger_ticket_info = '<div class="passenger-ticket-info">'
                        
                        # Create a row with trip info on left and passenger details on right
                        passenger_ticket_info += '<div class="passenger-trip-row">'
                        
                        # Left side: Trip information in black with full airport names
                        passenger_ticket_info += f'<div class="trip-info-left"><strong>Trip {trip_number}</strong> ({departure_airport} to {arrival_airport}), {airline} {flight_number}</div>'
                        
                        # Right side: Passenger details
                        passenger_ticket_info += '<div class="passenger-details-right">'
                        
                        # Display passengers with their individual ticket numbers and types lined up
                        if segment_passengers:
                            passenger_ticket_info += '<div class="passenger-names"><strong>Passengers:</strong><br>'
                            segment_passenger_types = segment.get('passenger_types', [])
                            for i, passenger_name in enumerate(segment_passengers):
                                # Get corresponding ticket number for this passenger
                                ticket_number = ''
                                if i < len(segment_ticket_numbers) and segment_ticket_numbers[i]:
                                    ticket_number = f' (Ticket: {segment_ticket_numbers[i]})'
                                
                                # Get passenger type (default to Adult if not provided)
                                passenger_type = 'Adult'
                                if i < len(segment_passenger_types) and segment_passenger_types[i]:
                                    passenger_type = segment_passenger_types[i]
                                
                                passenger_ticket_info += f'• {passenger_name} ({passenger_type}){ticket_number}<br>'
                            passenger_ticket_info += '</div>'
                        
                        # Display PNR in bold
                        if segment_pnr:
                            passenger_ticket_info += f'<div class="pnr-number"><strong>PNR: {segment_pnr}</strong></div>'
                        
                        passenger_ticket_info += '</div></div></div>'
                    
                    # Extract additional segment data - only show if data exists
                    travel_class = str(segment.get('travel_class', '')).strip()
                    baggage = str(segment.get('baggage_allowance', '')).strip()
                    departure_terminal = str(segment.get('departure_terminal', segment.get('terminal', ''))).strip()
                    arrival_terminal = str(segment.get('arrival_terminal', '')).strip()
                    aircraft = str(segment.get('aircraft_type', '')).strip()
                    connection_type = str(segment.get('connection_type', '')).strip()
                    duration = str(segment.get('duration', '')).strip()
                    
                    # Build conditional display elements - only show if data exists
                    dep_terminal_display = f'<div class="terminal-info">Terminal: {departure_terminal}</div>' if departure_terminal else ''
                    arr_terminal_display = f'<div class="terminal-info">Terminal: {arrival_terminal}</div>' if arrival_terminal else ''
                    aircraft_display = f'<div class="aircraft-info">{aircraft}</div>' if aircraft else ''
                    duration_display = f'<div class="duration-info">{duration}</div>' if duration else ''
                    baggage_display = f'<div class="baggage">Baggage: {baggage}</div>' if baggage else ''
                    travel_class_display = f'<div class="travel-class">{travel_class}</div>' if travel_class else ''
                    connection_display = f'<div class="flight-type">{connection_type}</div>' if connection_type else ''
                    
                    html_content += f"""
            <div class="flight-segment">
                <div class="flight-details">
                    <div class="departure-section">
                        <div class="section-label">Departure</div>
                        <div class="airport-time">{dep_code} | {departure_time}</div>
                        <div class="flight-date">{flight_date}</div>
                        <div class="airport-code">{departure_airport}</div>
                        {dep_terminal_display}
                    </div>
                    <div class="flight-middle">
                        {connection_display}
                        <div class="aircraft-icon">✈</div>
                        <div class="flight-airline">{airline} {flight_number}</div>
                        {aircraft_display}
                        {baggage_display}
                        {travel_class_display}
                        {duration_display}
                    </div>
                    <div class="arrival-section">
                        <div class="section-label">Arrival</div>
                        <div class="airport-time">{arr_code} | {arrival_time}</div>
                        <div class="flight-date">{flight_date}</div>
                        <div class="airport-code">{arrival_airport}</div>
                        {arr_terminal_display}
                    </div>
                </div>
                {passenger_ticket_info}
            </div>"""
            
            html_content += """
        </div>"""
        
        # Hotels Section (if hotel data exists)
        if hotel_data:
            # Check if we have multiple hotels
            if 'multiple_hotels' in hotel_data:
                print(f"DEBUG: Processing {hotel_data['hotel_count']} separate hotels")
                hotels_list = hotel_data['multiple_hotels']
                
                # Generate section for each hotel separately
                for hotel_index, single_hotel in enumerate(hotels_list):
                    html_content += f"""
        <div class="section">
            <div class="section-title">Hotel {hotel_index + 1}</div>
            <div class="hotel-header">
                <div class="hotel-main-name">{single_hotel.get('name', 'Hotel Name')}</div>
                <div class="hotel-main-address">{single_hotel.get('address', 'Hotel Address')}</div>
                <div class="hotel-main-phone">Phone: {single_hotel.get('phone', 'N/A')}</div>
            </div>
            <table class="hotel-details-table">
                <thead>
                    <tr>
                        <th>Check-In</th>
                        <th>Check-Out</th>
                        <th>Nights</th>
                        <th>Room Type</th>
                        <th>Board Basis</th>
                        <th>Lead Guest</th>
                        <th>Confirmation #</th>
                    </tr>
                </thead>
                <tbody>
                    <tr>
                        <td>{single_hotel.get('checkin_date', 'N/A')}</td>
                        <td>{single_hotel.get('checkout_date', 'N/A')}</td>
                        <td>{single_hotel.get('nights', 'N/A')}</td>
                        <td>{single_hotel.get('room_type', 'Standard Room')}</td>
                        <td>{single_hotel.get('meal_plan', 'Room Only')}</td>
                        <td>{single_hotel.get('primary_guest', customer.first_name + ' ' + customer.last_name if customer else 'Guest')}</td>
                        <td>{single_hotel.get('confirmation_reference', 'N/A')}</td>
                    </tr>
                </tbody>
            </table>
        </div>"""
            else:
                # Single hotel - use existing logic but simplified
                html_content += f"""
        <div class="section">
            <div class="section-title">Hotels</div>
            <div class="hotel-header">
                <div class="hotel-main-name">{hotel_data.get('name', 'Hotel Name')}</div>
                <div class="hotel-main-address">{hotel_data.get('address', 'Hotel Address')}</div>
                <div class="hotel-main-phone">Phone: {hotel_data.get('phone', 'N/A')}</div>
            </div>
            <table class="hotel-details-table">
                <thead>
                    <tr>
                        <th>Check-In</th>
                        <th>Check-Out</th>
                        <th>Nights</th>
                        <th>Room Type</th>
                        <th>Board Basis</th>
                        <th>Lead Guest</th>
                        <th>Confirmation #</th>
                    </tr>
                </thead>
                <tbody>
                    <tr>
                        <td>{hotel_data.get('checkin_date', 'N/A')}</td>
                        <td>{hotel_data.get('checkout_date', 'N/A')}</td>
                        <td>{hotel_data.get('nights', 'N/A')}</td>
                        <td>{hotel_data.get('room_type', 'Standard Room')}</td>
                        <td>{hotel_data.get('meal_plan', 'Room Only')}</td>
                        <td>{hotel_data.get('primary_guest', customer.first_name + ' ' + customer.last_name if customer else 'Guest')}</td>
                        <td>{hotel_data.get('confirmation_reference', 'N/A')}</td>
                    </tr>
                </tbody>
            </table>
        </div>"""
        
        # Footer
        html_content += f"""
        <div class="footer">
            <div style="margin-bottom: 5px; font-size: 10px;">
                <strong>Banking:</strong> {banking_info}
            </div>
            <div style="font-size: 10px;">
                <strong>Contact:</strong> {contact_info}
            </div>
        </div>
    </div>
</body>
</html>"""
        
        return html_content
    
    def _extract_flight_data(self, service_items):
        """Extract flight data from service items and confirmation documents"""
        flight_items = [item for item in service_items if item.service_type == 'FLIGHT']
        
        if not flight_items:
            return None
        
        # Initialize flight data with segments array
        flight_data = {
            'segments': [],
            'passenger_names': [],
            'ticket_numbers': []
        }
        
        # Process ALL flight items and their confirmation documents
        for flight_item in flight_items:
            for document in flight_item.documents:
                if document.document_type == 'CONFIRMATION' and document.notes:
                    try:
                        parsed_data = json.loads(document.notes)
                        
                        # Handle multi-segment flights
                        if 'segments' in parsed_data and parsed_data['segments']:
                            for i, segment in enumerate(parsed_data['segments']):
                                # Include segment if it has any meaningful data (airports, flight number, or date)
                                has_airports = segment.get('departure_airport') or segment.get('arrival_airport')
                                has_flight_info = segment.get('flight_number') or segment.get('airline')
                                has_date = segment.get('flight_date')
                                
                                if has_airports or has_flight_info or has_date:
                                    # Copy segment data and add document-level info if missing
                                    segment_with_pnr = segment.copy()
                                    
                                    # Inherit document-level data if not present in segment
                                    if not segment_with_pnr.get('pnr') and parsed_data.get('pnr'):
                                        segment_with_pnr['pnr'] = parsed_data['pnr']
                                    if not segment_with_pnr.get('ticket_number') and parsed_data.get('ticket_number'):
                                        segment_with_pnr['ticket_number'] = parsed_data['ticket_number']
                                    if not segment_with_pnr.get('travel_class') and parsed_data.get('travel_class'):
                                        segment_with_pnr['travel_class'] = parsed_data['travel_class']
                                    if not segment_with_pnr.get('baggage_allowance') and parsed_data.get('baggage_allowance'):
                                        segment_with_pnr['baggage_allowance'] = parsed_data['baggage_allowance']
                                    if not segment_with_pnr.get('terminal') and parsed_data.get('terminal'):
                                        segment_with_pnr['terminal'] = parsed_data['terminal']
                                    if not segment_with_pnr.get('seat_assignment') and parsed_data.get('seat_assignment'):
                                        segment_with_pnr['seat_assignment'] = parsed_data['seat_assignment']
                                    
                                    # Add safe fallbacks for missing data
                                    segment_with_pnr.setdefault('departure_airport', '')
                                    segment_with_pnr.setdefault('arrival_airport', '')
                                    segment_with_pnr.setdefault('departure_terminal', '')
                                    segment_with_pnr.setdefault('arrival_terminal', '')
                                    segment_with_pnr.setdefault('flight_date', '')
                                    segment_with_pnr.setdefault('departure_time', '')
                                    segment_with_pnr.setdefault('arrival_time', '')
                                    segment_with_pnr.setdefault('baggage_allowance', '')
                                    segment_with_pnr.setdefault('terminal', '')
                                    segment_with_pnr.setdefault('travel_class', '')
                                    
                                    flight_data['segments'].append(segment_with_pnr)

                        else:
                            # Handle single flight format - convert to segment
                            # Include if it has any meaningful data
                            has_airports = parsed_data.get('departure_airport') or parsed_data.get('arrival_airport')
                            has_flight_info = parsed_data.get('flight_number') or parsed_data.get('airline')
                            has_date = parsed_data.get('flight_date')
                            
                            if has_airports or has_flight_info or has_date:
                                single_segment = {
                                    'airline': parsed_data.get('airline', ''),
                                    'flight_number': parsed_data.get('flight_number', ''),
                                    'departure_airport': parsed_data.get('departure_airport', ''),
                                    'arrival_airport': parsed_data.get('arrival_airport', ''),
                                    'departure_terminal': parsed_data.get('departure_terminal', ''),
                                    'arrival_terminal': parsed_data.get('arrival_terminal', ''),
                                    'flight_date': parsed_data.get('flight_date', ''),
                                    'departure_time': parsed_data.get('flight_time', ''),
                                    'arrival_time': parsed_data.get('arrival_time', ''),
                                    'duration': parsed_data.get('duration', ''),
                                    'connection_type': parsed_data.get('connection_type', ''),
                                    'aircraft_type': parsed_data.get('aircraft_type', ''),
                                    'pnr': parsed_data.get('pnr', ''),
                                    'ticket_number': parsed_data.get('ticket_number', ''),
                                    'travel_class': parsed_data.get('travel_class', ''),
                                    'baggage_allowance': parsed_data.get('baggage_allowance', ''),
                                    'terminal': parsed_data.get('terminal', ''),
                                    'seat_assignment': parsed_data.get('seat_assignment', ''),
                                    'passenger_names': parsed_data.get('passenger_names', []),
                                    'ticket_numbers': parsed_data.get('ticket_numbers', []),
                                    'passenger_types': parsed_data.get('passenger_types', [])
                                }
                                flight_data['segments'].append(single_segment)

                        
                        # Collect passenger names and ticket numbers ONLY for the current document/flight
                        # Don't mix passenger names between different flight confirmations
                        if 'passenger_names' in parsed_data and parsed_data['passenger_names']:
                            # For multi-segment flights, assign passengers to the current segments only
                            current_doc_passengers = parsed_data['passenger_names']
                            current_doc_tickets = parsed_data.get('ticket_numbers', [])
                            segment_start_index = len(flight_data['segments']) - len(parsed_data.get('segments', [1]))
                            
                            # Assign passengers to segments from this document only
                            if 'segments' in parsed_data and parsed_data['segments']:
                                for i, segment in enumerate(parsed_data['segments']):
                                    segment_index = segment_start_index + i
                                    if segment_index < len(flight_data['segments']):
                                        # Store passenger names and ticket numbers for this specific segment
                                        flight_data['segments'][segment_index]['passenger_names'] = current_doc_passengers
                                        flight_data['segments'][segment_index]['ticket_numbers'] = current_doc_tickets
                            else:
                                # Single flight - assign to the last segment
                                if flight_data['segments']:
                                    flight_data['segments'][-1]['passenger_names'] = current_doc_passengers
                                    flight_data['segments'][-1]['ticket_numbers'] = current_doc_tickets
                            
                            # Also keep global passenger list for backward compatibility
                            if not flight_data['passenger_names']:  # Only if empty
                                flight_data['passenger_names'] = current_doc_passengers
                                flight_data['ticket_numbers'] = current_doc_tickets
                        
                        # Store segment-specific data without mixing between flights
                        # Each segment should keep its own PNR, ticket number, etc.
                        if 'segments' in parsed_data and parsed_data['segments']:
                            # For multi-segment format, data is already in segments
                            pass
                        else:
                            # For single flight, add the specific data to the segment we just created
                            if flight_data['segments']:
                                last_segment = flight_data['segments'][-1]
                                last_segment['pnr'] = parsed_data.get('pnr', '')
                                last_segment['ticket_number'] = parsed_data.get('ticket_number', '')
                                last_segment['travel_class'] = parsed_data.get('travel_class', '')
                                last_segment['terminal'] = parsed_data.get('terminal', '')
                        
                        # Only set global values if not already set (from first document)
                        if not flight_data.get('travel_class'):
                            flight_data['travel_class'] = parsed_data.get('travel_class', '')
                        if not flight_data.get('baggage_allowance'):
                            flight_data['baggage_allowance'] = parsed_data.get('baggage_allowance', '')
                        if not flight_data.get('seat_assignment'):
                            flight_data['seat_assignment'] = parsed_data.get('seat_assignment', '')
                        
                        # Extract notes from confirmation data
                        if not flight_data.get('notes'):
                            flight_data['notes'] = parsed_data.get('notes', '')
                        
                    except (json.JSONDecodeError, TypeError) as e:
                        logging.warning(f"Failed to parse JSON from document {document.id}: {e}")
                        # If not JSON, treat as plain text - continue with defaults
                        pass
        
        # Remove duplicate passenger names
        if flight_data['passenger_names']:
            flight_data['passenger_names'] = list(dict.fromkeys(flight_data['passenger_names']))
        
        # DISABLED: Flight segment sorting by date
        # Users want to control the order of flight segments themselves (e.g., outbound first, return second)
        # Sorting by date can swap the order unexpectedly, especially for round trips
        # Keep segments in the order they were entered by the user
        if flight_data['segments']:
            print(f"DEBUG: Flight segments order (preserved as entered):")
            for i, segment in enumerate(flight_data['segments']):
                print(f"DEBUG: Flight {i+1}: {segment.get('airline', '')} {segment.get('flight_number', '')} - {segment.get('flight_date', 'N/A')}")
        
        return flight_data if flight_data['segments'] else None
    
    def _extract_hotel_data(self, service_items):
        """Extract hotel data from service items and confirmation documents"""
        hotel_items = [item for item in service_items if item.service_type == 'HOTEL']
        
        if not hotel_items:
            return None
        
        # Process ALL hotel items instead of just the first one
        all_hotels = []
        
        for hotel in hotel_items:
            # Initialize with dynamic defaults from service item data
            hotel_data = {
                'name': hotel.description or 'Hotel Accommodation',  # Use service item description as primary name
                'address': 'Address not specified',
                'phone': 'Contact not specified',
                'checkin_date': hotel.start_date.strftime("%d-%b-%Y") if hotel.start_date else "Date not specified",
                'checkout_date': hotel.end_date.strftime("%d-%b-%Y") if hotel.end_date else "Date not specified",
                'nights': (hotel.end_date - hotel.start_date).days if hotel.start_date and hotel.end_date else 1,
                'room_type': 'Room type not specified',
                'meal_plan': 'Meal plan not specified',
                'description': hotel.description or 'Hotel accommodation',
                'confirmation_reference': 'Not provided'
            }
            
            print(f"DEBUG: Hotel description from ServiceItem: {hotel.description}")
            print(f"DEBUG: Number of documents for hotel: {len(hotel.documents)}")
            
            # Extract real data from confirmation documents  
            for document in hotel.documents:
                print(f"DEBUG: Checking document ID {document.id}")
                print(f"DEBUG: Document type: {document.document_type}")
                print(f"DEBUG: Document notes length: {len(document.notes) if document.notes else 0}")
                
                if document.document_type == 'CONFIRMATION' and document.notes:
                    try:
                        # Parse JSON notes for confirmation details (this is where the real data is!)
                        parsed_data = json.loads(document.notes)
                        print(f"DEBUG: Successfully parsed JSON from notes")
                        print(f"DEBUG: Parsed data keys: {list(parsed_data.keys())}")
                        print(f"DEBUG: Hotel name in parsed_data: '{parsed_data.get('hotel_name', 'NOT FOUND')}'")
                        print(f"DEBUG: Room count in parsed_data: '{parsed_data.get('room_count', 'NOT FOUND')}'")
                        print(f"DEBUG: Rooms data in parsed_data: '{parsed_data.get('rooms', 'NOT FOUND')}'")
                        
                        # Use real hotel name from confirmation, fallback to service item description
                        if 'hotel_name' in parsed_data and parsed_data['hotel_name']:
                            hotel_data['name'] = parsed_data['hotel_name']
                            print(f"DEBUG: Set hotel name to: '{hotel_data['name']}'")
                        elif hotel.description and hotel.description.strip():
                            # Fallback to service item description if hotel_name is empty
                            hotel_data['name'] = hotel.description.strip()
                            print(f"DEBUG: Using service item description as hotel name: '{hotel_data['name']}'")
                            
                        # Use real dates from confirmation
                        if 'from_date' in parsed_data and parsed_data['from_date']:
                            try:
                                from_date = datetime.strptime(parsed_data['from_date'], '%Y-%m-%d')
                                hotel_data['checkin_date'] = from_date.strftime("%d-%b-%Y")
                            except Exception as e:
                                logging.warning(f"Failed to parse from_date '{parsed_data['from_date']}': {e}")
                                hotel_data['checkin_date'] = parsed_data['from_date']
                        
                        if 'to_date' in parsed_data and parsed_data['to_date']:
                            try:
                                to_date = datetime.strptime(parsed_data['to_date'], '%Y-%m-%d')
                                hotel_data['checkout_date'] = to_date.strftime("%d-%b-%Y")
                                
                                # Calculate real nights from confirmation dates
                                if 'from_date' in parsed_data:
                                    try:
                                        from_date = datetime.strptime(parsed_data['from_date'], '%Y-%m-%d')
                                        hotel_data['nights'] = (to_date - from_date).days
                                    except Exception as inner_e:
                                        logging.warning(f"Failed to parse from_date for nights calculation: {inner_e}")
                                        hotel_data['nights'] = 1  # Safe fallback
                            except Exception as e:
                                logging.warning(f"Failed to parse to_date '{parsed_data['to_date']}': {e}")
                                hotel_data['checkout_date'] = parsed_data['to_date']
                        
                        # Extract address from confirmation if available
                        if 'address' in parsed_data and parsed_data['address']:
                            hotel_data['address'] = parsed_data['address']
                        elif 'hotel_address' in parsed_data and parsed_data['hotel_address']:
                            hotel_data['address'] = parsed_data['hotel_address']
                        
                        # Extract phone from confirmation if available    
                        if 'phone' in parsed_data and parsed_data['phone']:
                            hotel_data['phone'] = parsed_data['phone']
                        elif 'hotel_phone' in parsed_data and parsed_data['hotel_phone']:
                            hotel_data['phone'] = parsed_data['hotel_phone']
                        
                        # Extract notes/special notes for voucher display
                        if 'special_notes' in parsed_data and parsed_data['special_notes']:
                            hotel_data['notes'] = parsed_data['special_notes']
                        elif 'notes' in parsed_data and parsed_data['notes']:
                            hotel_data['notes'] = parsed_data['notes']
                        
                        # Extract room information 
                        lead_passengers = []  # Initialize outside conditional blocks
                        rooms_data = None     # Initialize outside conditional blocks
                        if 'rooms' in parsed_data and parsed_data['rooms']:
                            rooms_data = parsed_data['rooms']
                            # Store the raw rooms array for detailed voucher display
                            hotel_data['rooms'] = rooms_data
                            # Handle new room array format with lead passenger names
                            if isinstance(rooms_data, list) and len(rooms_data) > 0:
                                # Extract lead passenger names from room array
                                room_types = []
                                board_bases = []
                                room_counts = []
                                
                                for room in rooms_data:
                                    # Check both lead_passenger and lead_guest field names
                                    lead_name = room.get('lead_passenger') or room.get('lead_guest') or ''
                                    if lead_name:
                                        lead_passengers.append(lead_name)
                                    # Get room type and board basis for each room
                                    if 'room_type' in room and room['room_type']:
                                        room_types.append(room['room_type'])
                                        # Set the first room type as main room type (overwrite default)
                                        if hotel_data.get('room_type') == 'Room type not specified' or hotel_data.get('room_type') == 'Double':
                                            hotel_data['room_type'] = room['room_type']
                                            print(f"DEBUG: Set room_type from rooms array: {room['room_type']}")
                                    if 'meal_plan' in room and room['meal_plan']:
                                        board_bases.append(room['meal_plan'])
                                        # Set the first meal plan as main meal plan for backward compatibility
                                        hotel_data['meal_plan'] = room['meal_plan']
                                    elif 'board_basis' in room and room['board_basis']:
                                        board_bases.append(room['board_basis'])
                                        # Fallback to board_basis for backward compatibility
                                        hotel_data['meal_plan'] = room['board_basis']
                                    # Get room count for each room entry
                                    room_count = room.get('room_count', 1)
                                    room_counts.append(room_count)
                                
                                # Store detailed room information for voucher display
                                hotel_data['lead_passengers'] = lead_passengers
                                hotel_data['room_types'] = room_types  
                                hotel_data['board_bases'] = board_bases
                                hotel_data['room_counts'] = room_counts
                                hotel_data['total_room_count'] = sum(room_counts)
                                
                                print(f"DEBUG: Set room_counts: {room_counts}")
                                print(f"DEBUG: Set total_room_count: {sum(room_counts)}")
                            
                            # Use first lead passenger for the main display
                            if lead_passengers:
                                hotel_data['primary_guest'] = lead_passengers[0]
                        elif isinstance(rooms_data, dict):
                            # Handle legacy room format
                            # Convert string numbers to integers for comparison
                            single_count = int(rooms_data.get('single', 0))
                            double_count = int(rooms_data.get('double', 0))
                            twin_count = int(rooms_data.get('twin', 0))
                            triple_count = int(rooms_data.get('triple', 0))
                            
                            if single_count > 0:
                                hotel_data['room_type'] = 'Single Room'
                            elif double_count > 0:
                                hotel_data['room_type'] = 'Double Room'
                            elif twin_count > 0:
                                hotel_data['room_type'] = 'Twin Room'
                            elif triple_count > 0:
                                hotel_data['room_type'] = 'Triple Room'
                            elif rooms_data.get('other'):
                                hotel_data['room_type'] = rooms_data['other']
                        
                        # Extract room_type directly from top-level parsed_data if not set from rooms
                        if hotel_data.get('room_type') == 'Room type not specified':
                            if 'room_type' in parsed_data and parsed_data['room_type']:
                                hotel_data['room_type'] = parsed_data['room_type']
                                print(f"DEBUG: Set room_type from top-level: {parsed_data['room_type']}")
                            elif 'category' in parsed_data and parsed_data['category']:
                                hotel_data['room_type'] = parsed_data['category']
                                print(f"DEBUG: Set room_type from category: {parsed_data['category']}")
                        
                        # Extract meal plan from confirmation
                        if 'meal_plan' in parsed_data and parsed_data['meal_plan']:
                            hotel_data['meal_plan'] = parsed_data['meal_plan']
                        
                        # Extract confirmation reference
                        if 'confirmation_reference' in parsed_data and parsed_data['confirmation_reference']:
                            hotel_data['confirmation_reference'] = parsed_data['confirmation_reference']
                        
                        # Extract room_count from top-level data 
                        if 'room_count' in parsed_data and parsed_data['room_count']:
                            room_count = int(parsed_data['room_count'])
                            if room_count > 1:
                                hotel_data['total_room_count'] = room_count
                                print(f"DEBUG: Set total_room_count from top-level: {room_count}")
                        
                        # Log final hotel_data for debugging
                        print(f"DEBUG: Final hotel_data keys: {list(hotel_data.keys())}")
                        print(f"DEBUG: Final total_room_count: {hotel_data.get('total_room_count', 'NOT SET')}")
                        print(f"DEBUG: Final room_counts: {hotel_data.get('room_counts', 'NOT SET')}")
                                    
                    except (json.JSONDecodeError, TypeError) as e:
                        logging.warning(f"Failed to parse JSON from hotel document {document.id}: {e}")
                        # If not JSON, treat as plain text - continue with defaults
                        pass

            
            # Get hotel contact info from database using the real hotel name
            address, phone = self._get_hotel_contact_info(hotel_data['name'])
            if address:
                hotel_data['address'] = address
            if phone:
                hotel_data['phone'] = phone
            
            all_hotels.append(hotel_data)
        
        # Sort hotels by check-in date (ascending order)
        def get_checkin_date(hotel):
            try:
                checkin_str = hotel.get('checkin_date', 'N/A')
                print(f"DEBUG: Hotel '{hotel.get('name', 'Unknown')}' has check-in date: '{checkin_str}'")
                if checkin_str == 'N/A':
                    print(f"DEBUG: Hotel '{hotel.get('name', 'Unknown')}' has no date, using datetime.min")
                    return datetime.min  # Put hotels without dates at the beginning
                # Parse date format like "27-Jul-2025"
                parsed_date = datetime.strptime(checkin_str, "%d-%b-%Y")
                print(f"DEBUG: Hotel '{hotel.get('name', 'Unknown')}' parsed date: {parsed_date}")
                return parsed_date
            except Exception as e:
                logging.warning(f"Hotel '{hotel.get('name', 'Unknown')}' date parsing failed: {e}, using datetime.min")
                return datetime.min  # If parsing fails, put at beginning
        
        print(f"DEBUG: Before sorting - hotels order:")
        for i, hotel in enumerate(all_hotels):
            print(f"DEBUG: Hotel {i+1}: '{hotel.get('name', 'Unknown')}' - {hotel.get('checkin_date', 'N/A')}")
        
        all_hotels.sort(key=get_checkin_date)
        
        print(f"DEBUG: After sorting - hotels order:")
        for i, hotel in enumerate(all_hotels):
            print(f"DEBUG: Hotel {i+1}: '{hotel.get('name', 'Unknown')}' - {hotel.get('checkin_date', 'N/A')}")
        
        print(f"DEBUG: Sorted {len(all_hotels)} hotels by check-in date")
        
        # Always return the same format for consistency
        return {'multiple_hotels': all_hotels, 'hotel_count': len(all_hotels)}
    
    def _extract_transport_data(self, service_items):
        """Extract transport data from service items and confirmation documents (includes TRAIN)"""
        transport_items = [item for item in service_items if item.service_type in ['TRANSPORT', 'TRAIN']]
        
        if not transport_items:
            return []
        
        all_transports = []
        
        for transport in transport_items:
            # Determine if this is a train service
            is_train = transport.service_type == 'TRAIN'
            
            # Initialize with dynamic defaults from service item data
            transport_data = {
                'vehicle_type': transport.description or ('Train service' if is_train else 'Transport service'),
                'transport_type': 'Train' if is_train else '',
                'confirmation_reference': 'Not provided',
                'pickup_location': 'Departure not specified',
                'dropoff_location': 'Destination not specified', 
                'pickup_date': transport.start_date.strftime("%d-%b-%Y") if transport.start_date else "Date not specified",
                'pickup_time': 'Time not specified',
                'dropoff_time': '',
                'driver_name': '',
                'driver_contact': '',
                'description': transport.description or ('Train journey' if is_train else 'Ground transport'),
                'train_class': '',
                'coach_number': '',
                'seat_number': '',
                'train_number': '',
                'passenger_name': '',
                # Additional train-specific fields
                'train_operator': '',
                'departure_station': '',
                'arrival_station': '',
                'departure_platform': '',
                'meal_service': '',
                'luggage_allowance': '',
                'duration': '',
                'passenger_count': '',
                'additional_passengers': '',
                'special_requests': ''
            }
            
            print(f"DEBUG: Transport description from ServiceItem: {transport.description}")
            print(f"DEBUG: Number of documents for transport: {len(transport.documents)}")
            
            # Extract real data from confirmation documents  
            for document in transport.documents:
                print(f"DEBUG: Checking transport document ID {document.id}")
                print(f"DEBUG: Document type: {document.document_type}")
                print(f"DEBUG: Document notes length: {len(document.notes) if document.notes else 0}")
                
                if document.document_type == 'CONFIRMATION' and document.notes:
                    try:
                        # Parse JSON notes for confirmation details
                        parsed_data = json.loads(document.notes)
                        print(f"DEBUG: Successfully parsed transport JSON from notes")
                        print(f"DEBUG: Transport parsed data keys: {list(parsed_data.keys())}")
                        
                        # Extract transport details from confirmation
                        if 'vehicle_type' in parsed_data and parsed_data['vehicle_type']:
                            transport_data['vehicle_type'] = parsed_data['vehicle_type']
                        elif 'transport_type' in parsed_data and parsed_data['transport_type']:
                            transport_data['vehicle_type'] = parsed_data['transport_type']
                        
                        if 'pickup_location' in parsed_data and parsed_data['pickup_location']:
                            transport_data['pickup_location'] = parsed_data['pickup_location']
                            
                        if 'dropoff_location' in parsed_data and parsed_data['dropoff_location']:
                            transport_data['dropoff_location'] = parsed_data['dropoff_location']
                            
                        if 'pickup_date' in parsed_data and parsed_data['pickup_date']:
                            try:
                                from_date = datetime.strptime(parsed_data['pickup_date'], '%Y-%m-%d')
                                transport_data['pickup_date'] = from_date.strftime("%d-%b-%Y")
                            except Exception as e:
                                logging.warning(f"Failed to parse pickup_date '{parsed_data['pickup_date']}': {e}")
                                transport_data['pickup_date'] = parsed_data['pickup_date']
                                
                        if 'pickup_time' in parsed_data and parsed_data['pickup_time']:
                            transport_data['pickup_time'] = parsed_data['pickup_time']
                            
                        if 'driver_name' in parsed_data and parsed_data['driver_name']:
                            transport_data['driver_name'] = parsed_data['driver_name']
                            
                        if 'driver_contact' in parsed_data and parsed_data['driver_contact']:
                            transport_data['driver_contact'] = parsed_data['driver_contact']
                        
                        # Extract transport type
                        if 'transport_type' in parsed_data and parsed_data['transport_type']:
                            transport_data['transport_type'] = parsed_data['transport_type']
                        
                        # Train-specific fields - handle multiple field name variations
                        if parsed_data.get('train_class') or parsed_data.get('class_type'):
                            transport_data['train_class'] = parsed_data.get('train_class') or parsed_data.get('class_type')
                        if parsed_data.get('coach_number'):
                            transport_data['coach_number'] = parsed_data['coach_number']
                        if parsed_data.get('seat_number'):
                            transport_data['seat_number'] = parsed_data['seat_number']
                        if parsed_data.get('train_number'):
                            transport_data['train_number'] = parsed_data['train_number']
                        if parsed_data.get('passenger_name'):
                            transport_data['passenger_name'] = parsed_data['passenger_name']
                        if parsed_data.get('pnr'):
                            transport_data['confirmation_reference'] = parsed_data['pnr']
                        
                        # Map departure_city/arrival_city to pickup/dropoff and departure/arrival stations for trains
                        if parsed_data.get('departure_city'):
                            transport_data['pickup_location'] = parsed_data['departure_city']
                            # Also use as departure_station if not already set
                            if not parsed_data.get('departure_station'):
                                transport_data['departure_station'] = parsed_data['departure_city']
                        if parsed_data.get('arrival_city'):
                            transport_data['dropoff_location'] = parsed_data['arrival_city']
                            # Also use as arrival_station if not already set
                            if not parsed_data.get('arrival_station'):
                                transport_data['arrival_station'] = parsed_data['arrival_city']
                        
                        # Handle departure/arrival dates and times for trains
                        if parsed_data.get('departure_date'):
                            try:
                                from_date = datetime.strptime(parsed_data['departure_date'], '%Y-%m-%d')
                                transport_data['pickup_date'] = from_date.strftime("%d-%b-%Y")
                            except Exception as e:
                                logging.warning(f"Failed to parse departure_date: {e}")
                                transport_data['pickup_date'] = parsed_data['departure_date']
                        if parsed_data.get('departure_time'):
                            transport_data['pickup_time'] = parsed_data['departure_time']
                        if parsed_data.get('arrival_time'):
                            transport_data['dropoff_time'] = parsed_data['arrival_time']
                        
                        # Additional train-specific fields
                        if parsed_data.get('train_operator'):
                            transport_data['train_operator'] = parsed_data['train_operator']
                        if parsed_data.get('departure_station'):
                            transport_data['departure_station'] = parsed_data['departure_station']
                        if parsed_data.get('arrival_station'):
                            transport_data['arrival_station'] = parsed_data['arrival_station']
                        if parsed_data.get('departure_platform'):
                            transport_data['departure_platform'] = parsed_data['departure_platform']
                        if parsed_data.get('meal_service'):
                            transport_data['meal_service'] = parsed_data['meal_service']
                        if parsed_data.get('luggage_allowance'):
                            transport_data['luggage_allowance'] = parsed_data['luggage_allowance']
                        if parsed_data.get('duration'):
                            transport_data['duration'] = parsed_data['duration']
                        if parsed_data.get('passenger_count'):
                            transport_data['passenger_count'] = parsed_data['passenger_count']
                        if parsed_data.get('additional_passengers'):
                            transport_data['additional_passengers'] = parsed_data['additional_passengers']
                        if parsed_data.get('special_requests'):
                            transport_data['special_requests'] = parsed_data['special_requests']
                            
                        # Use confirmation reference from document or parsed data
                        if 'confirmation_reference' in parsed_data and parsed_data['confirmation_reference']:
                            transport_data['confirmation_reference'] = parsed_data['confirmation_reference']
                        elif hasattr(document, 'document_number') and document.document_number:
                            transport_data['confirmation_reference'] = document.document_number
                        
                        print(f"DEBUG: Set transport details from confirmation")
                        
                    except Exception as e:
                        logging.warning(f"Failed to parse transport confirmation JSON: {e}")
                        continue
            
            all_transports.append(transport_data)
            print(f"DEBUG: Added transport: {transport_data['pickup_location']} to {transport_data['dropoff_location']}")
        
        print(f"DEBUG: Extracted {len(all_transports)} transport items")
        return all_transports
    
    def _extract_visa_data(self, service_items):
        """Extract visa data from service items and confirmation documents"""
        visa_items = [item for item in service_items if item.service_type == 'VISA']
        
        if not visa_items:
            return []
        
        all_visas = []
        
        for visa in visa_items:
            # Initialize with dynamic defaults from service item data
            visa_data = {
                'visa_type': visa.description or 'Visa service',
                'confirmation_reference': 'Not provided',
                'country': 'Country not specified',
                'application_date': visa.start_date.strftime("%d-%b-%Y") if visa.start_date else "Date not specified",
                'validity_date': visa.end_date.strftime("%d-%b-%Y") if visa.end_date else "Date not specified",
                'passport_number': 'Not provided',
                'applicant_name': 'Not specified',
                'status': 'Status not specified',
                'description': visa.description or 'Visa processing'
            }
            
            print(f"DEBUG: Visa description from ServiceItem: {visa.description}")
            print(f"DEBUG: Number of documents for visa: {len(visa.documents)}")
            
            # Extract real data from confirmation documents  
            for document in visa.documents:
                print(f"DEBUG: Checking visa document ID {document.id}")
                print(f"DEBUG: Document type: {document.document_type}")
                print(f"DEBUG: Document notes length: {len(document.notes) if document.notes else 0}")
                
                if document.document_type in ['CONFIRMATION', 'VISA'] and document.notes:
                    try:
                        # Parse JSON notes for confirmation details
                        parsed_data = json.loads(document.notes)
                        print(f"DEBUG: Successfully parsed visa JSON from notes")
                        print(f"DEBUG: Visa parsed data keys: {list(parsed_data.keys())}")
                        
                        # Extract visa details from confirmation
                        if 'visa_type' in parsed_data and parsed_data['visa_type']:
                            visa_data['visa_type'] = parsed_data['visa_type']
                        elif 'type' in parsed_data and parsed_data['type']:
                            visa_data['visa_type'] = parsed_data['type']
                        
                        if 'country' in parsed_data and parsed_data['country']:
                            visa_data['country'] = parsed_data['country']
                            
                        if 'destination_country' in parsed_data and parsed_data['destination_country']:
                            visa_data['country'] = parsed_data['destination_country']
                            
                        if 'application_date' in parsed_data and parsed_data['application_date']:
                            try:
                                app_date = datetime.strptime(parsed_data['application_date'], '%Y-%m-%d')
                                visa_data['application_date'] = app_date.strftime("%d-%b-%Y")
                                visa_data['application_date_iso'] = parsed_data['application_date']
                            except Exception as e:
                                logging.warning(f"Failed to parse application_date '{parsed_data['application_date']}': {e}")
                                visa_data['application_date'] = parsed_data['application_date']
                                visa_data['application_date_iso'] = parsed_data['application_date']
                                
                        # Check for validity date using multiple possible field names
                        validity_value = parsed_data.get('validity_date') or parsed_data.get('valid_until') or parsed_data.get('valid_from')
                        if validity_value:
                            try:
                                valid_date = datetime.strptime(validity_value, '%Y-%m-%d')
                                visa_data['validity_date'] = valid_date.strftime("%d-%b-%Y")
                                visa_data['validity_date_iso'] = validity_value
                            except Exception as e:
                                logging.warning(f"Failed to parse validity_date '{validity_value}': {e}")
                                visa_data['validity_date'] = validity_value
                                visa_data['validity_date_iso'] = validity_value
                                
                        if 'passport_number' in parsed_data and parsed_data['passport_number']:
                            visa_data['passport_number'] = parsed_data['passport_number']
                            
                        if 'applicant_name' in parsed_data and parsed_data['applicant_name']:
                            visa_data['applicant_name'] = parsed_data['applicant_name']
                            
                        if 'status' in parsed_data and parsed_data['status']:
                            visa_data['status'] = parsed_data['status']
                        elif 'application_status' in parsed_data and parsed_data['application_status']:
                            visa_data['status'] = parsed_data['application_status']
                            
                        # Use confirmation reference from document
                        if hasattr(document, 'document_number') and document.document_number:
                            visa_data['confirmation_reference'] = document.document_number
                        
                        print(f"DEBUG: Set visa details from confirmation")
                        
                    except Exception as e:
                        logging.warning(f"Failed to parse visa confirmation JSON: {e}")
                        continue
            
            all_visas.append(visa_data)
            print(f"DEBUG: Added visa: {visa_data['visa_type']} for {visa_data['country']}")
        
        print(f"DEBUG: Extracted {len(all_visas)} visa items")
        return all_visas
    
    def _get_hotel_contact_info(self, hotel_name):
        """Look up hotel address and phone from CSV database"""
        if not hotel_name:
            return None, None
            
        try:
            csv_path = os.path.join(os.path.dirname(__file__), '../../attached_assets/hotelconswithaddress_1751201464690.csv')
            
            if not os.path.exists(csv_path):
                return None, None
                
            with open(csv_path, 'r', encoding='utf-8') as file:
                reader = csv.DictReader(file)
                for row in reader:
                    if hotel_name and row.get('Hotel Name'):
                        # Exact match for Barcelo Hotel Istanbul
                        if hotel_name.strip().lower() == row['Hotel Name'].strip().lower():
                            # Get full address from the CSV
                            address_parts = []
                            if row.get('Address'):
                                address_parts.append(row['Address'].strip())
                            if row.get('address line2') and row['address line2'].strip():
                                address_parts.append(row['address line2'].strip())
                            if row.get('Address line3') and row['Address line3'].strip():
                                address_parts.append(row['Address line3'].strip())
                            
                            # Join address parts properly
                            address = ', '.join([part for part in address_parts if part and part.strip() and part != ','])
                            
                            # Get phone number from address 4 column
                            phone = row.get('address 4', '').strip()
                            if not phone or '+' not in phone:
                                # Try other phone columns if available
                                phone = row.get('Address line4', '').strip()
                            
                            return address if address else None, phone if phone else None
                            
        except Exception as e:
            logging.error(f"Error reading hotel CSV: {e}")
            
        return None, None
    
    def generate_pdf(self):
        """Generate PDF from HTML content using weasyprint"""
        try:
            # Import weasyprint for HTML to PDF conversion
            from weasyprint import HTML
            
            
            # Generate the HTML content
            html_content = self.generate_html()
            
            # Create PDF from HTML with proper encoding
            html_doc = HTML(string=html_content, encoding='utf-8')
            
            # Generate PDF and return as BytesIO
            pdf_buffer = BytesIO()
            html_doc.write_pdf(pdf_buffer)
            pdf_buffer.seek(0)
            
            return pdf_buffer
            
        except ImportError as e:
            logging.error(f"Weasyprint not available: {e}")
            # Fallback: use reportlab for basic PDF generation
            return self._generate_pdf_reportlab()
        except Exception as e:
            logging.error(f"Error generating PDF with weasyprint: {e}")
            # Fallback to reportlab
            return self._generate_pdf_reportlab()
    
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
            textColor=colors.HexColor('#0B1F33'),
            alignment=TA_CENTER,
            spaceAfter=20
        )
        
        # Build content
        content = []
        
        # Header
        # Get company configuration
        from app.config import CompanyConfig
        company_config = CompanyConfig.get_all_config()
        
        content.append(Paragraph(company_config['name'], title_style))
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
        content.append(Paragraph(f"{company_config['name']} - Professional Travel Services", styles['Normal']))
        content.append(Paragraph(f"{company_config['email']} | {company_config['website']} | {company_config['phone']}", styles['Normal']))
        
        # Build PDF
        doc.build(content)
        buffer.seek(0)
        return buffer
    
    def generate_word(self):
        """Generate Word document from voucher data"""
        try:
            # Create new Word document
            doc = Document()
            
            # Set document margins
            sections = doc.sections
            for section in sections:
                section.top_margin = Inches(0.5)
                section.bottom_margin = Inches(0.5)
                section.left_margin = Inches(0.7)
                section.right_margin = Inches(0.7)
            
            # Import company configuration
            from app.config import CompanyConfig
            company_config = CompanyConfig.get_all_config()
            
            # Add header with logo
            self._add_word_header(doc, company_config)
            
            # Extract voucher data
            extracted_data = self.extract_voucher_data()
            
            # Add voucher details
            self._add_word_voucher_details(doc)
            
            # Add customer information
            self._add_word_customer_info(doc, extracted_data.get('customer'))
            
            # Add flights section
            flights = extracted_data.get('flights', [])
            if flights:
                self._add_word_flights_section(doc, flights)
            
            # Add hotels section
            hotels = extracted_data.get('hotels', [])
            if hotels:
                self._add_word_hotels_section(doc, hotels)
            
            # Add transport section
            transports = extracted_data.get('transports', [])
            if transports:
                self._add_word_transport_section(doc, transports)
            
            # Add visa section
            visas = extracted_data.get('visas', [])
            if visas:
                self._add_word_visa_section(doc, visas)
            
            # Add footer
            self._add_word_footer(doc, company_config)
            
            # Save to BytesIO buffer
            buffer = BytesIO()
            doc.save(buffer)
            buffer.seek(0)
            
            return buffer
            
        except Exception as e:
            logging.error(f"Error generating Word document: {e}")
            import traceback
            logging.error(f"Traceback: {traceback.format_exc()}")
            raise
    
    def _add_word_header(self, doc, company_config):
        """Add header with logo and company information"""
        try:
            # Create header table
            header_table = doc.add_table(rows=1, cols=2)
            header_table.alignment = WD_TABLE_ALIGNMENT.CENTER
            header_table.autofit = False
            
            # Set column widths
            header_table.columns[0].width = Inches(1.5)  # Logo column
            header_table.columns[1].width = Inches(5)    # Company info column
            
            # Logo cell
            logo_cell = header_table.cell(0, 0)
            logo_paragraph = logo_cell.paragraphs[0]
            
            # Try to add logo
            logo_path = os.path.join(os.path.dirname(__file__), '../../app/static/arab_travel_logo.png')
            if not os.path.exists(logo_path):
                # Try alternative paths
                logo_path = os.path.join(os.path.dirname(__file__), '../static/images/arabi-travel-logo.png')
            if not os.path.exists(logo_path):
                logo_path = os.path.join(os.path.dirname(__file__), '../static/arabi-travel-logo.png')
            if not os.path.exists(logo_path):
                logo_path = os.path.join(os.path.dirname(__file__), '../../static/arabilogo.jpg')
                
            if os.path.exists(logo_path):
                run = logo_paragraph.runs[0] if logo_paragraph.runs else logo_paragraph.add_run()
                run.add_picture(logo_path, width=Inches(1.2))
            else:
                # Add text if logo not found
                logo_paragraph.add_run("LOGO").bold = True
            
            # Company info cell
            info_cell = header_table.cell(0, 1)
            info_paragraph = info_cell.paragraphs[0]
            info_paragraph.alignment = WD_ALIGN_PARAGRAPH.CENTER
            
            # Company name
            company_run = info_paragraph.add_run(company_config.get('name', 'Arab Office for Travel and Tourism'))
            company_run.bold = True
            company_run.font.size = Pt(16)
            company_run.font.color.rgb = self._hex_to_rgb('#0B1F33')
            
            # Company tagline
            info_paragraph.add_run('\n')
            tagline_run = info_paragraph.add_run(company_config.get('tagline', 'Professional Travel Services'))
            tagline_run.font.size = Pt(10)
            tagline_run.font.color.rgb = self._hex_to_rgb('#F7931E')
            
            # Remove table borders
            self._remove_table_borders(header_table)
            
            # Add space after header
            doc.add_paragraph()
            
        except Exception as e:
            logging.error(f"Error adding Word header: {e}")
            # Add simple text header as fallback
            header = doc.add_paragraph()
            header.alignment = WD_ALIGN_PARAGRAPH.CENTER
            run = header.add_run(company_config.get('name', 'Arab Office for Travel and Tourism'))
            run.bold = True
            run.font.size = Pt(16)
    
    def _add_word_voucher_details(self, doc):
        """Add voucher details section"""
        # Title
        title_para = doc.add_paragraph()
        title_para.alignment = WD_ALIGN_PARAGRAPH.CENTER
        title_run = title_para.add_run(f'TRAVEL VOUCHER - {self.booking.reference_number}')
        title_run.bold = True
        title_run.font.size = Pt(14)
        title_run.font.color.rgb = self._hex_to_rgb('#0B1F33')
        
        doc.add_paragraph()
        
        # Voucher details table
        details_table = doc.add_table(rows=2, cols=4)
        details_table.style = 'Table Grid'
        
        # Headers
        headers = ['Voucher ID', 'Date', 'PNR', 'Status']
        for i, header in enumerate(headers):
            cell = details_table.cell(0, i)
            cell.paragraphs[0].add_run(header).bold = True
            self._set_cell_background(cell, '#f8f9fa')
        
        # Values
        values = [
            self.booking.reference_number,
            self.booking.created_at.strftime('%Y-%m-%d') if self.booking.created_at else '',
            'CONFIRMED',  # Could extract from flight data
            self.booking.status or 'CONFIRMED'
        ]
        
        for i, value in enumerate(values):
            details_table.cell(1, i).paragraphs[0].add_run(str(value))
        
        doc.add_paragraph()
    
    def _add_word_customer_info(self, doc, customer):
        """Add customer information section"""
        if not customer:
            return
            
        # Customer section title
        customer_title = doc.add_paragraph()
        customer_run = customer_title.add_run('PASSENGER INFORMATION')
        customer_run.bold = True
        customer_run.font.size = Pt(12)
        customer_run.font.color.rgb = self._hex_to_rgb('#0B1F33')
        
        # Customer details
        customer_table = doc.add_table(rows=3, cols=2)
        customer_table.style = 'Table Grid'
        
        # Customer data
        customer_data = [
            ('Name', f"{customer.first_name} {customer.last_name}" if hasattr(customer, 'first_name') else str(customer)),
            ('Email', getattr(customer, 'email', '')),
            ('Phone', getattr(customer, 'phone', ''))
        ]
        
        for i, (label, value) in enumerate(customer_data):
            label_cell = customer_table.cell(i, 0)
            label_cell.paragraphs[0].add_run(label).bold = True
            self._set_cell_background(label_cell, '#f8f9fa')
            
            value_cell = customer_table.cell(i, 1)
            value_cell.paragraphs[0].add_run(str(value))
        
        doc.add_paragraph()
    
    def _add_word_flights_section(self, doc, flights):
        """Add flights section"""
        # Flights section title
        flights_title = doc.add_paragraph()
        flights_run = flights_title.add_run('FLIGHT DETAILS')
        flights_run.bold = True
        flights_run.font.size = Pt(12)
        flights_run.font.color.rgb = self._hex_to_rgb('#0B1F33')
        
        for i, flight in enumerate(flights):
            # Flight card title
            flight_para = doc.add_paragraph()
            flight_run = flight_para.add_run(f"Flight {i+1}: {flight.get('flight_number', 'N/A')}")
            flight_run.bold = True
            flight_run.font.size = Pt(11)
            
            # Flight details table
            flight_table = doc.add_table(rows=6, cols=2)
            flight_table.style = 'Table Grid'
            
            flight_data = [
                ('Route', flight.get('route', '')),
                ('PNR', flight.get('pnr', '')),
                ('E-Ticket', flight.get('eticket', '')),
                ('Departure', flight.get('departure', '')),
                ('Arrival', flight.get('arrival', '')),
                ('Class', flight.get('class', 'Economy'))
            ]
            
            for j, (label, value) in enumerate(flight_data):
                label_cell = flight_table.cell(j, 0)
                label_cell.paragraphs[0].add_run(label).bold = True
                self._set_cell_background(label_cell, '#f8f9fa')
                
                value_cell = flight_table.cell(j, 1)
                value_cell.paragraphs[0].add_run(str(value))
            
            # Passengers
            passengers = flight.get('passengers', [])
            if passengers:
                doc.add_paragraph().add_run('Passengers:').bold = True
                for passenger in passengers:
                    doc.add_paragraph(f"• {passenger}", style='List Bullet')
            
            doc.add_paragraph()
    
    def _add_word_hotels_section(self, doc, hotels):
        """Add hotels section with full room details"""
        # Hotels section title
        hotels_title = doc.add_paragraph()
        hotels_run = hotels_title.add_run('HOTEL ACCOMMODATION')
        hotels_run.bold = True
        hotels_run.font.size = Pt(12)
        hotels_run.font.color.rgb = self._hex_to_rgb('#0B1F33')
        
        for i, hotel in enumerate(hotels):
            # Hotel card title
            hotel_para = doc.add_paragraph()
            hotel_run = hotel_para.add_run(f"Hotel {i+1}: {hotel.get('name', 'N/A')}")
            hotel_run.bold = True
            hotel_run.font.size = Pt(11)
            
            # Hotel details table (reduced to 5 rows for main info)
            hotel_table = doc.add_table(rows=5, cols=2)
            hotel_table.style = 'Table Grid'
            
            hotel_data = [
                ('Confirmation', hotel.get('confirmation_reference', '')),
                ('Address', hotel.get('address', '')),
                ('Check-in', hotel.get('checkin_date', '')),
                ('Check-out', hotel.get('checkout_date', '')),
                ('Nights', f"{hotel.get('nights', '')} nights" if hotel.get('nights') else '')
            ]
            
            for j, (label, value) in enumerate(hotel_data):
                label_cell = hotel_table.cell(j, 0)
                label_cell.paragraphs[0].add_run(label).bold = True
                self._set_cell_background(label_cell, '#f8f9fa')
                
                value_cell = hotel_table.cell(j, 1)
                value_cell.paragraphs[0].add_run(str(value))
            
            # Add room details table if rooms data exists
            rooms = hotel.get('rooms', [])
            if rooms and isinstance(rooms, list) and len(rooms) > 0:
                doc.add_paragraph()
                room_title_para = doc.add_paragraph()
                room_title_run = room_title_para.add_run(f'Room Details ({len(rooms)} room{"s" if len(rooms) > 1 else ""})')
                room_title_run.bold = True
                room_title_run.font.size = Pt(10)
                
                # Room details table with headers
                room_table = doc.add_table(rows=len(rooms) + 1, cols=4)
                room_table.style = 'Table Grid'
                
                # Headers
                room_headers = ['Room', 'Guest Name', 'Occupancy', 'Board Basis']
                for col_idx, header in enumerate(room_headers):
                    cell = room_table.cell(0, col_idx)
                    cell.paragraphs[0].add_run(header).bold = True
                    self._set_cell_background(cell, '#fff8f0')
                
                # Room data rows
                for room_idx, room in enumerate(rooms):
                    row_num = room_idx + 1
                    
                    # Room type/category
                    room_type = room.get('room_type') or room.get('category') or 'Standard'
                    room_table.cell(row_num, 0).paragraphs[0].add_run(str(room_type))
                    
                    # Guest name
                    guest_name = room.get('guest_name') or room.get('lead_passenger') or room.get('lead_guest') or 'Not specified'
                    room_table.cell(row_num, 1).paragraphs[0].add_run(str(guest_name))
                    
                    # Occupancy
                    adults = room.get('adults', 2)
                    children = room.get('children', 0)
                    occupancy = f"{adults} Adult{'s' if adults != 1 else ''}"
                    if children:
                        occupancy += f", {children} Child{'ren' if children > 1 else ''}"
                    room_table.cell(row_num, 2).paragraphs[0].add_run(occupancy)
                    
                    # Board basis
                    board_basis = room.get('board_basis') or room.get('meal_plan') or 'Room Only'
                    room_table.cell(row_num, 3).paragraphs[0].add_run(str(board_basis))
            else:
                # Fallback to simple room type and meal plan if no detailed rooms
                room_info_para = doc.add_paragraph()
                room_info_para.add_run('Room Type: ').bold = True
                room_info_para.add_run(hotel.get('room_type', 'Standard'))
                room_info_para.add_run('  |  ')
                room_info_para.add_run('Meal Plan: ').bold = True
                room_info_para.add_run(hotel.get('meal_plan', 'Room Only'))
                
                # Lead passengers
                lead_passengers = hotel.get('lead_passengers', [])
                if lead_passengers:
                    doc.add_paragraph().add_run('Lead Passengers:').bold = True
                    for passenger in lead_passengers:
                        if passenger:
                            doc.add_paragraph(f"• {passenger}", style='List Bullet')
            
            # Add notes if present
            notes = hotel.get('notes', '')
            if notes:
                notes_para = doc.add_paragraph()
                notes_para.add_run('Notes: ').bold = True
                notes_para.add_run(str(notes))
            
            doc.add_paragraph()
    
    def _add_word_transport_section(self, doc, transports):
        """Add transport section with full train and transport details"""
        if not transports:
            return
            
        # Transport section title
        transport_title = doc.add_paragraph()
        is_train = transports[0].get('transport_type') == 'Train' if transports else False
        section_label = 'TRAIN SERVICES' if is_train else 'TRANSPORT SERVICES'
        transport_run = transport_title.add_run(section_label)
        transport_run.bold = True
        transport_run.font.size = Pt(12)
        transport_run.font.color.rgb = self._hex_to_rgb('#0B1F33')
        
        for i, transport in enumerate(transports):
            is_train_item = transport.get('transport_type') == 'Train'
            
            # Transport/Train card title
            transport_para = doc.add_paragraph()
            title_text = transport.get('train_number') or transport.get('vehicle_type') or f"Transport {i+1}"
            if is_train_item:
                transport_run = transport_para.add_run(f"Train {i+1}: {title_text}")
            else:
                transport_run = transport_para.add_run(f"Transport {i+1}: {title_text}")
            transport_run.bold = True
            transport_run.font.size = Pt(11)
            
            # Add operator if available (for trains)
            if transport.get('train_operator'):
                operator_para = doc.add_paragraph()
                operator_para.add_run(f"Operator: {transport['train_operator']}")
            
            if is_train_item:
                # Train journey details table
                journey_table = doc.add_table(rows=2, cols=6)
                journey_table.style = 'Table Grid'
                
                # Journey headers
                journey_headers = ['Departure', 'Arrival', 'Date', 'Dep. Time', 'Arr. Time', 'Duration']
                for j, header in enumerate(journey_headers):
                    cell = journey_table.cell(0, j)
                    cell.paragraphs[0].add_run(header).bold = True
                    self._set_cell_background(cell, '#f0f8ff')
                
                # Journey values
                departure = transport.get('departure_station') or transport.get('pickup_location', '-')
                arrival = transport.get('arrival_station') or transport.get('dropoff_location', '-')
                journey_values = [
                    departure,
                    arrival,
                    transport.get('pickup_date', '-'),
                    transport.get('pickup_time', '-'),
                    transport.get('dropoff_time', '-'),
                    transport.get('duration', '-')
                ]
                for j, value in enumerate(journey_values):
                    journey_table.cell(1, j).paragraphs[0].add_run(str(value) if value else '-')
                
                doc.add_paragraph()  # Spacing
                
                # Train service details table
                service_table = doc.add_table(rows=2, cols=5)
                service_table.style = 'Table Grid'
                
                # Service headers
                service_headers = ['Class', 'Coach/Cabin', 'Seat', 'Platform', 'Meal Service']
                for j, header in enumerate(service_headers):
                    cell = service_table.cell(0, j)
                    cell.paragraphs[0].add_run(header).bold = True
                    self._set_cell_background(cell, '#e8f4e8')
                
                # Service values
                service_values = [
                    transport.get('train_class', 'Standard'),
                    transport.get('coach_number', '-'),
                    transport.get('seat_number', '-'),
                    transport.get('departure_platform', '-'),
                    transport.get('meal_service', 'None')
                ]
                for j, value in enumerate(service_values):
                    service_table.cell(1, j).paragraphs[0].add_run(str(value) if value else '-')
                
                doc.add_paragraph()  # Spacing
                
                # Additional train info
                info_para = doc.add_paragraph()
                info_para.add_run('Passenger: ').bold = True
                passenger = transport.get('passenger_name', 'Not specified')
                passenger_count = transport.get('passenger_count', '')
                if passenger_count and str(passenger_count) != '1':
                    info_para.add_run(f"{passenger} ({passenger_count} passengers)")
                else:
                    info_para.add_run(passenger)
                
                # Confirmation
                confirm_para = doc.add_paragraph()
                confirm_para.add_run('Confirmation: ').bold = True
                confirm_para.add_run(transport.get('confirmation_reference', 'N/A'))
                
                # Luggage if available
                if transport.get('luggage_allowance'):
                    luggage_para = doc.add_paragraph()
                    luggage_para.add_run('Luggage Allowance: ').bold = True
                    luggage_para.add_run(transport['luggage_allowance'])
                
                # Special requests if available
                if transport.get('special_requests'):
                    special_para = doc.add_paragraph()
                    special_para.add_run('Special Requests: ').bold = True
                    special_para.add_run(transport['special_requests'])
                    
            else:
                # Regular transport (car, bus, etc.)
                transport_table = doc.add_table(rows=2, cols=4)
                transport_table.style = 'Table Grid'
                
                # Headers
                headers = ['Pickup', 'Dropoff', 'Date', 'Time']
                for j, header in enumerate(headers):
                    cell = transport_table.cell(0, j)
                    cell.paragraphs[0].add_run(header).bold = True
                    self._set_cell_background(cell, '#f0f8ff')
                
                # Values
                values = [
                    transport.get('pickup_location', '-'),
                    transport.get('dropoff_location', '-'),
                    transport.get('pickup_date', '-'),
                    transport.get('pickup_time', '-')
                ]
                for j, value in enumerate(values):
                    transport_table.cell(1, j).paragraphs[0].add_run(str(value) if value else '-')
                
                doc.add_paragraph()  # Spacing
                
                # Driver info
                driver_para = doc.add_paragraph()
                driver_para.add_run('Driver: ').bold = True
                driver_para.add_run(transport.get('driver_name', 'TBD'))
                
                contact_para = doc.add_paragraph()
                contact_para.add_run('Contact: ').bold = True
                contact_para.add_run(transport.get('driver_contact', 'TBD'))
                
                confirm_para = doc.add_paragraph()
                confirm_para.add_run('Confirmation: ').bold = True
                confirm_para.add_run(transport.get('confirmation_reference', 'N/A'))
            
            doc.add_paragraph()  # Spacing between transports
        
        doc.add_paragraph()
    
    def _add_word_visa_section(self, doc, visas):
        """Add visa section"""
        if not visas:
            return
            
        # Visa section title
        visa_title = doc.add_paragraph()
        visa_run = visa_title.add_run('VISA SERVICES')
        visa_run.bold = True
        visa_run.font.size = Pt(12)
        visa_run.font.color.rgb = self._hex_to_rgb('#0B1F33')
        
        for i, visa in enumerate(visas):
            # Visa details
            visa_para = doc.add_paragraph()
            visa_run = visa_para.add_run(f"Visa {i+1}")
            visa_run.bold = True
            visa_run.font.size = Pt(11)
            
            # Add visa details as paragraph
            details = []
            if visa.get('destination'):
                details.append(f"Destination: {visa['destination']}")
            if visa.get('type'):
                details.append(f"Type: {visa['type']}")
            if visa.get('status'):
                details.append(f"Status: {visa['status']}")
            
            if details:
                doc.add_paragraph(' | '.join(details))
        
        doc.add_paragraph()
    
    def _add_word_footer(self, doc, company_config):
        """Add footer with company information"""
        doc.add_paragraph()
        
        # Footer
        footer_para = doc.add_paragraph()
        footer_para.alignment = WD_ALIGN_PARAGRAPH.CENTER
        
        footer_run = footer_para.add_run(f"{company_config.get('name', 'Arab Office for Travel and Tourism')}")
        footer_run.bold = True
        footer_run.font.size = Pt(10)
        
        footer_para.add_run('\n')
        
        contact_info = []
        if company_config.get('email'):
            contact_info.append(f"Email: {company_config['email']}")
        if company_config.get('phone'):
            contact_info.append(f"Phone: {company_config['phone']}")
        if company_config.get('website'):
            contact_info.append(f"Website: {company_config['website']}")
        
        if contact_info:
            contact_run = footer_para.add_run(' | '.join(contact_info))
            contact_run.font.size = Pt(9)
    
    def _hex_to_rgb(self, hex_color):
        """Convert hex color to RGB tuple"""
        from docx.shared import RGBColor
        hex_color = hex_color.lstrip('#')
        return RGBColor(int(hex_color[0:2], 16), int(hex_color[2:4], 16), int(hex_color[4:6], 16))
    
    def _set_cell_background(self, cell, color):
        """Set cell background color"""
        try:
            # Remove # from color if present
            color = color.lstrip('#')
            
            # Set cell background
            cell_xml = cell._tc
            cell_pr = cell_xml.get_or_add_tcPr()
            shading = OxmlElement('w:shd')
            shading.set(qn('w:fill'), color)
            cell_pr.append(shading)
        except Exception as e:
            logging.warning(f"Could not set cell background color: {e}")
    
    def _remove_table_borders(self, table):
        """Remove table borders"""
        try:
            tbl = table._tbl
            tblPr = tbl.tblPr
            tblBorders = OxmlElement('w:tblBorders')
            for border_name in ['top', 'left', 'bottom', 'right', 'insideH', 'insideV']:
                border = OxmlElement(f'w:{border_name}')
                border.set(qn('w:val'), 'nil')
                tblBorders.append(border)
            tblPr.append(tblBorders)
        except Exception as e:
            logging.warning(f"Could not remove table borders: {e}")
    
    def _prepare_passenger_data(self, customer):
        """Prepare passenger data from ALL flight segments to show complete passenger list with ticket numbers"""
        passengers = []
        added_passengers = set()  # Track unique passengers to avoid duplicates
        
        # Get flight data using the same logic as the voucher
        flight_data = self._extract_flight_data(self.booking.service_items)
        
        if flight_data and flight_data.get('segments'):
            # First, try to get passenger data from the most complete confirmation
            best_passenger_names = []
            best_passenger_types = []
            best_ticket_numbers = []
            
            # Look for confirmations with both passenger names and ticket numbers
            for segment in flight_data['segments']:
                if 'passenger_names' in segment and segment['passenger_names']:
                    segment_passenger_names = segment['passenger_names']
                    segment_passenger_types = segment.get('passenger_types', [])
                    segment_ticket_numbers = segment.get('ticket_numbers', [])
                    
                    # Use this segment if it has more complete data
                    if len(segment_passenger_names) > len(best_passenger_names):
                        best_passenger_names = segment_passenger_names
                        best_passenger_types = segment_passenger_types
                        best_ticket_numbers = segment_ticket_numbers
            
            # If no segment-specific data, try global flight data
            if not best_passenger_names and flight_data.get('passenger_names'):
                best_passenger_names = flight_data['passenger_names']
                best_passenger_types = flight_data.get('passenger_types', [])
                best_ticket_numbers = flight_data.get('ticket_numbers', [])
            
            # Create passenger list with sequential ticket assignment
            if best_passenger_names:
                for i, name in enumerate(best_passenger_names):
                    if name not in added_passengers:
                        # Get ticket number for this passenger (sequential assignment)
                        ticket_number = ''
                        if i < len(best_ticket_numbers) and best_ticket_numbers[i]:
                            ticket_number = best_ticket_numbers[i]
                        
                        # Get passenger type (default to Adult if not provided)
                        passenger_type = 'Adult'
                        if i < len(best_passenger_types) and best_passenger_types[i]:
                            passenger_type = best_passenger_types[i]
                        
                        passengers.append({
                            'name': name,
                            'type': passenger_type,
                            'ticket_number': ticket_number
                        })
                        added_passengers.add(name)
                
                return passengers
        
        # Final fallback to customer data if no confirmation passenger data
        if customer:
            full_name = f"Mr. {customer.first_name} {customer.last_name}" if customer.first_name and customer.last_name else "Passenger"
            passengers.append({
                'name': full_name,
                'type': 'Adult',
                'ticket_number': ''
            })
        
        return passengers