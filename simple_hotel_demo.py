#!/usr/bin/env python3
"""
Simple Hotel Room Table Demo - No Database Required
Shows the hotel confirmation form with full room table functionality
"""

from flask import Flask, render_template_string
import os

app = Flask(__name__)
app.secret_key = "demo-key"

# Complete hotel confirmation template with room table
HOTEL_TEMPLATE = '''
<!DOCTYPE html>
<html>
<head>
    <title>Hotel Room Table Demo</title>
    <link href="https://cdn.jsdelivr.net/npm/bootstrap@5.1.3/dist/css/bootstrap.min.css" rel="stylesheet">
    <link href="https://cdnjs.cloudflare.com/ajax/libs/font-awesome/6.0.0/css/all.min.css" rel="stylesheet">
</head>
<body class="bg-light">
    <div class="container mt-4">
        <div class="row justify-content-center">
            <div class="col-lg-10">
                <div class="card">
                    <div class="card-header bg-primary text-white">
                        <h4 class="mb-0">
                            <i class="fas fa-hotel me-2"></i>Hotel Room Table System Demo
                        </h4>
                        <small>File: ./app/templates/booking/confirm_hotel.html</small>
                    </div>
                    <div class="card-body">
                        
                        <!-- AI Hotel Scanner Section -->
                        <div class="mb-4">
                            <div class="p-3" style="background-color: #1e3a8a; border-radius: 8px; border: 2px solid #1e40af;">
                                <div class="d-flex justify-content-between align-items-center">
                                    <div>
                                        <h6 class="mb-1 text-white">
                                            <i class="fas fa-robot me-2"></i>AI Assistant
                                        </h6>
                                        <small class="text-white opacity-75">Upload a hotel booking confirmation to automatically fill the form</small>
                                    </div>
                                    <button type="button" class="btn btn-warning text-dark" style="background-color: #ffc107; border: 2px solid #ffca2c; font-weight: bold;">
                                        <i class="fas fa-scan me-1"></i>Scan with AI
                                    </button>
                                </div>
                            </div>
                        </div>

                        <div class="row mb-4">
                            <div class="col-md-6">
                                <h5>Hotel Information</h5>
                                <div class="mb-3">
                                    <label class="form-label">Hotel Name</label>
                                    <input type="text" name="hotel_name" class="form-control" placeholder="Enter hotel name">
                                </div>
                                
                                <div class="mb-3">
                                    <label class="form-label">Meal Plan</label>
                                    <select name="meal_plan" class="form-select">
                                        <option value="Room Only">Room Only</option>
                                        <option value="Breakfast">Breakfast</option>
                                        <option value="Half Board">Half Board</option>
                                        <option value="Full Board">Full Board</option>
                                        <option value="All Inclusive">All Inclusive</option>
                                    </select>
                                </div>
                            </div>
                            
                            <div class="col-md-6">
                                <h5>Room Configuration</h5>
                                <div class="row mb-3">
                                    <div class="col-md-3">
                                        <label class="form-label text-muted">Single Rooms</label>
                                        <input type="number" id="singleRooms" class="form-control" value="1" min="0" max="20">
                                    </div>
                                    <div class="col-md-3">
                                        <label class="form-label text-muted">Double Rooms</label>
                                        <input type="number" id="doubleRooms" class="form-control" value="0" min="0" max="20">
                                    </div>
                                    <div class="col-md-3">
                                        <label class="form-label text-muted">Triple Rooms</label>
                                        <input type="number" id="tripleRooms" class="form-control" value="0" min="0" max="20">
                                    </div>
                                    <div class="col-md-3">
                                        <label class="form-label text-muted">Other Rooms</label>
                                        <input type="number" id="otherRooms" class="form-control" value="0" min="0" max="20">
                                    </div>
                                </div>
                                
                                <!-- Generate Room Table Button -->
                                <div class="d-flex justify-content-center mb-4">
                                    <button type="button" id="generateRoomTable" class="btn btn-warning text-dark" style="background-color: #ffc107; border: 2px solid #ffca2c; font-weight: bold;">
                                        <i class="fas fa-table me-2"></i>Generate Room Table
                                    </button>
                                </div>
                            </div>
                        </div>
                        
                        <!-- Room Details Table -->
                        <div id="roomDetailsSection" class="mt-4">
                            <h6 class="mb-3 text-center">Room Details & Configuration</h6>
                            <p class="text-muted small mb-3 text-center">Configure individual room details below. Use Room Configuration above to add/remove rooms.</p>
                            
                            <div class="table-responsive">
                                <table class="table table-bordered table-hover" id="roomDetailsTable">
                                    <thead class="table-dark">
                                        <tr>
                                            <th class="text-center">Room #</th>
                                            <th class="text-center">Room Category</th>
                                            <th class="text-center">Hotel Room Option</th>
                                            <th class="text-center">Board Basis / Meals</th>
                                            <th class="text-center">Dietary Requirements</th>
                                            <th class="text-center">Check-in</th>
                                            <th class="text-center">Check-out</th>
                                        </tr>
                                    </thead>
                                    <tbody id="roomTableBody">
                                        <tr>
                                            <td class="text-center"><strong>Room 1</strong></td>
                                            <td class="text-center">
                                                <select name="rooms[0][category]" class="form-select form-select-sm">
                                                    <option value="Single" selected>Single</option>
                                                    <option value="Double">Double</option>
                                                    <option value="Triple">Triple</option>
                                                    <option value="Family">Family</option>
                                                    <option value="Suite">Suite</option>
                                                </select>
                                            </td>
                                            <td class="text-center">
                                                <input type="text" name="rooms[0][hotel_option]" class="form-control form-control-sm" placeholder="Premium, Sea View">
                                            </td>
                                            <td class="text-center">
                                                <select name="rooms[0][board_basis]" class="form-select form-select-sm">
                                                    <option value="Room Only">Room Only</option>
                                                    <option value="Bed & Breakfast">Bed & Breakfast</option>
                                                    <option value="Half Board">Half Board</option>
                                                    <option value="Full Board">Full Board</option>
                                                    <option value="All Inclusive">All Inclusive</option>
                                                </select>
                                            </td>
                                            <td class="text-center">
                                                <input type="text" name="rooms[0][dietary]" class="form-control form-control-sm" placeholder="Vegetarian, Halal">
                                            </td>
                                            <td class="text-center">
                                                <input type="date" name="rooms[0][checkin]" class="form-control form-control-sm" value="2025-08-19">
                                            </td>
                                            <td class="text-center">
                                                <input type="date" name="rooms[0][checkout]" class="form-control form-control-sm" value="2025-08-22">
                                            </td>
                                        </tr>
                                    </tbody>
                                </table>
                            </div>
                            
                            <div class="alert alert-info mt-3">
                                <i class="fas fa-info-circle me-2"></i>
                                <strong>Instructions:</strong> Set room quantities above and click "Generate Room Table" to create individual room configuration rows.
                            </div>
                        </div>
                        
                        <div class="mt-4">
                            <div class="alert alert-success">
                                <h6><i class="fas fa-check-circle me-2"></i>Hotel Room Table System Features:</h6>
                                <ul class="mb-0">
                                    <li><strong>AI Scanner Integration:</strong> Blue section at top with "Scan with AI" button</li>
                                    <li><strong>Room Configuration:</strong> Set quantities for Single, Double, Triple, Other rooms</li>
                                    <li><strong>Dynamic Table Generation:</strong> "Generate Room Table" creates rows automatically</li>
                                    <li><strong>Detailed Room Settings:</strong> Each room has category, options, meal plans, dietary requirements, dates</li>
                                    <li><strong>Form Structure:</strong> Uses array naming (rooms[0][category], rooms[1][category], etc.)</li>
                                </ul>
                            </div>
                        </div>
                    </div>
                </div>
            </div>
        </div>
    </div>

    <script src="https://cdn.jsdelivr.net/npm/bootstrap@5.1.3/dist/js/bootstrap.bundle.min.js"></script>
    <script>
    // Room table generation functionality - Exact copy from confirm_hotel.html
    function generateRoomTable() {
        console.log('Generating room table...');
        
        const singleRooms = parseInt(document.getElementById('singleRooms').value) || 0;
        const doubleRooms = parseInt(document.getElementById('doubleRooms').value) || 0;
        const tripleRooms = parseInt(document.getElementById('tripleRooms').value) || 0;
        const otherRooms = parseInt(document.getElementById('otherRooms').value) || 0;
        
        const tbody = document.getElementById('roomTableBody');
        tbody.innerHTML = '';
        
        let roomCount = 0;
        
        // Generate single rooms
        for (let i = 0; i < singleRooms; i++) {
            roomCount++;
            tbody.appendChild(createRoomRow(roomCount, 'Single'));
        }
        
        // Generate double rooms
        for (let i = 0; i < doubleRooms; i++) {
            roomCount++;
            tbody.appendChild(createRoomRow(roomCount, 'Double'));
        }
        
        // Generate triple rooms
        for (let i = 0; i < tripleRooms; i++) {
            roomCount++;
            tbody.appendChild(createRoomRow(roomCount, 'Triple'));
        }
        
        // Generate other rooms
        for (let i = 0; i < otherRooms; i++) {
            roomCount++;
            tbody.appendChild(createRoomRow(roomCount, 'Other'));
        }
        
        console.log(`Generated ${roomCount} rooms`);
    }

    function createRoomRow(roomNumber, category) {
        const row = document.createElement('tr');
        const checkinDate = '2025-08-19';
        const checkoutDate = '2025-08-22';
        
        row.innerHTML = `
            <td class="text-center"><strong>Room ${roomNumber}</strong></td>
            <td class="text-center">
                <select name="rooms[${roomNumber-1}][category]" class="form-select form-select-sm">
                    <option value="Single" ${category === 'Single' ? 'selected' : ''}>Single</option>
                    <option value="Double" ${category === 'Double' ? 'selected' : ''}>Double</option>
                    <option value="Triple" ${category === 'Triple' ? 'selected' : ''}>Triple</option>
                    <option value="Family" ${category === 'Family' ? 'selected' : ''}>Family</option>
                    <option value="Suite" ${category === 'Suite' ? 'selected' : ''}>Suite</option>
                    <option value="Other" ${category === 'Other' ? 'selected' : ''}>Other</option>
                </select>
            </td>
            <td class="text-center">
                <input type="text" name="rooms[${roomNumber-1}][hotel_option]" class="form-control form-control-sm" placeholder="Premium, Sea View">
            </td>
            <td class="text-center">
                <select name="rooms[${roomNumber-1}][board_basis]" class="form-select form-select-sm">
                    <option value="Room Only">Room Only</option>
                    <option value="Bed & Breakfast">Bed & Breakfast</option>
                    <option value="Half Board">Half Board</option>
                    <option value="Full Board">Full Board</option>
                    <option value="All Inclusive">All Inclusive</option>
                    <option value="Ultra All Inclusive">Ultra All Inclusive</option>
                </select>
            </td>
            <td class="text-center">
                <input type="text" name="rooms[${roomNumber-1}][dietary]" class="form-control form-control-sm" placeholder="Vegetarian, Halal, Gluten-free">
            </td>
            <td class="text-center">
                <input type="date" name="rooms[${roomNumber-1}][checkin]" class="form-control form-control-sm" value="${checkinDate}">
            </td>
            <td class="text-center">
                <input type="date" name="rooms[${roomNumber-1}][checkout]" class="form-control form-control-sm" value="${checkoutDate}">
            </td>
        `;
        
        return row;
    }

    // Event listeners
    document.addEventListener('DOMContentLoaded', function() {
        document.getElementById('generateRoomTable').addEventListener('click', generateRoomTable);
        
        // Demo functionality
        console.log('Hotel Room Table Demo loaded');
        console.log('Try changing room quantities and clicking "Generate Room Table"');
        
        // Auto-generate table on load for demo
        setTimeout(() => {
            generateRoomTable();
        }, 1000);
    });
    </script>
</body>
</html>
'''

@app.route('/')
def hotel_demo():
    return render_template_string(HOTEL_TEMPLATE)

@app.route('/booking/confirm_service/<int:item_id>')
def confirm_service_demo(item_id):
    return render_template_string(HOTEL_TEMPLATE)

if __name__ == '__main__':
    app.run(host='0.0.0.0', port=5001, debug=True)