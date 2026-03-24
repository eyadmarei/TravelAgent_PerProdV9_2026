// Hotel Scanner Modal JavaScript - Rebuilt for Table Preview
console.log('🏨 Hotel Scanner Modal v2.0 - Loading...');

// Global variables (check if already defined)
if (typeof extractedData === 'undefined') {
    var extractedData = {};
}
if (typeof isEditMode === 'undefined') {
    var isEditMode = false;
}

// Initialize when DOM is loaded or immediately if already loaded
function initializeHotelScanner() {
    console.log('🏨 Initializing Hotel Scanner...');
    
    // Set up global event delegation on document for the modal
    document.addEventListener('click', function(event) {
        // Handle AI Scan button clicks
        if (event.target && (
            event.target.textContent.includes('AI Scan') || 
            event.target.closest('button[data-bs-target="#hotelScannerModal"]')
        )) {
            console.log('🎯 AI Scan button clicked');
            return; // Let Bootstrap handle the modal opening
        }
        
        // Handle form submission within the modal (button click)
        if (event.target && event.target.id === 'modalHotelUploadBtn') {
            console.log('📤 Hotel scanner upload button clicked');
            event.preventDefault();
            handleFileUpload(event);
        }
        
        // Also handle any submit buttons in the modal
        if (event.target && event.target.type === 'submit' && 
            event.target.closest('#hotelScannerModal')) {
            console.log('📤 Hotel scanner submit button clicked');
            event.preventDefault();
            handleFileUpload(event);
        }
    });
    
    console.log('✅ Hotel Scanner event delegation set up');
}

// Initialize immediately
if (document.readyState === 'loading') {
    document.addEventListener('DOMContentLoaded', initializeHotelScanner);
} else {
    initializeHotelScanner();
}
// Handle file upload and analysis
async function handleFileUpload(event) {
    event.preventDefault();
        console.log('📤 File upload initiated...', event.target);
        
        // Try multiple ways to find the file input
        let fileInput = document.getElementById('modalHotelImage');
        if (!fileInput) {
            fileInput = document.querySelector('#hotelScannerModal input[type="file"]');
        }
        if (!fileInput) {
            fileInput = event.target.querySelector('input[type="file"]');
        }
        
        console.log('🔍 File input found:', !!fileInput);
        
        // Validate file selection
        if (!fileInput || !fileInput.files || fileInput.files.length === 0) {
            showErrorState('Please select a hotel voucher file first. Click "Choose File" and select an image or PDF document.');
            return;
        }
        
        const file = fileInput.files[0];
        
        // Validate file
        if (!file || file.size === 0) {
            showErrorState('Selected file is empty or invalid. Please choose a valid hotel voucher document.');
            return;
        }
        
        // Validate file type
        const validExtensions = ['.jpg', '.jpeg', '.png', '.pdf'];
        const fileExtension = file.name.toLowerCase().substr(file.name.lastIndexOf('.'));
        
        if (!validExtensions.includes(fileExtension)) {
            showErrorState('Invalid file type. Please upload a JPG, PNG, or PDF file.');
            return;
        }
        
        console.log('✅ File validation passed:', file.name, file.type, file.size);
        
        // Show loading state
        showLoadingState();
        
        try {
            // Create form data
            const formData = new FormData();
            formData.append('file', file);
            formData.append('ai_model', 'claude');
            formData.append('scan_type', 'hotel');
            
            // Get CSRF token
            const csrfToken = document.querySelector('input[name="csrf_token"]');
            if (csrfToken) {
                formData.append('csrf_token', csrfToken.value);
            }
            
            console.log('🚀 Sending to AI analysis endpoint (Claude)...');
            
            // Send to analysis endpoint
            const response = await fetch('/tools/analyze-ticket', {
                method: 'POST',
                body: formData
            });
            
            if (!response.ok) {
                throw new Error(`Server error: ${response.status} ${response.statusText}`);
            }
            
            const result = await response.json();
            console.log('📊 AI Analysis Result:', result);
            
            if (result.success && result.results) {
                // Check if we got hotel data
                if (result.results.hotel_name || result.results.confirmation_number || 
                    result.results.checkin_date || result.results.checkout_date) {
                    
                    extractedData = result.results;
                    showResultsState(result.results);
                } else {
                    showErrorState('No hotel information could be extracted from this document. Please make sure you\'ve uploaded a hotel booking confirmation or voucher.');
                }
            } else {
                showErrorState(result.error || 'Failed to analyze the hotel document. Please try again.');
            }
            
        } catch (error) {
            console.error('❌ Analysis error:', error);
            let errorMessage = 'AI analysis failed. ';
            
            if (error.message.includes('Server error')) {
                errorMessage += 'The server is experiencing issues. Please try again in a moment.';
            } else if (error.message.includes('NetworkError') || error.message.includes('fetch')) {
                errorMessage += 'Please check your internet connection and try again.';
            } else {
                errorMessage += 'Please try again or contact support if the problem persists.';
            }
            
            showErrorState(errorMessage);
        }
    }
    
    // State management functions
    function showLoadingState() {
        document.getElementById('modalUploadSection').style.display = 'none';
        document.getElementById('modalLoadingSection').style.display = 'block';
        document.getElementById('modalResultsSection').style.display = 'none';
        document.getElementById('modalErrorSection').style.display = 'none';
        
        // Update footer
        document.getElementById('defaultFooter').style.display = 'none';
        document.getElementById('resultsFooter').style.display = 'none';
        document.getElementById('errorFooter').style.display = 'none';
    }
    
    function showResultsState(data) {
        document.getElementById('modalUploadSection').style.display = 'none';
        document.getElementById('modalLoadingSection').style.display = 'none';
        document.getElementById('modalResultsSection').style.display = 'block';
        document.getElementById('modalErrorSection').style.display = 'none';
        
        // Update footer
        document.getElementById('defaultFooter').style.display = 'none';
        document.getElementById('resultsFooter').style.display = 'block';
        document.getElementById('errorFooter').style.display = 'none';
        
        // Populate the table preview
        populateTablePreview(data);
    }
    
    function showErrorState(message) {
        document.getElementById('modalUploadSection').style.display = 'none';
        document.getElementById('modalLoadingSection').style.display = 'none';
        document.getElementById('modalResultsSection').style.display = 'none';
        document.getElementById('modalErrorSection').style.display = 'block';
        
        // Update footer
        document.getElementById('defaultFooter').style.display = 'none';
        document.getElementById('resultsFooter').style.display = 'none';
        document.getElementById('errorFooter').style.display = 'block';
        
        // Set error message
        document.getElementById('errorMessage').textContent = message;
    }
    
    function showUploadState() {
        document.getElementById('modalUploadSection').style.display = 'block';
        document.getElementById('modalLoadingSection').style.display = 'none';
        document.getElementById('modalResultsSection').style.display = 'none';
        document.getElementById('modalErrorSection').style.display = 'none';
        
        // Update footer
        document.getElementById('defaultFooter').style.display = 'block';
        document.getElementById('resultsFooter').style.display = 'none';
        document.getElementById('errorFooter').style.display = 'none';
    }
    
    // Populate table preview with extracted data
    function populateTablePreview(data) {
        console.log('📋 Populating table preview with data:', data);
        
        // Hotel basic information
        document.getElementById('previewHotelName').value = data.hotel_name || '';
        document.getElementById('previewConfirmation').value = data.confirmation_number || data.booking_reference || '';
        document.getElementById('previewLocation').value = data.location || '';
        document.getElementById('previewCheckin').value = data.checkin_date || '';
        document.getElementById('previewCheckout').value = data.checkout_date || '';
        document.getElementById('previewCost').value = data.total_cost || '';
        document.getElementById('previewGuestName').value = data.lead_passenger || data.guest_name || '';
        // Decode HTML entities in board basis before setting value  
        const boardBasisRaw = data.board_basis || data.meal_plan || 'Room Only';
        document.getElementById('previewBoardBasis').value = decodeHtmlEntities(boardBasisRaw);
        
        // Room configuration - extract from rooms array or use defaults
        let singleRooms = 0, doubleRooms = 0, tripleRooms = 0, otherRooms = 0;
        let totalAdults = 0, totalChildren = 0;
        
        if (data.rooms && Array.isArray(data.rooms) && data.rooms.length > 0) {
            data.rooms.forEach(room => {
                const roomType = (room.room_type || '').toLowerCase();
                if (roomType.includes('single')) singleRooms++;
                else if (roomType.includes('double') || roomType.includes('twin')) doubleRooms++;
                else if (roomType.includes('triple')) tripleRooms++;
                else if (room.room_type) otherRooms++;
                
                totalAdults += parseInt(room.adults || 2);
                totalChildren += parseInt(room.children || 0);
            });
        } else {
            // Default to 1 double room if no room data
            doubleRooms = 1;
            totalAdults = 2; // Default assumption for a double room
        }
        
        document.getElementById('previewSingleRooms').value = singleRooms;
        document.getElementById('previewDoubleRooms').value = doubleRooms;
        document.getElementById('previewTripleRooms').value = tripleRooms;
        document.getElementById('previewOtherRooms').value = otherRooms;
        document.getElementById('previewAdults').value = totalAdults;
        document.getElementById('previewChildren').value = totalChildren;
        
        // Show raw data in accordion
        document.getElementById('rawExtractedData').textContent = JSON.stringify(data, null, 2);
        
        console.log('✅ Table preview populated successfully');
        
        // Make all preview fields editable by default
        enablePreviewFieldsEditMode();
        
        // Force update the Room Configuration Preview with the new data
        console.log('🔄 Updating Room Configuration Preview after AI scan...');
        setTimeout(() => {
            if (typeof updateRoomConfigurationPreview === 'function') {
                updateRoomConfigurationPreview();
                console.log('✅ Room Configuration Preview updated after AI scan');
            }
        }, 500);
    }
    
    // Enable edit mode by default for all preview fields
    function enablePreviewFieldsEditMode() {
        const inputs = document.querySelectorAll('#hotelInfoTable input, #roomConfigTable input, #previewBoardBasis');
        
        inputs.forEach(input => {
            input.removeAttribute('readonly');
            input.removeAttribute('disabled');
            input.disabled = false;
            input.classList.remove('border-0', 'bg-light');
            input.classList.add('border', 'bg-white');
        });
        
        console.log('✅ All preview fields are now editable by default');
    }
    
    // Legacy function - now just ensures fields are editable
    window.toggleEditMode = function() {
        enablePreviewFieldsEditMode();
        const button = event.target;
        button.innerHTML = '<i class="fas fa-check me-2"></i>Fields are Editable';
        button.classList.remove('btn-outline-primary');
        button.classList.add('btn-success');
        button.disabled = true;
    };
    
    // Apply data to main form
    window.applyDataToForm = function() {
        console.log('📝 Applying data to main form...');
        
        const extractedPreviewData = {
            hotel_name: document.getElementById('previewHotelName').value,
            confirmation_reference: document.getElementById('previewConfirmation').value,
            from_date: document.getElementById('previewCheckin').value,
            to_date: document.getElementById('previewCheckout').value,
            cost: document.getElementById('previewCost').value,
            meal_plan: document.getElementById('previewBoardBasis').value,
            single_rooms: parseInt(document.getElementById('previewSingleRooms').value) || 0,
            double_rooms: parseInt(document.getElementById('previewDoubleRooms').value) || 0,
            triple_rooms: parseInt(document.getElementById('previewTripleRooms').value) || 0,
            other_rooms: parseInt(document.getElementById('previewOtherRooms').value) || 0,
            adults: parseInt(document.getElementById('previewAdults').value) || 2,
            children: parseInt(document.getElementById('previewChildren').value) || 0
        };
        
        // Fill main form fields
        fillMainFormFields(extractedPreviewData);
        
        // Update room configuration - pass the detailed room data
        updateRoomConfiguration(extractedPreviewData, extractedData);
        
        // Close modal
        const modal = bootstrap.Modal.getInstance(document.getElementById('hotelScannerModal'));
        if (modal) {
            modal.hide();
        }
        
        // Show success message
        showSuccessMessage('✅ Hotel data applied successfully from AI scan!');
        console.log('✅ Data successfully applied to main form');
    };
    
    // Fill main form fields
    function fillMainFormFields(data) {
        const fieldMappings = {
            'hotel_name': data.hotel_name,
            'confirmation_reference': data.confirmation_reference,
            'from_date': data.from_date,
            'to_date': data.to_date,
            'cost': data.cost
        };
        
        Object.keys(fieldMappings).forEach(fieldName => {
            const input = document.querySelector(`input[name="${fieldName}"]`);
            if (input && fieldMappings[fieldName]) {
                input.value = fieldMappings[fieldName];
            }
        });
        
        // Handle meal plan select
        const mealPlanSelect = document.querySelector('select[name="meal_plan"]');
        if (mealPlanSelect && data.meal_plan) {
            mealPlanSelect.value = data.meal_plan;
        }
        
        // Don't force supplier selection - let user choose
        console.log('ℹ️ Supplier selection left for user to choose manually');
    }
    
    // Update room configuration
    function updateRoomConfiguration(data, detailedData) {
        console.log('🛏️ Updating room configuration with data:', data);
        console.log('🛏️ Detailed room data:', detailedData);
        
        // Set room quantity inputs
        const roomInputs = {
            'singleRooms': data.single_rooms,
            'doubleRooms': data.double_rooms,
            'tripleRooms': data.triple_rooms,
            'otherRooms': data.other_rooms
        };
        
        Object.keys(roomInputs).forEach(inputId => {
            const input = document.getElementById(inputId);
            if (input) {
                input.value = roomInputs[inputId];
                console.log(`Set ${inputId} to ${roomInputs[inputId]}`);
            }
        });
        
        // Generate room table using the detailed room data if available
        if (detailedData && detailedData.rooms && Array.isArray(detailedData.rooms)) {
            console.log('📋 Using detailed room data from parameter');
            generateRoomTableFromExtractedData(detailedData.rooms);
        } else if (extractedData && extractedData.rooms && Array.isArray(extractedData.rooms)) {
            console.log('📋 Using global extracted room data');
            generateRoomTableFromExtractedData(extractedData.rooms);
        } else {
            // Fallback: generate basic room table based on quantities
            if (typeof generateRoomTable === 'function') {
                console.log('📋 Generating basic room table');
                generateRoomTable();
            }
        }
    }
    
    // Generate room table with actual extracted room data
    function generateRoomTableFromExtractedData(rooms) {
        console.log('📋 Generating room table from extracted room data:', rooms);
        
        // Try multiple selectors to find the room table
        let tbody = document.querySelector('#roomTableBody');
        if (!tbody) {
            tbody = document.querySelector('#roomTable tbody');
        }
        if (!tbody) {
            tbody = document.querySelector('.room-table tbody');
        }
        if (!tbody) {
            console.warn('❌ Room table body not found with any selector');
            
            // Try to create the room section if it doesn't exist
            createRoomTableSection();
            tbody = document.querySelector('#roomTableBody');
        }
        
        if (!tbody) {
            console.error('❌ Failed to find or create room table body');
            return;
        }
        
        console.log('✅ Found room table body:', tbody);
        
        // Clear existing rows
        tbody.innerHTML = '';
        
        rooms.forEach((room, index) => {
            const roomRow = createDetailedRoomRow(index, room);
            tbody.appendChild(roomRow);
        });
        
        // Show the room table section
        const roomSection = document.querySelector('#roomTableSection, .room-table-section');
        if (roomSection) {
            roomSection.style.display = 'block';
            console.log('✅ Room table section made visible');
        }
        
        console.log(`✅ Generated ${rooms.length} detailed room rows`);
        
        // Update the Room Configuration Preview to stay consistent
        if (typeof updateRoomConfigurationPreview === 'function') {
            setTimeout(updateRoomConfigurationPreview, 100); // Small delay to ensure DOM is updated
        }
    }
    
    // Create room table section if it doesn't exist
    function createRoomTableSection() {
        console.log('🔧 Creating room table section...');
        
        // Find a good place to insert the room table
        const targetContainer = document.querySelector('.card-body') || document.body;
        
        const roomTableHTML = `
            <div id="roomTableSection" class="mt-4" style="display: block;">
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
                                <th>Check-in</th>
                                <th>Check-out</th>
                                <th>Actions</th>
                            </tr>
                        </thead>
                        <tbody id="roomTableBody">
                            <!-- Rows will be inserted here -->
                        </tbody>
                    </table>
                </div>
            </div>
        `;
        
        // Insert before the buttons section
        const buttonsSection = document.querySelector('.d-flex.gap-2, .btn-group');
        if (buttonsSection) {
            buttonsSection.insertAdjacentHTML('beforebegin', roomTableHTML);
        } else {
            targetContainer.insertAdjacentHTML('beforeend', roomTableHTML);
        }
        
        console.log('✅ Room table section created');
    }
    
    // Create detailed room row with extracted data
    function createDetailedRoomRow(index, roomData) {
        const row = document.createElement('tr');
        
        // Map room type from extracted data
        const roomType = mapRoomType(roomData.room_type);
        // Decode HTML entities in board_basis (e.g., "Bed &amp; Breakfast" → "Bed & Breakfast")
        const boardBasis = decodeHtmlEntities(roomData.board_basis || 'Room Only');
        const adults = roomData.adults || 2;
        const children = roomData.children || 0;
        const checkin = roomData.checkin_date || document.getElementById('previewCheckin')?.value || '';
        const checkout = roomData.checkout_date || document.getElementById('previewCheckout')?.value || '';
        
        const leadPassenger = roomData.lead_passenger || '';
        
        row.innerHTML = `
            <td>
                <div class="d-flex align-items-center">
                    <i class="fas fa-bed text-primary me-2"></i>
                    <span class="fw-bold">${index + 1}</span>
                </div>
            </td>
            <td class="room-summary">
                <strong>${leadPassenger || 'Guest Name'}</strong> | 
                ${document.getElementById('previewHotelName')?.value || 'Hotel Name'} | 
                ${roomType} Room | 
                ${boardBasis} | 
                ${checkin} to ${checkout}
            </td>
            <td><span class="badge bg-primary">${roomType}</span></td>
            <td class="text-center">${adults}</td>
            <td class="text-center">${children}</td>
            <td>${checkin}</td>
            <td>${checkout}</td>
            <td>
                <button type="button" class="btn btn-sm btn-outline-primary" 
                        onclick="editRoom(${index})" title="Edit Room">
                    <i class="fas fa-edit"></i>
                </button>
            </td>
        `;
        
        // Add hidden inputs for form submission - use actual room data
        console.log(`🔧 Creating hidden inputs for room ${index} with board_basis: "${boardBasis}"`);
        const hiddenInputs = `
            <input type="hidden" name="rooms[${index}][category]" value="${roomType}">
            <input type="hidden" name="rooms[${index}][lead_guest]" value="${leadPassenger}">
            <input type="hidden" name="rooms[${index}][adults]" value="${adults}">
            <input type="hidden" name="rooms[${index}][children]" value="${children}">
            <input type="hidden" name="rooms[${index}][infants]" value="0">
            <input type="hidden" name="rooms[${index}][extra_beds]" value="0">
            <input type="hidden" name="rooms[${index}][hotel_option]" value="${roomData.room_type || roomType + ' Room'}">
            <input type="hidden" name="rooms[${index}][board_basis]" value="${boardBasis}">
            <input type="hidden" name="rooms[${index}][dietary]" value="${roomData.dietary_requirements || ''}">
            <input type="hidden" name="rooms[${index}][checkin]" value="${checkin}">
            <input type="hidden" name="rooms[${index}][checkout]" value="${checkout}">
        `;
        
        row.innerHTML += hiddenInputs;
        
        return row;
    }
    
    // Map extracted room type to standard room types
    function mapRoomType(extractedType) {
        if (!extractedType) return 'Double';
        
        const type = extractedType.toLowerCase();
        if (type.includes('single')) return 'Single';
        if (type.includes('double')) return 'Double';
        if (type.includes('twin')) return 'Twin';
        if (type.includes('triple')) return 'Triple';
        return 'Other';
    }
    
    // Reset modal to initial state
    window.resetModalScanner = function() {
        console.log('🔄 Resetting modal scanner...');
        extractedData = {};
        isEditMode = false;
        
        // Reset form
        const form = document.getElementById('modalHotelUploadForm');
        if (form) {
            form.reset();
        }
        
        // Show upload state
        showUploadState();
    };
    
    function resetModalToInitialState() {
        resetModalScanner();
    }
    
    // Show success message
    function showSuccessMessage(message) {
        const successAlert = document.createElement('div');
        successAlert.className = 'alert alert-success alert-dismissible fade show position-fixed';
        successAlert.style.cssText = 'top: 20px; right: 20px; z-index: 9999; min-width: 350px;';
        successAlert.innerHTML = `
            <i class="fas fa-check-circle me-2"></i>${message}
            <button type="button" class="btn-close" data-bs-dismiss="alert"></button>
        `;
        
        document.body.appendChild(successAlert);
        
        // Auto-remove after 5 seconds
        setTimeout(() => {
            if (successAlert.parentNode) {
                successAlert.remove();
            }
        }, 5000);
    }
    
    // Manual room configuration from modal
    window.generateRoomsFromModal = function() {
        console.log('🛠️ Generating rooms from manual configuration modal...');
        
        const singleRooms = parseInt(document.getElementById('modalSingleRooms').value) || 0;
        const doubleRooms = parseInt(document.getElementById('modalDoubleRooms').value) || 0;
        const tripleRooms = parseInt(document.getElementById('modalTripleRooms').value) || 0;
        const otherRooms = parseInt(document.getElementById('modalOtherRooms').value) || 0;
        
        const totalRooms = singleRooms + doubleRooms + tripleRooms + otherRooms;
        
        if (totalRooms === 0) {
            alert('Please specify at least one room.');
            return;
        }
        
        console.log(`Creating ${totalRooms} rooms: S=${singleRooms}, D=${doubleRooms}, T=${tripleRooms}, O=${otherRooms}`);
        
        // Generate manual room data
        const manualRooms = [];
        let roomIndex = 0;
        
        // Get dates from main form
        const checkinDate = document.querySelector('input[name="from_date"]')?.value || '';
        const checkoutDate = document.querySelector('input[name="to_date"]')?.value || '';
        
        // Generate single rooms
        for (let i = 0; i < singleRooms; i++) {
            manualRooms.push({
                room_type: 'Single Room',
                board_basis: 'Room Only',
                adults: 1,
                children: 0,
                lead_passenger: '',
                checkin_date: checkinDate,
                checkout_date: checkoutDate
            });
        }
        
        // Generate double rooms  
        for (let i = 0; i < doubleRooms; i++) {
            manualRooms.push({
                room_type: 'Double Room',
                board_basis: 'Room Only',
                adults: 2,
                children: 0,
                lead_passenger: '',
                checkin_date: checkinDate,
                checkout_date: checkoutDate
            });
        }
        
        // Generate triple rooms
        for (let i = 0; i < tripleRooms; i++) {
            manualRooms.push({
                room_type: 'Triple Room',
                board_basis: 'Room Only',
                adults: 3,
                children: 0,
                lead_passenger: '',
                checkin_date: checkinDate,
                checkout_date: checkoutDate
            });
        }
        
        // Generate other rooms
        for (let i = 0; i < otherRooms; i++) {
            manualRooms.push({
                room_type: 'Other Room',
                board_basis: 'Room Only',
                adults: 2,
                children: 0,
                lead_passenger: '',
                checkin_date: checkinDate,
                checkout_date: checkoutDate
            });
        }
        
        // Generate the room table
        generateRoomTableFromExtractedData(manualRooms);
        
        // Close the modal
        const modal = bootstrap.Modal.getInstance(document.getElementById('roomConfigModal'));
        if (modal) {
            modal.hide();
        }
        
        // Show success message
        showSuccessMessage(`✅ Successfully created ${totalRooms} room configuration!`);
        console.log(`✅ Manual room configuration complete: ${totalRooms} rooms created`);
    };
    
    // Edit room functionality
    window.editRoom = function(roomIndex) {
        console.log(`✏️ Editing room ${roomIndex}...`);
        
        // Find the room row to get current values
        const roomRow = document.querySelector(`#roomTableBody tr:nth-child(${roomIndex + 1})`);
        if (!roomRow) {
            console.error('Room row not found for editing');
            return;
        }
        
        // Get current values from hidden inputs or visible content
        const currentCategory = roomRow.querySelector('input[name*="[category]"]')?.value || 'Double';
        const currentLeadGuest = roomRow.querySelector('input[name*="[lead_guest]"]')?.value || '';
        const currentAdults = roomRow.querySelector('input[name*="[adults]"]')?.value || '2';
        const currentChildren = roomRow.querySelector('input[name*="[children]"]')?.value || '0';
        const currentCheckin = roomRow.querySelector('input[name*="[checkin]"]')?.value || '';
        const currentCheckout = roomRow.querySelector('input[name*="[checkout]"]')?.value || '';
        
        // Populate edit modal
        document.getElementById('editRoomIndex').value = roomIndex;
        document.getElementById('editCategory').value = currentCategory;
        document.getElementById('editLeadGuest').value = currentLeadGuest;
        document.getElementById('editAdults').value = currentAdults;
        document.getElementById('editChildren').value = currentChildren;
        document.getElementById('editCheckin').value = currentCheckin;
        document.getElementById('editCheckout').value = currentCheckout;
        
        // Show edit modal
        const editModal = new bootstrap.Modal(document.getElementById('roomEditModal'));
        editModal.show();
        
        console.log(`✅ Edit modal opened for room ${roomIndex}`);
    };
    
    // Save room edits
    window.saveRoomEdits = function() {
        console.log('💾 Saving room edits...');
        
        const roomIndex = parseInt(document.getElementById('editRoomIndex').value);
        const category = document.getElementById('editCategory').value;
        const leadGuest = document.getElementById('editLeadGuest').value;
        const adults = parseInt(document.getElementById('editAdults').value) || 2;
        const children = parseInt(document.getElementById('editChildren').value) || 0;
        const checkin = document.getElementById('editCheckin').value;
        const checkout = document.getElementById('editCheckout').value;
        
        console.log(`Updating room ${roomIndex}:`, {category, leadGuest, adults, children, checkin, checkout});
        
        // Find and update the room row
        const roomRow = document.querySelector(`#roomTableBody tr:nth-child(${roomIndex + 1})`);
        if (!roomRow) {
            console.error('Room row not found for updating');
            return;
        }
        
        // Update visible content
        const roomSummary = roomRow.querySelector('.room-summary');
        const hotelName = document.querySelector('input[name="hotel_name"]')?.value || 'Hotel Name';
        roomSummary.innerHTML = `
            <strong>${leadGuest || 'Guest Name'}</strong> | 
            ${hotelName} | 
            ${category} Room | 
            Room Only | 
            ${checkin} to ${checkout}
        `;
        
        // Update badge
        const typeBadge = roomRow.querySelector('.badge');
        if (typeBadge) {
            typeBadge.textContent = category;
        }
        
        // Update guest counts
        // Note: Only update Adults and Children columns. Check-in/Check-out are shown in the room summary.
        // Template-rendered rows have a Check-in column at children[5], but dynamically created rows don't.
        // To avoid breaking the Actions column, we don't update children[5].
        const adultsCell = roomRow.children[3];
        const childrenCell = roomRow.children[4];
        
        if (adultsCell) adultsCell.textContent = adults;
        if (childrenCell) childrenCell.textContent = children;
        
        // Update or create hidden inputs
        let hiddenInputsContainer = roomSummary.querySelector('div[style*="display: none"]');
        
        // If no hidden inputs container exists, create one
        if (!hiddenInputsContainer) {
            hiddenInputsContainer = document.createElement('div');
            hiddenInputsContainer.style.display = 'none';
            roomSummary.appendChild(hiddenInputsContainer);
        }
        
        // Update or create each hidden input
        const updateOrCreateInput = (name, value) => {
            let input = hiddenInputsContainer.querySelector(`input[name="rooms[${roomIndex}][${name}]"]`);
            if (!input) {
                input = document.createElement('input');
                input.type = 'hidden';
                input.name = `rooms[${roomIndex}][${name}]`;
                hiddenInputsContainer.appendChild(input);
            }
            input.value = value;
        };
        
        updateOrCreateInput('category', category);
        updateOrCreateInput('lead_guest', leadGuest);
        updateOrCreateInput('adults', adults);
        updateOrCreateInput('children', children);
        updateOrCreateInput('room_type', category + ' Room');
        updateOrCreateInput('board_basis', 'Room Only');
        updateOrCreateInput('checkin', checkin);
        updateOrCreateInput('checkout', checkout);
        
        // Close modal
        const editModal = bootstrap.Modal.getInstance(document.getElementById('roomEditModal'));
        if (editModal) {
            editModal.hide();
        }
        
        // Update the room configuration preview to keep it consistent
        if (typeof updateRoomConfigurationPreview === 'function') {
            updateRoomConfigurationPreview();
        }
        
        // Show success message
        showSuccessMessage(`✅ Room ${roomIndex + 1} updated successfully!`);
        console.log(`✅ Room ${roomIndex} updated successfully`);
    };
    
    // Update Room Configuration Preview to show detailed room information
    function updateRoomConfigurationPreview() {
        console.log('📋 Updating Room Configuration Preview...');
        
        const previewContainer = document.getElementById('roomPreviewContainer');
        if (!previewContainer) return;
        
        // First check if we have data in the Hotel Scanner Modal (from AI scan)
        const hotelInfoTable = document.getElementById('hotelInfoTable');
        const scannerRoomData = [];
        
        if (hotelInfoTable) {
            // Try to extract data from the scanner modal
            const hotelName = document.getElementById('previewHotelName')?.value || '';
            const guestName = document.getElementById('previewGuestName')?.value || '';
            const boardBasisRaw = document.getElementById('previewBoardBasis')?.value || 'Room Only';
            // Decode HTML entities in board basis
            const boardBasis = decodeHtmlEntities(boardBasisRaw);
            
            if (hotelName || guestName) {
                scannerRoomData.push({
                    hotel_name: hotelName,
                    guest_name: guestName,
                    board_basis: boardBasis,
                    adults: '2',
                    children: '1'
                });
                console.log('📊 Found scanner data (decoded):', scannerRoomData);
            }
        }
        
        // Get current room data from main table
        const mainRoomTable = document.getElementById('roomTableBody');
        const hasMainTableData = mainRoomTable && mainRoomTable.children.length > 0;
        
        // Use scanner data if available, otherwise use main table
        if (scannerRoomData.length > 0) {
            console.log('🔍 Using AI scanned data for preview');
            displayPreviewFromScannerData(previewContainer, scannerRoomData);
            return;
        }
        
        if (!hasMainTableData) {
            previewContainer.innerHTML = `
                <div class="text-center text-muted py-3">
                    <i class="fas fa-bed fa-2x mb-2"></i>
                    <p class="mb-0">No rooms configured yet</p>
                </div>
            `;
            return;
        }
        
        // Build preview table with same format as main table
        let previewHTML = `
            <div class="table-responsive">
                <table class="table table-sm table-striped">
                    <thead class="table-success">
                        <tr>
                            <th>#</th>
                            <th>Room Summary</th>
                            <th>Board Basis</th>
                        </tr>
                    </thead>
                    <tbody>
        `;
        
        // Extract room data from main table
        Array.from(mainRoomTable.children).forEach((row, index) => {
            // Get detailed room data from hidden inputs
            const leadGuestInput = row.querySelector('input[name*="[lead_guest]"]');
            const hotelOptionInput = row.querySelector('input[name*="[hotel_option]"]');
            const boardBasisInput = row.querySelector('input[name*="[board_basis]"]');
            const adultsInput = row.querySelector('input[name*="[adults]"]');
            const childrenInput = row.querySelector('input[name*="[children]"]');
            const checkinInput = row.querySelector('input[name*="[checkin]"]');
            const checkoutInput = row.querySelector('input[name*="[checkout]"]');
            
            const leadGuest = leadGuestInput?.value || 'Guest Name';
            const hotelOption = hotelOptionInput?.value || 'Room Type';
            const boardBasis = boardBasisInput?.value || 'Room Only';
            const adults = adultsInput?.value || '1';
            const children = childrenInput?.value || '0';
            const checkin = checkinInput?.value || '';
            const checkout = checkoutInput?.value || '';
            
            previewHTML += `
                <tr>
                    <td>
                        <div class="d-flex align-items-center">
                            <i class="fas fa-bed text-success me-2"></i>
                            <span class="fw-bold">${index + 1}</span>
                        </div>
                    </td>
                    <td class="room-summary" style="font-size: 0.9em; line-height: 1.4; min-height: 60px; padding: 8px; vertical-align: top;">
                        <div class="mb-1"><strong>${leadGuest}</strong></div>
                        <div class="text-muted small mb-1">${hotelOption} | ${adults} Adults, ${children} Children</div>
                        <div class="mb-1">
                            <span class="badge bg-success text-white" style="font-size: 0.75em;">
                                <strong>${boardBasis}</strong>
                            </span>
                        </div>
                        <div class="text-muted small">${checkin} to ${checkout}</div>
                    </td>
                    <td>
                        <span class="badge bg-success text-white" style="font-size: 0.8em;">
                            <strong>${boardBasis}</strong>
                        </span>
                    </td>
                </tr>
            `;
        });
        
        previewHTML += `
                    </tbody>
                </table>
            </div>
        `;
        
        previewContainer.innerHTML = previewHTML;
        console.log('✅ Room Configuration Preview updated with detailed room data');
    }
    
    // Display preview from scanner data
    function displayPreviewFromScannerData(previewContainer, scannerData) {
        let previewHTML = `
            <div class="table-responsive">
                <table class="table table-sm table-striped">
                    <thead class="table-success">
                        <tr>
                            <th>#</th>
                            <th>Room Summary</th>
                            <th>Board Basis</th>
                        </tr>
                    </thead>
                    <tbody>
        `;
        
        scannerData.forEach((room, index) => {
            previewHTML += `
                <tr>
                    <td>
                        <div class="d-flex align-items-center">
                            <i class="fas fa-bed text-success me-2"></i>
                            <span class="fw-bold">${index + 1}</span>
                        </div>
                    </td>
                    <td class="room-summary" style="font-size: 0.9em; line-height: 1.4; min-height: 60px; padding: 8px; vertical-align: top;">
                        <div class="mb-1"><strong>${room.guest_name || 'Guest Name'}</strong></div>
                        <div class="text-muted small mb-1">${room.hotel_name || 'Hotel Name'} | ${room.adults || '2'} Adults, ${room.children || '0'} Children</div>
                        <div class="mb-1">
                            <span class="badge bg-success text-white" style="font-size: 0.75em;">
                                <strong>${room.board_basis || 'Room Only'}</strong>
                            </span>
                        </div>
                        <div class="text-muted small">AI Scanned Data</div>
                    </td>
                    <td>
                        <span class="badge bg-success text-white" style="font-size: 0.8em;">
                            <strong>${room.board_basis || 'Room Only'}</strong>
                        </span>
                    </td>
                </tr>
            `;
        });
        
        previewHTML += `
                    </tbody>
                </table>
            </div>
        `;
        
        previewContainer.innerHTML = previewHTML;
        console.log('✅ Room Configuration Preview updated with AI scanner data');
    }
    
    // Make function available globally
    window.updateRoomConfigurationPreview = updateRoomConfigurationPreview;
    
    // Add compatibility function for the save button in the modal
    window.saveRoomEdit = function() {
        // Call the existing saveRoomEdits function
        saveRoomEdits();
    };

    // Helper function to decode HTML entities
    function decodeHtmlEntities(text) {
        if (!text) return text;
        const textarea = document.createElement('textarea');
        textarea.innerHTML = text;
        return textarea.value;
    }
    
    // Make helper function available globally
    window.decodeHtmlEntities = decodeHtmlEntities;

console.log('🎯 Hotel Scanner Modal v2.0 fully loaded!');