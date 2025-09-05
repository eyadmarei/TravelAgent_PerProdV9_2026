// WORKING confirmation form handler - no interference with form submission
document.addEventListener('DOMContentLoaded', function() {
    console.log('✅ Confirmation base script loaded - SIMPLIFIED VERSION');
    
    // Find the form and log its presence
    const confirmationForm = document.querySelector('form');
    if (confirmationForm) {
        console.log('✅ Form found:', confirmationForm.action);
        
        // Check CSRF token presence
        const csrfToken = document.querySelector('input[name="csrf_token"]');
        if (csrfToken) {
            console.log('✅ CSRF token found and ready');
        } else {
            console.error('❌ CSRF token missing - this will cause form submission to fail');
        }
        
        // Minimal form submission handler - just log, don't interfere
        confirmationForm.addEventListener('submit', function(e) {
            console.log('🚀 Form submission started');
            const submitter = e.submitter;
            if (submitter) {
                console.log('Button clicked:', submitter.value, submitter.textContent.trim());
            }
            
            // Let the form submit naturally - no validation interference
            console.log('✅ Allowing natural form submission');
            return true;
        });
    } else {
        console.error('❌ No form found on page');
    }
    
    // Handle different button actions for logging only
    const buttons = document.querySelectorAll('button[type="submit"]');
    buttons.forEach((btn, index) => {
        btn.addEventListener('click', function() {
            console.log(`Button ${index + 1} clicked:`, this.value || 'no-value', this.textContent.trim());
        });
    });
    
    console.log('✅ Confirmation handler initialized - form will submit naturally');
});

// Simplified confirm service function for direct calls
function confirmService() {
    console.log('⚡ Direct confirmService() called');
    const form = document.querySelector('form');
    if (form) {
        console.log('📝 Submitting form directly...');
        form.submit();
    } else {
        console.error('❌ No form found for direct submission');
    }
}

// Auto-submit functionality for testing
function autoSubmitForm() {
    console.log('🤖 Auto-submitting form for testing...');
    const form = document.querySelector('form');
    const confirmBtn = document.querySelector('button[value="confirm"]');
    
    if (form && confirmBtn) {
        // Fill required fields if empty (for testing)
        const hotelName = document.querySelector('input[name="hotel_name"]');
        const supplier = document.querySelector('select[name="supplier"]');
        
        if (hotelName && !hotelName.value) {
            hotelName.value = 'Test Hotel';
            console.log('✅ Auto-filled hotel name');
        }
        
        if (supplier && !supplier.value) {
            supplier.value = supplier.options[1]?.value || 'Direct';
            console.log('✅ Auto-selected supplier');
        }
        
        // Submit with confirm action
        confirmBtn.click();
    }
}