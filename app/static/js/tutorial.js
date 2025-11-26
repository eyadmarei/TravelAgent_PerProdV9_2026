/**
 * TravelBookPro Interactive Tutorial System
 * Guides users through the booking process with Driver.js
 */

class TourManager {
    constructor() {
        this.driver = null;
        this.currentFlow = null;
        this.currentStep = 0;
        this.storageKeys = {
            active: 'tbp.tour.active',
            flow: 'tbp.tour.flow',
            step: 'tbp.tour.step',
            completed: 'tbp.tour.completed'
        };
        
        this.init();
    }

    init() {
        // Initialize Driver.js with custom configuration
        this.driver = new Driver({
            className: 'tbp-tour-driver',
            animate: true,
            opacity: 0.75,
            padding: 10,
            allowClose: true,
            overlayClickNext: false,
            doneBtnText: 'Finish Tour',
            closeBtnText: '×',
            nextBtnText: 'Next',
            prevBtnText: 'Previous',
            showButtons: true,
            keyboardControl: true,
            onHighlightStarted: (element) => {
                console.log('TourManager: Highlighting element:', element);
            },
            onDeselected: (element) => {
                console.log('TourManager: Deselecting element:', element);
                this.clearProgress();
            },
            onReset: () => {
                console.log('TourManager: Tour reset');
                this.clearProgress();
            }
        });

        // Auto-resume tour if active
        this.checkAndResumeTour();
        
        // Initialize UI triggers
        this.initializeTriggers();
    }

    /**
     * Define tour flows for different parts of the application
     */
    getTourFlows() {
        return {
            // Complete booking workflow tour
            complete_booking: {
                name: 'Complete Booking Tour',
                description: 'Learn how to create and manage bookings from start to finish',
                steps: [
                    {
                        element: '[data-tour="dashboard-welcome"]',
                        popover: {
                            title: 'Welcome to TravelBookPro!',
                            description: 'This is your main dashboard where you can see all your bookings and their status. Let\'s start by creating a new booking.',
                            position: 'bottom'
                        }
                    },
                    {
                        element: '[data-tour="create-booking-btn"]',
                        popover: {
                            title: 'Create New Booking',
                            description: 'Click here to start a new booking request. This is where all bookings begin.',
                            position: 'bottom'
                        }
                    }
                ]
            },

            // Dashboard navigation tour
            dashboard: {
                name: 'Dashboard Tour',
                description: 'Learn to navigate and use the dashboard effectively',
                steps: [
                    {
                        element: '[data-tour="status-cards"]',
                        popover: {
                            title: 'Status Overview Cards',
                            description: 'These cards show you booking counts by status. Click any card to filter bookings by that status.',
                            position: 'bottom'
                        }
                    },
                    {
                        element: '[data-tour="search-box"]',
                        popover: {
                            title: 'Smart Search',
                            description: 'Use this search box to find bookings by reference number, customer name, or destination.',
                            position: 'bottom'
                        }
                    },
                    {
                        element: '[data-tour="booking-table"]',
                        popover: {
                            title: 'Bookings Table',
                            description: 'All your bookings are listed here. You can sort, filter, and take actions on each booking.',
                            position: 'top'
                        }
                    }
                ]
            },

            // New booking creation flow
            booking_creation: {
                name: 'Create Booking',
                description: 'Step-by-step guide to creating a new booking',
                steps: [
                    {
                        element: '[data-tour="customer-selection"]',
                        popover: {
                            title: 'Select Customer',
                            description: 'First, choose the customer for this booking. You can search existing customers or create a new one.',
                            position: 'bottom'
                        }
                    },
                    {
                        element: '[data-tour="quick-start-section"]',
                        popover: {
                            title: 'Quick Start Options',
                            description: 'Choose a service type to get started quickly. Each option provides a tailored form for that type of service.',
                            position: 'right'
                        }
                    },
                    {
                        element: '[data-tour="service-details-form"]',
                        popover: {
                            title: 'Service Details',
                            description: 'Fill in the basic details for your service. Don\'t worry about getting everything perfect - you can always edit later.',
                            position: 'left'
                        }
                    }
                ]
            },

            // Flight confirmation tour  
            flight_confirmation: {
                name: 'Flight Confirmation',
                description: 'Learn how to confirm flight details and use AI scanning',
                steps: [
                    {
                        element: '[data-tour="ai-scanner"]',
                        popover: {
                            title: 'AI Document Scanner',
                            description: 'Upload a flight ticket or booking confirmation and our AI will automatically fill out the form for you!',
                            position: 'bottom'
                        }
                    },
                    {
                        element: '[data-tour="flight-segments"]',
                        popover: {
                            title: 'Flight Segments',
                            description: 'Add each flight leg separately. For connecting flights, create multiple segments.',
                            position: 'right'
                        }
                    },
                    {
                        element: '[data-tour="passenger-details"]',
                        popover: {
                            title: 'Passenger Information',
                            description: 'Add passenger names and ticket numbers for each flight segment.',
                            position: 'left'
                        }
                    },
                    {
                        element: '[data-tour="save-confirm-buttons"]',
                        popover: {
                            title: 'Save or Confirm',
                            description: 'Save as request to continue later, or confirm to finalize the booking. Note: Confirm is only available when the booking is in progress.',
                            position: 'top'
                        }
                    }
                ]
            }
        };
    }

    /**
     * Start a specific tour flow
     */
    startTour(flowName = 'complete_booking') {
        const flows = this.getTourFlows();
        const flow = flows[flowName];
        
        if (!flow) {
            console.error('TourManager: Unknown flow:', flowName);
            return;
        }

        console.log('TourManager: Starting tour:', flowName);
        
        this.currentFlow = flowName;
        this.currentStep = 0;
        this.saveProgress();

        // Filter steps to only include those with visible elements
        const visibleSteps = flow.steps.filter(step => {
            const element = document.querySelector(step.element);
            return element && this.isElementVisible(element);
        });

        if (visibleSteps.length === 0) {
            this.showNoStepsMessage();
            return;
        }

        // Start the tour with visible steps
        this.driver.defineSteps(visibleSteps.map((step, index) => ({
            ...step,
            popover: {
                ...step.popover,
                description: step.popover.description + this.getProgressFooter(index + 1, visibleSteps.length)
            }
        })));

        this.driver.start();
    }

    /**
     * Check if an element is visible and interactable
     */
    isElementVisible(element) {
        if (!element) return false;
        
        const rect = element.getBoundingClientRect();
        const style = window.getComputedStyle(element);
        
        return (
            rect.width > 0 &&
            rect.height > 0 &&
            style.visibility !== 'hidden' &&
            style.display !== 'none' &&
            element.offsetParent !== null
        );
    }

    /**
     * Get progress footer for popover
     */
    getProgressFooter(current, total) {
        return `<div class="tour-progress">Step ${current} of ${total}</div>`;
    }

    /**
     * Show message when no tour steps are available
     */
    showNoStepsMessage() {
        const toast = this.createToast(
            'No Tutorial Steps Available',
            'There are no tutorial steps available for this page. Try navigating to the dashboard or booking pages.',
            'info'
        );
        this.showToast(toast);
    }

    /**
     * Save tour progress to localStorage
     */
    saveProgress() {
        localStorage.setItem(this.storageKeys.active, 'true');
        localStorage.setItem(this.storageKeys.flow, this.currentFlow);
        localStorage.setItem(this.storageKeys.step, this.currentStep.toString());
    }

    /**
     * Clear tour progress
     */
    clearProgress() {
        Object.values(this.storageKeys).forEach(key => {
            localStorage.removeItem(key);
        });
        this.currentFlow = null;
        this.currentStep = 0;
    }

    /**
     * Check and resume active tour
     */
    checkAndResumeTour() {
        const isActive = localStorage.getItem(this.storageKeys.active);
        const flow = localStorage.getItem(this.storageKeys.flow);
        const step = parseInt(localStorage.getItem(this.storageKeys.step)) || 0;

        if (isActive === 'true' && flow) {
            // Wait for page to load, then resume
            setTimeout(() => {
                console.log('TourManager: Resuming tour:', flow, 'step:', step);
                this.currentFlow = flow;
                this.currentStep = step;
                this.startTour(flow);
            }, 1000);
        }
    }

    /**
     * Create and show completion toast
     */
    showCompletionToast() {
        const badge = document.createElement('div');
        badge.className = 'tour-completion-badge';
        badge.innerHTML = `
            <i class="fas fa-check-circle me-2"></i>
            Tutorial Completed! Great job learning the system.
        `;
        
        document.body.appendChild(badge);
        
        // Animate in
        setTimeout(() => badge.classList.add('show'), 100);
        
        // Remove after 4 seconds
        setTimeout(() => {
            badge.classList.remove('show');
            setTimeout(() => badge.remove(), 500);
        }, 4000);
    }

    /**
     * Create toast notification
     */
    createToast(title, message, type = 'info') {
        const toastId = 'tour-toast-' + Date.now();
        const iconMap = {
            info: 'fas fa-info-circle',
            success: 'fas fa-check-circle',
            warning: 'fas fa-exclamation-triangle',
            error: 'fas fa-times-circle'
        };

        return `
            <div id="${toastId}" class="toast" role="alert" aria-live="assertive" aria-atomic="true">
                <div class="toast-header">
                    <i class="${iconMap[type]} me-2" style="color: var(--bs-${type});"></i>
                    <strong class="me-auto">${title}</strong>
                    <button type="button" class="btn-close" data-bs-dismiss="toast"></button>
                </div>
                <div class="toast-body">${message}</div>
            </div>
        `;
    }

    /**
     * Show toast notification
     */
    showToast(toastHtml) {
        // Create toast container if it doesn't exist
        let container = document.querySelector('.toast-container');
        if (!container) {
            container = document.createElement('div');
            container.className = 'toast-container position-fixed top-0 end-0 p-3';
            container.style.zIndex = '1055';
            document.body.appendChild(container);
        }

        container.insertAdjacentHTML('beforeend', toastHtml);
        const toastElement = container.lastElementChild;
        const toast = new bootstrap.Toast(toastElement);
        toast.show();

        // Remove from DOM after hidden
        toastElement.addEventListener('hidden.bs.toast', () => {
            toastElement.remove();
        });
    }

    /**
     * Initialize tour trigger buttons
     */
    initializeTriggers() {
        // Wait for DOM to be ready
        if (document.readyState === 'loading') {
            document.addEventListener('DOMContentLoaded', () => this.setupTriggers());
        } else {
            this.setupTriggers();
        }
    }

    /**
     * Setup tour trigger buttons
     */
    setupTriggers() {
        // Add tour trigger to navigation if not already present
        this.addNavigationTrigger();
        
        // Add mobile FAB
        this.addMobileFAB();

        // Bind global tour functions
        window.startTour = (flow) => this.startTour(flow);
        window.skipTour = () => {
            this.clearProgress();
            if (this.driver) {
                this.driver.reset();
            }
        };
    }

    /**
     * Add tour trigger button to navigation
     */
    addNavigationTrigger() {
        const header = document.querySelector('.main-header');
        if (!header || header.querySelector('.tour-trigger-btn')) {
            return; // Already exists or no header
        }

        const rightSection = header.querySelector('.d-flex:last-child') || header;
        const button = document.createElement('button');
        button.className = 'tour-trigger-btn me-2';
        button.innerHTML = '<i class="fas fa-question-circle me-1"></i>Help';
        button.onclick = () => this.showTourMenu();

        rightSection.insertBefore(button, rightSection.firstChild);
    }

    /**
     * Add mobile floating action button
     */
    addMobileFAB() {
        if (document.querySelector('.tour-fab')) {
            return; // Already exists
        }

        const fab = document.createElement('button');
        fab.className = 'tour-fab';
        fab.innerHTML = '<i class="fas fa-question"></i>';
        fab.onclick = () => this.showTourMenu();
        fab.title = 'Start Tutorial';

        document.body.appendChild(fab);
    }

    /**
     * Show tour selection menu
     */
    showTourMenu() {
        const flows = this.getTourFlows();
        const currentPage = this.detectCurrentPage();
        
        let menuItems = '';
        Object.keys(flows).forEach(flowKey => {
            const flow = flows[flowKey];
            const isRecommended = this.isFlowRecommendedForPage(flowKey, currentPage);
            const badge = isRecommended ? '<span class="badge bg-warning text-dark ms-2">Recommended</span>' : '';
            
            menuItems += `
                <a href="#" class="list-group-item list-group-item-action" onclick="startTour('${flowKey}'); bootstrap.Modal.getInstance(document.getElementById('tourMenuModal')).hide();">
                    <div class="d-flex w-100 justify-content-between">
                        <h6 class="mb-1">${flow.name}${badge}</h6>
                    </div>
                    <p class="mb-1">${flow.description}</p>
                </a>
            `;
        });

        const modalHtml = `
            <div class="modal fade" id="tourMenuModal" tabindex="-1">
                <div class="modal-dialog">
                    <div class="modal-content">
                        <div class="modal-header">
                            <h5 class="modal-title">
                                <i class="fas fa-graduation-cap me-2" style="color: #1CA6A6;"></i>
                                Choose a Tutorial
                            </h5>
                            <button type="button" class="btn-close" data-bs-dismiss="modal"></button>
                        </div>
                        <div class="modal-body">
                            <div class="list-group">
                                ${menuItems}
                            </div>
                            <div class="mt-3 text-center">
                                <small class="text-muted">
                                    <i class="fas fa-lightbulb me-1"></i>
                                    Tutorials can be skipped at any time by clicking the × button
                                </small>
                            </div>
                        </div>
                    </div>
                </div>
            </div>
        `;

        // Remove existing modal
        const existingModal = document.getElementById('tourMenuModal');
        if (existingModal) {
            existingModal.remove();
        }

        // Add new modal
        document.body.insertAdjacentHTML('beforeend', modalHtml);
        const modal = new bootstrap.Modal(document.getElementById('tourMenuModal'));
        modal.show();
    }

    /**
     * Detect current page for contextual tour recommendations
     */
    detectCurrentPage() {
        const path = window.location.pathname;
        if (path.includes('dashboard')) return 'dashboard';
        if (path.includes('new') || path.includes('booking')) return 'booking';
        if (path.includes('confirm')) return 'confirmation';
        return 'home';
    }

    /**
     * Check if a tour flow is recommended for the current page
     */
    isFlowRecommendedForPage(flowKey, currentPage) {
        const recommendations = {
            dashboard: ['dashboard', 'complete_booking'],
            booking: ['booking_creation', 'complete_booking'],
            confirmation: ['flight_confirmation'],
            home: ['complete_booking']
        };

        return recommendations[currentPage]?.includes(flowKey) || false;
    }
}

// Initialize tour manager when DOM is ready and Driver.js is available
let tourManager;

function initTourManager() {
    if (typeof Driver !== 'undefined') {
        tourManager = new TourManager();
        window.tourManager = tourManager;
    } else {
        // Wait for Driver.js to be available
        setTimeout(initTourManager, 100);
    }
}

if (document.readyState === 'loading') {
    document.addEventListener('DOMContentLoaded', initTourManager);
} else {
    initTourManager();
}

// Make tour manager globally available for debugging
window.TourManager = TourManager;