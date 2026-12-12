const byId = (id) => document.getElementById(id);
const escapeHTML = (value) => String(value ?? "—").replace(/[&<>"']/g, (char) => ({
  "&": "&amp;",
  "<": "&lt;",
  ">": "&gt;",
  '"': "&quot;",
  "'": "&#39;",
}[char]));

let toastTimer;

function showToast(message, isError = false) {
  const toast = byId("toast");
  toast.textContent = message;
  toast.classList.toggle("is-error", isError);
  toast.classList.add("is-visible");
  window.clearTimeout(toastTimer);
  toastTimer = window.setTimeout(() => toast.classList.remove("is-visible"), 3600);
}

function formatDate(value) {
  if (!value) return "Not set";
  const parsed = new Date(`${value}T12:00:00`);
  if (Number.isNaN(parsed.getTime())) return escapeHTML(value);
  return new Intl.DateTimeFormat(undefined, { month: "short", day: "numeric", year: "numeric" }).format(parsed);
}

function formatTimestamp(value) {
  if (!value) return "Time unavailable";
  const parsed = new Date(value);
  if (Number.isNaN(parsed.getTime())) return escapeHTML(value);
  return new Intl.DateTimeFormat(undefined, { month: "short", day: "numeric", hour: "numeric", minute: "2-digit" }).format(parsed);
}

function humanize(value) {
  return String(value ?? "unknown").replaceAll("_", " ").replace(/\b\w/g, (letter) => letter.toUpperCase());
}

function statusClass(value) {
  if (value === "due") return "status-due";
  if (value === "upcoming" || value === "future_dated") return "status-upcoming";
  if (value === "completed") return "status-completed";
  return "status-invalid";
}

function initials(name) {
  return String(name ?? "?").split(/\s+/).filter(Boolean).slice(0, 2).map((part) => part[0]).join("").toUpperCase() || "?";
}

function renderLeads(data) {
  const body = byId("lead-table-body");
  byId("lead-section-count").textContent = `${data.leads.length} ${data.leads.length === 1 ? "lead" : "leads"}`;
  byId("nav-lead-count").textContent = String(data.summary.total_leads);
  byId("due-count").textContent = String(data.due_reminders.length);

  if (!data.leads.length) {
    body.innerHTML = '<tr><td colspan="3"><div class="empty-state">No leads are available in the mock connector.</div></td></tr>';
  } else {
    body.innerHTML = data.leads.map((lead) => `
      <tr>
        <td class="customer-cell"><span class="customer-name">${escapeHTML(lead.name || "Unnamed lead")}</span><span class="customer-id">${escapeHTML(lead.customer_id || "No customer ID")}</span></td>
        <td class="date-cell">${formatDate(lead.follow_up_date)}</td>
        <td><span class="status-pill ${statusClass(lead.state)}">${escapeHTML(humanize(lead.state))}</span></td>
      </tr>`).join("");
  }

  const dueList = byId("due-list");
  if (!data.due_reminders.length) {
    dueList.innerHTML = '<div class="empty-state">No pending follow-ups are due. The queue is clear.</div>';
    return;
  }
  dueList.innerHTML = data.due_reminders.map((lead) => `
    <div class="due-item">
      <span class="due-avatar" aria-hidden="true">${escapeHTML(initials(lead.name))}</span>
      <span class="due-person"><strong>${escapeHTML(lead.name)}</strong><span>${escapeHTML(lead.customer_id)}</span></span>
      <span class="due-date">${formatDate(lead.follow_up_date)}</span>
    </div>`).join("");
}

function renderDrafts(drafts) {
  byId("draft-section-count").textContent = `${drafts.length} ${drafts.length === 1 ? "draft" : "drafts"}`;
  byId("nav-draft-count").textContent = String(drafts.filter((draft) => draft.status === "pending_approval").length);
  const container = byId("draft-list");
  if (!drafts.length) {
    container.innerHTML = '<div class="empty-loading">No reminder drafts yet. Due leads will appear here after automation runs.</div>';
    return;
  }
  container.innerHTML = drafts.map((draft) => {
    const state = draft.status || "pending_approval";
    const stateClass = state === "approved" ? "is-approved" : state === "rejected" ? "is-rejected" : "";
    const actions = state === "pending_approval"
      ? `<button class="decision-button approve" type="button" data-decision="approve" data-draft-id="${escapeHTML(draft.draft_id)}" aria-label="Approve draft for ${escapeHTML(draft.name)}"><svg viewBox="0 0 16 16" aria-hidden="true"><path d="m3 8 3.2 3.2L13 4.5"/></svg>Approve</button><button class="decision-button reject" type="button" data-decision="reject" data-draft-id="${escapeHTML(draft.draft_id)}" aria-label="Reject draft for ${escapeHTML(draft.name)}"><svg viewBox="0 0 16 16" aria-hidden="true"><path d="m4 4 8 8M12 4l-8 8"/></svg>Reject</button>`
      : `<span class="draft-state ${stateClass}">${escapeHTML(humanize(state))}</span>`;
    return `
      <article class="draft-card">
        <div class="draft-customer"><strong>${escapeHTML(draft.name)}</strong><span>${escapeHTML(draft.customer_id)} · due ${formatDate(draft.follow_up_date)}</span></div>
        <div class="draft-message">${escapeHTML(draft.message)}</div>
        <div class="draft-actions">${actions}</div>
      </article>`;
  }).join("");
}

function renderActivity(data) {
  const logs = [...data.logs].reverse();
  byId("log-count").textContent = `${logs.length} ${logs.length === 1 ? "entry" : "entries"}`;
  byId("last-activity").textContent = data.last_activity ? `Last event ${formatTimestamp(data.last_activity)}` : "No activity yet";
  const activity = byId("activity-list");
  if (!logs.length) {
    activity.innerHTML = '<div class="empty-state">No execution events have been recorded.</div>';
  } else {
    activity.innerHTML = logs.slice(0, 8).map((entry) => {
      const result = String(entry.result ?? "unknown");
      const markerClass = result === "failed" ? "is-failed" : result === "rejected" ? "is-rejected" : result === "skipped" ? "is-skipped" : "";
      return `
        <div class="activity-row">
          <span class="activity-marker ${markerClass}"></span>
          <span class="activity-copy"><strong>${escapeHTML(humanize(entry.action))} · ${escapeHTML(humanize(result))}</strong><span>${escapeHTML(entry.event_id)}${entry.detail ? ` · ${escapeHTML(entry.detail)}` : ""}</span></span>
          <span class="activity-meta">${entry.attempt ? `Try ${escapeHTML(entry.attempt)} · ` : ""}${formatTimestamp(entry.timestamp)}</span>
        </div>`;
    }).join("");
  }

  const diagnostics = byId("diagnostic-list");
  const items = [
    ...data.validation_errors.map((lead) => ({ kind: "validation", lead })),
    ...data.retry_events.map((entry) => ({ kind: "retry", entry })),
  ];
  byId("diagnostic-count").textContent = `${items.length} ${items.length === 1 ? "item" : "items"}`;
  if (!items.length) {
    diagnostics.innerHTML = '<div class="empty-state">No validation errors or retry events.</div>';
    return;
  }
  diagnostics.innerHTML = items.map((item) => item.kind === "validation"
    ? `<div class="diagnostic-item"><span class="diagnostic-symbol">!</span><span class="diagnostic-copy"><strong>Lead validation issue</strong><span>${escapeHTML(item.lead.customer_id || item.lead.name || "Unidentified lead")} · ${escapeHTML(item.lead.validation_errors.join(", "))}</span></span></div>`
    : `<div class="diagnostic-item"><span class="diagnostic-symbol is-retry">↻</span><span class="diagnostic-copy"><strong>Retry / failure · ${escapeHTML(humanize(item.entry.result))}</strong><span>${escapeHTML(item.entry.event_id)} · attempt ${escapeHTML(item.entry.attempt || 1)}${item.entry.detail ? ` · ${escapeHTML(item.entry.detail)}` : ""}</span></span></div>`
  ).join("");
}

function renderDashboard(data) {
  byId("metric-total-leads").textContent = String(data.summary.total_leads);
  byId("metric-due").textContent = String(data.summary.due_followups);
  byId("metric-approvals").textContent = String(data.summary.pending_approvals);
  byId("metric-drafts").textContent = String(data.summary.generated_drafts);
  byId("today-label").textContent = new Intl.DateTimeFormat(undefined, { weekday: "short", month: "short", day: "numeric", year: "numeric" }).format(new Date());
  const status = byId("system-status");
  status.classList.toggle("is-error", data.automation_status !== "operational");
  status.querySelector("span").textContent = data.automation_status === "operational" ? "Automation ready" : "Attention needed";
  byId("lead-panel-note").textContent = `Follow-up decisions calculated for ${formatDate(data.generated_at)}.`;
  renderLeads(data);
  renderDrafts(data.drafts);
  renderActivity(data);
}

async function loadDashboard() {
  const refresh = byId("refresh-button");
  refresh.classList.add("is-loading");
  try {
    const response = await fetch("/dashboard-data", { headers: { Accept: "application/json" } });
    const data = await response.json();
    if (!response.ok) throw new Error(data.detail || "Dashboard data could not be loaded.");
    renderDashboard(data);
  } catch (error) {
    const status = byId("system-status");
    status.classList.add("is-error");
    status.querySelector("span").textContent = "Connection issue";
    byId("notice-bar").textContent = error.message || "Dashboard data could not be loaded.";
    byId("notice-bar").hidden = false;
    showToast("Could not load dashboard data. Check the API and refresh.", true);
  } finally {
    refresh.classList.remove("is-loading");
  }
}

async function postJSON(path) {
  const response = await fetch(path, { method: "POST", headers: { Accept: "application/json" } });
  const body = await response.json();
  if (!response.ok) throw new Error(body.detail || "The request could not be completed.");
  return body;
}

byId("refresh-button").addEventListener("click", loadDashboard);
byId("trigger-button").addEventListener("click", async (event) => {
  const button = event.currentTarget;
  button.disabled = true;
  button.querySelector("span").textContent = "Running automation…";
  try {
    const result = await postJSON("/trigger");
    const processed = result.results.filter((item) => item.outcome === "processed").length;
    const skipped = result.results.filter((item) => item.outcome === "skipped").length;
    const rejected = result.results.filter((item) => item.outcome === "rejected").length;
    await loadDashboard();
    showToast(`Run complete: ${processed} draft${processed === 1 ? "" : "s"} created, ${skipped} skipped, ${rejected} rejected.`);
  } catch (error) {
    showToast(error.message || "Automation could not be triggered.", true);
  } finally {
    button.disabled = false;
    button.querySelector("span").textContent = "Trigger automation";
  }
});

byId("draft-list").addEventListener("click", async (event) => {
  const button = event.target.closest("button[data-decision]");
  if (!button) return;
  const decision = button.dataset.decision;
  const draftId = button.dataset.draftId;
  button.disabled = true;
  try {
    await postJSON(`/drafts/${encodeURIComponent(draftId)}/${decision}`);
    await loadDashboard();
    showToast(`Draft ${decision === "approve" ? "approved" : "rejected"}. No message was sent.`);
  } catch (error) {
    button.disabled = false;
    showToast(error.message || "The draft decision could not be saved.", true);
  }
});

document.querySelectorAll("[data-nav-link]").forEach((link) => {
  link.addEventListener("click", () => {
    document.querySelectorAll("[data-nav-link]").forEach((item) => item.classList.remove("is-active"));
    link.classList.add("is-active");
  });
});

loadDashboard();