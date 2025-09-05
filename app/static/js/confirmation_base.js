// BULLETPROOF confirmation handler - no conflicts
(function() {
    'use strict';
    
    console.log('🔥 BULLETPROOF CONFIRMATION LOADED');
    
    function setupConfirmHandler() {
        try {
            const form = document.querySelector('form[method="POST"]');
            const confirmBtn = document.querySelector('button[name="action"][value="confirm"]');
            const saveBtn = document.querySelector('button[name="action"][value="save_request"]');
            
            if (!form) {
                console.warn('❌ No form found');
                return;
            }
            
            console.log('✅ Form found:', form.action);
            
            // Handle confirm button
            if (confirmBtn) {
                confirmBtn.onclick = function(e) {
                    e.preventDefault();
                    e.stopImmediatePropagation();
                    
                    console.log('🚀 CONFIRM CLICKED - DIRECT SUBMIT');
                    
                    // FORCE action to confirm - remove any existing action inputs first
                    const existingActions = form.querySelectorAll('input[name="action"]');
                    existingActions.forEach(input => input.remove());
                    
                    // Create fresh action input
                    const actionInput = document.createElement('input');
                    actionInput.type = 'hidden';
                    actionInput.name = 'action';
                    actionInput.value = 'confirm';
                    form.appendChild(actionInput);
                    
                    console.log('✅ FORCED action to confirm:', actionInput.value);
                    
                    // Submit form directly
                    form.submit();
                    return false;
                };
                console.log('✅ Confirm handler attached');
            }
            
            // Handle save button
            if (saveBtn) {
                saveBtn.onclick = function(e) {
                    e.preventDefault();
                    e.stopImmediatePropagation();
                    
                    console.log('💾 SAVE CLICKED - DIRECT SUBMIT');
                    
                    // FORCE action to save_request - remove any existing action inputs first
                    const existingActions = form.querySelectorAll('input[name="action"]');
                    existingActions.forEach(input => input.remove());
                    
                    // Create fresh action input
                    const actionInput = document.createElement('input');
                    actionInput.type = 'hidden';
                    actionInput.name = 'action';
                    actionInput.value = 'save_request';
                    form.appendChild(actionInput);
                    
                    console.log('✅ FORCED action to save_request:', actionInput.value);
                    
                    form.submit();
                    return false;
                };
                console.log('✅ Save handler attached');
            }
            
        } catch (err) {
            console.error('Error setting up handlers:', err);
        }
    }
    
    // Try multiple ways to initialize
    if (document.readyState === 'loading') {
        document.addEventListener('DOMContentLoaded', setupConfirmHandler);
    } else {
        setupConfirmHandler();
    }
    
    // Also try after a short delay to ensure all elements are loaded
    setTimeout(setupConfirmHandler, 500);
    
    console.log('✅ BULLETPROOF HANDLERS READY');
})();

// Global emergency function
window.forceConfirm = function() {
    console.log('🆘 EMERGENCY CONFIRM');
    const form = document.querySelector('form[method="POST"]');
    if (form) {
        let actionInput = form.querySelector('input[name="action"]');
        if (!actionInput) {
            actionInput = document.createElement('input');
            actionInput.type = 'hidden';
            actionInput.name = 'action';
            actionInput.value = 'confirm';
            form.appendChild(actionInput);
        } else {
            actionInput.value = 'confirm';
        }
        form.submit();
    } else {
        alert('No form found!');
    }
};