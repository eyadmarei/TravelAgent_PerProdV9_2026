// Base confirmation functionality
document.addEventListener('DOMContentLoaded', function() {
    console.log('Confirmation base script loaded');
    
    // Store original required attributes
    const originalRequiredFields = new Map();
    
    // Find all required fields and store their original state
    const requiredFields = document.querySelectorAll('[required]');
    requiredFields.forEach(field => {
        originalRequiredFields.set(field, true);
    });
    
    // Handle Save Request button - disable HTML validation
    const saveRequestBtn = document.querySelector('button[name="action"][value="save_request"]');
    if (saveRequestBtn) {
        saveRequestBtn.addEventListener('click', function(e) {
            console.log('Save Request button clicked - disabling HTML validation');
            // Remove required attributes to bypass HTML validation
            const form = this.closest('form');
            if (form) {
                const requiredFields = form.querySelectorAll('[required]');
                requiredFields.forEach(field => {
                    field.removeAttribute('required');
                    field.classList.remove('is-invalid');
                });
            }
        });
    }
    
    // Handle Confirm button - ensure HTML validation is enabled (except for optional cost amounts)
    const confirmBtns = document.querySelectorAll('button[name="action"][value="confirm"]');
    confirmBtns.forEach(btn => {
        btn.addEventListener('click', function(e) {
            console.log('Confirm button clicked - enabling HTML validation');
            // Restore required attributes for full validation, except cost_amount which is optional for packages
            const form = this.closest('form');
            if (form && originalRequiredFields) {
                originalRequiredFields.forEach((isRequired, field) => {
                    if (isRequired && field.name !== 'cost_amount') {
                        field.setAttribute('required', 'required');
                    }
                });
            }
        });
    });
    
    // Handle Next button - ensure HTML validation is enabled (except for optional cost amounts)
    const nextBtn = document.querySelector('button[name="action"][value="next"]');
    if (nextBtn) {
        nextBtn.addEventListener('click', function(e) {
            console.log('Next button clicked - enabling HTML validation');
            // Restore required attributes for full validation, except cost_amount which is optional for packages
            const form = this.closest('form');
            if (form && originalRequiredFields) {
                originalRequiredFields.forEach((isRequired, field) => {
                    if (isRequired && field.name !== 'cost_amount') {
                        field.setAttribute('required', 'required');
                    }
                });
            }
        });
    }
    
    // Common form validation (now only applies when required attributes are present)
    const confirmationForm = document.querySelector('form');
    if (confirmationForm) {
        confirmationForm.addEventListener('submit', function(e) {
            const currentRequiredFields = this.querySelectorAll('[required]');
            let isValid = true;
            
            // Skip validation for save_request action
            const submitter = e.submitter;
            if (submitter && submitter.value === 'save_request') {
                console.log('Skipping validation for save_request action');
                return true; // Allow submission
            }
            
            console.log('🔍 Validating form submission...');
            console.log('Required fields found:', currentRequiredFields.length);
            console.log('Submitter:', submitter);
            
            // Check each required field
            currentRequiredFields.forEach(field => {
                const fieldValue = field.value ? field.value.trim() : '';
                console.log(`Field ${field.name || field.id}: "${fieldValue}" (required: ${field.required})`);
                
                if (!fieldValue) {
                    isValid = false;
                    field.classList.add('is-invalid');
                    console.log(`❌ Field ${field.name || field.id} is empty`);
                } else {
                    field.classList.remove('is-invalid');
                    console.log(`✅ Field ${field.name || field.id} is valid`);
                }
            });
            
            if (!isValid) {
                e.preventDefault();
                console.log('❌ Form validation failed - preventing submission');
                
                // Show specific error message about what's missing
                const emptyFields = Array.from(currentRequiredFields)
                    .filter(field => !field.value || !field.value.trim())
                    .map(field => field.name || field.id || 'Unknown field');
                
                alert(`Please fill in the following required fields:\n• ${emptyFields.join('\n• ')}`);
                return false;
            }
            
            console.log('✅ Form validation passed - allowing submission');
            return true;
        });
    }
});

// Function to handle direct confirmation submit (no modal)
function confirmService() {
    console.log('Direct confirm service called');
    
    // Get the form
    const form = document.querySelector('form');
    if (!form) {
        console.error('Form not found');
        return;
    }
    
    // Find or create action input
    let actionInput = form.querySelector('input[name="action"]');
    if (!actionInput) {
        actionInput = document.createElement('input');
        actionInput.type = 'hidden';
        actionInput.name = 'action';
        form.appendChild(actionInput);
    }
    actionInput.value = 'confirm';
    
    console.log('Submitting form with action: confirm');
    
    // Submit the form directly
    form.submit();
}

document.addEventListener('DOMContentLoaded', function() {
    // Mark originally required fields for later restoration
    const requiredFields = document.querySelectorAll('[required]');
    requiredFields.forEach(field => {
        field.setAttribute('data-originally-required', 'true');
    });
    
    // Initialize any date pickers
    const datePickers = document.querySelectorAll('input[type="date"]');
    datePickers.forEach(picker => {
        if (!picker.value) {
            const today = new Date().toISOString().split('T')[0];
            picker.value = today;
        }
    });
    
    // Common functionality for notes character count
    const notesTextarea = document.querySelector('textarea[name="notes"]');
    if (notesTextarea) {
        const maxLength = 500;
        const charCountSpan = document.createElement('span');
        charCountSpan.className = 'text-muted small';
        charCountSpan.textContent = `0/${maxLength} characters`;
        notesTextarea.parentNode.appendChild(charCountSpan);
        
        notesTextarea.addEventListener('input', function() {
            const currentLength = this.value.length;
            charCountSpan.textContent = `${currentLength}/${maxLength} characters`;
            
            if (currentLength > maxLength) {
                charCountSpan.classList.add('text-danger');
                this.value = this.value.substring(0, maxLength);
                charCountSpan.textContent = `${maxLength}/${maxLength} characters`;
            } else {
                charCountSpan.classList.remove('text-danger');
            }
        });
    }
});