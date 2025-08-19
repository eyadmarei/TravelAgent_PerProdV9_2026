console.log('Loading hotel form filling script');

// Room table generation functionality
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
    const checkinDate = document.querySelector('input[name="rooms[0][checkin]"]')?.value || '';
    const checkoutDate = document.querySelector('input[name="rooms[0][checkout]"]')?.value || '';
    
    row.innerHTML = `
        <td class="text-center align-middle"><strong>Room ${roomNumber}</strong></td>
        <td class="text-center align-middle">
            <select name="rooms[${roomNumber-1}][category]" class="form-select form-select-sm">
                <option value="Single" ${category === 'Single' ? 'selected' : ''}>Single</option>
                <option value="Double" ${category === 'Double' ? 'selected' : ''}>Double</option>
                <option value="Triple" ${category === 'Triple' ? 'selected' : ''}>Triple</option>
                <option value="Family" ${category === 'Family' ? 'selected' : ''}>Family</option>
                <option value="Suite" ${category === 'Suite' ? 'selected' : ''}>Suite</option>
                <option value="Other" ${category === 'Other' ? 'selected' : ''}>Other</option>
            </select>
        </td>
        <td class="text-center align-middle">
            <input type="text" name="rooms[${roomNumber-1}][hotel_option]" class="form-control form-control-sm text-center" placeholder="Premium, Premier Sea" value="">
        </td>
        <td class="text-center align-middle">
            <select name="rooms[${roomNumber-1}][board_basis]" class="form-select form-select-sm">
                <option value="Room Only">Room Only</option>
                <option value="Bed & Breakfast">Bed & Breakfast</option>
                <option value="Half Board">Half Board</option>
                <option value="Full Board">Full Board</option>
                <option value="All Inclusive">All Inclusive</option>
                <option value="Ultra All Inclusive">Ultra All Inclusive</option>
            </select>
        </td>
        <td class="text-center align-middle">
            <input type="text" name="rooms[${roomNumber-1}][dietary]" class="form-control form-control-sm text-center" placeholder="Vegetarian, Halal, Gluten-free" value="">
        </td>
        <td class="text-center align-middle">
            <input type="date" name="rooms[${roomNumber-1}][checkin]" class="form-control form-control-sm" value="${checkinDate}">
        </td>
        <td class="text-center align-middle">
            <input type="date" name="rooms[${roomNumber-1}][checkout]" class="form-control form-control-sm" value="${checkoutDate}">
        </td>
    `;
    
    return row;
}

// Note: AI scanning functionality is handled by hotel_scanner_modal.js

// Initialize event listeners
document.addEventListener('DOMContentLoaded', function() {
    const generateBtn = document.getElementById('generateRoomTable');
    if (generateBtn) {
        generateBtn.addEventListener('click', generateRoomTable);
        console.log('Generate room table button initialized');
    }
});

console.log('Hotel form filling script loaded');