export default function LayoutB() {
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
    <div style={{ fontFamily: "'Segoe UI', sans-serif", background: "#f0f2f5", minHeight: "100vh" }}>
      {/* Header */}
      <div style={{ background: "#0B1F3B", padding: "12px 24px", display: "flex", alignItems: "center", justifyContent: "space-between" }}>
        <div style={{ display: "flex", alignItems: "center", gap: 12 }}>
          <div style={{ background: "#F36B21", borderRadius: 8, width: 36, height: 36, display: "flex", alignItems: "center", justifyContent: "center", fontSize: 18 }}>🏢</div>
          <div>
            <div style={{ color: "#fff", fontWeight: 700, fontSize: 16 }}>{agency.name}</div>
            <div style={{ color: "#94a3b8", fontSize: 11 }}>{agency.company}</div>
          </div>
        </div>
        <button style={{ background: "rgba(255,255,255,0.1)", color: "#e2e8f0", border: "1px solid rgba(255,255,255,0.15)", borderRadius: 8, padding: "6px 14px", fontSize: 13, cursor: "pointer" }}>← Back to Dashboard</button>
      </div>

      {/* Two-column body */}
      <div style={{ display: "grid", gridTemplateColumns: "1fr 360px", gap: 0, minHeight: "calc(100vh - 60px)" }}>

        {/* LEFT — Operations */}
        <div style={{ padding: "20px 20px 20px 24px", display: "flex", flexDirection: "column", gap: 16 }}>
          {/* Period + Add buttons */}
          <div style={{ background: "#fff", borderRadius: 12, padding: "16px 20px", boxShadow: "0 1px 3px rgba(0,0,0,0.07)" }}>
            <div style={{ display: "flex", alignItems: "center", gap: 12, marginBottom: 14 }}>
              <div style={{ flex: 1 }}>
                <label style={{ fontSize: 11, color: "#94a3b8", textTransform: "uppercase", letterSpacing: 0.6, fontWeight: 600 }}>Billing Period</label>
                <select style={{ display: "block", width: "100%", marginTop: 4, background: "#f8fafc", border: "1px solid #e2e8f0", borderRadius: 8, padding: "8px 12px", fontSize: 14, color: "#1e293b" }}>
                  <option>{period}</option>
                </select>
              </div>
            </div>
            <div style={{ display: "flex", gap: 8, flexWrap: "wrap" }}>
              <span style={{ fontSize: 12, color: "#94a3b8", alignSelf: "center" }}>Add:</span>
              {["✈ Flight", "🏨 Hotel", "🚗 Transport", "📋 Visa", "🛡 Insurance"].map(s => (
                <button key={s} style={{ background: "#f1f5f9", border: "1px solid #e2e8f0", borderRadius: 8, padding: "5px 11px", fontSize: 12, cursor: "pointer" }}>{s}</button>
              ))}
            </div>
          </div>

          {/* Bookings table — takes remaining space */}
          <div style={{ background: "#fff", borderRadius: 12, boxShadow: "0 1px 3px rgba(0,0,0,0.07)", flex: 1, overflow: "hidden" }}>
            <div style={{ background: "#0B1F3B", padding: "14px 20px", display: "flex", alignItems: "center", justifyContent: "space-between" }}>
              <span style={{ color: "#fff", fontWeight: 600, fontSize: 14 }}>📋 Bookings for {period}</span>
              <span style={{ background: "#F36B21", color: "#fff", borderRadius: 20, padding: "2px 10px", fontSize: 12, fontWeight: 600 }}>{bookings.length}</span>
            </div>
            <table style={{ width: "100%", borderCollapse: "collapse", fontSize: 13 }}>
              <thead>
                <tr style={{ background: "#f8fafc" }}>
                  {["Reference", "Guest", "Service", "Date", "Amount", "Status", ""].map(h => (
                    <th key={h} style={{ padding: "10px 16px", textAlign: "left", color: "#64748b", fontWeight: 600, fontSize: 11, textTransform: "uppercase", borderBottom: "1px solid #e2e8f0" }}>{h}</th>
                  ))}
                </tr>
              </thead>
              <tbody>
                {bookings.map((b) => (
                  <tr key={b.ref} style={{ borderBottom: "1px solid #f1f5f9" }}>
                    <td style={{ padding: "13px 16px", fontWeight: 700, color: "#0B1F3B" }}>{b.ref}</td>
                    <td style={{ padding: "13px 16px", color: "#334155" }}>{b.guest}</td>
                    <td style={{ padding: "13px 16px" }}><span style={{ background: "#e2e8f0", borderRadius: 6, padding: "2px 8px", fontSize: 11, fontWeight: 600 }}>{b.service}</span></td>
                    <td style={{ padding: "13px 16px", color: "#64748b" }}>{b.date}</td>
                    <td style={{ padding: "13px 16px", fontWeight: 600 }}>${b.amount.toLocaleString()}</td>
                    <td style={{ padding: "13px 16px" }}>
                      <span style={{ background: b.status === "CONFIRMED" ? "#dcfce7" : b.status === "BOOKED" ? "#dbeafe" : "#fef3c7", color: b.status === "CONFIRMED" ? "#166534" : b.status === "BOOKED" ? "#1e40af" : "#92400e", borderRadius: 20, padding: "3px 10px", fontSize: 11, fontWeight: 600 }}>{b.status}</span>
                    </td>
                    <td style={{ padding: "13px 16px" }}>
                      <button style={{ background: "none", border: "1px solid #e2e8f0", borderRadius: 6, padding: "3px 8px", fontSize: 12, cursor: "pointer" }}>✏️</button>
                    </td>
                  </tr>
                ))}
              </tbody>
              <tfoot>
                <tr style={{ background: "#f8fafc", borderTop: "2px solid #e2e8f0" }}>
                  <td colSpan={4} style={{ padding: "12px 16px", fontWeight: 700 }}>Period Total</td>
                  <td style={{ padding: "12px 16px", fontWeight: 800, color: "#0B1F3B", fontSize: 15 }}>${bookings.reduce((s, b) => s + b.amount, 0).toLocaleString()}</td>
                  <td colSpan={2} />
                </tr>
              </tfoot>
            </table>
          </div>
        </div>

        {/* RIGHT — Financial panel */}
        <div style={{ background: "#1e293b", padding: "20px 18px", display: "flex", flexDirection: "column", gap: 14 }}>
          <div style={{ color: "#94a3b8", fontSize: 11, textTransform: "uppercase", letterSpacing: 1, fontWeight: 700 }}>Financial Overview</div>

          {/* KPI stack */}
          {[
            { label: "Total Revenue", value: `$${stats.revenue.toLocaleString()}`, sub: "This period", color: "#fff", bg: "rgba(255,255,255,0.07)" },
            { label: "Credit Balance", value: `$${stats.creditBalance}`, sub: "Available prepayments", color: "#34d399", bg: "rgba(52,211,153,0.1)" },
            { label: "Outstanding Debits", value: `$${stats.debits}`, sub: "Unpaid charges", color: "#f87171", bg: "rgba(248,113,113,0.1)" },
            { label: "Prior Balance", value: `$${stats.prevBalance}`, sub: "Carried forward", color: "#fbbf24", bg: "rgba(251,191,36,0.1)" },
          ].map(k => (
            <div key={k.label} style={{ background: k.bg, borderRadius: 10, padding: "14px 16px", border: `1px solid rgba(255,255,255,0.06)` }}>
              <div style={{ fontSize: 11, color: "#94a3b8", marginBottom: 2 }}>{k.label}</div>
              <div style={{ fontSize: 22, fontWeight: 800, color: k.color, marginBottom: 2 }}>{k.value}</div>
              <div style={{ fontSize: 11, color: "#64748b" }}>{k.sub}</div>
            </div>
          ))}

          {/* Net due */}
          <div style={{ background: netDue > 0 ? "rgba(239,68,68,0.15)" : "rgba(52,211,153,0.15)", borderRadius: 10, padding: "16px", border: `1px solid ${netDue > 0 ? "rgba(239,68,68,0.3)" : "rgba(52,211,153,0.3)"}` }}>
            <div style={{ fontSize: 11, color: "#94a3b8", marginBottom: 4 }}>🧮 NET AMOUNT DUE</div>
            <div style={{ fontSize: 30, fontWeight: 900, color: netDue > 0 ? "#f87171" : "#34d399" }}>${netDue.toFixed(2)}</div>
            <div style={{ fontSize: 11, color: "#64748b", marginTop: 4 }}>Invoice + Prior − Credits</div>
          </div>

          {/* Action buttons */}
          <div style={{ display: "flex", flexDirection: "column", gap: 8, marginTop: 4 }}>
            <button style={{ background: "#10b981", color: "#fff", border: "none", borderRadius: 9, padding: "10px", fontSize: 13, fontWeight: 600, cursor: "pointer" }}>💳 Record Prepayment</button>
            <button style={{ background: "rgba(255,255,255,0.08)", color: "#e2e8f0", border: "1px solid rgba(255,255,255,0.12)", borderRadius: 9, padding: "10px", fontSize: 13, fontWeight: 600, cursor: "pointer" }}>📄 View Invoices</button>
            <button style={{ background: "#F36B21", color: "#fff", border: "none", borderRadius: 9, padding: "10px", fontSize: 13, fontWeight: 600, cursor: "pointer" }}>🧾 Generate Invoice</button>
          </div>

          {/* Period status */}
          <div style={{ marginTop: "auto", background: "rgba(255,255,255,0.05)", borderRadius: 10, padding: "12px 14px", display: "flex", alignItems: "center", justifyContent: "space-between" }}>
            <div>
              <div style={{ fontSize: 11, color: "#64748b" }}>Period Status</div>
              <div style={{ color: "#fbbf24", fontWeight: 700, fontSize: 14 }}>● OPEN</div>
            </div>
            <button style={{ background: "#0B1F3B", color: "#94a3b8", border: "1px solid rgba(255,255,255,0.1)", borderRadius: 8, padding: "6px 12px", fontSize: 12, cursor: "pointer" }}>🔒 Close Period</button>
          </div>
        </div>
      </div>
    </div>
  );
}
