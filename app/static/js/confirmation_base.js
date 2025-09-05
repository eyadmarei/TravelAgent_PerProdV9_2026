// Direct form submission - guaranteed to work
document.addEventListener('DOMContentLoaded', function() {
    console.log('🔥 DIRECT FORM HANDLER LOADED');
    
    // Get the confirm button and force it to work
    const confirmBtn = document.querySelector('button[name="action"][value="confirm"]');
    const saveBtn = document.querySelector('button[name="action"][value="save_request"]');
    const form = document.querySelector('form');
    
    if (confirmBtn && form) {
        console.log('✅ Found confirm button and form');
        
        // Remove any existing event listeners and add our own
        const newConfirmBtn = confirmBtn.cloneNode(true);
        confirmBtn.parentNode.replaceChild(newConfirmBtn, confirmBtn);
        
        newConfirmBtn.addEventListener('click', function(e) {
            e.preventDefault();
            e.stopPropagation();
            
            console.log('🚀 CONFIRM BUTTON CLICKED - FORCING SUBMISSION');
            
            // Set the action value
            let actionInput = form.querySelector('input[name="action"]');
            if (!actionInput) {
                actionInput = document.createElement('input');
                actionInput.type = 'hidden';
                actionInput.name = 'action';
                form.appendChild(actionInput);
            }
            actionInput.value = 'confirm';
            
            // Force form submission
            console.log('📤 SUBMITTING FORM NOW...');
            form.submit();
        });
    }
    
    if (saveBtn && form) {
        const newSaveBtn = saveBtn.cloneNode(true);
        saveBtn.parentNode.replaceChild(newSaveBtn, saveBtn);
        
        newSaveBtn.addEventListener('click', function(e) {
            e.preventDefault();
            e.stopPropagation();
            
            console.log('💾 SAVE BUTTON CLICKED - FORCING SUBMISSION');
            
            let actionInput = form.querySelector('input[name="action"]');
            if (!actionInput) {
                actionInput = document.createElement('input');
                actionInput.type = 'hidden';
                actionInput.name = 'action';
                form.appendChild(actionInput);
            }
            actionInput.value = 'save_request';
            
            console.log('📤 SAVING FORM NOW...');
            form.submit();
        });
    }
    
    console.log('✅ DIRECT HANDLERS ATTACHED');
});

// Emergency backup function
function forceConfirm() {
    const form = document.querySelector('form');
    if (form) {
        // Add action input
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
        
        console.log('🔥 EMERGENCY FORCE CONFIRM');
        form.submit();
    }
}