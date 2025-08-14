// Hotel confirmation form functionality
document.addEventListener('DOMContentLoaded', function() {
    console.log('Hotel confirmation form loaded');
    
    // Initialize hotel room management
    initializeHotelRoomManagement();
    
    // Initialize hotel scanning
    initializeHotelScanning();
});

function initializeHotelRoomManagement() {
    // Initialize room management functionality
    updateRoomRemoveButtons();
    updateRoomSummary();
    
    // Add event listeners for automatic summary updates
    document.addEventListener('change', function(e) {
        if (e.target.matches('input[name*="[room_count]"], input[name*="[adults]"], input[name*="[children]"]')) {
            updateRoomSummary();
        }
    });
}

function createRoomHtml(roomIndex) {
    return `
        <tr class="hotel-room-row" data-room-index="${roomIndex}">
            <td class="text-center align-middle">
                <span class="badge" style="background-color: #FFBF00; color: #000;">
                    <i class="fas fa-bed me-1"></i>${roomIndex + 1}
                </span>
            </td>
            <td>
                <input type="number" name="rooms[${roomIndex}][room_count]" class="form-control form-control-sm" value="1" min="1" max="10" style="text-align: center;" onchange="updateRoomSummary()">
            </td>
            <td>
                <select name="rooms[${roomIndex}][room_type]" class="form-select form-select-sm">
                    <option value="">Select Type</option>
                    <option value="Single Room">Single</option>
                    <option value="Double Room">Double</option>
                    <option value="Twin Room">Twin</option>
                    <option value="Triple Room">Triple</option>
                    <option value="Family Room">Family</option>
                    <option value="Suite">Suite</option>
                    <option value="Junior Suite">Junior Suite</option>
                    <option value="Executive Suite">Executive Suite</option>
                    <option value="Presidential Suite">Presidential Suite</option>
                    <option value="Connecting Rooms">Connecting</option>
                    <option value="Other">Other</option>
                </select>
            </td>
            <td>
                <select name="rooms[${roomIndex}][board_basis]" class="form-select form-select-sm">
                    <option value="Room Only">Room Only</option>
                    <option value="Bed & Breakfast (BB)">B&B</option>
                    <option value="Half Board (HB)">Half Board</option>
                    <option value="Full Board (FB)">Full Board</option>
                    <option value="All Inclusive (AI)">All Inclusive</option>
                    <option value="Ultra All Inclusive">Ultra AI</option>
                </select>
            </td>
            <td>
                <input type="date" name="rooms[${roomIndex}][checkin_date]" class="form-control form-control-sm" required>
            </td>
            <td>
                <input type="date" name="rooms[${roomIndex}][checkout_date]" class="form-control form-control-sm" required>
            </td>
            <td>
                <input type="number" name="rooms[${roomIndex}][adults]" class="form-control form-control-sm" value="2" min="1" max="6" style="text-align: center;" onchange="updateRoomSummary()">
            </td>
            <td>
                <input type="number" name="rooms[${roomIndex}][children]" class="form-control form-control-sm" value="0" min="0" max="4" style="text-align: center;" onchange="updateRoomSummary()">
            </td>
            <td>
                <input type="text" name="rooms[${roomIndex}][lead_passenger]" class="form-control form-control-sm" placeholder="Mr. YOUSEF">
            </td>
            <td class="text-center align-middle">
                <button type="button" class="btn btn-sm btn-outline-danger" onclick="removeHotelRoom(this)" title="Remove Room">
                    <i class="fas fa-trash"></i>
                </button>
            </td>
        </tr>
    `;
}

function addHotelRoom() {
    const tbody = document.getElementById('hotelRoomsTableBody');
    const roomCount = tbody.children.length;
    const newRoomIndex = roomCount;
    
    const newRoomHtml = createRoomHtml(newRoomIndex);
    
    tbody.insertAdjacentHTML('beforeend', newRoomHtml);
    updateRoomRemoveButtons();
    updateRoomSummary();
}

function removeHotelRoom(button) {
    const roomRow = button.closest('.hotel-room-row');
    const tbody = document.getElementById('hotelRoomsTableBody');
    
    // Don't allow removing the last room
    if (tbody.children.length > 1) {
        roomRow.remove();
        updateRoomNumbers();
        updateRoomRemoveButtons();
        updateRoomSummary();
    }
}

function updateRoomNumbers() {
    const tbody = document.getElementById('hotelRoomsTableBody');
    const rooms = tbody.querySelectorAll('.hotel-room-row');
    
    rooms.forEach((room, index) => {
        // Update room number badge
        const badge = room.querySelector('.badge');
        badge.innerHTML = `<i class="fas fa-bed me-1"></i>${index + 1}`;
        
        // Update data attribute
        room.setAttribute('data-room-index', index);
        
        // Update field names
        const inputs = room.querySelectorAll('input, select');
        inputs.forEach(input => {
            const name = input.getAttribute('name');
            if (name && name.includes('rooms[')) {
                const newName = name.replace(/rooms\[\d+\]/, `rooms[${index}]`);
                input.setAttribute('name', newName);
            }
        });
    });
}

function updateRoomRemoveButtons() {
    const tbody = document.getElementById('hotelRoomsTableBody');
    const removeButtons = tbody.querySelectorAll('.btn-outline-danger');
    
    // Hide remove button if only one room, show for multiple rooms
    removeButtons.forEach((btn, index) => {
        if (tbody.children.length === 1) {
            btn.classList.add('d-none');
        } else {
            btn.classList.remove('d-none');
        }
    });
}

function updateRoomSummary() {
    const tbody = document.getElementById('hotelRoomsTableBody');
    const rooms = tbody.querySelectorAll('.hotel-room-row');
    
    let totalRooms = 0;
    let totalAdults = 0;
    let totalChildren = 0;
    
    rooms.forEach(room => {
        // Get room count
        const roomCountInput = room.querySelector('input[name*="[room_count]"]');
        const roomCount = parseInt(roomCountInput?.value || 1);
        totalRooms += roomCount;
        
        // Get adults count
        const adultsInput = room.querySelector('input[name*="[adults]"]');
        const adults = parseInt(adultsInput?.value || 0);
        totalAdults += (adults * roomCount);
        
        // Get children count
        const childrenInput = room.querySelector('input[name*="[children]"]');
        const children = parseInt(childrenInput?.value || 0);
        totalChildren += (children * roomCount);
    });
    
    // Update summary display
    const totalRoomCountSpan = document.getElementById('totalRoomCount');
    const totalGuestCountSpan = document.getElementById('totalGuestCount');
    const totalAdultsSpan = document.getElementById('totalAdults');
    const totalChildrenSpan = document.getElementById('totalChildren');
    
    if (totalRoomCountSpan) totalRoomCountSpan.textContent = totalRooms;
    if (totalGuestCountSpan) totalGuestCountSpan.textContent = totalAdults + totalChildren;
    if (totalAdultsSpan) totalAdultsSpan.textContent = totalAdults;
    if (totalChildrenSpan) totalChildrenSpan.textContent = totalChildren;
}

// Room count management functions removed - each room now has its own count field

function resetModalForNewScan() {
    // Reset modal sections
    document.getElementById('modalUploadSection').style.display = 'block';
    document.getElementById('modalLoadingSection').style.display = 'none';
    document.getElementById('modalResultsSection').style.display = 'none';
    document.getElementById('modalErrorSection').style.display = 'none';
    
    // Clear file input
    const fileInput = document.getElementById('modalHotelImage');
    if (fileInput) {
        fileInput.value = '';
    }
    
    // Clear stored data
    window.hotelScanData = null;
}

function initializeHotelScanning() {
    // Hotel scanning modal and AI functionality
    const modal = document.getElementById('hotelScannerModal');
    const uploadForm = document.getElementById('modalHotelUploadForm');
    
    if (uploadForm) {
        uploadForm.addEventListener('submit', function(e) {
            e.preventDefault();
            analyzeHotelVoucher();
        });
    }
    
    // Ensure Fill Form button is properly connected
    setTimeout(() => {
        const fillButton = document.getElementById('fillHotelForm');
        if (fillButton && !fillButton.hasListener) {
            fillButton.addEventListener('click', function(e) {
                e.preventDefault();
                fillHotelForm();
            });
            fillButton.hasListener = true;
        }
    }, 500);
}

function analyzeHotelVoucher() {
    const fileInput = document.getElementById('modalHotelImage');
    const file = fileInput.files[0];
    
    if (!file) {
        alert('Please select a file first');
        return;
    }
    
    // Show loading state
    document.getElementById('modalUploadSection').style.display = 'none';
    document.getElementById('modalLoadingSection').style.display = 'block';
    document.getElementById('modalResultsSection').style.display = 'none';
    
    // Create FormData for file upload
    const formData = new FormData();
    formData.append('image', file);
    
    // Use the existing API endpoint
    fetch('/booking/api/scan-hotel-voucher', {
        method: 'POST',
        body: formData
    })
    .then(response => response.json())
    .then(data => {
        console.log('Hotel voucher analysis result:', data);
        
        // Hide loading
        document.getElementById('modalLoadingSection').style.display = 'none';
        
        if (data.error) {
            alert('Error analyzing voucher: ' + data.error);
            document.getElementById('modalUploadSection').style.display = 'block';
            return;
        }
        
        // Show results
        displayHotelScanResults(data);
        document.getElementById('modalResultsSection').style.display = 'block';
    })
    .catch(error => {
        console.error('Error:', error);
        document.getElementById('modalLoadingSection').style.display = 'none';
        document.getElementById('modalUploadSection').style.display = 'block';
        alert('Error analyzing voucher: ' + error.message);
    });
}

function displayHotelScanResults(data) {
    // Display basic hotel information
    document.getElementById('extractedHotelName').textContent = data.hotel_name || '-';
    document.getElementById('extractedCheckin').textContent = data.checkin_date || '-';
    document.getElementById('extractedCheckout').textContent = data.checkout_date || '-';
    document.getElementById('extractedConfirmation').textContent = data.confirmation_number || '-';
    document.getElementById('extractedCost').textContent = data.total_cost || '-';
    
    // Display room details
    const roomsContainer = document.getElementById('extractedRoomsContainer');
    roomsContainer.innerHTML = '';
    
    if (data.rooms && data.rooms.length > 0) {
        data.rooms.forEach((room, index) => {
            const roomHtml = `
                <div class="mb-2 p-2 bg-light rounded">
                    <strong>Room ${index + 1}:</strong> ${room.room_type || 'N/A'}<br>
                    <small>
                        <strong>🏨 Room Count:</strong> <span class="fw-bold text-primary">${room.room_count || 1} rooms</span> |
                        <strong>Board:</strong> ${room.board_basis || 'N/A'}<br>
                        <strong>Guests:</strong> ${room.adults || 0} adults, ${room.children || 0} children |
                        <strong>Lead Guest:</strong> ${room.lead_passenger || 'N/A'}
                    </small>
                </div>
            `;
            roomsContainer.insertAdjacentHTML('beforeend', roomHtml);
        });
    } else {
        roomsContainer.innerHTML = '<div class="text-muted">No room details found</div>';
    }
    
    // Store data for form filling
    window.hotelScanData = data;
    console.log('Stored hotel scan data:', data);
}

// Make fillHotelForm globally accessible
window.fillHotelForm = function(data) {
    // If data is not passed, use stored data
    if (!data) {
        data = window.hotelScanData;
    }
    
    if (!data) {
        console.log('No hotel scan data available');
        return;
    }

    
    // Fill basic hotel information
    const hotelNameInput = document.querySelector('input[name="hotel_name"]');
    if (hotelNameInput && data.hotel_name) {
        hotelNameInput.value = data.hotel_name;
    }
    
    // Check-in and check-out dates are now at room level - handled in fillRoomData function
    
    // Fill cost if available
    const costInput = document.querySelector('input[name="cost"]');
    if (costInput && data.total_cost) {
        // Extract numeric value from cost string
        const numericCost = data.total_cost.replace(/[^\d.]/g, '');
        if (numericCost) {
            costInput.value = numericCost;
        }
    }
    
    // Clear existing rooms and create new ones based on scanned data
    if (data.rooms && data.rooms.length > 0) {
        const container = document.getElementById('hotelRoomsContainer');
        
        // Clear all existing rooms
        container.innerHTML = '';
        
        // For each room type detected, create room cards
        data.rooms.forEach((room, index) => {
            // Create room card
            const roomHtml = createRoomHtml(index);
            container.insertAdjacentHTML('beforeend', roomHtml);
            
            // Fill room data immediately
            fillRoomData(index, room);
        });
        
        updateRoomRemoveButtons();
    }

    
    // Close modal
    const modal = bootstrap.Modal.getInstance(document.getElementById('hotelScannerModal'));
    if (modal) {
        modal.hide();
    }
    
    // Show success message
    alert('Hotel details filled successfully from the voucher!');
};

function fillRoomData(roomIndex, roomData) {
    // Fill room count if available
    const roomCountInput = document.querySelector(`input[name="rooms[${roomIndex}][room_count]"]`);
    if (roomCountInput && roomData.room_count) {
        roomCountInput.value = roomData.room_count;
    }
    
    // Fill room type - try to find exact match or closest match
    const roomTypeSelect = document.querySelector(`select[name="rooms[${roomIndex}][room_type]"]`);
    if (roomTypeSelect && roomData.room_type) {
        const roomType = roomData.room_type.toLowerCase();
        let matchedOption = null;
        
        // Try to find exact or partial match
        for (let option of roomTypeSelect.options) {
            const optionText = option.textContent.toLowerCase();
            if (optionText.includes(roomType) || roomType.includes(optionText.replace(' room', ''))) {
                matchedOption = option.value;
                break;
            }
        }
        
        if (matchedOption) {
            roomTypeSelect.value = matchedOption;
        } else {
            // If no match found, set as "Other" and add a note
            roomTypeSelect.value = 'Other';
        }
    }
    
    // Fill board basis
    const boardSelect = document.querySelector(`select[name="rooms[${roomIndex}][board_basis]"]`);
    if (boardSelect && roomData.board_basis) {
        const boardBasis = roomData.board_basis;
        let matchedBoard = null;
        
        // Map board basis to options
        if (boardBasis.toLowerCase().includes('all inclusive') || boardBasis.toLowerCase().includes('ai')) {
            matchedBoard = 'All Inclusive (AI)';
        } else if (boardBasis.toLowerCase().includes('full board') || boardBasis.toLowerCase().includes('fb')) {
            matchedBoard = 'Full Board (FB)';
        } else if (boardBasis.toLowerCase().includes('half board') || boardBasis.toLowerCase().includes('hb')) {
            matchedBoard = 'Half Board (HB)';
        } else if (boardBasis.toLowerCase().includes('breakfast') || boardBasis.toLowerCase().includes('bb')) {
            matchedBoard = 'Bed & Breakfast (BB)';
        } else if (boardBasis.toLowerCase().includes('room only')) {
            matchedBoard = 'Room Only';
        }
        
        if (matchedBoard) {
            boardSelect.value = matchedBoard;
        }
    }
    
    // Fill check-in and check-out dates (use global dates if room-specific not available)
    const checkinInput = document.querySelector(`input[name="rooms[${roomIndex}][checkin_date]"]`);
    if (checkinInput) {
        const checkinDate = roomData.checkin_date || window.hotelScanData?.checkin_date;
        if (checkinDate) {
            checkinInput.value = checkinDate;
        }
    }
    
    const checkoutInput = document.querySelector(`input[name="rooms[${roomIndex}][checkout_date]"]`);
    if (checkoutInput) {
        const checkoutDate = roomData.checkout_date || window.hotelScanData?.checkout_date;
        if (checkoutDate) {
            checkoutInput.value = checkoutDate;
        }
    }
    
    // Fill guest numbers
    const adultsInput = document.querySelector(`input[name="rooms[${roomIndex}][adults]"]`);
    if (adultsInput && roomData.adults) {
        adultsInput.value = roomData.adults;
    }
    
    const childrenInput = document.querySelector(`input[name="rooms[${roomIndex}][children]"]`);
    if (childrenInput && roomData.children) {
        childrenInput.value = roomData.children;
    }
    
    // Fill lead passenger
    const leadPassengerInput = document.querySelector(`input[name="rooms[${roomIndex}][lead_passenger]"]`);
    if (leadPassengerInput && roomData.lead_passenger) {
        leadPassengerInput.value = roomData.lead_passenger;
    }
}