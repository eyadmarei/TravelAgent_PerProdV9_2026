// Room setup and editing functions for hotel confirmation

// Function to edit a room - opens the modal with current room data
function editRoom(roomIndex) {
    console.log('Editing room with index:', roomIndex);
    
    // Find the table row for this room
    const row = document.querySelector(`tr[data-room-index="${roomIndex}"]`);
    if (!row) {
        console.error('Room row not found for index:', roomIndex);
        return;
    }
    
    // Store the room index for saving later
    document.getElementById('editRoomIndex').value = roomIndex;
    
    // Extract current values from hidden inputs
    const category = row.querySelector(`input[name="rooms[${roomIndex}][category]"]`)?.value || '';
    const leadGuest = row.querySelector(`input[name="rooms[${roomIndex}][lead_guest]"]`)?.value || '';
    const adults = row.querySelector(`input[name="rooms[${roomIndex}][adults]"]`)?.value || '1';
    const children = row.querySelector(`input[name="rooms[${roomIndex}][children]"]`)?.value || '0';
    const infants = row.querySelector(`input[name="rooms[${roomIndex}][infants]"]`)?.value || '0';
    const extraBeds = row.querySelector(`input[name="rooms[${roomIndex}][extra_beds]"]`)?.value || '0';
    const hotelOption = row.querySelector(`input[name="rooms[${roomIndex}][hotel_option]"]`)?.value || '';
    const boardBasisRaw = row.querySelector(`input[name="rooms[${roomIndex}][board_basis]"]`)?.value || 'Room Only';
    const dietary = row.querySelector(`input[name="rooms[${roomIndex}][dietary]"]`)?.value || '';
    const checkin = row.querySelector(`input[name="rooms[${roomIndex}][checkin]"]`)?.value || '';
    const checkout = row.querySelector(`input[name="rooms[${roomIndex}][checkout]"]`)?.value || '';
    
    // Clean up board basis value (remove HTML entities and normalize)
    let boardBasis = boardBasisRaw.replace(/&amp;/g, '&').trim();
    
    // Debug logging
    console.log('Raw board basis from hidden input:', boardBasisRaw);
    console.log('Cleaned board basis:', boardBasis);
    
    // Map common board basis variations to exact modal option values
    const boardBasisMapping = {
        'Room Only': 'Room Only',
        'Bed & Breakfast': 'Bed & Breakfast',
        'Bed &amp; Breakfast': 'Bed & Breakfast',
        'BB': 'Bed & Breakfast',
        'Half Board': 'Half Board',
        'HB': 'Half Board',
        'Full Board': 'Full Board',
        'FB': 'Full Board',
        'All Inclusive': 'All Inclusive',
        'AI': 'All Inclusive'
    };
    
    // Use mapping to get the correct value, or default to the original value
    boardBasis = boardBasisMapping[boardBasis] || boardBasis;
    
    // Populate the modal fields
    document.getElementById('editCategory').value = category;
    document.getElementById('editLeadGuest').value = leadGuest;
    document.getElementById('editAdults').value = adults;
    document.getElementById('editChildren').value = children;
    document.getElementById('editInfants').value = infants;
    document.getElementById('editExtraBeds').value = extraBeds;
    document.getElementById('editHotelOption').value = hotelOption;
    document.getElementById('editBoardBasis').value = boardBasis;
    document.getElementById('editDietary').value = dietary;
    document.getElementById('editCheckin').value = checkin;
    document.getElementById('editCheckout').value = checkout;
    
    // Show the modal
    const modal = new bootstrap.Modal(document.getElementById('roomEditModal'));
    modal.show();
    
    // Debug: Check what hidden inputs actually exist for this room
    console.log('All hidden inputs for room', roomIndex, ':');
    const allInputs = row.querySelectorAll('input[type="hidden"]');
    allInputs.forEach(input => {
        console.log(`  ${input.name}: "${input.value}"`);
    });
    
    console.log('Room edit modal opened with data:', {
        roomIndex, category, leadGuest, adults, children, infants, 
        extraBeds, hotelOption, boardBasisRaw, boardBasis, dietary, checkin, checkout
    });
    
    // Verify the board basis field gets set correctly
    setTimeout(() => {
        const boardBasisSelect = document.getElementById('editBoardBasis');
        console.log('Board basis select value after setting:', boardBasisSelect.value);
        console.log('Available board basis options:', Array.from(boardBasisSelect.options).map(opt => opt.value));
    }, 100);
}

// Function to save room edits - updates the table and hidden inputs
function saveRoomEdit() {
    const roomIndex = document.getElementById('editRoomIndex').value;
    
    if (roomIndex === '') {
        console.error('No room index found for saving');
        return;
    }
    
    console.log('Saving room edit for index:', roomIndex);
    
    // Get updated values from modal
    const category = document.getElementById('editCategory').value;
    const leadGuest = document.getElementById('editLeadGuest').value;
    const adults = document.getElementById('editAdults').value;
    const children = document.getElementById('editChildren').value;
    const infants = document.getElementById('editInfants').value;
    const extraBeds = document.getElementById('editExtraBeds').value;
    const hotelOption = document.getElementById('editHotelOption').value;
    const boardBasis = document.getElementById('editBoardBasis').value;
    const dietary = document.getElementById('editDietary').value;
    const checkin = document.getElementById('editCheckin').value;
    const checkout = document.getElementById('editCheckout').value;
    
    // Find the table row
    const row = document.querySelector(`tr[data-room-index="${roomIndex}"]`);
    if (!row) {
        console.error('Room row not found for index:', roomIndex);
        return;
    }
    
    // Update hidden inputs
    const updateHiddenInput = (name, value) => {
        let input = row.querySelector(`input[name="rooms[${roomIndex}][${name}]"]`);
        if (!input) {
            // Create the hidden input if it doesn't exist
            input = document.createElement('input');
            input.type = 'hidden';
            input.name = `rooms[${roomIndex}][${name}]`;
            row.appendChild(input);
        }
        input.value = value;
    };
    
    updateHiddenInput('category', category);
    updateHiddenInput('lead_guest', leadGuest);
    updateHiddenInput('adults', adults);
    updateHiddenInput('children', children);
    updateHiddenInput('infants', infants);
    updateHiddenInput('extra_beds', extraBeds);
    updateHiddenInput('hotel_option', hotelOption);
    updateHiddenInput('board_basis', boardBasis);
    updateHiddenInput('dietary', dietary);
    updateHiddenInput('checkin', checkin);
    updateHiddenInput('checkout', checkout);
    
    // Update visible table cells
    const cells = row.querySelectorAll('td');
    
    // Update room summary (index 1) - this is the preview column
    if (cells[1]) {
        const hotelName = document.getElementById('hotel_name')?.value || 'Hotel Name';
        const roomType = hotelOption || category || 'Room Type';
        const checkInOut = `${checkin || 'Check-in'} to ${checkout || 'Check-out'}`;
        
        // Clean up board basis for display (remove HTML entities)
        const displayBoardBasis = boardBasis.replace(/&amp;/g, '&') || 'Room Only';
        
        cells[1].innerHTML = `
            <strong>${leadGuest || 'Guest Name'}</strong> | 
            ${hotelName} | 
            ${roomType} | 
            ${displayBoardBasis} | 
            ${checkInOut}
        `;
        cells[1].className = 'room-summary';
        
        console.log('Updated room summary preview with:', {
            leadGuest, hotelName, roomType, displayBoardBasis, checkInOut
        });
    }
    
    // Update category badge (index 2)
    if (cells[2]) {
        cells[2].innerHTML = `<span class="badge bg-primary">${category || 'Standard'}</span>`;
    }
    
    // Update adults (index 3)
    if (cells[3]) {
        cells[3].textContent = adults;
    }
    
    // Update children (index 4)
    if (cells[4]) {
        cells[4].textContent = children;
    }
    
    // Update check-in (index 5)
    if (cells[5]) {
        cells[5].textContent = checkin || '-';
    }
    
    // Update check-out (index 6)
    if (cells[6]) {
        cells[6].textContent = checkout || '-';
    }
    
    // Close the modal
    const modal = bootstrap.Modal.getInstance(document.getElementById('roomEditModal'));
    if (modal) {
        modal.hide();
    }
    
    console.log('Room edit saved successfully for index:', roomIndex);
    
    // Update the room configuration preview if it exists (in hotel scanner modal)
    updateRoomConfigurationPreview();
    
    // Show success message
    showSuccessMessage('✅ Room details updated successfully!');
}

// Function to show success messages
function showSuccessMessage(message) {
    // Create or update success alert
    let alert = document.querySelector('.alert-success');
    if (!alert) {
        alert = document.createElement('div');
        alert.className = 'alert alert-success alert-dismissible fade show';
        alert.innerHTML = `
            ${message}
            <button type="button" class="btn-close" data-bs-dismiss="alert"></button>
        `;
        
        // Insert at the top of the form
        const form = document.querySelector('form');
        if (form) {
            form.insertBefore(alert, form.firstChild);
        }
    } else {
        alert.innerHTML = `
            ${message}
            <button type="button" class="btn-close" data-bs-dismiss="alert"></button>
        `;
    }
    
    // Auto-hide after 3 seconds
    setTimeout(() => {
        if (alert && alert.parentNode) {
            alert.classList.remove('show');
            setTimeout(() => {
                if (alert && alert.parentNode) {
                    alert.remove();
                }
            }, 150);
        }
    }, 3000);
}

// Function to update the room configuration preview in the hotel scanner modal
function updateRoomConfigurationPreview() {
    console.log('Updating room configuration preview...');
    
    // Check if preview elements exist (they're in the hotel scanner modal)
    const previewAdults = document.getElementById('previewAdults');
    const previewChildren = document.getElementById('previewChildren');
    const previewSingleRooms = document.getElementById('previewSingleRooms');
    const previewDoubleRooms = document.getElementById('previewDoubleRooms');
    const previewTripleRooms = document.getElementById('previewTripleRooms');
    const previewOtherRooms = document.getElementById('previewOtherRooms');
    
    // Only proceed if preview elements exist
    if (!previewAdults || !previewChildren) {
        console.log('Preview elements not found - modal may not be loaded yet');
        return;
    }
    
    // Count rooms by category and calculate totals
    let roomCounts = {
        single: 0,
        double: 0,
        triple: 0,
        other: 0
    };
    
    let totalAdults = 0;
    let totalChildren = 0;
    
    // Get all room rows from the table
    const roomRows = document.querySelectorAll('#roomTableBody tr[data-room-index]');
    
    roomRows.forEach(row => {
        const roomIndex = row.getAttribute('data-room-index');
        
        // Get room category
        const categoryInput = row.querySelector(`input[name="rooms[${roomIndex}][category]"]`);
        const category = categoryInput?.value?.toLowerCase() || 'other';
        
        // Get adults and children
        const adultsInput = row.querySelector(`input[name="rooms[${roomIndex}][adults]"]`);
        const childrenInput = row.querySelector(`input[name="rooms[${roomIndex}][children]"]`);
        
        const adults = parseInt(adultsInput?.value) || 0;
        const children = parseInt(childrenInput?.value) || 0;
        
        // Count room by category
        if (category.includes('single')) {
            roomCounts.single++;
        } else if (category.includes('double')) {
            roomCounts.double++;
        } else if (category.includes('triple')) {
            roomCounts.triple++;
        } else {
            roomCounts.other++;
        }
        
        // Add to totals
        totalAdults += adults;
        totalChildren += children;
    });
    
    // Update preview fields
    if (previewSingleRooms) previewSingleRooms.value = roomCounts.single;
    if (previewDoubleRooms) previewDoubleRooms.value = roomCounts.double;
    if (previewTripleRooms) previewTripleRooms.value = roomCounts.triple;
    if (previewOtherRooms) previewOtherRooms.value = roomCounts.other;
    
    previewAdults.value = totalAdults;
    previewChildren.value = totalChildren;
    
    console.log('Room configuration preview updated:', {
        roomCounts,
        totalAdults,
        totalChildren
    });
}

// Function to clear the room table
function clearRoomTable() {
    const tbody = document.querySelector('#roomTableBody');
    if (tbody) {
        tbody.innerHTML = `
            <tr>
                <td colspan="8" class="text-center py-4 text-muted">
                    <i class="fas fa-bed fa-2x mb-2 d-block"></i>
                    <p class="mb-0">No rooms configured yet</p>
                    <small>Use the Setup button above to add rooms manually or AI Scan to extract from a hotel voucher</small>
                </td>
            </tr>
        `;
        console.log('Room table cleared');
        showSuccessMessage('✅ Room table cleared successfully!');
    }
}

console.log('Room setup functions loaded successfully');