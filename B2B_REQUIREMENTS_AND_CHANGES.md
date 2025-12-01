# B2B Portal - Business Requirements Document & Code Changes

## Overview

The B2B Portal is a comprehensive agency management system for travel agencies to manage billing periods, bookings, services, invoices, and financial accounts with a professional dark blue and golden-orange design system.

---

## Business Requirements (BRD)

### 1. **Agency Management**
- View agency details with company name
- Manage multiple billing periods per agency
- Track credit balances and outstanding debits
- Display agency-specific financial metrics

### 2. **Billing Period Management**
- Create and manage billing periods (OPEN/CLOSED status)
- Open periods allow booking additions and invoice generation
- Close periods to lock bookings and create final invoices
- Reopen periods if changes are needed

### 3. **Service Management**
- Add multiple service types: Flight, Hotel, Transport, Visa, Insurance
- Quick-add service buttons for rapid booking creation
- Services linked to specific billing periods

### 4. **Booking Management**
- Track bookings within periods with reference numbers, guest names, dates
- Display booking amounts and status
- Show total revenue per period
- Support booking status lifecycle

### 5. **Invoice Management**
- Generate invoices for confirmed bookings in a period
- Prevent invoice generation when period is closed
- Multiple invoice generation attempts (draft and final)
- Invoice number tracking with MAX(serial) to prevent duplicates

### 6. **Financial Management**
- **Credit Balance**: Prepayments/agency credits from AgencyInvoicePayment records
- **Outstanding Debits**: Unpaid invoice amounts
- Manage credits and debits through dedicated interfaces
- Display credit/debit on the agency detail page

### 7. **Data Display**
- Summary stats: Total Bookings, Total Revenue, Period Status, Invoiced Status
- Bookings table with Reference, Lead Guest, Service, Date, Amount, Status, Actions
- Professional card-based layout for financial cards

---

## Design System

### Color Palette
- **Primary**: Dark Navy Blue (#1e3a5f)
- **Accent**: Warm Golden Orange Gradient (#E89B5B to #F39C12)
- **Secondary**: Light Gray (#6c757d)
- **Gradients**:
  - Button gradient: 135deg from #E89B5B to #F39C12
  - Credit card gradient: Navy blue gradient
  - Debit card gradient: Golden orange gradient
  - Icon gradient: Golden orange text gradient

### Typography & Components
- Headers: Dark navy blue
- Numbers: Dark navy blue (#1e3a5f)
- Icons: Golden orange gradient for stat cards
- Buttons: Golden orange gradient with white text
- Badges: Golden orange gradient for OPEN/YES status
- Cards: White background with shadow effects
- Modals: Bootstrap primary (dark) headers

---

## Code Changes

### 1. **CSS Styling** (`app/static/css/main.css`)

#### Custom Color Classes
```css
/* Navy Blue */
.bg-navy {
    background-color: #1e3a5f !important;
    color: white !important;
}

.text-navy {
    color: #1e3a5f !important;
}

/* Golden Orange */
.bg-orange {
    background-color: #f39c12 !important;
    color: white !important;
}

.text-orange {
    color: #f39c12 !important;
}
```

#### Button & Icon Gradients
```css
/* Gold Gradient Button */
.btn-gold-gradient {
    background: linear-gradient(135deg, #E89B5B, #F39C12);
    border: none;
    color: white !important;
    font-weight: 500;
    box-shadow: 0 2px 4px rgba(243, 156, 18, 0.3);
    transition: all 0.3s ease;
}

.btn-gold-gradient:hover {
    background: linear-gradient(135deg, #F39C12, #E67E22);
    color: white !important;
    box-shadow: 0 4px 8px rgba(243, 156, 18, 0.4);
    transform: translateY(-1px);
}

.btn-gold-gradient:active {
    background: linear-gradient(135deg, #E67E22, #D68910);
    transform: translateY(0);
}

.btn-gold-gradient:disabled {
    background: linear-gradient(135deg, #bdc3c7, #95a5a6);
    cursor: not-allowed;
    box-shadow: none;
}

/* Gold Gradient Icon */
.icon-gold-gradient {
    background: linear-gradient(135deg, #E89B5B, #F39C12);
    -webkit-background-clip: text;
    -webkit-text-fill-color: transparent;
    background-clip: text;
}
```

### 2. **Template Changes** (`app/templates/b2b/agency_detail.html`)

#### Service Button Section
```html
<!-- All service buttons use btn-gold-gradient class -->
<button type="button" class="btn btn-sm btn-gold-gradient" onclick="addService('FLIGHT')">
    <i class="fas fa-plane"></i>
</button>
<button type="button" class="btn btn-gold-gradient ms-2" onclick="generateInvoice()">
    <i class="fas fa-file-invoice-dollar me-2"></i>Generate Invoice
</button>
```

#### Summary Stats Cards
```html
<!-- Stat cards with golden icons -->
<div class="card border">
    <div class="card-body text-center">
        <i class="fas fa-clipboard-list fa-2x mb-2 icon-gold-gradient"></i>
        <h6 class="text-muted">Total Bookings</h6>
        <h2 class="mb-0" style="color: #1e3a5f;">{{ bookings|length }}</h2>
    </div>
</div>

<!-- Status badge with gradient -->
<span class="badge" style="background: linear-gradient(135deg, #E89B5B, #F39C12); color: white;">OPEN</span>
```

#### Period Control Buttons
```html
<!-- Close Period (Dark Navy) -->
<button type="submit" class="btn btn-sm" style="background-color: #1e3a5f; color: white;">
    <i class="fas fa-lock me-1"></i>Close Period
</button>

<!-- Reopen Period (Golden Gradient) -->
<button type="submit" class="btn btn-gold-gradient btn-sm">
    <i class="fas fa-unlock me-1"></i>Reopen Period
</button>
```

#### Financial Cards
```html
<!-- Credit Balance Card (Navy Gradient) -->
<div style="background: linear-gradient(135deg, #1e3a5f, #16304d); border-radius: 8px;">
    <h6 class="mb-1 opacity-75"><i class="fas fa-wallet me-2"></i>Credit Balance</h6>
    <h2 class="mb-0">${{ credit_balance }}</h2>
    <a href="..." class="btn btn-gold-gradient btn-sm">
        <i class="fas fa-wallet me-2"></i>Manage
    </a>
</div>

<!-- Debit Card (Orange Gradient) -->
<div style="background: linear-gradient(135deg, #E89B5B, #E67E22); border-radius: 8px;">
    <h6 class="mb-1 opacity-75"><i class="fas fa-file-invoice-dollar me-2"></i>Outstanding Debits</h6>
    <h2 class="mb-0">${{ debit_balance }}</h2>
</div>
```

#### Bookings Table Header
```html
<!-- Header with dark navy -->
<div class="card-header" style="background-color: #1e3a5f;">
    <h5 class="mb-0 text-white"><i class="fas fa-list me-2"></i>Bookings for {{ period }}</h5>
</div>
```

#### Booking Status Badge
```html
<span class="badge bg-navy">{{ booking.status }}</span>
```

---

## Technical Implementation Details

### Files Modified
1. **`app/static/css/main.css`**
   - Added `.btn-gold-gradient` class with hover/active states
   - Added `.icon-gold-gradient` class for gradient text
   - Added `.bg-navy`, `.text-navy`, `.bg-orange`, `.text-orange` utility classes

2. **`app/templates/b2b/agency_detail.html`**
   - Updated all service buttons to use `btn-gold-gradient`
   - Added `icon-gold-gradient` class to stat card icons
   - Updated badge colors with gradient backgrounds
   - Updated financial cards with appropriate gradients
   - Updated header and status badges to use navy blue

3. **Other B2B Templates** (batch update via sed)
   - Updated all instances of old colors to new scheme
   - Applied golden gradient colors throughout B2B portal

### Color Mapping
| Element | Old Color | New Color | Gradient |
|---------|-----------|-----------|----------|
| Primary Buttons | Bootstrap Primary | Golden Orange | #E89B5B → #F39C12 |
| Icons (Stats) | Gray | Golden Orange | Text gradient |
| OPEN Badge | Bootstrap Success | Golden Orange | #E89B5B → #F39C12 |
| Credit Card | Teal | Navy Blue | #1e3a5f → #16304d |
| Debit Card | Red | Golden Orange | #E89B5B → #E67E22 |
| Headers | Dark | Navy Blue | #1e3a5f |
| Status Badges | Bootstrap | Navy Blue | #1e3a5f |

---

## Features Implemented

✅ **Period Management**: Open/Close periods with state control
✅ **Service Quick-Add**: 5 service types accessible via buttons
✅ **Financial Tracking**: Credit balance and outstanding debits display
✅ **Invoice Generation**: Modal-based invoice creation
✅ **Responsive Design**: Works on desktop, tablet, mobile
✅ **Professional Styling**: Consistent navy + orange gradient design
✅ **Icon Integration**: FontAwesome icons throughout
✅ **Status Tracking**: Visual status indicators for periods and bookings
✅ **Booking Management**: Full CRUD operations with service tracking

---

## User Interface Flow

1. **Dashboard** → View all agencies
2. **Agency Detail** → Select billing period, view summary stats
3. **Add Services** → Click golden service buttons to add bookings
4. **Manage Finances** → View/manage credits and debits
5. **Generate Invoice** → Create invoice when period ready
6. **Close Period** → Lock period for final processing
7. **View Bookings** → Table shows all period bookings with actions

---

## Responsive Breakpoints

- **Desktop (≥768px)**: Full layout with side-by-side cards
- **Tablet (576-768px)**: Stacked layout
- **Mobile (<576px)**: Single column, full-width buttons

---

## Accessibility

- Semantic HTML structure
- ARIA labels on icons
- High contrast colors (Navy #1e3a5f and Orange #F39C12)
- Keyboard navigation support
- Bootstrap accessibility features

---

## Future Enhancements

- Export booking data to CSV/Excel
- Advanced filtering and search on bookings table
- Payment tracking dashboard
- Multi-currency support
- Booking timeline view
- Bulk operations on bookings
- Custom invoice templates
