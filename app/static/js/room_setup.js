// Simple, working room setup functions
console.log('🛠️ Room setup script loaded');

// Open manual setup modal
window.openManualSetupModal = function() {
    console.log('🔧 Opening manual setup modal...');
    try {
        const modal = new bootstrap.Modal(document.getElementById('roomConfigModal'));
        modal.show();
        console.log('✅ Manual setup modal opened');
    } catch (error) {
        console.error('❌ Error opening modal:', error);
        alert('Error opening room setup. Please refresh the page.');
    }
};

// Generate rooms from modal - simplified version
window.generateRoomsFromModal = function() {
    console.log('🏗️ Generating rooms from modal...');
    
    const single = parseInt(document.getElementById('modalSingleRooms')?.value) || 0;
    const double = parseInt(document.getElementById('modalDoubleRooms')?.value) || 0;
    const triple = parseInt(document.getElementById('modalTripleRooms')?.value) || 0;
    const other = parseInt(document.getElementById('modalOtherRooms')?.value) || 0;
    
    const total = single + double + triple + other;
    
    if (total === 0) {
        alert('Please specify at least one room.');
        return;
    }
    
    console.log(`Creating ${total} rooms: S=${single}, D=${double}, T=${triple}, O=${other}`);
    
    // Find or create room table
    let tbody = document.querySelector('#roomTableBody');
    if (!tbody) {
        createRoomTableSection();
        tbody = document.querySelector('#roomTableBody');
    }
    
    if (!tbody) {
        console.error('❌ Cannot create room table');
        return;
    }
    
    // Clear existing rooms
    tbody.innerHTML = '';
    
    let roomIndex = 0;
    
    // Add rooms
    for (let i = 0; i < single; i++) {
        tbody.appendChild(createRoomRow(roomIndex++, 'Single', 1, 0));
    }
    for (let i = 0; i < double; i++) {
        tbody.appendChild(createRoomRow(roomIndex++, 'Double', 2, 0));
    }
    for (let i = 0; i < triple; i++) {
        tbody.appendChild(createRoomRow(roomIndex++, 'Triple', 3, 0));
    }
    for (let i = 0; i < other; i++) {
        tbody.appendChild(createRoomRow(roomIndex++, 'Other', 2, 0));
    }
    
    // Close modal
    const modal = bootstrap.Modal.getInstance(document.getElementById('roomConfigModal'));
    if (modal) {
        modal.hide();
    }
    
    // Show success
    alert(`✅ Created ${total} rooms successfully!`);
    console.log(`✅ Successfully created ${total} rooms`);
};

// Create room table if missing
function createRoomTableSection() {
    const container = document.querySelector('.card-body');
    if (!container) return;
    
    const tableHTML = `
        <div id="roomTableSection" class="mt-4">
            <h5 class="text-primary mb-3">
                <i class="fas fa-bed me-2"></i>Room Details
            </h5>
            <div class="table-responsive">
                <table id="roomTable" class="table table-striped">
                    <thead class="table-primary">
                        <tr>
                            <th>#</th>
                            <th>Room Summary</th>
                            <th>Type</th>
                            <th>Adults</th>
                            <th>Children</th>
                            <th>Actions</th>
                        </tr>
                    </thead>
                    <tbody id="roomTableBody">
                    </tbody>
                </table>
            </div>
        </div>
    `;
    
    container.insertAdjacentHTML('beforeend', tableHTML);
}

// Create a room row with full details - must match the 7-column table structure in confirm_hotel.html
function createRoomRowWithDetails(index, type, adults, children, leadGuest, boardBasis) {
    const row = document.createElement('tr');
    row.setAttribute('data-room-index', index);
    const hotelName = document.querySelector('input[name="hotel_name"]')?.value || 'Hotel';
    const defaultCheckin = document.querySelector('input[name="from_date"]')?.value || '-';
    const defaultCheckout = document.querySelector('input[name="to_date"]')?.value || '-';
    const guestName = leadGuest || `Guest ${index + 1}`;
    const board = boardBasis || 'Room Only';
    
    row.innerHTML = `
        <td>
            <div class="d-flex align-items-center">
                <i class="fas fa-bed text-primary me-2"></i>
                <span class="fw-bold">${index + 1}</span>
            </div>
        </td>
        <td class="room-summary" style="line-height: 1.6; word-wrap: break-word; padding: 15px 10px; vertical-align: top; white-space: normal;">
            <div class="mb-2"><strong style="font-size: 1.05em;">${guestName}</strong></div>
            <div class="text-muted small mb-2" style="line-height: 1.5;">
                <strong>${hotelName}</strong><br>
                <span class="text-info">${type}</span>
            </div>
            <div class="mb-2">
                <span class="badge bg-success text-white" style="font-size: 0.85em; padding: 4px 8px;">
                    <strong>${board}</strong>
                </span>
            </div>
            <div class="text-muted small" style="line-height: 1.4;">
                <i class="fas fa-calendar me-1"></i>${defaultCheckin} to ${defaultCheckout}
            </div>
        </td>
        <td><span class="badge bg-primary">${type}</span></td>
        <td>${adults}</td>
        <td>${children}</td>
        <td>${defaultCheckin}</td>
        <td>
            <div class="btn-group" role="group">
                <button type="button" class="btn btn-sm btn-outline-primary" onclick="editRoom(${index})" title="Edit Room">
                    <i class="fas fa-edit"></i>
                </button>
                <button type="button" class="btn btn-sm btn-outline-danger" onclick="deleteRoom(${index})" title="Delete Room">
                    <i class="fas fa-trash"></i>
                </button>
                <button type="button" class="btn btn-sm btn-outline-info" onclick="printVoucherForRoom(${index})" title="Print Voucher">
                    <i class="fas fa-print"></i>
                </button>
            </div>
        </td>
    `;
    
    // Add hidden inputs for form submission
    const summaryTd = row.querySelector('.room-summary');
    const hiddenInputs = document.createElement('div');
    hiddenInputs.style.display = 'none';
    
    const checkinValue = defaultCheckin !== '-' ? defaultCheckin : '';
    const checkoutValue = defaultCheckout !== '-' ? defaultCheckout : '';
    
    hiddenInputs.innerHTML = `
        <input type="hidden" name="rooms[${index}][category]" value="${type}">
        <input type="hidden" name="rooms[${index}][lead_guest]" value="${guestName}">
        <input type="hidden" name="rooms[${index}][adults]" value="${adults}">
        <input type="hidden" name="rooms[${index}][children]" value="${children}">
        <input type="hidden" name="rooms[${index}][room_type]" value="${type}">
        <input type="hidden" name="rooms[${index}][hotel_option]" value="${type}">
        <input type="hidden" name="rooms[${index}][board_basis]" value="${board}">
        <input type="hidden" name="rooms[${index}][checkin]" value="${checkinValue}">
        <input type="hidden" name="rooms[${index}][checkout]" value="${checkoutValue}">
    `;
    summaryTd.appendChild(hiddenInputs);
    
    return row;
}

// Create a room row (legacy) - must match the 7-column table structure in confirm_hotel.html
function createRoomRow(index, type, adults, children) {
    const row = document.createElement('tr');
    row.setAttribute('data-room-index', index);
    const hotelName = document.querySelector('input[name="hotel_name"]')?.value || 'Hotel';
    const defaultCheckin = document.querySelector('input[name="from_date"]')?.value || '-';
    const defaultCheckout = document.querySelector('input[name="to_date"]')?.value || '-';
    
    row.innerHTML = `
        <td>
            <div class="d-flex align-items-center">
                <i class="fas fa-bed text-primary me-2"></i>
                <span class="fw-bold">${index + 1}</span>
            </div>
        </td>
        <td class="room-summary" style="line-height: 1.6; word-wrap: break-word; padding: 15px 10px; vertical-align: top; white-space: normal;">
            <div class="mb-2"><strong style="font-size: 1.05em;">Guest ${index + 1}</strong></div>
            <div class="text-muted small mb-2" style="line-height: 1.5;">
                <strong>${hotelName}</strong><br>
                <span class="text-info">${type} Room</span>
            </div>
            <div class="mb-2">
                <span class="badge bg-success text-white" style="font-size: 0.85em; padding: 4px 8px;">
                    <strong>Room Only</strong>
                </span>
            </div>
            <div class="text-muted small" style="line-height: 1.4;">
                <i class="fas fa-calendar me-1"></i>${defaultCheckin} to ${defaultCheckout}
            </div>
        </td>
        <td><span class="badge bg-primary">${type}</span></td>
        <td>${adults}</td>
        <td>${children}</td>
        <td>${defaultCheckin}</td>
        <td>
            <div class="btn-group" role="group">
                <button type="button" class="btn btn-sm btn-outline-primary" onclick="editRoom(${index})" title="Edit Room">
                    <i class="fas fa-edit"></i>
                </button>
                <button type="button" class="btn btn-sm btn-outline-danger" onclick="deleteRoom(${index})" title="Delete Room">
                    <i class="fas fa-trash"></i>
                </button>
                <button type="button" class="btn btn-sm btn-outline-info" onclick="printVoucherForRoom(${index})" title="Print Voucher">
                    <i class="fas fa-print"></i>
                </button>
            </div>
        </td>
    `;
    
    // Fix hidden input placement - add to summary TD instead of row
    const summaryTd = row.querySelector('.room-summary');
    const hiddenInputs = document.createElement('div');
    hiddenInputs.style.display = 'none';
    
    // Use the checkin/checkout values already defined above
    const checkinValue = defaultCheckin !== '-' ? defaultCheckin : '';
    const checkoutValue = defaultCheckout !== '-' ? defaultCheckout : '';
    
    hiddenInputs.innerHTML = `
        <input type="hidden" name="rooms[${index}][category]" value="${type}">
        <input type="hidden" name="rooms[${index}][lead_guest]" value="Guest ${index + 1}">
        <input type="hidden" name="rooms[${index}][adults]" value="${adults}">
        <input type="hidden" name="rooms[${index}][children]" value="${children}">
        <input type="hidden" name="rooms[${index}][room_type]" value="${type} Room">
        <input type="hidden" name="rooms[${index}][hotel_option]" value="${type}">
        <input type="hidden" name="rooms[${index}][board_basis]" value="Room Only">
        <input type="hidden" name="rooms[${index}][checkin]" value="${checkinValue}">
        <input type="hidden" name="rooms[${index}][checkout]" value="${checkoutValue}">
    `;
    summaryTd.appendChild(hiddenInputs);
    
    return row;
}

// Clear room table
window.clearRoomTable = function() {
    const tbody = document.querySelector('#roomTableBody');
    if (tbody) {
        tbody.innerHTML = '';
        console.log('✅ Room table cleared');
    }
};

// Add new room from modal - reads values from the Add Room modal
window.addRoomFromModal = function() {
    console.log('➕ Adding new room from modal...');
    
    // Get values from modal
    const category = document.getElementById('newRoomCategory')?.value || 'Double';
    const adults = parseInt(document.getElementById('newRoomAdults')?.value) || 2;
    const children = parseInt(document.getElementById('newRoomChildren')?.value) || 0;
    const leadGuest = document.getElementById('newRoomLeadGuest')?.value || '';
    const boardBasis = document.getElementById('newRoomBoardBasis')?.value || 'Room Only';
    
    let tbody = document.querySelector('#roomTableBody');
    if (!tbody) {
        createRoomTableSection();
        tbody = document.querySelector('#roomTableBody');
    }
    
    if (!tbody) {
        console.error('❌ Cannot create room table');
        return;
    }
    
    // Get current room count
    const currentRows = tbody.querySelectorAll('tr[data-room-index]');
    const roomIndex = currentRows.length;
    
    console.log(`Adding room with index: ${roomIndex}, type: ${category}`);
    
    // Remove "no rooms" placeholder if it exists
    const noRoomsRow = tbody.querySelector('tr td[colspan]');
    if (noRoomsRow) {
        noRoomsRow.parentElement.remove();
    }
    
    // Create and add new room row with selected values
    const newRoom = createRoomRowWithDetails(roomIndex, category, adults, children, leadGuest, boardBasis);
    tbody.appendChild(newRoom);
    
    console.log(`✅ Added new room ${roomIndex + 1}: ${category}`);
    
    // Close the modal properly
    const addRoomModal = document.getElementById('addRoomModal');
    if (addRoomModal) {
        // Use Bootstrap's hide method
        const modalInstance = bootstrap.Modal.getInstance(addRoomModal);
        if (modalInstance) {
            modalInstance.hide();
        } else {
            // Fallback: manually close
            addRoomModal.classList.remove('show');
            addRoomModal.style.display = 'none';
            document.body.classList.remove('modal-open');
            const backdrop = document.querySelector('.modal-backdrop');
            if (backdrop) backdrop.remove();
        }
    }
    
    // Reset form for next room
    if (document.getElementById('newRoomLeadGuest')) {
        document.getElementById('newRoomLeadGuest').value = '';
    }
};

// Initialize Add Room button event listener when DOM is ready
document.addEventListener('DOMContentLoaded', function() {
    const addRoomBtn = document.getElementById('addRoomBtn');
    if (addRoomBtn) {
        addRoomBtn.addEventListener('click', function(e) {
            e.preventDefault();
            e.stopPropagation();
            window.addRoomFromModal();
        });
        console.log('✅ Add Room button event listener attached');
    }
});

// Legacy function for backward compatibility
window.addNewRoom = function() {
    console.log('➕ Adding new room (legacy)...');
    
    let tbody = document.querySelector('#roomTableBody');
    if (!tbody) {
        createRoomTableSection();
        tbody = document.querySelector('#roomTableBody');
    }
    
    if (!tbody) {
        console.error('❌ Cannot create room table');
        return;
    }
    
    // Get current room count
    const currentRows = tbody.querySelectorAll('tr[data-room-index]');
    const roomIndex = currentRows.length;
    
    // Remove "no rooms" placeholder if it exists
    const noRoomsRow = tbody.querySelector('tr td[colspan]');
    if (noRoomsRow) {
        noRoomsRow.parentElement.remove();
    }
    
    // Create and add new room row
    const newRoom = createRoomRow(roomIndex, 'Double', 2, 0);
    tbody.appendChild(newRoom);
    
    console.log(`✅ Added new room ${roomIndex + 1}`);
};

// Note: editRoom is defined in confirm_hotel.html with full functionality
// This file only provides fallback if that script hasn't loaded yet

// Delete room function  
window.deleteRoom = function(index) {
    if (confirm(`Are you sure you want to delete Room ${index + 1}?`)) {
        const roomRow = document.querySelector(`tr[data-room-index="${index}"]`);
        if (roomRow) {
            roomRow.remove();
            console.log(`🗑️ Deleted room ${index + 1}`);
        }
    }
};

console.log('✅ Room setup functions ready');