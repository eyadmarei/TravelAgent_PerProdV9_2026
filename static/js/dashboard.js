/**
 * Dashboard filtering and interaction functionality
 */

// Filter bookings by status
function filterBookings(status) {
    // Redirect to dashboard with status filter
    if (status === 'REQUEST') {
        window.location.href = '/dashboard';
    } else {
        window.location.href = `/dashboard?filter=${status}`;
    }
}

// Show all bookings
function showAllBookings() {
    window.location.href = '/dashboard?show_all=true';
}

// Handle booking view buttons
document.addEventListener('DOMContentLoaded', function() {
    // Add click handlers for view booking buttons
    const viewBookingBtns = document.querySelectorAll('.view-booking-btn');
    
    viewBookingBtns.forEach(btn => {
        btn.addEventListener('click', function() {
            const bookingId = this.dataset.bookingId;
            if (bookingId) {
                window.location.href = `/booking/${bookingId}`;
            }
        });
    });
    
    // Add hover effects to status cards
    const statusCards = document.querySelectorAll('.row.mb-4 .card');
    statusCards.forEach(card => {
        card.addEventListener('mouseenter', function() {
            this.style.transform = 'translateY(-2px)';
            this.style.transition = 'transform 0.2s ease';
            this.style.boxShadow = '0 4px 8px rgba(0,0,0,0.1)';
        });
        
        card.addEventListener('mouseleave', function() {
            this.style.transform = 'translateY(0)';
            this.style.boxShadow = 'none';
        });
    });
    
    // Highlight active status filter if any
    const urlParams = new URLSearchParams(window.location.search);
    const filter = urlParams.get('filter');
    const showAll = urlParams.get('show_all');
    
    if (filter || showAll) {
        // Add visual indication of active filter
        const activeCard = document.querySelector(`[onclick="filterBookings('${filter}')"]`);
        if (activeCard) {
            activeCard.style.backgroundColor = '#FFBF00';
            activeCard.style.color = '#000';
        }
    }
});

// Auto-refresh dashboard every 30 seconds (optional)
setInterval(function() {
    // Only refresh if user is not actively interacting
    if (document.hidden === false && !document.querySelector('.modal.show')) {
        // Uncomment the line below to enable auto-refresh
        // location.reload();
    }
}, 30000);