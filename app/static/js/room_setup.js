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

// Create a room row
function createRoomRow(index, type, adults, children) {
    const row = document.createElement('tr');
    row.setAttribute('data-room-index', index);
    const hotelName = document.querySelector('input[name="hotel_name"]')?.value || 'Hotel';
    
    row.innerHTML = `
        <td><span class="fw-bold">${index + 1}</span></td>
        <td class="room-summary">
            <strong>Guest ${index + 1}</strong> | ${hotelName} | ${type} Room | Room Only
        </td>
        <td><span class="badge bg-primary">${type}</span></td>
        <td class="text-center">${adults}</td>
        <td class="text-center">${children}</td>
        <td>
            <button type="button" class="btn btn-sm btn-outline-primary" onclick="editRoom(${index})">
                <i class="fas fa-edit"></i>
            </button>
            <button type="button" class="btn btn-sm btn-outline-danger" onclick="deleteRoom(${index})">
                <i class="fas fa-trash"></i>
            </button>
        </td>
    `;
    
    // Fix hidden input placement - add to summary TD instead of row
    const summaryTd = row.querySelector('.room-summary');
    const hiddenInputs = document.createElement('div');
    hiddenInputs.style.display = 'none';
    
    // Get hotel check-in/check-out dates to use as defaults
    const defaultCheckin = document.querySelector('input[name="from_date"]')?.value || '';
    const defaultCheckout = document.querySelector('input[name="to_date"]')?.value || '';
    
    hiddenInputs.innerHTML = `
        <input type="hidden" name="rooms[${index}][category]" value="${type}">
        <input type="hidden" name="rooms[${index}][lead_guest]" value="Guest ${index + 1}">
        <input type="hidden" name="rooms[${index}][adults]" value="${adults}">
        <input type="hidden" name="rooms[${index}][children]" value="${children}">
        <input type="hidden" name="rooms[${index}][room_type]" value="${type} Room">
        <input type="hidden" name="rooms[${index}][board_basis]" value="Room Only">
        <input type="hidden" name="rooms[${index}][checkin]" value="${defaultCheckin}">
        <input type="hidden" name="rooms[${index}][checkout]" value="${defaultCheckout}">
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

// Add new room function - the missing piece!
window.addNewRoom = function() {
    console.log('➕ Adding new room...');
    
    let tbody = document.querySelector('#roomTableBody');
    if (!tbody) {
        createRoomTableSection();
        tbody = document.querySelector('#roomTableBody');
    }
    
    if (!tbody) {
        console.error('❌ Cannot create room table');
        alert('Error: Room table not found. Please refresh the page.');
        return;
    }
    
    // Get current room count
    const currentRows = tbody.querySelectorAll('tr[data-room-index]');
    const roomIndex = currentRows.length;
    
    console.log(`Adding room with index: ${roomIndex}`);
    
    // Remove "no rooms" placeholder if it exists
    const noRoomsRow = tbody.querySelector('tr td[colspan]');
    if (noRoomsRow) {
        noRoomsRow.parentElement.remove();
    }
    
    // Create and add new room row
    const newRoom = createRoomRow(roomIndex, 'Double', 2, 0);
    tbody.appendChild(newRoom);
    
    console.log(`✅ Added new room ${roomIndex + 1}`);
    
    // Automatically open edit modal so user can set room type
    const editModal = document.getElementById('roomEditModal');
    if (editModal) {
        // Small delay to let DOM update
        setTimeout(() => {
            window.editRoom(roomIndex);
        }, 100);
    } else {
        alert(`Room ${roomIndex + 1} added! Click Edit to set room type and details.`);
    }
};

// Edit room function - delegate to modal if available, otherwise show alert
window.editRoom = function(index) {
    // Check if the enhanced editRoom is available (from confirm_hotel.html)
    const editModal = document.getElementById('roomEditModal');
    if (editModal) {
        // Use Bootstrap modal to edit
        const roomRow = document.querySelector(`tr[data-room-index="${index}"]`);
        if (!roomRow) {
            alert('Error: Could not find room to edit.');
            return;
        }
        
        // Populate modal fields from hidden inputs
        document.getElementById('editRoomIndex').value = index;
        document.getElementById('editCategory').value = document.querySelector(`input[name="rooms[${index}][category]"]`)?.value || 'Double';
        document.getElementById('editLeadGuest').value = document.querySelector(`input[name="rooms[${index}][lead_guest]"]`)?.value || '';
        document.getElementById('editAdults').value = document.querySelector(`input[name="rooms[${index}][adults]"]`)?.value || '2';
        document.getElementById('editChildren').value = document.querySelector(`input[name="rooms[${index}][children]"]`)?.value || '0';
        
        if (document.getElementById('editInfants')) {
            document.getElementById('editInfants').value = document.querySelector(`input[name="rooms[${index}][infants]"]`)?.value || '0';
        }
        if (document.getElementById('editExtraBeds')) {
            document.getElementById('editExtraBeds').value = document.querySelector(`input[name="rooms[${index}][extra_beds]"]`)?.value || '0';
        }
        if (document.getElementById('editHotelOption')) {
            document.getElementById('editHotelOption').value = document.querySelector(`input[name="rooms[${index}][hotel_option]"]`)?.value || '';
        }
        if (document.getElementById('editBoardBasis')) {
            document.getElementById('editBoardBasis').value = document.querySelector(`input[name="rooms[${index}][board_basis]"]`)?.value || 'Room Only';
        }
        if (document.getElementById('editDietary')) {
            document.getElementById('editDietary').value = document.querySelector(`input[name="rooms[${index}][dietary]"]`)?.value || '';
        }
        if (document.getElementById('editCheckin')) {
            document.getElementById('editCheckin').value = document.querySelector(`input[name="rooms[${index}][checkin]"]`)?.value || '';
        }
        if (document.getElementById('editCheckout')) {
            document.getElementById('editCheckout').value = document.querySelector(`input[name="rooms[${index}][checkout]"]`)?.value || '';
        }
        
        const modal = new bootstrap.Modal(editModal);
        modal.show();
    } else {
        alert(`Please use the hotel confirmation page to edit room details.`);
    }
};

// Delete room function  
window.deleteRoom = function(index) {
    if (confirm(`Are you sure you want to delete Room ${index + 1}?`)) {
        const roomRow = document.querySelector(`tr[data-room-index="${index}"]`);
        if (roomRow) {
            roomRow.remove();
            console.log(`🗑️ Deleted room ${index + 1}`);
            alert(`Room ${index + 1} deleted successfully!`);
        }
    }
};

console.log('✅ Room setup functions ready');