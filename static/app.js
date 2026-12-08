"use strict";

const state = {
  activeTab: "assigned",
  metrics: null,
  jobs: [],
  technicians: [],
  queue: [],
};

function escapeHtml(value) {
  if (value === null || value === undefined) return "";
  return String(value)
    .replace(/&/g, "&amp;")
    .replace(/</g, "&lt;")
    .replace(/>/g, "&gt;")
    .replace(/"/g, "&quot;")
    .replace(/'/g, "&#39;");
}

function formatSlot(startIso, endIso) {
  if (!startIso) return "—";
  const datePart = startIso.slice(0, 10);
  const startTime = startIso.slice(11, 16);
  const endTime = endIso ? endIso.slice(11, 16) : "";
  return endTime ? `${datePart} ${startTime}-${endTime}` : `${datePart} ${startTime}`;
}

function summarizeAvailability(availability) {
  if (!availability || availability.length === 0) return "No shifts configured";
  const groups = new Map();
  for (const w of availability) {
    const windowKey = `${w.start_time}-${w.end_time}`;
    if (!groups.has(windowKey)) groups.set(windowKey, []);
    groups.get(windowKey).push(w.day_name);
  }
  const parts = [];
  for (const [hours, days] of groups.entries()) {
    parts.push(`${days.join(", ")} (${hours})`);
  }
  return parts.join(" · ");
}

function outcomeBadge(outcome) {
  switch (outcome) {
    case "ASSIGNED":
      return '<span class="badge badge-success">ASSIGNED</span>';
    case "UNASSIGNED":
      return '<span class="badge badge-warning">UNASSIGNED</span>';
    case "REJECTED":
      return '<span class="badge badge-danger">REJECTED</span>';
    case "MERGED_DUPLICATE":
      return '<span class="badge badge-purple">MERGED_DUPLICATE</span>';
    default:
      return `<span class="badge badge-neutral">${escapeHtml(outcome)}</span>`;
  }
}

function showFeedback(message, type) {
  const banner = document.getElementById("feedback-banner");
  banner.textContent = message;
  banner.className = `feedback-banner ${type}`;
}

function clearFeedback() {
  const banner = document.getElementById("feedback-banner");
  banner.className = "feedback-banner hidden";
  banner.textContent = "";
}

async function fetchJson(url, options = {}) {
  const response = await fetch(url, options);
  const data = await response.json();
  if (!response.ok) {
    throw new Error(data.detail || data.reason || `Request failed (${response.status})`);
  }
  return data;
}

function renderHealth(health) {
  const badge = document.getElementById("health-badge");
  if (health.status === "ok") {
    badge.textContent = `API Healthy · ${health.active_technicians} Techs`;
    badge.className = "badge badge-success";
  } else {
    badge.textContent = "Database Degraded";
    badge.className = "badge badge-danger";
  }
}

function renderMetrics(metrics) {
  const rec = metrics.reconciliation;
  const jobs = metrics.jobs;
  const alerts = metrics.alerts;
  const pilot = metrics.pilot_metric;

  document.getElementById("kpi-total").textContent = rec.total_incoming_requests;
  document.getElementById("kpi-assigned").textContent = rec.assigned;
  document.getElementById(
    "kpi-assigned-sub"
  ).textContent = `Auto: ${jobs.auto_assigned_jobs} · Manual: ${jobs.manual_assigned_jobs}`;

  document.getElementById("kpi-unassigned").textContent = rec.unassigned;
  document.getElementById("kpi-unassigned-sub").textContent = `Open alerts: ${alerts.open_alerts}`;

  document.getElementById("kpi-rejected").textContent = rec.rejected;
  document.getElementById("kpi-duplicates").textContent = rec.merged_duplicates;

  const eq = `Total (${rec.total_incoming_requests}) = Assigned (${rec.assigned}) + Unassigned (${rec.unassigned}) + Rejected (${rec.rejected}) + Merged Duplicates (${rec.merged_duplicates})`;
  document.getElementById("reconcile-equation").textContent = eq;

  const recBadge = document.getElementById("reconcile-status");
  if (rec.is_reconciled) {
    recBadge.textContent = "RECONCILED";
    recBadge.className = "badge badge-success";
  } else {
    recBadge.textContent = "MISMATCH";
    recBadge.className = "badge badge-danger";
  }

  document.getElementById("pilot-count").textContent = pilot.measured_assignments;
  const avgTimeEl = document.getElementById("pilot-avg-time");
  if (pilot.avg_seconds_to_assignment === null || pilot.avg_seconds_to_assignment === undefined) {
    avgTimeEl.textContent = "No assignments yet";
  } else if (pilot.avg_seconds_to_assignment < 60) {
    avgTimeEl.textContent = `${pilot.avg_seconds_to_assignment} sec`;
  } else {
    avgTimeEl.textContent = `${pilot.avg_minutes_to_assignment} min`;
  }
}

function renderManagerQueue(queue) {
  const badge = document.getElementById("queue-count-badge");
  badge.textContent = `${queue.length} Open`;
  badge.className = queue.length > 0 ? "badge badge-warning" : "badge badge-success";

  const container = document.getElementById("manager-queue-container");
  if (queue.length === 0) {
    container.innerHTML =
      '<div class="empty-state">No open unassigned jobs in the manager exception queue.</div>';
    return;
  }

  container.innerHTML = queue
    .map((item) => {
      const optionsHtml = (item.candidate_diagnostics || [])
        .map((c) => {
          const distLabel = c.distance_km !== null ? `${c.distance_km.toFixed(2)} km` : "no ZIP";
          const conflictTag = c.has_time_overlap ? " [CONFLICT: busy slot]" : "";
          const noteTag =
            !c.has_time_overlap && c.exclusion_reason ? ` [${c.exclusion_reason}]` : "";
          const disabledAttr = c.has_time_overlap ? "disabled" : "";
          return `<option value="${c.technician_id}" ${disabledAttr}>#${c.technician_id} ${escapeHtml(
            c.technician_name
          )} (${escapeHtml(c.home_zip)} · ${distLabel} · workload ${c.active_workload})${escapeHtml(
            conflictTag || noteTag
          )}</option>`;
        })
        .join("");

      const cityLabel = item.customer_city ? ` (${escapeHtml(item.customer_city)})` : "";
      return `
        <article class="queue-card" data-job-id="${item.id}">
          <div class="queue-card-top">
            <div>
              <h3 class="queue-title">Job #${item.id} · ${escapeHtml(
        item.customer_name
      )} — ${escapeHtml(item.appliance_type)}</h3>
              <span class="mono">External ID: ${escapeHtml(item.external_request_id)}</span>
            </div>
            <span class="badge badge-warning">OPEN ALERT #${item.alert_id}</span>
          </div>
          <div class="queue-meta">
            <span><strong>Required Skill:</strong> <code>${escapeHtml(
              item.required_skill
            )}</code></span>
            <span><strong>Customer ZIP:</strong> ${escapeHtml(item.customer_zip)}${cityLabel}</span>
            <span><strong>Requested Window:</strong> ${escapeHtml(
              formatSlot(item.requested_start, item.requested_end)
            )} (${item.duration_minutes}m)</span>
          </div>
          <div class="queue-reason">
            <strong>Failure Reason:</strong> ${escapeHtml(item.alert_reason || item.decision_reason)}
          </div>
          <form class="assign-form" data-job-id="${item.id}">
            <select class="assign-select" name="technician_id" required>
              <option value="">Select technician for manual assignment...</option>
              ${optionsHtml}
            </select>
            <input
              type="text"
              class="assign-note"
              name="reason"
              placeholder="Optional manager override note (e.g., confirmed overtime)"
              maxlength="300"
            />
            <button type="submit" class="btn btn-primary">Assign Technician</button>
          </form>
        </article>
      `;
    })
    .join("");

  container.querySelectorAll(".assign-form").forEach((form) => {
    form.addEventListener("submit", handleManualAssign);
  });
}

function renderJobsAndEventsTable() {
  const thead = document.getElementById("jobs-thead");
  const tbody = document.getElementById("jobs-tbody");

  if (state.activeTab === "events") {
    thead.innerHTML = `
      <tr>
        <th>Event ID</th>
        <th>External ID</th>
        <th>Initial</th>
        <th>Final Outcome</th>
        <th>Job ID</th>
        <th>Received (UTC)</th>
        <th>Latency</th>
        <th>Reason</th>
      </tr>
    `;
    const events = state.metrics ? state.metrics.recent_events : [];
    if (events.length === 0) {
      tbody.innerHTML =
        '<tr><td colspan="8" class="empty-cell">No webhook events recorded yet.</td></tr>';
      return;
    }
    tbody.innerHTML = events
      .map(
        (ev) => `
      <tr>
        <td class="mono">#${ev.id}</td>
        <td class="mono">${escapeHtml(ev.external_request_id || "—")}</td>
        <td>${outcomeBadge(ev.initial_outcome)}</td>
        <td>${outcomeBadge(ev.final_outcome)}</td>
        <td class="mono">${ev.job_id ? `#${ev.job_id}` : "—"}</td>
        <td class="mono">${escapeHtml(ev.received_at)}</td>
        <td class="mono">${ev.processing_ms} ms</td>
        <td class="reason-cell">${escapeHtml(ev.outcome_reason)}</td>
      </tr>
    `
      )
      .join("");
    return;
  }

  const rows =
    state.activeTab === "assigned"
      ? state.jobs.filter((j) => j.status === "ASSIGNED")
      : state.jobs;

  thead.innerHTML = `
    <tr>
      <th>Job ID</th>
      <th>External ID</th>
      <th>Customer &amp; Appliance</th>
      <th>Skill / ZIP</th>
      <th>Appointment Slot</th>
      <th>Status</th>
      <th>Technician &amp; Distance</th>
      <th>Assignment / Decision Reason</th>
    </tr>
  `;

  if (rows.length === 0) {
    const label =
      state.activeTab === "assigned" ? "No assigned jobs yet." : "No jobs created yet.";
    tbody.innerHTML = `<tr><td colspan="8" class="empty-cell">${label}</td></tr>`;
    return;
  }

  tbody.innerHTML = rows
    .map((job) => {
      const techInfo = job.assigned_technician_id
        ? `#${job.assigned_technician_id} ${escapeHtml(job.assigned_technician_name)} (${escapeHtml(
            job.assignment_method || ""
          )})${
            job.distance_km !== null && job.distance_km !== undefined
              ? `<br><span class="muted-meta">${Number(job.distance_km).toFixed(2)} km mock</span>`
              : ""
          }`
        : '<span class="muted-meta">Unassigned</span>';

      return `
      <tr>
        <td class="mono">#${job.id}</td>
        <td class="mono">${escapeHtml(job.external_request_id)}</td>
        <td>
          <strong>${escapeHtml(job.customer_name)}</strong><br />
          <span class="muted-meta">${escapeHtml(job.appliance_type)}</span>
        </td>
        <td>
          <code>${escapeHtml(job.required_skill)}</code><br />
          <span class="muted-meta">${escapeHtml(job.customer_zip)}${
        job.customer_city ? ` · ${escapeHtml(job.customer_city)}` : ""
      }</span>
        </td>
        <td class="mono">${escapeHtml(
          formatSlot(job.requested_start, job.requested_end)
        )}<br /><span class="muted-meta">${job.duration_minutes} min</span></td>
        <td>${outcomeBadge(job.status)}</td>
        <td>${techInfo}</td>
        <td class="reason-cell">${escapeHtml(job.decision_reason)}</td>
      </tr>
    `;
    })
    .join("");
}

function renderTechnicians(technicians) {
  const grid = document.getElementById("technicians-grid");
  if (!technicians || technicians.length === 0) {
    grid.innerHTML = '<div class="empty-state">No technicians seeded.</div>';
    return;
  }

  grid.innerHTML = technicians
    .map((tech) => {
      const skillsHtml = tech.skills
        .map((s) => `<span class="skill-tag">${escapeHtml(s)}</span>`)
        .join("");

      const jobsHtml =
        tech.assigned_jobs.length === 0
          ? "<span>No assigned jobs</span>"
          : `<ul>${tech.assigned_jobs
              .map(
                (j) =>
                  `<li><span class="mono">#${j.id}</span> ${escapeHtml(
                    formatSlot(j.requested_start, j.requested_end)
                  )} · ${escapeHtml(j.customer_name)} (${escapeHtml(j.customer_zip)})</li>`
              )
              .join("")}</ul>`;

      return `
        <article class="tech-card">
          <div class="tech-card-head">
            <div>
              <h3 class="tech-name">#${tech.id} ${escapeHtml(tech.name)}</h3>
              <span class="tech-loc">ZIP ${escapeHtml(tech.home_zip)}${
        tech.home_city ? ` · ${escapeHtml(tech.home_city)}` : ""
      }</span>
            </div>
            <span class="badge ${tech.active_workload > 0 ? "badge-info" : "badge-neutral"}">
              Workload: ${tech.active_workload}
            </span>
          </div>
          <div class="skill-tags">${skillsHtml}</div>
          <div class="tech-schedule">
            <strong>Availability:</strong> ${escapeHtml(summarizeAvailability(tech.availability))}
          </div>
          <div class="tech-jobs">
            <strong>Booked Slots:</strong>
            ${jobsHtml}
          </div>
        </article>
      `;
    })
    .join("");
}

async function handleManualAssign(event) {
  event.preventDefault();
  clearFeedback();

  const form = event.currentTarget;
  const jobId = form.dataset.jobId;
  const select = form.querySelector('select[name="technician_id"]');
  const noteInput = form.querySelector('input[name="reason"]');
  const submitBtn = form.querySelector('button[type="submit"]');

  if (!select.value) {
    showFeedback("Please select a technician before submitting.", "error");
    return;
  }

  submitBtn.disabled = true;
  try {
    const result = await fetchJson(`/api/manager/jobs/${jobId}/assign`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        technician_id: Number(select.value),
        reason: noteInput.value.trim() || null,
      }),
    });
    showFeedback(
      `Job #${result.id} manually assigned to ${result.assigned_technician_name}.`,
      "success"
    );
    await loadDashboard();
  } catch (err) {
    showFeedback(`Manual assignment failed: ${err.message}`, "error");
  } finally {
    submitBtn.disabled = false;
  }
}

async function loadDashboard() {
  try {
    const [health, metrics, jobs, technicians, queue] = await Promise.all([
      fetchJson("/health"),
      fetchJson("/api/metrics"),
      fetchJson("/api/jobs"),
      fetchJson("/api/technicians"),
      fetchJson("/api/manager/queue"),
    ]);

    state.metrics = metrics;
    state.jobs = jobs;
    state.technicians = technicians;
    state.queue = queue;

    renderHealth(health);
    renderMetrics(metrics);
    renderManagerQueue(queue);
    renderJobsAndEventsTable();
    renderTechnicians(technicians);

    document.getElementById("last-updated").textContent = `Updated ${new Date().toLocaleTimeString()}`;
  } catch (err) {
    showFeedback(`Unable to refresh dashboard data: ${err.message}`, "error");
  }
}

document.addEventListener("DOMContentLoaded", () => {
  document.getElementById("refresh-btn").addEventListener("click", () => {
    clearFeedback();
    loadDashboard();
  });

  document.querySelectorAll(".tab-btn").forEach((btn) => {
    btn.addEventListener("click", () => {
      document.querySelectorAll(".tab-btn").forEach((b) => b.classList.remove("active"));
      btn.classList.add("active");
      state.activeTab = btn.dataset.tab;
      renderJobsAndEventsTable();
    });
  });

  loadDashboard();
});
