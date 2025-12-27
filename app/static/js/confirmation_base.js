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
                    console.log('📝 Form element:', form);
                    console.log('📝 Form method:', form.getAttribute('method'));
                    console.log('📝 Form action URL:', form.getAttribute('action'));
                    
                    // Add hidden action input
                    let actionInput = form.querySelector('input[name="action"]');
                    if (!actionInput) {
                        actionInput = document.createElement('input');
                        actionInput.type = 'hidden';
                        actionInput.name = 'action';
                        form.appendChild(actionInput);
                    }
                    actionInput.value = 'confirm';
                    console.log('📝 Action input set to:', actionInput.value);
                    
                    // Submit form directly using native submit
                    console.log('🚀 Calling HTMLFormElement.prototype.submit...');
                    HTMLFormElement.prototype.submit.call(form);
                    console.log('✅ Form submit called');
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
                    console.log('📝 Form action URL:', form.getAttribute('action'));
                    
                    let actionInput = form.querySelector('input[name="action"]');
                    if (!actionInput) {
                        actionInput = document.createElement('input');
                        actionInput.type = 'hidden';
                        actionInput.name = 'action';
                        form.appendChild(actionInput);
                    }
                    actionInput.value = 'save_request';
                    
                    // Submit form directly using native submit
                    HTMLFormElement.prototype.submit.call(form);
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