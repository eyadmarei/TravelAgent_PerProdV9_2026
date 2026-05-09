export default function LayoutC() {
  const agency = { name: "Saja Najjar", company: "Arab Office for Travel" };
  const period = "May 2026 — OPEN";
  const stats = { bookings: 3, revenue: 4200, creditBalance: 350, debits: 0, prevBalance: 250 };
  const netDue = stats.revenue + stats.prevBalance - stats.creditBalance;
  const bookings = [
    { ref: "B-MAY-006", guest: "Saja Najjar", service: "FLIGHT", date: "May 08, 2026", amount: 1800, status: "CONFIRMED" },
    { ref: "B-MAY-009", guest: "Tariq Jalboush", service: "HOTEL", date: "May 11, 2026", amount: 1400, status: "BOOKED" },
    { ref: "B-MAY-012", guest: "Layla Hassan", service: "VISA", date: "May 14, 2026", amount: 1000, status: "IN-PROGRESS" },
  ];

  return (
    <div style={{ fontFamily: "'Segoe UI', sans-serif", background: "#f8fafc", minHeight: "100vh" }}>

      {/* Sticky command bar — everything in one dense row */}
      <div style={{ background: "#0B1F3B", padding: "0 24px", display: "flex", alignItems: "stretch", gap: 0, position: "sticky", top: 0, zIndex: 10, borderBottom: "1px solid rgba(255,255,255,0.08)" }}>
        {/* Agency */}
        <div style={{ display: "flex", alignItems: "center", gap: 10, padding: "12px 20px 12px 0", borderRight: "1px solid rgba(255,255,255,0.1)", marginRight: 20, minWidth: 180 }}>
          <div style={{ background: "#F36B21", borderRadius: 6, width: 30, height: 30, display: "flex", alignItems: "center", justifyContent: "center" }}>🏢</div>
          <div>
            <div style={{ color: "#fff", fontWeight: 700, fontSize: 14, lineHeight: 1.2 }}>{agency.name}</div>
            <div style={{ color: "#94a3b8", fontSize: 10 }}>{agency.company}</div>
          </div>
        </div>

        {/* Period selector */}
        <div style={{ display: "flex", alignItems: "center", gap: 8, borderRight: "1px solid rgba(255,255,255,0.1)", padding: "0 20px 0 0", marginRight: 16 }}>
          <span style={{ color: "#94a3b8", fontSize: 11 }}>Period:</span>
          <select style={{ background: "#1e3a5f", color: "#e2e8f0", border: "1px solid #334155", borderRadius: 6, padding: "5px 10px", fontSize: 12 }}>
            <option>{period}</option>
          </select>
          <span style={{ background: "#fbbf24", color: "#1e293b", borderRadius: 4, padding: "2px 8px", fontSize: 10, fontWeight: 700 }}>OPEN</span>
        </div>

        {/* Add service icons */}
        <div style={{ display: "flex", alignItems: "center", gap: 6, borderRight: "1px solid rgba(255,255,255,0.1)", padding: "0 16px 0 0", marginRight: 16 }}>
          <span style={{ color: "#64748b", fontSize: 10 }}>ADD:</span>
          {[{ icon: "✈", t: "Flight" }, { icon: "🏨", t: "Hotel" }, { icon: "🚗", t: "Transport" }, { icon: "📋", t: "Visa" }, { icon: "🛡", t: "Insurance" }].map(s => (
            <button key={s.t} title={s.t} style={{ background: "rgba(255,255,255,0.06)", border: "1px solid rgba(255,255,255,0.1)", borderRadius: 6, width: 28, height: 28, fontSize: 13, cursor: "pointer", display: "flex", alignItems: "center", justifyContent: "center" }}>{s.icon}</button>
          ))}
        </div>

        {/* Action buttons */}
        <div style={{ display: "flex", alignItems: "center", gap: 8, marginLeft: "auto" }}>
          <button style={{ background: "#10b981", color: "#fff", border: "none", borderRadius: 6, padding: "6px 12px", fontSize: 12, fontWeight: 600, cursor: "pointer" }}>💳 Prepayment</button>
          <button style={{ background: "rgba(255,255,255,0.08)", color: "#e2e8f0", border: "1px solid rgba(255,255,255,0.12)", borderRadius: 6, padding: "6px 12px", fontSize: 12, cursor: "pointer" }}>📄 Invoices</button>
          <button style={{ background: "#F36B21", color: "#fff", border: "none", borderRadius: 6, padding: "6px 12px", fontSize: 12, fontWeight: 600, cursor: "pointer" }}>🧾 Generate</button>
          <button style={{ background: "rgba(255,255,255,0.05)", color: "#94a3b8", border: "1px solid rgba(255,255,255,0.08)", borderRadius: 6, padding: "6px 12px", fontSize: 12, cursor: "pointer" }}>← Back</button>
        </div>
      </div>

      {/* 5-pill KPI strip */}
      <div style={{ display: "flex", gap: 0, background: "#fff", borderBottom: "1px solid #e2e8f0" }}>
        {[
          { label: "Bookings", value: stats.bookings.toString(), icon: "📋", accent: "#0B1F3B" },
          { label: "Revenue", value: `$${stats.revenue.toLocaleString()}`, icon: "💰", accent: "#0B1F3B" },
          { label: "Credit", value: `$${stats.creditBalance}`, icon: "🏦", accent: "#10b981" },
          { label: "Debits", value: `$${stats.debits}`, icon: "⚠️", accent: "#ef4444" },
          { label: "Prior Bal.", value: `$${stats.prevBalance}`, icon: "📊", accent: "#f59e0b" },
        ].map((k, i) => (
          <div key={k.label} style={{ flex: 1, padding: "12px 20px", borderRight: i < 4 ? "1px solid #f1f5f9" : "none", display: "flex", alignItems: "center", gap: 12 }}>
            <div style={{ fontSize: 20 }}>{k.icon}</div>
            <div>
              <div style={{ fontSize: 10, color: "#94a3b8", textTransform: "uppercase", letterSpacing: 0.6 }}>{k.label}</div>
              <div style={{ fontSize: 18, fontWeight: 800, color: k.accent, lineHeight: 1.2 }}>{k.value}</div>
            </div>
          </div>
        ))}
      </div>

      {/* Net due alert bar */}
      <div style={{ background: netDue > 0 ? "#fef2f2" : "#f0fdf4", borderBottom: `3px solid ${netDue > 0 ? "#fca5a5" : "#86efac"}`, padding: "10px 24px", display: "flex", alignItems: "center", gap: 32 }}>
        <div style={{ fontWeight: 700, fontSize: 13, color: "#1e293b" }}>🧮 NET AMOUNT DUE</div>
        <div style={{ display: "flex", gap: 20, fontSize: 12, color: "#64748b", flex: 1 }}>
          <span>Invoice: <strong style={{ color: "#1e293b" }}>${stats.revenue.toLocaleString()}</strong></span>
          <span style={{ color: "#94a3b8" }}>+</span>
          <span>Prior: <strong style={{ color: "#f59e0b" }}>+${stats.prevBalance}</strong></span>
          <span style={{ color: "#94a3b8" }}>−</span>
          <span>Credits: <strong style={{ color: "#10b981" }}>-${stats.creditBalance}</strong></span>
        </div>
        <div style={{ textAlign: "right" }}>
          <div style={{ fontSize: 24, fontWeight: 900, color: netDue > 0 ? "#ef4444" : "#10b981", lineHeight: 1 }}>${netDue.toFixed(2)}</div>
          <div style={{ fontSize: 10, color: "#94a3b8" }}>{netDue > 0 ? "AMOUNT OWED" : "CREDIT BALANCE"}</div>
        </div>
      </div>

      {/* Main bookings table — full width, takes all space */}
      <div style={{ padding: "20px 24px" }}>
        <div style={{ background: "#fff", borderRadius: 12, boxShadow: "0 1px 3px rgba(0,0,0,0.06)", overflow: "hidden" }}>
          <div style={{ padding: "14px 20px", display: "flex", alignItems: "center", justifyContent: "space-between", borderBottom: "1px solid #f1f5f9" }}>
            <div style={{ fontWeight: 700, fontSize: 14, color: "#0B1F3B" }}>Bookings — {period}</div>
            <div style={{ display: "flex", gap: 8 }}>
              <input placeholder="Search bookings..." style={{ border: "1px solid #e2e8f0", borderRadius: 8, padding: "5px 12px", fontSize: 12, color: "#334155", width: 180 }} />
              <select style={{ border: "1px solid #e2e8f0", borderRadius: 8, padding: "5px 10px", fontSize: 12, color: "#334155" }}>
                <option>All Statuses</option>
              </select>
            </div>
          </div>
          <table style={{ width: "100%", borderCollapse: "collapse", fontSize: 13 }}>
            <thead>
              <tr style={{ background: "#f8fafc" }}>
                {["Reference", "Lead Guest", "Service", "Accounting Date", "Amount", "Status", "Actions"].map(h => (
                  <th key={h} style={{ padding: "11px 18px", textAlign: "left", color: "#94a3b8", fontWeight: 600, fontSize: 11, textTransform: "uppercase", letterSpacing: 0.5, borderBottom: "1px solid #e2e8f0" }}>{h}</th>
                ))}
              </tr>
            </thead>
            <tbody>
              {bookings.map((b) => (
                <tr key={b.ref} style={{ borderBottom: "1px solid #f8fafc" }} onMouseEnter={e => (e.currentTarget.style.background = "#f8fafc")} onMouseLeave={e => (e.currentTarget.style.background = "")}>
                  <td style={{ padding: "14px 18px" }}>
                    <div style={{ fontWeight: 700, color: "#0B1F3B", fontSize: 13 }}>{b.ref}</div>
                  </td>
                  <td style={{ padding: "14px 18px", color: "#334155" }}>{b.guest}</td>
                  <td style={{ padding: "14px 18px" }}>
                    <span style={{ background: "#e0f2fe", color: "#0369a1", borderRadius: 6, padding: "3px 10px", fontSize: 11, fontWeight: 700 }}>{b.service}</span>
                  </td>
                  <td style={{ padding: "14px 18px", color: "#64748b", fontSize: 12 }}>{b.date}</td>
                  <td style={{ padding: "14px 18px", fontWeight: 700, color: "#0B1F3B" }}>${b.amount.toLocaleString()}</td>
                  <td style={{ padding: "14px 18px" }}>
                    <span style={{ background: b.status === "CONFIRMED" ? "#dcfce7" : b.status === "BOOKED" ? "#dbeafe" : "#fef3c7", color: b.status === "CONFIRMED" ? "#166534" : b.status === "BOOKED" ? "#1e40af" : "#92400e", borderRadius: 20, padding: "4px 12px", fontSize: 11, fontWeight: 600 }}>{b.status}</span>
                  </td>
                  <td style={{ padding: "14px 18px" }}>
                    <div style={{ display: "flex", gap: 6 }}>
                      <button style={{ background: "#f1f5f9", border: "1px solid #e2e8f0", borderRadius: 6, padding: "4px 10px", fontSize: 12, cursor: "pointer" }}>✏️ Edit</button>
                      <button style={{ background: "#fff7ed", border: "1px solid #fed7aa", borderRadius: 6, padding: "4px 10px", fontSize: 12, cursor: "pointer", color: "#c2410c" }}>✕</button>
                    </div>
                  </td>
                </tr>
              ))}
            </tbody>
            <tfoot>
              <tr style={{ background: "#0B1F3B" }}>
                <td colSpan={4} style={{ padding: "13px 18px", fontWeight: 700, color: "#e2e8f0" }}>Period Total</td>
                <td style={{ padding: "13px 18px", fontWeight: 800, color: "#F36B21", fontSize: 16 }}>${bookings.reduce((s, b) => s + b.amount, 0).toLocaleString()}</td>
                <td colSpan={2} />
              </tr>
            </tfoot>
          </table>
        </div>
      </div>
    </div>
  );
}
