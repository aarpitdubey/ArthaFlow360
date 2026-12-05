const profileListEl = document.getElementById("profileList");
const profileDetailEl = document.getElementById("profileDetail");
const reportAreaEl = document.getElementById("reportArea");

let activeProfile = null;

const money = (n) =>
  "$" + Number(n).toLocaleString(undefined, { maximumFractionDigits: 0 });

function initials(name) {
  return name
    .split(" ")
    .map((p) => p[0])
    .join("")
    .slice(0, 2)
    .toUpperCase();
}

async function loadProfiles() {
  try {
    const res = await fetch("/profiles");
    if (!res.ok) throw new Error(`HTTP ${res.status}`);
    const profiles = await res.json();
    renderProfileList(profiles);
  } catch (err) {
    profileListEl.innerHTML = `<div class="error-box">Couldn't load profiles: ${err.message}. Is the FastAPI server running?</div>`;
  }
}

function renderProfileList(profiles) {
  profileListEl.innerHTML = "";
  profiles.forEach((p) => {
    const card = document.createElement("div");
    card.className = "profile-card";
    card.dataset.id = p.customer_id;
    card.innerHTML = `
      <div class="avatar">${initials(p.name)}</div>
      <div class="profile-card-meta">
        <strong>${p.name}</strong>
        <span>${p.customer_id}</span>
      </div>
    `;
    card.addEventListener("click", () => selectProfile(p.customer_id, card));
    profileListEl.appendChild(card);
  });
}

async function selectProfile(customerId, cardEl) {
  document
    .querySelectorAll(".profile-card")
    .forEach((c) => c.classList.remove("active"));
  cardEl.classList.add("active");

  reportAreaEl.innerHTML = `
    <div class="empty-state">
      <div class="empty-icon">📊</div>
      <p>Your AI advisor's report will appear here.</p>
    </div>`;

  profileDetailEl.innerHTML = `<div class="skeleton">Loading profile…</div>`;

  try {
    const res = await fetch(`/profiles/${customerId}`);
    if (!res.ok) throw new Error(`HTTP ${res.status}`);
    const profile = await res.json();
    activeProfile = profile;
    renderProfileDetail(profile);
  } catch (err) {
    profileDetailEl.innerHTML = `<div class="error-box">Couldn't load profile: ${err.message}</div>`;
  }
}

function renderProfileDetail(p) {
  const otherDebtRow = p.other_debt_type
    ? `
      <div class="stat-box">
        <div class="label">${p.other_debt_type.replace("_", " ")}</div>
        <div class="value">${money(p.other_debt_amount)} @ ${p.other_debt_apr}%</div>
      </div>`
    : "";

  profileDetailEl.innerHTML = `
    <div class="detail-header">
      <div class="avatar">${initials(p.name)}</div>
      <div>
        <h3>${p.name}</h3>
        <p>${p.customer_id} &middot; ${p.dependents} dependent${p.dependents === 1 ? "" : "s"}</p>
      </div>
    </div>

    <div class="stat-grid">
      <div class="stat-box">
        <div class="label">Monthly income</div>
        <div class="value">${money(p.monthly_income)}</div>
      </div>
      <div class="stat-box">
        <div class="label">Monthly debt payments</div>
        <div class="value">${money(p.monthly_debt_payments)}</div>
      </div>
      <div class="stat-box">
        <div class="label">Credit card debt</div>
        <div class="value">${money(p.credit_card_debt)} @ ${p.credit_card_apr}%</div>
      </div>
      <div class="stat-box">
        <div class="label">Current savings</div>
        <div class="value">${money(p.current_savings)}</div>
      </div>
      ${otherDebtRow}
    </div>

    ${p.notes ? `<div class="notes-box">📝 ${p.notes}</div>` : ""}

    <button id="adviseBtn" class="advise-btn">Get AI Advisor Report →</button>
  `;

  document.getElementById("adviseBtn").addEventListener("click", () => getAdvice(p.customer_id));
}

async function getAdvice(customerId) {
  const btn = document.getElementById("adviseBtn");
  btn.disabled = true;
  btn.textContent = "Consulting specialists…";

  reportAreaEl.innerHTML = `
    <div class="empty-state">
      <div class="spinner"></div>
      <p>Orchestrator is delegating to the risk, budget &amp; emergency-fund specialists…</p>
    </div>`;

  try {
    const res = await fetch(`/advise/${customerId}`, { method: "POST" });
    if (!res.ok) throw new Error(`HTTP ${res.status}`);
    const report = await res.json();
    renderReport(report);
  } catch (err) {
    reportAreaEl.innerHTML = `<div class="error-box">Advisor request failed: ${err.message}</div>`;
  } finally {
    btn.disabled = false;
    btn.textContent = "Get AI Advisor Report →";
  }
}

function renderReport(r) {
  const riskLevel = (r.risk.risk_level || "").toLowerCase();
  const badgeClass = ["low", "medium", "high"].includes(riskLevel) ? riskLevel : "medium";

  reportAreaEl.innerHTML = `
    <div class="report-summary">💡 ${r.summary}</div>

    <div class="report-cards">

      <div class="report-card">
        <h4>🛡️ Risk Assessment <span class="badge ${badgeClass}">${r.risk.risk_level}</span></h4>
        <div class="bar-label"><span>Risk score</span><span>${r.risk.risk_score}/100</span></div>
        <div class="bar-track"><div class="bar-fill risk" style="width:${r.risk.risk_score}%"></div></div>
        <div class="factor-tags">
          ${r.risk.risk_factors.map((f) => `<span class="factor-tag">${f}</span>`).join("")}
        </div>
      </div>

      <div class="report-card">
        <h4>💰 Budget Plan</h4>
        <div class="mini-grid">
          <div class="mini-stat">
            <div class="label">Monthly savings target</div>
            <div class="value">${money(r.budget.monthly_savings_target)}</div>
          </div>
          <div class="mini-stat">
            <div class="label">Recommended rate</div>
            <div class="value">${r.budget.recommended_savings_rate_pct}%</div>
          </div>
        </div>
        <div class="bar-track"><div class="bar-fill savings" style="width:${Math.min(r.budget.recommended_savings_rate_pct, 100)}%"></div></div>
        <ul class="rec-list">
          ${r.budget.top_recommendations.map((rec) => `<li>${rec}</li>`).join("")}
        </ul>
      </div>

      <div class="report-card">
        <h4>🧯 Emergency Fund Plan</h4>
        <div class="mini-grid">
          <div class="mini-stat">
            <div class="label">Target</div>
            <div class="value">${r.emergency_fund.target_months_of_expenses} months</div>
          </div>
          <div class="mini-stat">
            <div class="label">Target amount</div>
            <div class="value">${money(r.emergency_fund.target_amount)}</div>
          </div>
        </div>
        <div class="bar-label"><span>Current progress</span><span>${r.emergency_fund.current_progress_pct}%</span></div>
        <div class="bar-track"><div class="bar-fill progress" style="width:${Math.min(r.emergency_fund.current_progress_pct, 100)}%"></div></div>
      </div>

    </div>
  `;
}

loadProfiles();
