// BULLETPROOF confirmation handler - no conflicts
(function() {
    'use strict';
    
    console.log('🔥 BULLETPROOF CONFIRMATION LOADED');
    
    // Profit calculation function
    function updateProfitCalculation() {
        const sellingInput = document.getElementById('selling_amount');
        const costInput = document.getElementById('cost_amount');
        const profitDisplay = document.getElementById('calculated_profit');
        
        if (!sellingInput || !profitDisplay) return;
        
        const selling = parseFloat(sellingInput.value) || 0;
        const cost = parseFloat(costInput ? costInput.value : 0) || 0;
        const profit = selling - cost;
        
        profitDisplay.textContent = '$' + profit.toFixed(2);
        
        // Color the profit display
        if (profit > 0) {
            profitDisplay.style.color = '#28a745';
        } else if (profit < 0) {
            profitDisplay.style.color = '#dc3545';
        } else {
            profitDisplay.style.color = '#6c757d';
        }
    }
    
    // Setup profit calculation listeners
    function setupProfitCalculation() {
        const sellingInput = document.getElementById('selling_amount');
        const costInput = document.getElementById('cost_amount');
        
        if (sellingInput) {
            sellingInput.addEventListener('input', updateProfitCalculation);
            sellingInput.addEventListener('change', updateProfitCalculation);
        }
        if (costInput) {
            costInput.addEventListener('input', updateProfitCalculation);
            costInput.addEventListener('change', updateProfitCalculation);
        }
        
        // Initial calculation
        updateProfitCalculation();
    }
    
    function setupConfirmHandler() {
        try {
            const form = document.querySelector('form[method="POST"]');
            
            if (!form) {
                console.warn('❌ No form found');
                return;
            }
            
            console.log('✅ Form found - action URL:', form.getAttribute('action'));
            
            // Find all action buttons with data-action attribute
            const actionButtons = document.querySelectorAll('.flight-action-btn[data-action]');
            
            if (actionButtons.length === 0) {
                // Fallback to old button structure
                const confirmBtn = document.querySelector('button[name="action"][value="confirm"]');
                const saveBtn = document.querySelector('button[name="action"][value="save_request"]');
                
                if (confirmBtn) {
                    confirmBtn.onclick = function(e) {
                        e.preventDefault();
                        let actionInput = form.querySelector('input[name="action"]');
                        if (!actionInput) {
                            actionInput = document.createElement('input');
                            actionInput.type = 'hidden';
                            actionInput.name = 'action';
                            form.appendChild(actionInput);
                        }
                        actionInput.value = 'confirm';
                        HTMLFormElement.prototype.submit.call(form);
                    };
                    console.log('✅ Legacy confirm handler attached');
                }
                
                if (saveBtn) {
                    saveBtn.onclick = function(e) {
                        e.preventDefault();
                        let actionInput = form.querySelector('input[name="action"]');
                        if (!actionInput) {
                            actionInput = document.createElement('input');
                            actionInput.type = 'hidden';
                            actionInput.name = 'action';
                            form.appendChild(actionInput);
                        }
                        actionInput.value = 'save_request';
                        HTMLFormElement.prototype.submit.call(form);
                    };
                    console.log('✅ Legacy save handler attached');
                }
                return;
            }
            
            // Handle buttons with data-action attribute (new structure)
            actionButtons.forEach(function(btn) {
                btn.onclick = function(e) {
                    e.preventDefault();
                    e.stopImmediatePropagation();
                    
                    const actionValue = btn.getAttribute('data-action');
                    console.log('🚀 ACTION BUTTON CLICKED:', actionValue);
                    console.log('📝 Form action URL:', form.getAttribute('action'));
                    
                    // Set the hidden action input
                    let actionInput = document.getElementById('form_action_input');
                    if (!actionInput) {
                        actionInput = form.querySelector('input[name="action"]');
                    }
                    if (!actionInput) {
                        actionInput = document.createElement('input');
                        actionInput.type = 'hidden';
                        actionInput.name = 'action';
                        actionInput.id = 'form_action_input';
                        form.appendChild(actionInput);
                    }
                    actionInput.value = actionValue;
                    console.log('📝 Action input set to:', actionValue);
                    
                    // Submit form using native method
                    console.log('🚀 Submitting form...');
                    HTMLFormElement.prototype.submit.call(form);
                    return false;
                };
            });
            
            console.log('✅ Action handlers attached to', actionButtons.length, 'buttons');
            
        } catch (err) {
            console.error('Error setting up handlers:', err);
        }
    }
    
    // Try multiple ways to initialize
    if (document.readyState === 'loading') {
        document.addEventListener('DOMContentLoaded', function() {
            setupConfirmHandler();
            setupProfitCalculation();
        });
    } else {
        setupConfirmHandler();
        setupProfitCalculation();
    }
    
    // Also try after a short delay to ensure all elements are loaded
    setTimeout(function() {
        setupConfirmHandler();
        setupProfitCalculation();
    }, 500);
    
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