import os
import json
import base64
import logging
import httpx
import ssl
from openai import OpenAI
from pdf2image import convert_from_bytes
from PIL import Image
import io
import anthropic
from anthropic import Anthropic

# AI Model Configuration  
# OpenAI configuration for document analysis
MODEL_NAME = "gpt-4o"
BASE_URL = "https://api.openai.com/v1"

# Claude configuration for document analysis
# The newest Anthropic model is "claude-sonnet-4-20250514", not "claude-3-7-sonnet-20250219", "claude-3-5-sonnet-20241022" nor "claude-3-sonnet-20240229".
CLAUDE_MODEL = "claude-sonnet-4-20250514"

def normalize_meal_plan(meal_plan_value):
    """
    Normalize meal plan values to standard format
    """
    if not meal_plan_value:
        return "Room Only"
    
    # Convert to lowercase for easier matching
    value = meal_plan_value.strip().lower()
    
    # Normalize to standard meal plan values
    if value in ['breakfast', 'with breakfast', 'bb', 'b&b', 'b&bf', 'bed & breakfast', 'breakfast included', 'continental breakfast', 'cp']:
        return "Bed & Breakfast"
    elif value in ['room only', 'ro', 'accommodation only', 'no breakfast']:
        return "Room Only"
    elif value in ['half board', 'hb', 'half-board']:
        return "Half Board"
    elif value in ['full board', 'fb', 'full-board']:
        return "Full Board"
    elif value in ['all inclusive', 'ai', 'all inclsive', 'all-inclusive']:
        return "All Inclusive"
    elif value in ['ultra all inclusive', 'uai', 'premium all inclusive']:
        return "Ultra All Inclusive"
    else:
        # Return as-is if no match found
        return meal_plan_value

# Create a more robust AI client with better SSL handling
def create_robust_openai_client():
    """Create OpenAI client with robust connection handling"""
    try:
        # Create SSL context with more permissive settings
        ssl_context = ssl.create_default_context()
        ssl_context.check_hostname = True
        ssl_context.verify_mode = ssl.CERT_REQUIRED
        
        # Create httpx client with robust settings
        http_client = httpx.Client(
            timeout=httpx.Timeout(60.0, connect=10.0),  # 60s total, 10s connect
            limits=httpx.Limits(max_connections=5, max_keepalive_connections=2),
            verify=ssl_context,
            follow_redirects=True,
            max_redirects=3
        )
        
        return OpenAI(
            api_key=os.environ.get("OPENAI_API_KEY"),
            base_url=BASE_URL,
            http_client=http_client,
            max_retries=3,
            timeout=45.0
        )
    except Exception as e:
        logger.error(f"Failed to create robust AI client: {e}")
        # Fallback to default client
        return OpenAI(
            api_key=os.environ.get("OPENAI_API_KEY"),
            base_url=BASE_URL,
            timeout=30.0,
            max_retries=2
        )

def create_claude_client():
    """Create Claude (Anthropic) client for image analysis"""
    try:
        api_key = os.environ.get("ANTHROPIC_API_KEY")
        if not api_key:
            logger.error("ANTHROPIC_API_KEY not found in environment")
            return None
            
        return Anthropic(api_key=api_key, timeout=45.0)
    except Exception as e:
        logger.error(f"Failed to create Claude client: {e}")
        return None

# Initialize logging
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

# Log AI service being used
logger.info("🤖 Using OpenAI API for document analysis")
logger.info(f"📋 Model: {MODEL_NAME}")
logger.info(f"🔗 Base URL: {BASE_URL}")

def format_image_content(image_data, text_prompt):
    """
    Format image content for OpenAI vision API
    """
    # Determine image format
    if image_data.startswith("/9j/"):
        image_format = "jpeg"
    elif image_data.startswith("iVBOR"):
        image_format = "png"
    else:
        image_format = "jpeg"  # fallback
    
    # OpenAI format: structured content with image_url
    data_uri = f"data:image/{image_format};base64,{image_data}"
    return [
        {"type": "text", "text": text_prompt},
        {"type": "image_url", "image_url": {"url": data_uri}}
    ]

def create_vision_client():
    """
    Create a client specifically for vision tasks
    Uses OpenAI for image analysis
    """
    try:
        # Create SSL context with more permissive settings
        ssl_context = ssl.create_default_context()
        ssl_context.check_hostname = True
        ssl_context.verify_mode = ssl.CERT_REQUIRED
        
        # Create httpx client with robust settings
        http_client = httpx.Client(
            timeout=httpx.Timeout(60.0, connect=10.0),
            limits=httpx.Limits(max_connections=5, max_keepalive_connections=2),
            verify=ssl_context,
            follow_redirects=True,
            max_redirects=3
        )
        
        return OpenAI(
            api_key=os.environ.get("OPENAI_API_KEY"),
            base_url="https://api.openai.com/v1",
            http_client=http_client,
            max_retries=3,
            timeout=45.0
        )
    except Exception as e:
        logger.error(f"Failed to create vision client: {e}")
        return OpenAI(
            api_key=os.environ.get("OPENAI_API_KEY"),
            base_url="https://api.openai.com/v1",
            timeout=30.0,
            max_retries=2
        )

def create_vision_message(role, text_prompt, image_data=None):
    """
    Create a properly formatted message for vision API calls
    Vision always uses OpenAI format since DeepSeek doesn't support images
    """
    if image_data:
        # Always use OpenAI format for vision
        image_format = "jpeg" if image_data.startswith("/9j/") else "png"
        data_uri = f"data:image/{image_format};base64,{image_data}"
        return {
            "role": role, 
            "content": [
                {"type": "text", "text": text_prompt},
                {"type": "image_url", "image_url": {"url": data_uri}}
            ]
        }
    else:
        # Text-only message
        return {"role": role, "content": text_prompt}

def get_empty_result_template(error_message=None):
    """Helper function to return a standardized empty result template"""
    result = {
        "flight_number": "",
        "airline": "",
        "departure_airport": "",
        "departure_code": "",
        "arrival_airport": "",
        "arrival_code": "",
        "departure_date": "",
        "departure_time": "",
        "arrival_date": "",
        "arrival_time": "",
        "booking_reference": "",
        "passenger_names": [],
        "passenger_types": [],
        "ticket_numbers": []
    }

    if error_message:
        result["error"] = error_message

    return result

def convert_pdf_to_image(pdf_data):
    """
    Convert PDF to image for analysis.
    
    Args:
        pdf_data: Raw PDF file data (bytes)
        
    Returns:
        Base64 encoded image data of all pages combined or first page if combination fails
    """
    try:
        # Convert PDF to images (all pages, max 5 for performance)
        images = convert_from_bytes(pdf_data, dpi=200)
        
        if not images:
            logger.error("No pages found in PDF")
            return None
        
        # Limit to first 5 pages to avoid performance issues
        images = images[:5]
        logger.info(f"Processing {len(images)} pages from PDF")
        
        MAX_DIM = 7800  # Claude's hard limit is 8000px; keep a small buffer

        if len(images) == 1:
            # Single page - resize if needed
            single = images[0]
            if single.width > MAX_DIM or single.height > MAX_DIM:
                scale = min(MAX_DIM / single.width, MAX_DIM / single.height)
                new_w = int(single.width * scale)
                new_h = int(single.height * scale)
                single = single.resize((new_w, new_h), Image.LANCZOS)
                logger.info(f"Single-page PDF resized to {new_w}x{new_h}")
            img_buffer = io.BytesIO()
            single.save(img_buffer, format='PNG')
            img_data = base64.b64encode(img_buffer.getvalue()).decode('utf-8')
        else:
            # Multiple pages - combine vertically
            total_width = max(img.width for img in images)
            total_height = sum(img.height for img in images) + (len(images) - 1) * 20  # 20px spacing
            
            # Create combined image
            combined_img = Image.new('RGB', (total_width, total_height), 'white')
            
            y_offset = 0
            for img in images:
                # Center the image if it's narrower than total width
                x_offset = (total_width - img.width) // 2
                combined_img.paste(img, (x_offset, y_offset))
                y_offset += img.height + 20  # Add spacing
            
            # Resize combined image if either dimension exceeds Claude's 8000px limit
            if combined_img.width > MAX_DIM or combined_img.height > MAX_DIM:
                scale = min(MAX_DIM / combined_img.width, MAX_DIM / combined_img.height)
                new_w = int(combined_img.width * scale)
                new_h = int(combined_img.height * scale)
                combined_img = combined_img.resize((new_w, new_h), Image.LANCZOS)
                logger.info(f"Combined PDF ({len(images)} pages) resized to {new_w}x{new_h}")
            
            # Convert combined image to base64
            img_buffer = io.BytesIO()
            combined_img.save(img_buffer, format='PNG')
            img_data = base64.b64encode(img_buffer.getvalue()).decode('utf-8')
        
        logger.info(f"Successfully converted PDF to image, size: {len(img_data)}")
        return img_data
        
    except Exception as e:
        logger.error(f"Error converting PDF to image: {str(e)}")
        # Fallback to first page only if multi-page processing fails
        try:
            images = convert_from_bytes(pdf_data, first_page=1, last_page=1, dpi=200)
            if images:
                fallback_img = images[0]
                if fallback_img.width > 7800 or fallback_img.height > 7800:
                    scale = min(7800 / fallback_img.width, 7800 / fallback_img.height)
                    fallback_img = fallback_img.resize((int(fallback_img.width * scale), int(fallback_img.height * scale)), Image.LANCZOS)
                    logger.info("Fallback image resized to fit within 7800px")
                img_buffer = io.BytesIO()
                fallback_img.save(img_buffer, format='PNG')
                img_data = base64.b64encode(img_buffer.getvalue()).decode('utf-8')
                logger.info("Fallback: Using first page only")
                return img_data
        except Exception as fallback_e:
            logger.error(f"Fallback also failed: {str(fallback_e)}")
        return None

def convert_pdf_to_images_list(pdf_data, max_pages=4, dpi=180):
    """
    Convert PDF to a list of base64-encoded images, one per page.
    Keeps full per-page resolution so OCR quality is maximised.

    Args:
        pdf_data: Raw PDF bytes
        max_pages: Maximum number of pages to process
        dpi: Rendering DPI (180 is a good balance of quality vs size)

    Returns:
        List of base64-encoded PNG strings, or None on failure
    """
    try:
        images = convert_from_bytes(pdf_data, dpi=dpi)
        if not images:
            logger.error("convert_pdf_to_images_list: no pages found")
            return None

        images = images[:max_pages]
        MAX_DIM = 7800

        result = []
        for i, img in enumerate(images):
            if img.width > MAX_DIM or img.height > MAX_DIM:
                scale = min(MAX_DIM / img.width, MAX_DIM / img.height)
                img = img.resize((int(img.width * scale), int(img.height * scale)), Image.LANCZOS)
                logger.info(f"PDF page {i+1} resized to {img.width}x{img.height}")
            buf = io.BytesIO()
            img.save(buf, format='PNG')
            result.append(base64.b64encode(buf.getvalue()).decode('utf-8'))

        logger.info(f"convert_pdf_to_images_list: {len(result)} pages ready")
        return result

    except Exception as e:
        logger.error(f"convert_pdf_to_images_list failed: {str(e)}")
        return None


def analyze_flight_ticket(image_data, model='openai'):
    """
    Analyze a flight ticket image using selected AI model's vision capabilities.

    Args:
        image_data: Base64 encoded image data
        model: AI model to use ('openai' or 'claude')

    Returns:
        Dictionary containing extracted flight information
    """
    if model == 'claude':
        return analyze_flight_ticket_claude(image_data)
    else:
        # Default to OpenAI
        return analyze_flight_ticket_openai(image_data)

def analyze_flight_ticket_openai(image_data):
    """
    Analyze a flight ticket image using OpenAI's vision capabilities.
    """
    api_key = os.environ.get("OPENAI_API_KEY")
    if not api_key:
        logger.error("OpenAI API key not found in environment variables")
        return get_empty_result_template("OpenAI API key not configured")

    client = create_robust_openai_client()

    try:
        system_prompt = """
        You are an expert airline ticket analyzer specializing in complex multi-leg and connecting flight itineraries. 
        Examine this airline ticket/e-ticket carefully and extract ALL flight information.

        CRITICAL: Look for ALL flight segments including:
        - Outbound flights (departure city to destination)
        - Return flights (destination back to origin)  
        - Connecting flights (intermediate stops)
        - Multi-city segments (different destinations)
        - Code-share flights (same journey operated by different airlines)

        AIRLINE TICKET PATTERNS TO RECOGNIZE:
        - Qatar Airways tickets often show connecting flights through Doha (DOH)
        - Emirates tickets may connect through Dubai (DXB)
        - Turkish Airlines connects through Istanbul (IST)
        - Look for flight tables, itinerary sections, or segment listings
        - Check for "via" or "connecting through" phrases
        - Identify layover times and connection airports

        For EACH flight segment found, extract:
        1. Flight number (e.g., 'QR 402', 'EK 903', 'TK 154')
        2. Airline name (Qatar Airways, Emirates, Turkish Airlines, etc.)
        3. Departure airport with city name and code (e.g., 'Amman Queen Alia (AMM)')
        4. Arrival airport with city name and code (e.g., 'Doha Hamad (DOH)')
        5. Flight date (YYYY-MM-DD format preferred)
        6. Departure time (HH:MM in 24-hour format)
        7. Arrival time (HH:MM in 24-hour format)
        8. Connection type ("direct", "connecting", "layover")
        9. Aircraft type if visible (e.g., "Boeing 777", "Airbus A350")
        10. **PASSENGERS FOR THIS SEGMENT**: Names of passengers traveling on this specific flight
        11. **PASSENGER TYPES FOR THIS SEGMENT**: Age classification for each passenger (Adult/Child/Infant)
        12. **TICKET NUMBERS FOR THIS SEGMENT**: Ticket numbers for passengers on this specific flight

        SEGMENT-SPECIFIC PASSENGER ASSIGNMENT - **VERY IMPORTANT**:
        **DEFAULT RULE**: If passengers are listed at the TOP of the document (in header or passenger list), they ALL travel on ALL flight segments together.
        
        **HOW TO ASSIGN PASSENGERS**:
        1. **MOST COMMON CASE (95% of tickets)**: ALL passengers listed at top = ALL passengers on EVERY segment
           - If you see 5 passengers listed in header → Assign all 5 to EVERY flight segment
           - If you see seats assigned to all passengers on each flight → All passengers on that flight
           - Example: Header shows "HAMADEH/AMEERA MRS, HAMADEH/MOTASEM MR, HAMADEH/FARAH MS, HAMADEH/YAFA MS, HAMADEH/MOHAMMAD (INF)"
             AND Segment 1 shows seats for all 5 passengers → ALL 5 passengers travel on Segment 1
             AND Segment 2 shows seats for all 5 passengers → ALL 5 passengers travel on Segment 2
             (Same logic for all segments)
        
        2. **RARE CASE**: Only if the document EXPLICITLY shows different passengers per segment (very uncommon)
           - Example of explicit difference: "Segment 1: John Smith only", "Segment 2: Jane Smith only"
        
        3. **LOOK FOR SEAT ASSIGNMENTS**: If each flight segment lists seat numbers for ALL passengers, that confirms ALL passengers are on ALL segments
        
        **BOTTOM LINE**: When in doubt, assign ALL passengers to ALL segments. This is the correct behavior for 99% of family/group bookings.

        PASSENGER & BOOKING INFO - CRITICAL PNR EXTRACTION:
        **HIGHEST PRIORITY**: Look VERY carefully for PNR/Booking Reference/Confirmation codes:
        - **Search patterns**: PNR, PN, Booking Reference, Confirmation Code, Record Locator, Reservation Code
        - **Format variations**: Usually 5-7 alphanumeric characters (e.g., "ABC123", "XVS04V", "PQRST1", "7G4HJ2")
        - **Common locations**: Header sections, passenger details area, booking summary, confirmation details
        - **Labels to look for**: "PNR:", "PN:", "Booking Ref:", "Confirmation:", "Record Locator:", "Reservation:"
        - **Arabic/multilingual**: May appear in Arabic or other languages alongside English
        - **CRITICAL**: Include PNR in BOTH the global booking_reference AND in each flight segment
        - **Segment-specific PNRs**: Each flight segment may have its own PNR (especially for connecting flights)
        - **PASSENGER TYPES**: Identify passenger age categories for each passenger:
          * **Adult**: Passengers 12+ years old, or if no age specified assume Adult
          * **Child**: Passengers 2-11 years old, look for "CHD", "Child", age indicators
          * **Infant**: Passengers under 2 years old, look for "INF", "Infant", "Baby"
          * **Default**: If no age information found, classify as "Adult"
          * **Sequential matching**: passenger_types array must match passenger_names order
        - Passenger names per flight segment (not just globally)
        - **CRITICAL: E-ticket numbers** - Look EXTREMELY carefully for ticket numbers throughout the document:
          * **HIGHEST PRIORITY SEARCH AREAS**:
            - **"FLIGHT TICKET(S)" section** - Usually at the bottom of documents
            - **"TKT #" or "TKT#" lines** - Look for pattern "TKT # [3 digits]-[10 digits]-[passenger name]"
            - **"TICKET:" lines** - Look for exact pattern "TICKET: QR/ETKT [3 digits] [10+ digits] FOR [passenger name]"
            - **"GENERAL INFORMATION" section** - Often contains ticket numbers at the end
            - **Example from Emirates**: "TKT # 176-2418763658-HAMADEH / AMEERA MRS" → extract "176-2418763658" or "1762418763658"
            - **Example from Qatar**: "TICKET: QR/ETKT 157 2126932797 FOR HREISH/MOHAMMED MR" → extract "2126932797"
          * **Ticket number formats to find** (CAPTURE ALL, EVERY PASSENGER NEEDS A TICKET):
            - **Emirates TKT format**: "TKT # XXX-XXXXXXXXXX-PASSENGER" (e.g., "TKT # 176-2418763658-HAMADEH/AMEERA MRS")
            - **Emirates ETKT format**: "EK/ETKT XXX-XXXXXXXXXX" (e.g., "EK/ETKT 176-2418763658")
            - **Qatar Airways pattern**: "QR/ETKT [3-digit code] [10-13 digit number]" (e.g., "QR/ETKT 157 2126932797")
            - **Turkish Airlines pattern**: "TK/ETKT [digits] [10-13 digit number]"
            - **Plain number pattern**: 10-13 digit numbers in ticket sections (e.g., 2126932797, 1572345678901)
          * **Search locations**:
            - Bottom sections labeled "FLIGHT TICKET(S)", "TICKETS", "E-TICKETS"
            - Lines starting with "TICKET:" 
            - Passenger details sections
            - Confirmation/summary areas
            - Barcode regions and reference sections
          * **CRITICAL EXTRACTION RULE**: When you find "TICKET: QR/ETKT 157 2126932797 FOR PASSENGER", extract the NUMBER AFTER the 3-digit code
            - From "QR/ETKT 157 2126932797" → extract "2126932797" 
            - From "EK/ETKT 618 1234567890" → extract "1234567890"
          * **ASSIGNMENT TO ALL SEGMENTS**: If only ONE ticket number is found (like "2126932797"), assign it to ALL flight segments for that passenger
            - Single ticket for multi-segment journey: Same ticket number goes to all segments where that passenger travels
            - Multiple tickets for multiple passengers: Assign sequentially per passenger per segment
          * **SEARCH EVERYWHERE**: passenger tables, flight-specific sections, segment details, bottom of document
          * **NEVER LEAVE EMPTY**: If you find ANY ticket number, assign it to the passenger across ALL their flight segments
        - Travel class (Economy, Business, First)
        - Seat assignments if shown

        OUTPUT FORMAT - JSON ONLY:
        **CRITICAL**: For each segment, passenger_names, passenger_types, and ticket_numbers arrays MUST be in matching sequential order
        {
            "flight_type": "one_way|round_trip|multi_city",
            "segments": [
                {
                    "flight_number": "QR 402",
                    "airline": "Qatar Airways", 
                    "departure_airport": "Amman Queen Alia Intl",
                    "departure_code": "AMM",
                    "arrival_airport": "Doha Hamad Intl",
                    "arrival_code": "DOH",
                    "flight_date": "2025-07-15",
                    "departure_time": "14:30",
                    "arrival_time": "16:45",
                    "duration": "2h 15m",
                    "connection_type": "connecting",
                    "aircraft_type": "Boeing 777",
                    "pnr": "XVS04V",
                    "passenger_names": ["John Smith", "Jane Smith", "Baby Smith"],
                    "passenger_types": ["Adult", "Adult", "Infant"],
                    "ticket_numbers": ["1572345678901", "1572345678902", "1572345678903"]
                }
            ],
            "booking_reference": "ABC123",
            "travel_class": "Economy",
            "terminal": "Terminal 3",
            "baggage_allowance": "23kg",
            "seat_assignment": "12A, 12B"
        }

        IMPORTANT: 
        - Add ALL segments as separate objects in the segments array
        - For connecting flights, identify the connection airport correctly
        - If round-trip, ensure both outbound AND return segments are captured
        - For multi-city, capture each city-to-city segment
        - **TICKET NUMBERS ARE THE TOP PRIORITY** - Look EXTREMELY carefully throughout the entire document:
          * **MANDATORY SEARCH AREAS** (check ALL of these):
            1. **"FLIGHT TICKET(S)" section** - Usually at document bottom
            2. **Lines starting with "TICKET:"** - Most common location
            3. **E-TICKET or ETKT sections** - Electronic ticket references
            4. **Passenger detail tables** - May have ticket columns
            5. **Confirmation/booking summary** - Reference numbers area
          * **EXACT PATTERN EXAMPLES** (EXTRACT ALL TICKET NUMBERS YOU SEE):
            - "TKT # 176-2418763658-HAMADEH / AMEERA MRS" → EXTRACT: "176-2418763658" or "1762418763658"
            - "TKT# 176-2418763659-HAMADEH / MOTASEM MR" → EXTRACT: "176-2418763659" or "1762418763659"
            - "TICKET: QR/ETKT 157 2126932797 FOR HREISH/MOHAMMED MR" → EXTRACT: "2126932797"
            - "TICKET: EK/ETKT 618 1234567890 FOR SMITH/JOHN MR" → EXTRACT: "1234567890"
            - "E-TICKET: 9876543210 PASSENGER: DOE/JANE MS" → EXTRACT: "9876543210"
            - **CRITICAL**: If you see 5 passengers, you MUST extract 5 ticket numbers (one per passenger)
          * **NUMBER EXTRACTION RULES** (CAPTURE EVERY TICKET NUMBER):
            - **Emirates TKT format**: Extract "XXX-XXXXXXXXXX" from "TKT # 176-2418763658-PASSENGER"
            - **Standard ETKT format**: Extract number after airline code (QR/ETKT, EK/ETKT, etc.)
            - **Plain number format**: Extract standalone long numbers (10+ digits) in ticket sections
            - **CRITICAL**: Count passengers → Count ticket numbers → They MUST match
            - Include ALL ticket numbers found - NEVER leave arrays empty if ticket numbers exist in the document
            - If document shows 5 passengers with 5 TKT # lines, you MUST extract all 5 ticket numbers
          * **ASSIGNMENT STRATEGY**:
            - If ONE ticket found: Assign SAME ticket to ALL segments for that passenger
            - If multiple tickets found: Assign one per passenger per segment
            - **CRITICAL**: Same passenger on multiple segments = SAME ticket number for ALL their segments
          * **DEBUGGING**: If you find "TICKET: QR/ETKT 157 2126932797", you MUST extract "2126932797" and assign it
        - If information is unclear, extract what you can confidently read
        - Ticket number extraction is more important than other details - prioritize finding these numbers
        """

        logger.info(f"Sending request to OpenAI API with image of size {len(image_data)}")

        # Determine format based on base64 prefix
        image_format = "jpeg"
        if image_data.startswith("/9j/"):
            image_format = "jpeg"
        elif image_data.startswith("iVBOR"):
            image_format = "png"

        # For vision tasks, always use OpenAI (DeepSeek doesn't support image analysis)
        vision_client = create_vision_client()
        
        messages = [
            {"role": "system", "content": system_prompt},
            create_vision_message("user", "Please analyze this flight ticket and extract all available information.", image_data)
        ]

        response = vision_client.chat.completions.create(
            model="gpt-4o",  # Always use OpenAI's vision model
            messages=messages,
            response_format={"type": "json_object"},
            max_tokens=3000,
            timeout=45
        )

        content = response.choices[0].message.content
        if not content:
            logger.error("Empty response from OpenAI API")
            return get_empty_result_template("Empty response from OpenAI API")

        # Check if the response was truncated
        finish_reason = response.choices[0].finish_reason
        if finish_reason == 'length':
            logger.warning("OpenAI response was truncated due to token limit")
            
        logger.info(f"Raw response length: {len(content)} characters")
        logger.info(f"Finish reason: {finish_reason}")
        logger.info(f"Raw response: {content}")  # Full response for debugging

        try:
            # Handle potential markdown JSON formatting and truncation
            if content.startswith('```json'):
                content = content[7:-3].strip()
            elif content.startswith('```'):
                content = content[3:-3].strip()
            
            # If response was truncated, try to fix incomplete JSON
            if finish_reason == 'length' and not content.endswith('}'):
                logger.warning("Attempting to fix truncated JSON response")
                # Count open/close braces to try to balance them
                open_braces = content.count('{')
                close_braces = content.count('}')
                missing_braces = open_braces - close_braces
                content = content.rstrip(',') + '}' * missing_braces
            
            result = json.loads(content)
            logger.info("Successfully parsed OpenAI response")

            # Ensure the result has the new multi-segment format
            if 'segments' not in result:
                # Convert old format to new format
                if any(key in result for key in ["flight_number", "airline", "departure_airport"]):
                    segments = [{
                        "flight_number": result.get("flight_number", ""),
                        "airline": result.get("airline", ""),
                        "departure_airport": result.get("departure_airport", ""),
                        "departure_code": result.get("departure_code", ""),
                        "arrival_airport": result.get("arrival_airport", ""),
                        "arrival_code": result.get("arrival_code", ""),
                        "flight_date": result.get("departure_date", ""),
                        "departure_time": result.get("departure_time", ""),
                        "arrival_time": result.get("arrival_time", ""),
                        "duration": "",
                        "connection_type": "",
                        "aircraft_type": ""
                    }]
                    result = {
                        "flight_type": "one_way",
                        "segments": segments,
                        "booking_reference": result.get("booking_reference", ""),
                        "passenger_names": result.get("passenger_names", []),
                        "passenger_types": result.get("passenger_types", []),
                        "ticket_numbers": result.get("ticket_numbers", []),
                        "travel_class": "",
                        "terminal": "",
                        "baggage_allowance": "",
                        "seat_assignment": ""
                    }
                else:
                    # Empty result
                    result = {
                        "flight_type": "one_way",
                        "segments": [],
                        "booking_reference": "",
                        "passenger_names": [],
                        "passenger_types": [],
                        "ticket_numbers": [],
                        "travel_class": "",
                        "terminal": "",
                        "baggage_allowance": "",
                        "seat_assignment": ""
                    }

            # Ensure segments is a list
            if not isinstance(result.get('segments'), list):
                result['segments'] = []

            # Validate each segment has required keys
            for segment in result['segments']:
                segment_keys = [
                    "flight_number", "airline", "departure_airport", "departure_code",
                    "arrival_airport", "arrival_code", "flight_date", "departure_time",
                    "arrival_time", "duration", "connection_type", "aircraft_type"
                ]
                for key in segment_keys:
                    if key not in segment:
                        segment[key] = ""

            # Check if ticket numbers were found - if not, make a second targeted call
            ticket_numbers_found = False
            for segment in result.get('segments', []):
                tickets = segment.get('ticket_numbers', [])
                logger.info(f"Checking segment tickets: {tickets}")
                if tickets and len(tickets) > 0:
                    # Check for actual ticket numbers (not placeholder text)
                    valid_tickets = [t for t in tickets if t and t not in ['Not Provided', 'N/A', '', 'None', 'not provided', 'not available']]
                    logger.info(f"Valid tickets after filtering: {valid_tickets}")
                    if valid_tickets:
                        ticket_numbers_found = True
                        break
            
            logger.info(f"Final ticket_numbers_found status: {ticket_numbers_found}")
            
            if not ticket_numbers_found:
                logger.warning("No ticket numbers found in main analysis, trying targeted extraction...")
                ticket_numbers = extract_ticket_numbers_only(image_data)
                if not ticket_numbers:
                    logger.warning("Targeted extraction failed, trying plain text extraction...")
                    ticket_numbers = extract_ticket_numbers_plain_text(image_data)
                if ticket_numbers:
                    logger.info(f"Found ticket numbers via fallback extraction: {ticket_numbers}")
                    # Assign found ticket numbers to all segments for all passengers
                    for i, segment in enumerate(result.get('segments', [])):
                        logger.info(f"Segment {i}: passenger_names={segment.get('passenger_names')}, current_tickets={segment.get('ticket_numbers')}")
                        # Assign the same ticket number to all segments (same passenger)
                        if segment.get('passenger_names'):
                            segment['ticket_numbers'] = ticket_numbers.copy()  # Assign all found tickets
                            logger.info(f"Assigned tickets to segment {i}: {segment['ticket_numbers']}")
                        
                    # Also assign to the main result level for compatibility
                    if 'ticket_numbers' in result:
                        result['ticket_numbers'] = ticket_numbers.copy()
                        logger.info(f"Assigned tickets to main result: {result['ticket_numbers']}")

            return result

        except json.JSONDecodeError as json_err:
            logger.error(f"Failed to parse JSON: {json_err}")
            logger.error(f"Raw content: {content}")
            return get_empty_result_template(f"Failed to parse response: {json_err}")

    except (ConnectionError, TimeoutError, OSError) as conn_err:
        logger.error(f"Network/SSL connection error with OpenAI API: {str(conn_err)}")
        return get_empty_result_template("Unable to connect to AI analysis service. Please try again.")
    except Exception as e:
        logger.error(f"Error in OpenAI analysis: {str(e)}")
        return get_empty_result_template(f"Error analyzing ticket: {str(e)}")

def extract_ticket_numbers_only(image_data):
    """
    Make a targeted OpenAI call specifically to extract ticket numbers
    """
    api_key = os.environ.get("OPENAI_API_KEY")
    if not api_key:
        return []

    client = create_robust_openai_client()

    try:
        ticket_only_prompt = """
        Look at this airline ticket document and find ALL ticket numbers for ALL passengers.
        
        CRITICAL: Look for ALL of these patterns:
        1. **Emirates TKT format**: "TKT # 176-2418763658-HAMADEH / AMEERA MRS"
           → Extract: "176-2418763658" or "1762418763658"
        2. **Qatar Airways**: "TICKET: QR/ETKT 157 2126932797 FOR HREISH/MOHAMMED MR"
           → Extract: "2126932797"
        3. **Standard ETKT**: "EK/ETKT 176-2418763658" or "QR/ETKT 157 2126932797"
        
        Search in these sections:
        - "GENERAL INFORMATION" section
        - "TKT #" or "TKT#" lines
        - "TICKET:" lines
        - "E-TICKET" or "ETKT" sections
        - Bottom of document
        
        **CRITICAL**: If you see 5 passengers, extract ALL 5 ticket numbers.
        Return as JSON object with ALL ticket numbers you find:
        {"ticket_numbers": ["176-2418763658", "176-2418763659", "176-2418763660", "176-2418763661", "176-2418763662"]}
        
        DO NOT return empty array. Count the passengers and make sure you extract a ticket number for EACH passenger.
        """

        # Determine format based on base64 prefix
        image_format = "jpeg"
        if image_data.startswith("/9j/"):
            image_format = "jpeg"
        elif image_data.startswith("iVBOR"):
            image_format = "png"

        # For vision tasks, always use OpenAI
        vision_client = create_vision_client()
        
        messages = [
            create_vision_message("user", "Find ALL ticket numbers in this document. Extract the COMPLETE ticket number including any prefix digits. For example: if you see 'TICKET: QR/ETKT 176 2391548297', extract '1762391548297' (all 13 digits). Look for patterns like: [3 digits] [space] [10 digits]. Return JSON: {\"exact_text_found\": \"exact line you see\", \"ticket_numbers\": [\"complete numbers with all digits\"]}", image_data)
        ]

        response = vision_client.chat.completions.create(
            model="gpt-4o",  # Always use OpenAI's vision model
            messages=messages,
            response_format={"type": "json_object"},
            max_tokens=800,
            timeout=30
        )

        content = response.choices[0].message.content
        logger.info(f"Raw targeted ticket extraction response: {content}")
        
        if not content:
            return []

        # Parse the response
        if content.startswith('```json'):
            content = content[7:-3].strip()
        elif content.startswith('```'):
            content = content[3:-3].strip()

        try:
            result = json.loads(content)
            logger.info(f"Parsed targeted extraction result: {result}")
            # Log what OpenAI actually saw in the document
            if 'exact_text_found' in result:
                logger.info(f"OpenAI reports seeing this exact text: {result['exact_text_found']}")
            
            # Handle different response formats
            if isinstance(result, list):
                ticket_numbers = result
            elif isinstance(result, dict) and 'ticket_numbers' in result:
                ticket_numbers = result['ticket_numbers']
                logger.info(f"Extracted ticket numbers: {ticket_numbers}")
            elif isinstance(result, dict) and 'tickets' in result:
                ticket_numbers = result['tickets']
            else:
                # Try to extract from any array in the object
                ticket_numbers = []
                for value in result.values():
                    if isinstance(value, list):
                        ticket_numbers.extend(value)
                        break
            
            # Clean and validate ticket numbers - accept 10-13 digit numbers
            clean_tickets = []
            for ticket in ticket_numbers:
                if isinstance(ticket, str) and ticket.isdigit() and len(ticket) >= 10:
                    clean_tickets.append(ticket)
                elif isinstance(ticket, str) and ticket.replace(' ', '').isdigit():
                    # Handle numbers with spaces like "176 2391548297"
                    clean_tickets.append(ticket.replace(' ', ''))
            
            logger.info(f"Targeted ticket extraction found: {clean_tickets}")
            return clean_tickets

        except json.JSONDecodeError:
            logger.error(f"Failed to parse ticket extraction response: {content}")
            return []

    except (ConnectionError, TimeoutError, OSError) as conn_err:
        logger.error(f"Network/SSL connection error in targeted extraction: {str(conn_err)}")
        return []
    except Exception as e:
        logger.error(f"Error in targeted ticket extraction: {str(e)}")
        return []

def extract_ticket_numbers_plain_text(image_data):
    """
    Plain text OpenAI extraction as final fallback
    """
    api_key = os.environ.get("OPENAI_API_KEY")
    if not api_key:
        return []

    client = create_robust_openai_client()

    try:
        # Determine format
        image_format = "jpeg" if image_data.startswith("/9j/") else "png"
        # For vision tasks, always use OpenAI
        vision_client = create_vision_client()
        
        messages = [
            create_vision_message("user", "Find the complete ticket number in this document. Look for patterns like 'TICKET: QR/ETKT 176 2391548297' and extract ALL digits including the 3-digit prefix. For example: if you see '176 2391548297', reply with '1762391548297'. Reply with the complete 13-digit number, nothing else.", image_data)
        ]

        response = vision_client.chat.completions.create(
            model="gpt-4o",  # Always use OpenAI's vision model
            messages=messages,
            max_tokens=100,
            timeout=30
        )

        content = response.choices[0].message.content
        if content:
            content = content.strip()
            logger.info(f"Plain text extraction response: '{content}'")
        else:
            logger.warning("Plain text extraction returned no content")
            return []
        
        # Use regex to find complete ticket numbers (13 digits, can be split by spaces)
        import re
        # Look for 13-digit numbers (with or without spaces)
        numbers = re.findall(r'\b\d{13}\b', content)
        if not numbers:
            # Fallback: look for patterns like "176 2391548297" and join them
            pattern_matches = re.findall(r'\b(\d{3})\s*(\d{10})\b', content)
            numbers = [match[0] + match[1] for match in pattern_matches]
        logger.info(f"Complete ticket numbers found via regex: {numbers}")
        
        return numbers if numbers else []

    except (ConnectionError, TimeoutError, OSError) as conn_err:
        logger.error(f"Network/SSL connection error in plain text extraction: {str(conn_err)}")
        return []  
    except Exception as e:
        logger.error(f"Error in plain text extraction: {str(e)}")
        return []

def analyze_hotel_document(file_data, filename, model='openai'):
    """
    Analyze a hotel booking/confirmation document for hotel information.
    
    Args:
        file_data: Raw file data (bytes)
        filename: Original filename to determine file type
        model: AI model to use ('openai' or 'claude')
        
    Returns:
        Dictionary containing extracted hotel information
    """
    try:
        # Check if it's a PDF
        if filename.lower().endswith('.pdf'):
            logger.info(f"Processing hotel PDF file: {filename}")
            image_data = convert_pdf_to_image(file_data)
            if not image_data:
                return {"error": "Failed to convert PDF to image"}
        else:
            # It's an image file
            logger.info(f"Processing hotel image file: {filename}")
            image_data = base64.b64encode(file_data).decode('utf-8')

        # Use selected model for vision analysis
        return analyze_hotel_image(image_data, model)
        
    except Exception as e:
        logger.error(f"Error analyzing hotel document: {str(e)}")
        return {"error": f"Error analyzing hotel document: {str(e)}"}

def analyze_hotel_image(image_data, model='openai'):
    """
    Analyze a hotel document image using selected vision API
    """
    if model == 'claude':
        return analyze_hotel_image_claude(image_data)
    else:
        # Default to OpenAI
        return analyze_hotel_image_openai(image_data)

def analyze_hotel_image_openai(image_data):
    """
    Analyze a hotel document image using OpenAI Vision API
    """
    api_key = os.environ.get("OPENAI_API_KEY")
    if not api_key:
        return {"error": "OpenAI API key not configured"}

    client = create_robust_openai_client()

    try:
        system_prompt = """
        You are an expert at extracting hotel booking information from documents.
        Analyze this hotel booking confirmation, voucher, or reservation document and extract all available information.
        
        Look for:
        - Hotel name and location
        - Check-in and check-out dates (format as YYYY-MM-DD)
        - Room details (type, number of rooms, guests per room)
        - Meal plan (Room Only, Bed & Breakfast, Half Board, Full Board, All Inclusive)
        - Confirmation/booking reference number
        - Total cost and currency
        - Guest names and room assignments
        - Special requests or dietary requirements
        - Contact information
        
        SPECIAL INSTRUCTIONS FOR BOARD BASIS (MEAL PLAN) - READ CAREFULLY:
        
        PRIORITY ORDER (check these sections in this exact order):
        1. ESSENTIAL INFORMATION section - HIGHEST PRIORITY
        2. CONTRACT COMMENT/INCLUSIONS section - HIGH PRIORITY  
        3. "Included in price:" or "Not included in the price:" sections - HIGH PRIORITY
        4. Room details/room type descriptions - LOWEST PRIORITY (often incorrect)
        
        STRONG SIGNALS FOR BREAKFAST INCLUDED (booking-specific):
        - "Included in price: breakfast" or "Included in price: Breakfast" = BREAKFAST INCLUDED
        - "Meal plan: BB" or "Meal plan: Bed & Breakfast" = BREAKFAST INCLUDED  
        - "Rate includes breakfast" = BREAKFAST INCLUDED
        - "breakfast included" (in rate/inclusions section) = BREAKFAST INCLUDED
        - "with breakfast" (in rate/room description) = BREAKFAST INCLUDED
        
        WEAK SIGNALS (may be generic disclaimers - use with caution):
        - "if the rate is inclusive of breakfast" = May indicate breakfast inclusion, but verify with other strong signals
        - "rate is inclusive of breakfast" = May indicate breakfast inclusion, but verify with other strong signals
        
        IGNORE these generic policy statements:
        - "breakfast will only be provided for maximum number of 2 guests"
        - "additional guests will have to pay for breakfast" 
        - "breakfast charge directly to hotel"
        
        BOARD BASIS MAPPING (return EXACT canonical values):
        * "No Breakfast", "Room Only", "RO", "Accommodation Only" = "Room Only"
        * "Breakfast", "With Breakfast", "BB", "B&B", "B&Bf", "Bed & Breakfast", "Breakfast Included", "Continental Breakfast", "CP" = "Bed & Breakfast"
        * "Half Board", "HB", "HB+", "MAP", "Dinner & Breakfast", "Half Pension" = "Half Board"
        * "Full Board", "FB", "FB+", "AP", "All Meals", "Full Pension" = "Full Board"
        * "All Inclusive", "AI", "AI+", "All Inc", "Soft AI", "Ultra All Inclusive", "UAI" = "All Inclusive"
        
        CRITICAL RULE:
        If ESSENTIAL INFORMATION or CONTRACT sections mention breakfast being provided/inclusive/included, 
        IGNORE any "No Breakfast" in room details - the contract overrides room descriptions.
        
        Default to "Room Only" ONLY if contract/essential sections explicitly state no breakfast.
        
        OUTPUT FORMAT - JSON ONLY:
        {
            "hotel_name": "Hotel Name",
            "location": "City, Country",
            "checkin_date": "2025-08-20",
            "checkout_date": "2025-08-23",
            "confirmation_number": "ABC123456",
            "booking_reference": "REF789",
            "total_cost": "1,200.00 USD",
            "currency": "USD",
            "rooms": [
                {
                    "room_type": "Deluxe Double Room",
                    "meal_plan": "Half Board",
                    "adults": 2,
                    "children": 0,
                    "lead_passenger": "John Smith",
                    "dietary_requirements": "Vegetarian",
                    "checkin_date": "2025-08-20",
                    "checkout_date": "2025-08-23"
                }
            ],
            "special_notes": "Late check-in requested",
            "supplier": "Hotel Direct",
            "contact_phone": "+1234567890",
            "contact_email": "info@hotel.com"
        }
        
        If information is not available, use empty strings or appropriate default values.
        For room counts: if not specified, assume 1 room with 2 adults and 0 children.
        """

        logger.info(f"Sending hotel document to OpenAI API with image of size {len(image_data)}")

        # Determine format based on base64 prefix
        image_format = "jpeg"
        if image_data.startswith("/9j/"):
            image_format = "jpeg"
        elif image_data.startswith("iVBOR"):
            image_format = "png"

        # For vision tasks, always use OpenAI (DeepSeek doesn't support image analysis)
        vision_client = create_vision_client()
        
        messages = [
            {"role": "system", "content": system_prompt},
            create_vision_message("user", "Please analyze this hotel booking document and extract all available information.", image_data)
        ]

        response = vision_client.chat.completions.create(
            model="gpt-4o",  # Always use OpenAI's vision model
            messages=messages,
            response_format={"type": "json_object"},
            max_tokens=2000,
            timeout=45
        )

        content = response.choices[0].message.content
        if not content:
            logger.error("Empty response from OpenAI API for hotel analysis")
            return {"error": "Empty response from AI analysis"}

        logger.info(f"Raw hotel analysis response length: {len(content)} characters")
        logger.info(f"Raw hotel response: {content}")

        try:
            # Handle potential markdown JSON formatting
            if content.startswith('```json'):
                content = content[7:-3].strip()
            elif content.startswith('```'):
                content = content[3:-3].strip()
            
            result = json.loads(content)
            logger.info("Successfully parsed OpenAI hotel response")

            # Ensure rooms is a list
            if 'rooms' not in result or not isinstance(result['rooms'], list):
                result['rooms'] = []

            # Normalize meal plan values in all rooms
            for room in result['rooms']:
                if 'meal_plan' in room:
                    room['meal_plan'] = normalize_meal_plan(room['meal_plan'])

            # If no rooms found, create a default room
            if not result['rooms']:
                result['rooms'] = [{
                    "room_type": "",
                    "meal_plan": "Room Only",
                    "adults": 2,
                    "children": 0,
                    "lead_passenger": "",
                    "dietary_requirements": "",
                    "checkin_date": result.get("checkin_date", ""),
                    "checkout_date": result.get("checkout_date", "")
                }]

            return result

        except json.JSONDecodeError as json_err:
            logger.error(f"Failed to parse hotel JSON: {json_err}")
            logger.error(f"Raw content: {content}")
            return {"error": f"Failed to parse response: {json_err}"}

    except (ConnectionError, TimeoutError, OSError) as conn_err:
        logger.error(f"Network/SSL connection error with OpenAI API: {str(conn_err)}")
        return {"error": "Unable to connect to AI analysis service. Please try again."}
    except Exception as e:
        logger.error(f"Error in OpenAI hotel analysis: {str(e)}")
        return {"error": f"Error analyzing hotel document: {str(e)}"}

def analyze_hotel_image_claude(image_data):
    """
    Analyze a hotel document image using Claude's vision capabilities.
    """
    import os
    try:
        import anthropic
    except ImportError:
        logger.error("Anthropic package not installed")
        return {"error": "Claude integration not available"}
    
    api_key = os.environ.get("ANTHROPIC_API_KEY")
    if not api_key:
        return {"error": "Claude API key not configured"}

    try:
        client = anthropic.Anthropic(api_key=api_key)

        system_prompt = """
        You are an expert at extracting hotel booking information from documents.
        Analyze this hotel booking confirmation, voucher, or reservation document and extract all available information.
        
        Look for:
        - Hotel name and location
        - Check-in and check-out dates (format as YYYY-MM-DD)
        - Room details (type, number of rooms, guests per room)
        - Meal plan (Room Only, Bed & Breakfast, Half Board, Full Board, All Inclusive)
        - Confirmation/booking reference number
        - Total cost and currency
        - Guest names and room assignments

        Return your response as a JSON object with this structure:
        {
            "hotel_name": "Hotel Name",
            "location": "City, Country",
            "checkin_date": "2024-12-15",
            "checkout_date": "2024-12-18",
            "confirmation_number": "ABC123",
            "booking_reference": "REF456",
            "total_cost": "500",
            "currency": "USD",
            "rooms": [
                {
                    "room_type": "Standard Double",
                    "meal_plan": "Bed & Breakfast",
                    "adults": 2,
                    "children": 0,
                    "lead_passenger": "Guest Name"
                }
            ]
        }
        """

        # Determine image format
        image_format = "image/jpeg"
        if image_data.startswith("iVBOR"):
            image_format = "image/png"

        # Create message with image
        message = client.messages.create(
            model=CLAUDE_MODEL,
            max_tokens=1500,
            messages=[
                {
                    "role": "user",
                    "content": [
                        {
                            "type": "image",
                            "source": {
                                "type": "base64",
                                "media_type": image_format,
                                "data": image_data
                            }
                        },
                        {
                            "type": "text",
                            "text": system_prompt
                        }
                    ]
                }
            ]
        )

        # Parse response - Claude content handling
        content = ""
        if message.content and len(message.content) > 0:
            for block in message.content:
                if hasattr(block, 'type') and block.type == 'text':
                    content += block.text
                elif isinstance(block, dict) and 'text' in block:
                    content += block['text']
        
        logger.info(f"Claude hotel analysis response: {content}")

        # Try to parse JSON response
        import json
        try:
            # Clean the response and extract JSON
            if "```json" in content:
                content = content.split("```json")[1].split("```")[0]
            elif "```" in content:
                content = content.split("```")[1]
            
            content = content.strip()
            result = json.loads(content)
            
            logger.info("Successfully parsed Claude hotel response")
            return result
            
        except json.JSONDecodeError as je:
            logger.error(f"Failed to parse Claude hotel JSON response: {str(je)}")
            return {"error": f"Error parsing Claude hotel response: {str(je)}"}

    except Exception as e:
        logger.error(f"Error in Claude hotel analysis: {str(e)}")
        return {"error": f"Error analyzing hotel document with Claude: {str(e)}"}

def analyze_flight_ticket_claude(image_data, image_data_list=None):
    """
    Analyze a flight ticket image using Claude's vision capabilities.

    Args:
        image_data: Base64 encoded image data (single image fallback)
        image_data_list: Optional list of base64 images (one per PDF page).
                         When provided, each page is sent as a separate image block
                         so Claude sees full-resolution text on every page.

    Returns:
        Dictionary containing extracted flight information
    """
    import os
    try:
        # Import anthropic here to avoid issues if not installed
        import anthropic
    except ImportError:
        logger.error("Anthropic package not installed")
        return get_empty_result_template("Claude integration not available")
    
    api_key = os.environ.get("ANTHROPIC_API_KEY")
    if not api_key:
        logger.error("Claude API key not found in environment variables")
        return get_empty_result_template("Claude API key not configured")

    try:
        # The newest Anthropic model is "claude-sonnet-4-20250514", not "claude-3-7-sonnet-20250219", "claude-3-5-sonnet-20241022" nor "claude-3-sonnet-20240229". 
        # If the user doesn't specify a model, always prefer using "claude-sonnet-4-20250514" as it is the latest model.
        client = anthropic.Anthropic(api_key=api_key)

        # Create the vision prompt for Claude
        system_prompt = """
        You are an expert airline ticket analyzer specializing in complex multi-leg and connecting flight itineraries.
        Examine this airline ticket/e-ticket carefully and extract ALL flight information.

        DOCUMENT FORMATS TO RECOGNIZE:

        **FORMAT 1 - Arabi Travel / Travel Agency E-Ticket**:
        These documents have a specific structure:
        - "Booking Id: ARA25756" — this is the AGENCY booking number, NOT the PNR
        - "GDS PNR: Y3R263" or "Booking Ref: Y3R263" — this IS the airline PNR/booking reference → use this as booking_reference
        - "Airline Ref: RJ" — airline code reference per trip segment
        - Passengers listed in a table: "Mr. Mohammad Ghrouf | Adult | E-Ticket No: 512-6047585546"
        - Flight segments labeled as "Trip 1 (Queen Alia Intl Arpt to Dubai Intl Arpt), Royal Jordanian RJ 614"
        - Departure format: "AMM | 17:35" and Arrival: "DXB | 21:35"
        - Date format: "Thu, 25 Dec 2025"
        - E-Ticket format: "E-Ticket No: 512-6047585546" or "E-Ticket No:512-6047585546"
        - Flight number in title: "Royal Jordanian RJ 614" → flight_number = "RJ 614", airline = "Royal Jordanian"

        **FORMAT 2 - Standard Airline E-Ticket (Emirates, Qatar, etc.)**:
        - "PNR:", "Booking Reference:", "Record Locator:" → use as booking_reference
        - "TKT # 176-2418763658-PASSENGER" or "TICKET: QR/ETKT 157 2126932797"
        - Flight segments in itinerary table with flight numbers like "EK 903", "QR 402"

        EXTRACTION RULES:

        **PNR / BOOKING REFERENCE**:
        - For Arabi Travel docs: use "GDS PNR" value (e.g., Y3R263), NOT the Booking Id (ARA number)
        - For standard airline tickets: use PNR / Booking Reference / Record Locator
        - Set as booking_reference AND as pnr in each segment

        **FLIGHT SEGMENTS**: Extract every Trip/segment:
        - flight_number: airline code + number (e.g., "RJ 614", "EK 903")
        - airline: full airline name
        - departure_airport: full name of departure airport
        - departure_code: IATA 3-letter code (e.g., AMM, DXB)
        - arrival_airport: full name of arrival airport
        - arrival_code: IATA 3-letter code
        - flight_date: YYYY-MM-DD format (convert "Thu, 25 Dec 2025" → "2025-12-25")
        - departure_time: HH:MM 24-hour format
        - arrival_time: HH:MM 24-hour format

        **PASSENGERS**: All passengers listed at the top apply to ALL segments:
        - passenger_names: full name as shown (e.g., "Mr. Mohammad Ghrouf")
        - passenger_types: Adult / Child / Infant based on document
        - ticket_numbers: E-Ticket number for each passenger (same ticket applies to ALL segments)
          * For Arabi Travel format: "E-Ticket No: 512-6047585546" → extract "512-6047585546"
          * For Emirates: "TKT # 176-2418763658-NAME" → extract "176-2418763658"
          * For Qatar: "TICKET: QR/ETKT 157 2126932797" → extract "2126932797"
          * Each passenger has their own unique ticket number — extract ALL of them

        **CRITICAL RULES**:
        - ALL passengers travel on ALL segments (default for group bookings)
        - Same ticket number for a passenger applies to ALL their segments
        - If 2 passengers, extract 2 ticket numbers
        - If 5 passengers, extract 5 ticket numbers

        Return ONLY a JSON object with this structure:
        {
            "flight_type": "one_way|round_trip|multi_city",
            "segments": [
                {
                    "flight_number": "RJ 614",
                    "airline": "Royal Jordanian",
                    "departure_airport": "Queen Alia Intl",
                    "departure_code": "AMM",
                    "arrival_airport": "Dubai Intl",
                    "arrival_code": "DXB",
                    "flight_date": "2025-12-25",
                    "departure_time": "17:35",
                    "arrival_time": "21:35",
                    "passenger_names": ["Mr. Mohammad Ghrouf", "Mrs. Aysheh Grough"],
                    "passenger_types": ["Adult", "Adult"],
                    "ticket_numbers": ["512-6047585546", "512-6047585547"],
                    "pnr": "Y3R263"
                }
            ],
            "booking_reference": "Y3R263",
            "travel_class": "Economy"
        }
        """

        # Build the content array - use multi-image if available (better OCR quality)
        content = []

        def _media_type(b64):
            return "image/png" if b64.startswith("iVBOR") else "image/jpeg"

        if image_data_list:
            logger.info(f"Sending {len(image_data_list)} page images to Claude")
            for page_b64 in image_data_list:
                content.append({
                    "type": "image",
                    "source": {
                        "type": "base64",
                        "media_type": _media_type(page_b64),
                        "data": page_b64
                    }
                })
        else:
            content.append({
                "type": "image",
                "source": {
                    "type": "base64",
                    "media_type": _media_type(image_data),
                    "data": image_data
                }
            })

        content.append({
            "type": "text",
            "text": "Please analyze this flight ticket and extract all information as JSON. Focus on extracting all flight segments, all passenger names with their individual ticket/e-ticket numbers, and the correct PNR/GDS PNR (not the agency booking ID)."
        })

        # Create message with image - use system parameter for instructions
        message = client.messages.create(
            model=CLAUDE_MODEL,
            max_tokens=2500,
            system=system_prompt,
            messages=[{"role": "user", "content": content}]
        )

        # Parse response - Claude content handling
        content = ""
        if message.content and len(message.content) > 0:
            for block in message.content:
                if hasattr(block, 'type') and block.type == 'text':
                    content += block.text
                elif isinstance(block, dict) and 'text' in block:
                    content += block['text']
        
        logger.info(f"Claude raw response: {content}")

        # Try to parse JSON response
        import json
        try:
            # Clean the response and extract JSON
            if "```json" in content:
                content = content.split("```json")[1].split("```")[0]
            elif "```" in content:
                content = content.split("```")[1]
            
            content = content.strip()
            result = json.loads(content)
            
            logger.info("Successfully parsed Claude response")
            return result
            
        except json.JSONDecodeError as je:
            logger.error(f"Failed to parse Claude JSON response: {str(je)}")
            logger.error(f"Raw content: {content}")
            return get_empty_result_template(f"Error parsing Claude response: {str(je)}")

    except Exception as e:
        logger.error(f"Error in Claude analysis: {str(e)}")
        return get_empty_result_template(f"Error analyzing ticket with Claude: {str(e)}")

def analyze_document(file_data, filename, model='openai'):
    """
    Analyze a document (PDF or image) for travel information.
    Determines document type and uses appropriate analysis function.
    
    Args:
        file_data: Raw file data (bytes)
        filename: Original filename to determine file type
        model: AI model to use ('openai' or 'claude')
        
    Returns:
        Dictionary containing extracted travel information
    """
    try:
        filename_lower = filename.lower()
        is_pdf = filename_lower.endswith('.pdf')

        def _pdf_to_claude(raw_pdf):
            """Convert PDF bytes → list of per-page images and call Claude."""
            pages = convert_pdf_to_images_list(raw_pdf)
            if not pages:
                return get_empty_result_template("Failed to convert PDF to images")
            logger.info(f"analyze_document: PDF → {len(pages)} page(s) for Claude")
            return analyze_flight_ticket_claude(pages[0], image_data_list=pages)

        def _image_for_model(raw_bytes, mdl):
            """Encode image bytes and call the right model."""
            img_b64 = base64.b64encode(raw_bytes).decode('utf-8')
            return analyze_flight_ticket(img_b64, mdl)

        def _pdf_for_model(raw_pdf, mdl):
            """Convert PDF for the given model."""
            if mdl == 'claude':
                return _pdf_to_claude(raw_pdf)
            img_b64 = convert_pdf_to_image(raw_pdf)
            if not img_b64:
                return get_empty_result_template("Failed to convert PDF to image")
            return analyze_flight_ticket(img_b64, mdl)

        # Smart detection based on filename
        if any(kw in filename_lower for kw in ['ticket', 'flight', 'airline', 'emirates', 'qatar', 'etihad', 'turkish']):
            logger.info(f"Filename '{filename}' suggests flight document")
            return _pdf_for_model(file_data, model) if is_pdf else _image_for_model(file_data, model)

        if any(kw in filename_lower for kw in ['hotel', 'booking', 'reservation', 'accommodation']):
            logger.info(f"Filename '{filename}' suggests hotel document")
            return analyze_hotel_document(file_data, filename, model)

        # Unclear filename — try flight first
        logger.info(f"Filename '{filename}' unclear, trying flight analysis")
        return _pdf_for_model(file_data, model) if is_pdf else _image_for_model(file_data, model)

    except Exception as e:
        logger.error(f"Error analyzing document {filename}: {str(e)}")
        return get_empty_result_template(f"Error analyzing document: {str(e)}")

def get_empty_hotel_result_template(error_message=None):
    """Helper function to return a standardized empty hotel result template"""
    result = {
        "hotel_name": "",
        "checkin_date": "",
        "checkout_date": "",
        "confirmation_number": "",
        "total_cost": "",
        "nights": "",
        "address": "",
        "phone": "",
        "room_count": 1,
        "rooms": [
            {
                "room_count": 1,
                "room_type": "",
                "meal_plan": "Room Only",
                "checkin_date": "",
                "checkout_date": "",
                "adults": 2,
                "children": 0,
                "lead_passenger": ""
            }
        ]
    }

    if error_message:
        result["error"] = error_message

    return result

def analyze_hotel_voucher(image_data):
    """
    Analyze a hotel voucher/booking confirmation image using OpenAI's vision capabilities.

    Args:
        image_data: Base64 encoded image data

    Returns:
        Dictionary containing extracted hotel information
    """
    api_key = os.environ.get("OPENAI_API_KEY")
    if not api_key:
        logger.error("OpenAI API key not found in environment variables")
        return get_empty_hotel_result_template("OpenAI API key not configured")

    client = create_robust_openai_client()

    try:
        system_prompt = """
        You are a hotel booking confirmation analyzer. Please carefully examine this hotel voucher/booking confirmation and extract the following key information:

        1. Hotel name (full hotel name)
        2. Check-in date (in format YYYY-MM-DD if possible)
        3. Check-out date (in format YYYY-MM-DD if possible)
        4. Confirmation number/booking reference
        5. Individual room details (if multiple rooms are shown)
        6. Total cost/price (with currency if visible)
        7. Number of nights
        8. Hotel address (if visible)
        9. Hotel phone number (if visible)

        IMPORTANT: Pay attention to room quantity indicators like "03 Dbl" which means 3 double rooms.
        
        For room extraction:
        1. First identify the TOTAL NUMBER of rooms from quantity indicators (like "03 Dbl" = 3 rooms)
        2. Then extract room details for each room type, creating separate entries if multiple rooms of same type
        
        For each room, include:
        - Room count: Number of rooms of this specific type (e.g., if "03 Dbl" then room_count=3)
        - Room type: Extract the EXACT room type name as written (e.g., "STD ROOM", "Urban Deluxe Twin Bed", "Dbl", "Standard Double Room", etc.)
        - Meal plan: Look for meal plan information and standardize it:
          * "Room Only" (if no meals mentioned)
          * "Bed & Breakfast" (if BB, breakfast, Breakfast, or similar mentioned)
          * "Half Board" (if HB, half board, or dinner+breakfast mentioned)
          * "Full Board" (if FB, full board, or all meals mentioned)
          * "All Inclusive" (if AI, ALL INCLUSIVE, ALL INCLSIVE, all inclusive, or similar mentioned)
          * "Ultra All Inclusive" (if ultra, premium all inclusive mentioned)
        - Check-in date (in YYYY-MM-DD format)
        - Check-out date (in YYYY-MM-DD format)  
        - Number of adults per room
        - Number of children per room
        - Lead passenger/guest name for that room

        Return the results in JSON format with these exact keys:
        - hotel_name
        - checkin_date
        - checkout_date
        - confirmation_number
        - total_cost
        - nights
        - address (full hotel address)
        - phone (hotel contact number)
        - room_count (total number of rooms as integer)
        - rooms (array of room objects with keys: room_count, room_type, meal_plan, checkin_date, checkout_date, adults, children, lead_passenger)

        Example for multiple rooms:
        {
          "hotel_name": "PARKROYAL COLLECTION Kuala Lumpur",
          "checkin_date": "2025-06-06",
          "checkout_date": "2025-11-06",
          "confirmation_number": "18",
          "total_cost": "",
          "nights": 5,
          "address": "Jln Sultan Ismail, Bukit Bintang, 50250 Kuala Lumpur",
          "phone": "+60 3-2782 8388",
          "rooms": [
            {
              "room_type": "urban deluxe twin bed",
              "meal_plan": "Bed & Breakfast",
              "adults": 2,
              "children": 0,
              "lead_passenger": "Mr. YOUSEF ABUSALEEM"
            },
            {
              "room_type": "urban deluxe twin bed",
              "meal_plan": "Bed & Breakfast",
              "adults": 2,
              "children": 0,
              "lead_passenger": "Mr. Yazan Abdalnabi"
            },
            {
              "room_type": "urban deluxe twin bed",
              "meal_plan": "Bed & Breakfast",
              "adults": 2,
              "children": 0,
              "lead_passenger": "Mr. Malik Abdalnabi"
            }
          ]
        }

        Focus on accuracy over completeness. If you cannot clearly read a field, leave it empty rather than guessing.
        """

        user_prompt = """Please analyze this hotel booking confirmation/voucher image and extract the hotel booking details in the requested JSON format.

IMPORTANT: If this is clearly a flight ticket or e-ticket instead of a hotel confirmation, respond with a JSON error like:
{"error": "This appears to be a flight ticket, not a hotel confirmation. Please upload a hotel booking confirmation."}

Otherwise, extract all the hotel details as requested, paying special attention to:
- ROOM COUNT: Look for quantity indicators like "03 Dbl" (meaning 3 double rooms) and create ONE room entry with room_count=3
- If you see "03 Dbl" create ONE room entry with room_count=3 and room_type "Double Room", NOT 3 separate entries
- Multiple rooms if shown in a table format
- Each room's lead passenger name (may be same person for multiple rooms)
- Room types exactly as written (like "STD ROOM", "urban deluxe twin bed", "Dbl", "Standard Room")
- Meal plan - Look carefully for meal plan text that might be abbreviated or contain typos:
  * "ALL INCLUSIVE", "ALL INCLSIVE", "AI", "All Inc", "All-Inclusive" → use "All Inclusive"
  * "BB", "Breakfast", "B&B" → use "Bed & Breakfast"
  * "HB", "Half Board" → use "Half Board" 
  * "FB", "Full Board" → use "Full Board"
  * If no meal plan visible → use "Room Only"
- Guest counts (Adult, Child, Infant numbers) - distribute across rooms if total counts given
- Total guest count may need to be divided across multiple rooms

EXAMPLE: If you see "03 Dbl" with "6 adults, 1 child" total, create ONE room entry with room_count=3, room_type="Double Room", adults=2, children=0 (average per room).
"""

        response = client.chat.completions.create(
            model=MODEL_NAME,
            messages=[
                {"role": "system", "content": system_prompt},
                {
                    "role": "user",
                    "content": [
                        {"type": "text", "text": user_prompt},
                        {
                            "type": "image_url",
                            "image_url": {"url": f"data:image/jpeg;base64,{image_data}"}
                        }
                    ]
                }
            ],
            max_tokens=1000,
            temperature=0.1
        )

        content = response.choices[0].message.content
        if content:
            content = content.strip()
        else:
            content = ""
        logger.info(f"OpenAI response for hotel voucher: {content}")

        # Try to parse JSON from the response
        try:
            # Look for JSON content
            if content.startswith('```json'):
                content = content[7:-3]  # Remove ```json and ```
            elif content.startswith('```'):
                content = content[3:-3]  # Remove ``` and ```
            
            result = json.loads(content)
            
            # Normalize meal plan values in all rooms
            if 'rooms' in result and isinstance(result['rooms'], list):
                for room in result['rooms']:
                    if 'meal_plan' in room:
                        room['meal_plan'] = normalize_meal_plan(room['meal_plan'])
            
            # Ensure all expected keys exist with default values
            template = get_empty_hotel_result_template()
            for key in template:
                if key not in result:
                    result[key] = template[key]
            
            return result
            
        except json.JSONDecodeError as json_err:
            logger.error(f"Failed to parse JSON: {json_err}")
            logger.error(f"Raw content: {content}")
            return get_empty_hotel_result_template(f"Failed to parse response: {json_err}")

    except Exception as e:
        logger.error(f"Error in OpenAI hotel voucher analysis: {str(e)}")
        return get_empty_hotel_result_template(f"Error analyzing hotel voucher: {str(e)}")


def analyze_passport_document(file_data, filename, model='claude'):
    """
    Analyze a passport image or scan and extract personal data fields.
    Supports JPG, PNG, PDF. Always uses Claude by default for best OCR accuracy.

    Returns a dict with keys:
        full_name, passport_number, nationality, date_of_birth (YYYY-MM-DD),
        gender (Male/Female), expiry_date (YYYY-MM-DD), issuing_country
    """
    try:
        if filename.lower().endswith('.pdf'):
            image_data = convert_pdf_to_image(file_data)
            if not image_data:
                return {"error": "Failed to convert PDF to image"}
        else:
            image_data = base64.b64encode(file_data).decode('utf-8')

        return _analyze_passport_claude(image_data)

    except Exception as e:
        logger.error(f"Error in analyze_passport_document: {str(e)}")
        return {"error": f"Error analyzing passport: {str(e)}"}


def _analyze_passport_claude(image_data):
    """
    Use Claude vision to extract data from a passport bio-data page.
    """
    api_key = os.environ.get("ANTHROPIC_API_KEY")
    if not api_key:
        return {"error": "Claude API key not configured"}

    try:
        client = anthropic.Anthropic(api_key=api_key)

        prompt = """You are an expert at reading passport documents (bio-data page or MRZ strip).
Extract all personal information visible on this passport page.

Return ONLY a JSON object with exactly these keys (use empty string "" if not found):
{
    "full_name": "FIRSTNAME LASTNAME (as printed, not inverted)",
    "passport_number": "passport document number",
    "nationality": "nationality as written on the passport (e.g. Jordanian, Saudi, Egyptian)",
    "issuing_country": "country that issued the passport",
    "date_of_birth": "YYYY-MM-DD",
    "expiry_date": "YYYY-MM-DD",
    "gender": "Male or Female",
    "place_of_birth": ""
}

Rules:
- full_name: If the passport shows surname first (e.g. "GHROUF MOHAMMAD"), reverse it to "MOHAMMAD GHROUF". Use title case.
- date_of_birth and expiry_date: Always output as YYYY-MM-DD regardless of how printed.
- gender: Output exactly "Male" or "Female". If you see "M" → "Male", "F" → "Female".
- nationality: Write the adjective form (e.g. "Jordanian" not "Jordan").
- Do not include any explanation. Return only valid JSON.
"""

        image_format = "image/jpeg"
        if image_data.startswith("iVBOR"):
            image_format = "image/png"

        message = client.messages.create(
            model=CLAUDE_MODEL,
            max_tokens=800,
            messages=[
                {
                    "role": "user",
                    "content": [
                        {
                            "type": "image",
                            "source": {
                                "type": "base64",
                                "media_type": image_format,
                                "data": image_data
                            }
                        },
                        {
                            "type": "text",
                            "text": prompt
                        }
                    ]
                }
            ]
        )

        content = ""
        for block in message.content:
            if hasattr(block, 'type') and block.type == 'text':
                content += block.text
            elif isinstance(block, dict) and 'text' in block:
                content += block['text']

        logger.info(f"Claude passport response: {content}")

        # Strip markdown fences if present
        if "```json" in content:
            content = content.split("```json")[1].split("```")[0]
        elif "```" in content:
            content = content.split("```")[1]

        content = content.strip()
        result = json.loads(content)
        logger.info(f"Passport data extracted: name={result.get('full_name')}, passport={result.get('passport_number')}")
        return result

    except json.JSONDecodeError as je:
        logger.error(f"Failed to parse passport JSON: {str(je)}")
        return {"error": f"Could not parse passport data: {str(je)}"}
    except Exception as e:
        logger.error(f"Error in Claude passport analysis: {str(e)}")
        return {"error": f"Error analyzing passport with Claude: {str(e)}"}
