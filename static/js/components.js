/**
 * Reusable UI formatters, badges, drawers, toasts, and state placeholders.
 */

export function escapeHtml(str) {
  return String(str ?? "")
    .replace(/&/g, "&amp;")
    .replace(/</g, "&lt;")
    .replace(/>/g, "&gt;")
    .replace(/"/g, "&quot;");
}

export function formatTimeShort(iso) {
  if (!iso) return "--:--:--";
  const d = new Date(iso);
  if (Number.isNaN(d.getTime())) return String(iso);
  return d.toLocaleTimeString([], { hour12: false, hour: "2-digit", minute: "2-digit", second: "2-digit" });
}

export function formatDateTime(iso) {
  if (!iso) return "N/A";
  const d = new Date(iso);
  if (Number.isNaN(d.getTime())) return String(iso);
  return d.toLocaleString([], {
    year: "numeric",
    month: "short",
    day: "2-digit",
    hour: "2-digit",
    minute: "2-digit",
    second: "2-digit",
    hour12: false,
  });
}

export function severityBadge(level) {
  const norm = String(level || "Low").toLowerCase();
  const cls =
    norm === "critical"
      ? "badge-critical"
      : norm === "high"
      ? "badge-high"
      : norm === "medium"
      ? "badge-medium"
      : "badge-ok";
  return `<span class="badge ${cls}">${escapeHtml(level || "Low")}</span>`;
}

export function sourceBadge(source) {
  if (source === "simulated") {
    return `<span class="badge badge-source-sim">SIMULATED</span>`;
  }
  if (source === "live_os") {
    return `<span class="badge badge-source-live">LIVE HOST</span>`;
  }
  return `<span class="badge badge-source-demo">DEMO CLUSTER</span>`;
}

export function loadingState(label = "Loading telemetry...") {
  return `
    <div class="state-box" role="status">
      <h3 class="mono">${escapeHtml(label)}</h3>
      <p>Synchronizing telemetry buffer and ML inference state.</p>
    </div>
  `;
}

export function errorState(message, retryId = "retryViewBtn") {
  return `
    <div class="state-box" role="alert" style="border-color: var(--status-crit-border);">
      <h3 style="color: var(--status-crit);">Unable to load workspace data</h3>
      <p>${escapeHtml(message)}</p>
      <button class="btn btn-primary" id="${retryId}" type="button">Retry Request</button>
    </div>
  `;
}

export function emptyState(title, detail) {
  return `
    <div class="state-box">
      <h3>${escapeHtml(title)}</h3>
      <p>${escapeHtml(detail)}</p>
    </div>
  `;
}

export function showToast(message, isError = false) {
  const host = document.getElementById("toastHost");
  if (!host) return;
  const el = document.createElement("div");
  el.className = "toast-banner";
  if (isError) {
    el.style.borderLeftColor = "var(--status-crit)";
  }
  el.textContent = message;
  host.innerHTML = "";
  host.appendChild(el);
  setTimeout(() => {
    if (el.parentNode) el.remove();
  }, 3600);
}

export function openDrawer({ eyebrow, title, html }) {
  const backdrop = document.getElementById("drawerBackdrop");
  const drawer = document.getElementById("detailDrawer");
  document.getElementById("drawerEyebrow").textContent = eyebrow || "INSPECTION";
  document.getElementById("drawerTitle").textContent = title || "Details";
  document.getElementById("drawerBody").innerHTML = html;
  backdrop.classList.add("open");
  drawer.classList.add("open");
  drawer.setAttribute("aria-hidden", "false");
}

export function closeDrawer() {
  const backdrop = document.getElementById("drawerBackdrop");
  const drawer = document.getElementById("detailDrawer");
  backdrop.classList.remove("open");
  drawer.classList.remove("open");
  drawer.setAttribute("aria-hidden", "true");
}
