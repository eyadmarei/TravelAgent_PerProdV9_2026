import os
import base64
import logging
import traceback
from datetime import datetime
from flask import Blueprint, render_template, request, jsonify, current_app
from app.utils.openai_helper import analyze_flight_ticket, analyze_document, analyze_hotel_document, analyze_passport_document

# Create a blueprint for tool-related routes
tools_bp = Blueprint('tools', __name__, url_prefix='/tools')

@tools_bp.route('/ticket-scanner')
def ticket_scanner():
    """Display the flight ticket scanner tool page"""
    has_api_key = bool(os.environ.get("OPENAI_API_KEY"))
    return render_template('tools/ticket_scanner.html', has_api_key=has_api_key)

@tools_bp.route('/analyze-ticket', methods=['POST'])
def analyze_ticket():
    """API endpoint for analyzing ticket images with AI"""
    try:
        # Get selected AI model from request
        selected_model = request.form.get('ai_model', 'claude').lower()
        current_app.logger.info(f"Selected AI model: {selected_model}")
        
        # Check API keys based on selected model
        if selected_model == 'claude' and not os.environ.get("ANTHROPIC_API_KEY"):
            return jsonify({'error': 'Claude API key is not configured. Please contact the administrator.'}), 500
        elif selected_model == 'openai' and not os.environ.get("OPENAI_API_KEY"):
            return jsonify({'error': 'OpenAI API key is not configured. Please contact the administrator.'}), 500

        # Check for CSRF token in form data
        if 'csrf_token' not in request.form:
            current_app.logger.error("CSRF token missing in ticket analysis request")
            return jsonify({'error': 'CSRF token missing. Please refresh the page and try again.'}), 400
            
        # Note: Flask-WTF will automatically validate the token when handling form submissions
        # through a form class, but for API endpoints we need to handle it manually if needed

        if 'file' not in request.files:
            return jsonify({'error': 'No file provided'}), 400

        file = request.files['file']
        if not file or not file.filename:
            return jsonify({'error': 'Invalid file'}), 400

        if not file.filename.lower().endswith(('.jpg', '.jpeg', '.png', '.pdf')):
            return jsonify({'error': 'File must be an image (JPG, JPEG, PNG) or PDF'}), 400

        timestamp = datetime.now().strftime("%Y%m%d-%H%M%S")

        try:
            file_data = file.read()
            file_size = len(file_data)

            if file_size > 5 * 1024 * 1024:
                return jsonify({'error': 'File too large. Please upload an image smaller than 5MB'}), 400

            if file_size < 100:
                return jsonify({'error': 'File too small. The image may be corrupt or empty'}), 400

            current_app.logger.info(
                f"[{timestamp}] Received file: {file.filename}, size: {file_size} bytes"
            )

        except Exception as e:
            current_app.logger.error(f"[{timestamp}] Error reading file: {str(e)}")
            return jsonify({'error': f"Could not process file: {str(e)}"}), 400

        scan_type = request.form.get('scan_type', 'auto').lower()
        current_app.logger.info(f"[{timestamp}] Sending document to {selected_model.upper()} for analysis. Scan type: {scan_type}")

        if scan_type == 'hotel':
            # Hotel scanner - go straight to hotel analysis
            analysis_results = analyze_hotel_document(file_data, file.filename, selected_model)
            if analysis_results and 'error' not in analysis_results and analysis_results.get('hotel_name'):
                current_app.logger.info(f"[{timestamp}] Successfully analyzed hotel document: {analysis_results.get('hotel_name')}")
                return jsonify({'success': True, 'results': analysis_results})
            error_msg = analysis_results.get('error', 'Could not extract hotel data') if analysis_results else 'No data returned'
            return jsonify({'error': error_msg}), 500

        elif scan_type == 'flight':
            # Flight scanner - go straight to flight analysis, skip hotel detection
            current_app.logger.info(f"[{timestamp}] Flight scan mode: skipping hotel analysis")
            analysis_results = analyze_document(file_data, file.filename, selected_model)

        else:
            # Auto mode - try hotel first, then flight
            analysis_results = analyze_hotel_document(file_data, file.filename, selected_model)
            if analysis_results and 'error' not in analysis_results and analysis_results.get('hotel_name'):
                current_app.logger.info(f"[{timestamp}] Successfully analyzed hotel document: {analysis_results.get('hotel_name')}")
                return jsonify({'success': True, 'results': analysis_results})
            current_app.logger.info(f"[{timestamp}] Hotel analysis failed or no hotel data found, trying flight analysis")
            analysis_results = analyze_document(file_data, file.filename, selected_model)

        if 'error' in analysis_results and analysis_results['error']:
            error_msg = analysis_results['error']
            current_app.logger.error(f"[{timestamp}] {selected_model.upper()} analysis error: {error_msg}")
            return jsonify({'error': f"{selected_model.upper()} analysis error: {error_msg}"}), 500

        # Handle both old format and new multi-segment format
        segments = analysis_results.get('segments', [])
        if segments:
            first_segment = segments[0]
            if len(segments) == 1:
                current_app.logger.info(
                    f"[{timestamp}] Success - Flight: {first_segment.get('flight_number')}, "
                    f"Airline: {first_segment.get('airline')}, "
                    f"{first_segment.get('departure_airport')} → {first_segment.get('arrival_airport')}"
                )
            else:
                last_segment = segments[-1]
                current_app.logger.info(
                    f"[{timestamp}] Success - {len(segments)} segments: {first_segment.get('flight_number')} "
                    f"({first_segment.get('departure_code')} → {last_segment.get('arrival_code')}), "
                    f"Airline: {first_segment.get('airline')}, PNR: {analysis_results.get('booking_reference', 'N/A')}"
                )
        else:
            # Fallback to old format
            current_app.logger.info(
                f"[{timestamp}] Success - Flight: {analysis_results.get('flight_number')}, "
                f"Airline: {analysis_results.get('airline')}, "
                f"{analysis_results.get('departure_airport')} → {analysis_results.get('arrival_airport')}"
            )

        return jsonify({'success': True, 'results': analysis_results})

    except Exception as e:
        stack_trace = traceback.format_exc()
        current_app.logger.error(f"Unhandled error: {str(e)}\n{stack_trace}")
        return jsonify({'error': f"Error processing ticket: {str(e)}"}), 500


@tools_bp.route('/analyze-passport', methods=['POST'])
def analyze_passport():
    """API endpoint for scanning a passport image with Claude AI and extracting personal data."""
    try:
        if 'csrf_token' not in request.form:
            return jsonify({'error': 'CSRF token missing. Please refresh the page and try again.'}), 400

        if 'file' not in request.files:
            return jsonify({'error': 'No file provided'}), 400

        file = request.files['file']
        if not file or not file.filename:
            return jsonify({'error': 'Invalid file'}), 400

        if not file.filename.lower().endswith(('.jpg', '.jpeg', '.png', '.pdf')):
            return jsonify({'error': 'File must be JPG, PNG, or PDF'}), 400

        file_data = file.read()

        if len(file_data) > 5 * 1024 * 1024:
            return jsonify({'error': 'File too large. Maximum 5MB allowed.'}), 400
        if len(file_data) < 100:
            return jsonify({'error': 'File too small or empty.'}), 400

        timestamp = datetime.now().strftime("%Y%m%d-%H%M%S")
        current_app.logger.info(f"[{timestamp}] Passport scan: {file.filename}, {len(file_data)} bytes")

        result = analyze_passport_document(file_data, file.filename, model='claude')

        if 'error' in result and result['error']:
            current_app.logger.error(f"[{timestamp}] Passport scan error: {result['error']}")
            return jsonify({'error': result['error']}), 500

        current_app.logger.info(f"[{timestamp}] Passport extracted: {result.get('full_name')} / {result.get('passport_number')}")
        return jsonify({'success': True, 'data': result})

    except Exception as e:
        stack_trace = traceback.format_exc()
        current_app.logger.error(f"Unhandled passport scan error: {str(e)}\n{stack_trace}")
        return jsonify({'error': f"Error processing passport: {str(e)}"}), 500
