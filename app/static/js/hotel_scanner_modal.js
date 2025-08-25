// Hotel Scanner Modal JavaScript
document.addEventListener('DOMContentLoaded', function() {
    console.log('Hotel scanner modal script loaded');
    
    function initializeModal() {
        const modal = document.getElementById('hotelScannerModal');
        const uploadForm = document.getElementById('modalHotelUploadForm');
        const uploadSection = document.getElementById('modalUploadSection');
        const loadingSection = document.getElementById('modalLoadingSection');
        const resultsSection = document.getElementById('modalResultsSection');
        const errorSection = document.getElementById('modalErrorSection');
        
        // Footer sections
        const defaultFooter = document.getElementById('defaultFooter');
        const resultsFooter = document.getElementById('resultsFooter');
        const errorFooter = document.getElementById('errorFooter');
        
        console.log('Modal elements check:', {
            modal: !!modal,
            uploadForm: !!uploadForm,
            uploadSection: !!uploadSection,
            loadingSection: !!loadingSection,
            resultsSection: !!resultsSection,
            errorSection: !!errorSection
        });
        
        if (!uploadForm) {
            console.warn('Upload form not found, retrying in 500ms...');
            setTimeout(initializeModal, 500);
            return;
        }
        
        let extractedData = {};
        
        // Add a test function to verify file input
        window.testFileInput = function() {
            const fileInput = document.getElementById('modalHotelImage');
            console.log('Test - File input found:', !!fileInput);
            if (fileInput) {
                console.log('Test - Files selected:', fileInput.files.length);
                console.log('Test - Input value:', fileInput.value);
                if (fileInput.files.length > 0) {
                    console.log('Test - File details:', {
                        name: fileInput.files[0].name,
                        size: fileInput.files[0].size,
                        type: fileInput.files[0].type
                    });
                }
            }
            return fileInput;
        };

        // Handle form submission
        console.log('Hotel scanner form event listener attached');
        uploadForm.addEventListener('submit', async function(e) {
            e.preventDefault();
            console.log('Hotel scanner form submitted');
            
            const fileInput = document.getElementById('modalHotelImage');
            console.log('File input found:', !!fileInput);
            
            if (!fileInput) {
                alert('File input not found. Please refresh the page and try again.');
                return;
            }
            
            console.log('Files available:', fileInput.files.length);
            console.log('File input value:', fileInput.value);
            
            const file = fileInput.files[0];
            
            if (!file || fileInput.files.length === 0) {
                console.error('FILE SELECTION ISSUE:', {
                    hasFile: !!file,
                    filesLength: fileInput.files.length,
                    inputValue: fileInput.value,
                    inputType: fileInput.type,
                    inputAccept: fileInput.accept
                });
                
                alert('SELECT ITEM FROM LIST - Please select a hotel voucher file first by clicking "Choose file" and selecting an image or PDF document.');
                return;
            }
            
            console.log('File selected successfully:', file.name, file.type, file.size);

            // Show loading state
            showLoadingState();

            try {
                // Create form data
                const formData = new FormData();
                formData.append('file', file);
                formData.append('csrf_token', document.querySelector('input[name="csrf_token"]').value);

                // Send to analysis endpoint
                const response = await fetch('/tools/analyze-ticket', {
                    method: 'POST',
                    body: formData
                });

                // Check if response is OK
                if (!response.ok) {
                    throw new Error(`Server error: ${response.status} ${response.statusText}`);
                }

                // Check if response is JSON
                const contentType = response.headers.get('content-type');
                if (!contentType || !contentType.includes('application/json')) {
                    const text = await response.text();
                    console.error('Non-JSON response:', text.substring(0, 200));
                    throw new Error('Server returned invalid response format');
                }

                const result = await response.json();

                if (result.success && result.results) {
                    extractedData = result.results;
                    showResultsState(result.results);
                } else {
                    showErrorState(result.error || 'Failed to analyze hotel voucher');
                }
            } catch (error) {
                console.error('Analysis error:', error);
                let errorMessage = 'AI scanning failed. ';
                
                if (error.message.includes('Server error')) {
                    errorMessage += 'Server is experiencing issues. Please try again in a moment.';
                } else if (error.message.includes('invalid response')) {
                    errorMessage += 'Server response error. The AI service may be temporarily unavailable.';
                } else if (error.message.includes('NetworkError') || error.message.includes('fetch')) {
                    errorMessage += 'Please check your internet connection and try again.';
                } else {
                    errorMessage += 'Please try again or contact support if the problem persists.';
                }
                
                showErrorState(errorMessage);
            }
        });
    }

    // Show different states
    function showLoadingState() {
        uploadSection.style.display = 'none';
        loadingSection.style.display = 'block';
        resultsSection.style.display = 'none';
        errorSection.style.display = 'none';
        
        defaultFooter.style.display = 'none';
        resultsFooter.style.display = 'none';
        errorFooter.style.display = 'none';
    }

    function showResultsState(data) {
        uploadSection.style.display = 'none';
        loadingSection.style.display = 'none';
        resultsSection.style.display = 'block';
        errorSection.style.display = 'none';
        
        defaultFooter.style.display = 'none';
        resultsFooter.style.display = 'block';
        errorFooter.style.display = 'none';
        
        // Populate preview fields
        populatePreviewFields(data);
    }

    function showErrorState(errorMessage) {
        uploadSection.style.display = 'none';
        loadingSection.style.display = 'none';
        resultsSection.style.display = 'none';
        errorSection.style.display = 'block';
        
        defaultFooter.style.display = 'none';
        resultsFooter.style.display = 'none';
        errorFooter.style.display = 'block';
        
        document.getElementById('errorMessage').textContent = errorMessage;
    }

    function showDefaultState() {
        uploadSection.style.display = 'block';
        loadingSection.style.display = 'none';
        resultsSection.style.display = 'none';
        errorSection.style.display = 'none';
        
        defaultFooter.style.display = 'block';
        resultsFooter.style.display = 'none';
        errorFooter.style.display = 'none';
    }

    // Populate preview fields with extracted data
    function populatePreviewFields(data) {
        console.log('Populating preview fields with:', data);

        // Basic hotel information
        document.getElementById('previewHotelName').value = data.hotel_name || '';
        document.getElementById('previewConfirmation').value = data.confirmation_number || '';
        document.getElementById('previewCheckin').value = data.checkin_date || '';
        document.getElementById('previewCheckout').value = data.checkout_date || '';
        document.getElementById('previewCost').value = data.total_cost || '';

        // Room configuration - try to extract from data
        let singleRooms = 0, doubleRooms = 0, tripleRooms = 0, otherRooms = 0;
        
        if (data.rooms && Array.isArray(data.rooms)) {
            data.rooms.forEach(room => {
                const category = (room.category || '').toLowerCase();
                if (category.includes('single')) singleRooms++;
                else if (category.includes('double') || category.includes('twin')) doubleRooms++;
                else if (category.includes('triple')) tripleRooms++;
                else otherRooms++;
            });
        } else {
            // Default to 1 room if no specific room data
            doubleRooms = 1;
        }

        document.getElementById('previewSingleRooms').value = singleRooms;
        document.getElementById('previewDoubleRooms').value = doubleRooms;
        document.getElementById('previewTripleRooms').value = tripleRooms;
        document.getElementById('previewOtherRooms').value = otherRooms;

        // Board basis
        const boardBasis = data.meal_plan || data.board_basis || 'Room Only';
        document.getElementById('previewBoardBasis').value = boardBasis;

        // Show additional extracted info if available
        const additionalInfo = document.getElementById('additionalExtractedInfo');
        const rawDataDiv = document.getElementById('rawExtractedData');
        
        if (data.raw_text || Object.keys(data).length > 6) {
            additionalInfo.style.display = 'block';
            rawDataDiv.innerHTML = `
                <strong>All Extracted Data:</strong><br>
                ${JSON.stringify(data, null, 2).replace(/\n/g, '<br>').replace(/ /g, '&nbsp;')}
            `;
        }
    }

    // Apply preview data to main form
    window.applyPreviewDataToForm = function() {
        const previewData = {
            hotel_name: document.getElementById('previewHotelName').value,
            confirmation_number: document.getElementById('previewConfirmation').value,
            checkin_date: document.getElementById('previewCheckin').value,
            checkout_date: document.getElementById('previewCheckout').value,
            total_cost: document.getElementById('previewCost').value,
            single_rooms: parseInt(document.getElementById('previewSingleRooms').value) || 0,
            double_rooms: parseInt(document.getElementById('previewDoubleRooms').value) || 0,
            triple_rooms: parseInt(document.getElementById('previewTripleRooms').value) || 0,
            other_rooms: parseInt(document.getElementById('previewOtherRooms').value) || 0,
            board_basis: document.getElementById('previewBoardBasis').value
        };

        // Fill main form fields
        fillMainFormFields(previewData);
        
        // Generate room table based on room counts
        updateRoomCounts(previewData);
        
        // Close modal
        const modalInstance = bootstrap.Modal.getInstance(modal);
        if (modalInstance) {
            modalInstance.hide();
        }

        // Show success message
        showSuccessMessage('Hotel data applied successfully from AI scan!');
    };

    // Fill main form fields
    function fillMainFormFields(data) {
        // Hotel basic information
        const hotelNameInput = document.querySelector('input[name="hotel_name"]');
        if (hotelNameInput) hotelNameInput.value = data.hotel_name;

        const confirmationInput = document.querySelector('input[name="confirmation_reference"]');
        if (confirmationInput) confirmationInput.value = data.confirmation_number;

        const checkinInput = document.querySelector('input[name="from_date"]');
        if (checkinInput) checkinInput.value = data.checkin_date;

        const checkoutInput = document.querySelector('input[name="to_date"]');
        if (checkoutInput) checkoutInput.value = data.checkout_date;

        const costInput = document.querySelector('input[name="cost"]');
        if (costInput && data.total_cost) {
            const numericCost = data.total_cost.toString().replace(/[^\d.]/g, '');
            if (numericCost) costInput.value = numericCost;
        }

        // Board basis
        const mealPlanSelect = document.querySelector('select[name="meal_plan"]');
        if (mealPlanSelect) mealPlanSelect.value = data.board_basis;
    }

    // Update room configuration counts
    function updateRoomCounts(data) {
        const singleRoomsInput = document.getElementById('singleRooms');
        const doubleRoomsInput = document.getElementById('doubleRooms');
        const tripleRoomsInput = document.getElementById('tripleRooms');
        const otherRoomsInput = document.getElementById('otherRooms');

        if (singleRoomsInput) singleRoomsInput.value = data.single_rooms;
        if (doubleRoomsInput) doubleRoomsInput.value = data.double_rooms;
        if (tripleRoomsInput) tripleRoomsInput.value = data.triple_rooms;
        if (otherRoomsInput) otherRoomsInput.value = data.other_rooms;

        // Trigger room table generation if the function exists
        if (typeof generateRoomTable === 'function') {
            generateRoomTable();
        } else {
            console.log('generateRoomTable function not found - room table will not be auto-generated');
        }
    }

    // Reset modal for new scan
    window.resetModalScanner = function() {
        extractedData = {};
        document.getElementById('modalHotelUploadForm').reset();
        showDefaultState();
    };

    // Show success message
    function showSuccessMessage(message) {
        // Create temporary success alert
        const successAlert = document.createElement('div');
        successAlert.className = 'alert alert-success alert-dismissible fade show position-fixed';
        successAlert.style.cssText = 'top: 20px; right: 20px; z-index: 9999; min-width: 300px;';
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

    // Reset when modal is closed
    if (modal) {
        modal.addEventListener('hidden.bs.modal', function() {
            resetModalScanner();
        });
    }

    }
    
    // Start the initialization
    initializeModal();
});