export default function LayoutA() {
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
    <div style={{ fontFamily: "'Segoe UI', sans-serif", background: "#f4f6f9", minHeight: "100vh", padding: "0" }}>
      {/* Top command bar */}
      <div style={{ background: "#0B1F3B", padding: "14px 28px", display: "flex", alignItems: "center", justifyContent: "space-between", gap: 16 }}>
        <div>
          <div style={{ color: "#fff", fontWeight: 700, fontSize: 18 }}>🏢 {agency.name}</div>
          <div style={{ color: "#94a3b8", fontSize: 12 }}>{agency.company}</div>
        </div>
        <div style={{ display: "flex", alignItems: "center", gap: 10 }}>
          <select style={{ background: "#1e3a5f", color: "#e2e8f0", border: "1px solid #334155", borderRadius: 8, padding: "6px 12px", fontSize: 13 }}>
            <option>{period}</option>
          </select>
          <button style={{ background: "#F36B21", color: "#fff", border: "none", borderRadius: 8, padding: "7px 16px", fontSize: 13, fontWeight: 600, cursor: "pointer" }}>← Dashboard</button>
        </div>
      </div>

      <div style={{ padding: "24px 28px", maxWidth: 1200, margin: "0 auto" }}>
        {/* Action ribbon */}
        <div style={{ background: "#fff", borderRadius: 12, padding: "14px 20px", marginBottom: 20, display: "flex", alignItems: "center", gap: 10, boxShadow: "0 1px 4px rgba(0,0,0,0.06)", flexWrap: "wrap" }}>
          <span style={{ color: "#64748b", fontSize: 13, fontWeight: 600, marginRight: 4 }}>Add Service:</span>
          {["✈ Flight", "🏨 Hotel", "🚗 Transport", "📋 Visa", "🛡 Insurance"].map(s => (
            <button key={s} style={{ background: "#f1f5f9", border: "1px solid #e2e8f0", borderRadius: 8, padding: "5px 12px", fontSize: 12, cursor: "pointer", color: "#1e293b" }}>{s}</button>
          ))}
          <div style={{ marginLeft: "auto", display: "flex", gap: 8 }}>
            <button style={{ background: "#10b981", color: "#fff", border: "none", borderRadius: 8, padding: "7px 14px", fontSize: 13, fontWeight: 600, cursor: "pointer" }}>💳 Prepayment</button>
            <button style={{ background: "#0ea5e9", color: "#fff", border: "none", borderRadius: 8, padding: "7px 14px", fontSize: 13, fontWeight: 600, cursor: "pointer" }}>📄 Invoices</button>
            <button style={{ background: "#F36B21", color: "#fff", border: "none", borderRadius: 8, padding: "7px 14px", fontSize: 13, fontWeight: 600, cursor: "pointer" }}>🧾 Generate Invoice</button>
          </div>
        </div>

        {/* KPI row — 5 cards */}
        <div style={{ display: "grid", gridTemplateColumns: "repeat(5, 1fr)", gap: 14, marginBottom: 20 }}>
          {[
            { label: "Bookings", value: stats.bookings, color: "#0B1F3B", icon: "📋" },
            { label: "Revenue", value: `$${stats.revenue.toFixed(2)}`, color: "#0B1F3B", icon: "💰" },
            { label: "Credit Balance", value: `$${stats.creditBalance.toFixed(2)}`, color: "#10b981", icon: "🏦" },
            { label: "Outstanding", value: `$${stats.debits.toFixed(2)}`, color: "#ef4444", icon: "⚠️" },
            { label: "Prior Balance", value: `$${stats.prevBalance.toFixed(2)}`, color: "#f59e0b", icon: "📊" },
          ].map(k => (
            <div key={k.label} style={{ background: "#fff", borderRadius: 12, padding: "16px", boxShadow: "0 1px 4px rgba(0,0,0,0.06)", textAlign: "center" }}>
              <div style={{ fontSize: 22, marginBottom: 4 }}>{k.icon}</div>
              <div style={{ fontSize: 11, color: "#94a3b8", textTransform: "uppercase", letterSpacing: 0.5, marginBottom: 4 }}>{k.label}</div>
              <div style={{ fontSize: 20, fontWeight: 700, color: k.color }}>{k.value}</div>
            </div>
          ))}
        </div>

        {/* Net due banner */}
        <div style={{ background: netDue > 0 ? "#fef2f2" : "#f0fdf4", border: `2px solid ${netDue > 0 ? "#fca5a5" : "#86efac"}`, borderRadius: 12, padding: "16px 24px", marginBottom: 20, display: "flex", alignItems: "center", justifyContent: "space-between" }}>
          <div>
            <div style={{ fontWeight: 700, fontSize: 15, color: "#1e293b", marginBottom: 6 }}>🧮 Net Amount Due</div>
            <div style={{ display: "flex", gap: 24, fontSize: 13 }}>
              <span style={{ color: "#64748b" }}>Invoice <strong style={{ color: "#1e293b" }}>${stats.revenue}</strong></span>
              <span style={{ color: "#64748b" }}>+ Prior <strong style={{ color: "#f59e0b" }}>+${stats.prevBalance}</strong></span>
              <span style={{ color: "#64748b" }}>− Credits <strong style={{ color: "#10b981" }}>-${stats.creditBalance}</strong></span>
            </div>
          </div>
          <div style={{ textAlign: "right" }}>
            <div style={{ fontSize: 11, color: "#94a3b8", marginBottom: 2 }}>Net Due</div>
            <div style={{ fontSize: 28, fontWeight: 800, color: netDue > 0 ? "#ef4444" : "#10b981" }}>${netDue.toFixed(2)}</div>
          </div>
        </div>

        {/* Bookings table */}
        <div style={{ background: "#fff", borderRadius: 12, boxShadow: "0 1px 4px rgba(0,0,0,0.06)", overflow: "hidden" }}>
          <div style={{ background: "#0B1F3B", padding: "14px 20px" }}>
            <div style={{ color: "#fff", fontWeight: 600, fontSize: 14 }}>📋 Bookings — {period}</div>
          </div>
          <table style={{ width: "100%", borderCollapse: "collapse", fontSize: 13 }}>
            <thead>
              <tr style={{ background: "#f8fafc" }}>
                {["Reference", "Lead Guest", "Service", "Date", "Amount", "Status", "Actions"].map(h => (
                  <th key={h} style={{ padding: "10px 16px", textAlign: "left", color: "#64748b", fontWeight: 600, fontSize: 11, textTransform: "uppercase", letterSpacing: 0.5, borderBottom: "1px solid #e2e8f0" }}>{h}</th>
                ))}
              </tr>
            </thead>
            <tbody>
              {bookings.map((b, i) => (
                <tr key={b.ref} style={{ borderBottom: "1px solid #f1f5f9", background: i % 2 === 0 ? "#fff" : "#fafafa" }}>
                  <td style={{ padding: "12px 16px", fontWeight: 600, color: "#0B1F3B" }}>{b.ref}</td>
                  <td style={{ padding: "12px 16px", color: "#334155" }}>{b.guest}</td>
                  <td style={{ padding: "12px 16px" }}><span style={{ background: "#e2e8f0", borderRadius: 6, padding: "2px 8px", fontSize: 11, fontWeight: 600 }}>{b.service}</span></td>
                  <td style={{ padding: "12px 16px", color: "#64748b" }}>{b.date}</td>
                  <td style={{ padding: "12px 16px", fontWeight: 600, color: "#0B1F3B" }}>${b.amount.toLocaleString()}</td>
                  <td style={{ padding: "12px 16px" }}>
                    <span style={{ background: b.status === "CONFIRMED" ? "#dcfce7" : b.status === "BOOKED" ? "#dbeafe" : "#fef3c7", color: b.status === "CONFIRMED" ? "#166534" : b.status === "BOOKED" ? "#1e40af" : "#92400e", borderRadius: 6, padding: "3px 10px", fontSize: 11, fontWeight: 600 }}>{b.status}</span>
                  </td>
                  <td style={{ padding: "12px 16px" }}>
                    <button style={{ background: "#f1f5f9", border: "none", borderRadius: 6, padding: "4px 10px", fontSize: 12, cursor: "pointer", marginRight: 4 }}>✏️</button>
                    <button style={{ background: "#fef3c7", border: "none", borderRadius: 6, padding: "4px 10px", fontSize: 12, cursor: "pointer" }}>✕</button>
                  </td>
                </tr>
              ))}
              <tr style={{ background: "#f8fafc", borderTop: "2px solid #e2e8f0" }}>
                <td colSpan={4} style={{ padding: "12px 16px", fontWeight: 700, color: "#1e293b" }}>Total</td>
                <td style={{ padding: "12px 16px", fontWeight: 700, color: "#0B1F3B" }}>${bookings.reduce((s, b) => s + b.amount, 0).toLocaleString()}</td>
                <td colSpan={2} />
              </tr>
            </tbody>
          </table>
        </div>
      </div>
    </div>
  );
}
