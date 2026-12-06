/* ============================================================
   Notch Window Controller — Dexter-inspired Bento Control Deck
   Wires frontend to Rust backend via Tauri commands + events:
   - get_assistant_state / set_assistant_state
   - get_ollama_status, get_docker_status, get_github_summary
   - request_assistant_action (safe auto-execute, risky = confirm)
   - assistant-state-changed event (state machine bus)
   - system-metrics-updated event (1s telemetry)
   - action-confirmation-required event (risky action guardrail)
   ============================================================ */

const { invoke, listen, WebviewWindow } = window.__TAURI__.core;

const STATE_EVENT = "assistant-state-changed";
const METRICS_EVENT = "system-metrics-updated";
const CONFIRM_EVENT = "action-confirmation-required";

const STATE_LABELS = {
  idle: "IDLE",
  listening: "LISTENING",
  thinking: "THINKING",
  speaking: "SPEAKING",
  working: "WORKING",
  interrupted: "INTERRUPTED",
};

const POLL_INTERVAL_MS = 3000;

let currentState = "idle";
let pollTimers = {};

// ── DOM refs ──
const els = {
  notch: document.getElementById("notch"),
  statusPill: document.getElementById("status-pill"),
  statusText: document.getElementById("status-text"),
  avatarWrap: document.getElementById("avatar-wrap"),
  btnEdit: document.getElementById("btn-edit"),
  btnMute: document.getElementById("btn-mute"),
  btnHud: document.getElementById("btn-hud"),
  btnMode: document.getElementById("btn-mode"),
  confirmCard: document.getElementById("confirm-card"),
  confirmMessage: document.getElementById("confirm-message"),
  confirmAction: document.getElementById("confirm-action"),
  btnConfirmDeny: document.getElementById("btn-confirm-deny"),
  btnConfirmApprove: document.getElementById("btn-confirm-approve"),

  // Service tiles
  badgeOllama: document.getElementById("badge-ollama"),
  valOllama: document.getElementById("val-ollama"),
  subOllama: document.getElementById("sub-ollama"),
  btnOllamaRefresh: document.getElementById("btn-ollama-refresh"),

  badgeDocker: document.getElementById("badge-docker"),
  valDocker: document.getElementById("val-docker"),
  subDocker: document.getElementById("sub-docker"),

  badgeSteam: document.getElementById("badge-steam"),
  valSteam: document.getElementById("val-steam"),
  subSteam: document.getElementById("sub-steam"),
  btnSteamToggle: document.getElementById("btn-steam-toggle"),

  badgeGithub: document.getElementById("badge-github"),
  valGithub: document.getElementById("val-github"),
  subGithub: document.getElementById("sub-github"),

  badgeGpu: document.getElementById("badge-gpu"),
  valGpu: document.getElementById("val-gpu"),
  subGpu: document.getElementById("sub-gpu"),

  badgeCpu: document.getElementById("badge-cpu"),
  valCpu: document.getElementById("val-cpu"),
  subCpu: document.getElementById("sub-cpu"),

  badgeNet: document.getElementById("badge-net"),
  valPing: document.getElementById("val-ping"),
  subNet: document.getElementById("sub-net"),

  badgeCompanion: document.getElementById("badge-companion"),
  valCompanion: document.getElementById("val-companion"),
  subCompanion: document.getElementById("sub-companion"),
  btnCompanionFocus: document.getElementById("btn-companion-focus"),

  badgeDev: document.getElementById("badge-dev"),
  valDev: document.getElementById("val-dev"),
  subDev: document.getElementById("sub-dev"),
  btnDevTerminal: document.getElementById("btn-dev-terminal"),
  btnDevEditor: document.getElementById("btn-dev-editor"),
};

// ── State pill / avatar glow ──
function setState(state) {
  currentState = state;
  const label = STATE_LABELS[state] || state;
  if (els.statusText) els.statusText.textContent = label;
  if (els.statusPill) {
    els.statusPill.dataset.state = state;
  }
  if (els.avatarWrap) {
    els.avatarWrap.className = "avatar-wrap";
    if (state) els.avatarWrap.classList.add(`state-${state}`);
  }
}

// ── Confirmation card (risky action guardrail) ──
function showConfirm(action, reason) {
  if (!els.confirmCard || !els.confirmMessage || !els.confirmAction) return;
  els.confirmMessage.textContent = `Perform `;
  if (els.confirmAction) els.confirmAction.textContent = action;
  els.confirmCard.classList.remove("hidden");
}

function hideConfirm() {
  if (els.confirmCard) els.confirmCard.classList.add("hidden");
}

function resolveConfirm(approved) {
  hideConfirm();
  // Emit back to backend? Tauri doesn't have a direct "confirm response" command
  // in this version; the backend just waits. We log the decision.
  console.log(`[notch] confirmation ${approved ? "approved" : "denied"}`);
}

// ── Service polling helpers ──
async function pollOllama() {
  try {
    const status = await invoke("get_ollama_status");
    if (els.badgeOllama) els.badgeOllama.textContent = status.status.toUpperCase();
    if (els.valOllama) els.valOllama.textContent = status.models.length
      ? status.models.join(", ")
      : "none";
    if (els.subOllama) els.subOllama.textContent = status.error || "online";
  } catch (e) {
    console.error("[notch] ollama poll failed:", e);
  }
}

async function pollDocker() {
  try {
    const status = await invoke("get_docker_status");
    if (els.badgeDocker) els.badgeDocker.textContent = status.status.toUpperCase();
    if (els.valDocker) els.valDocker.textContent = status.container_count;
    if (els.subDocker) els.subDocker.textContent = status.error || "online";
  } catch (e) {
    console.error("[notch] docker poll failed:", e);
  }
}

async function pollGithub() {
  try {
    const status = await invoke("get_github_summary");
    if (els.badgeGithub) els.badgeGithub.textContent = status.status.toUpperCase();
    if (els.valGithub) els.valGithub.textContent = status.current_branch || "—";
    if (els.subGithub) {
      const parts = [];
      if (status.is_dirty !== undefined) parts.push(status.is_dirty ? "dirty" : "clean");
      if (status.recent_commit_count !== undefined) parts.push(`${status.recent_commit_count} commits`);
      els.subGithub.textContent = parts.join(" · ") || "checking…";
    }
  } catch (e) {
    console.error("[notch] github poll failed:", e);
  }
}

function startPolls() {
  stopPolls();
  pollOllama();
  pollDocker();
  pollGithub();
  pollTimers.ollama = setInterval(pollOllama, POLL_INTERVAL_MS);
  pollTimers.docker = setInterval(pollDocker, POLL_INTERVAL_MS);
  pollTimers.github = setInterval(pollGithub, POLL_INTERVAL_MS);
}

function stopPolls() {
  Object.values(pollTimers).forEach((t) => clearInterval(t));
  pollTimers = {};
}

// ── Action commands ──
async function requestAction(action, reason = "notch") {
  try {
    const result = await invoke("request_assistant_action", { action, reason });
    if (result === "ConfirmationRequired") {
      // Backend emitted action-confirmation-required; UI shows card via listener
    } else if (result === "Executed") {
      console.log(`[notch] action executed: ${action}`);
    } else if (result === "Rejected") {
      console.log(`[notch] action rejected: ${action}`);
    }
  } catch (e) {
    console.error(`[notch] action failed: ${action}`, e);
  }
}

// ── Telemetry listener ──
function setupMetricsListener() {
  listen(METRICS_EVENT, (event) => {
    const p = event.payload || {};
    if (els.valGpu) els.valGpu.textContent = (p.gpu_utilization_percent ?? "—") + "%";
    if (els.subGpu)
      els.subGpu.textContent = `VRAM: ${p.vram_used_gb ?? "—"} / ${p.vram_total_gb ?? "—"} GB`;
    if (els.badgeGpu) els.badgeGpu.textContent = (p.gpu_utilization_percent ?? 0) > 70 ? "high" : "ok";

    if (els.valCpu) els.valCpu.textContent = (p.cpu_load_percent ?? "—") + "%";
    if (els.subCpu)
      els.subCpu.textContent = `RAM: ${p.ram_used_gb ?? "—"} / ${p.ram_total_gb ?? "—"} GB`;
    if (els.badgeCpu) els.badgeCpu.textContent = (p.cpu_load_percent ?? 0) > 80 ? "high" : "ok";

    if (els.valPing) els.valPing.textContent = (p.ping_ms ?? "—") + " ms";
    if (els.badgeNet) els.badgeNet.textContent = (p.ping_ms ?? 999) > 100 ? "slow" : "ok";
    if (els.subNet) els.subNet.textContent = `RX/TX: — KB/s`;
  });
}

// ── Init ──
async function init() {
  // Listen to backend state changes (same bus as desktop).
  await listen(STATE_EVENT, (event) => {
    const payload = event.payload || {};
    const { to } = payload;
    if (to) setState(to);
  });

  // Listen to telemetry.
  setupMetricsListener();

  // Listen to risky-action confirmations.
  await listen(CONFIRM_EVENT, (event) => {
    const p = event.payload || {};
    showConfirm(p.action || "unknown", p.reason || "");
  });

  // Initial state fetch.
  try {
    const state = await invoke("get_assistant_state");
    setState(state);
  } catch (_) {}

  // Start service polls.
  startPolls();

  // ── Button handlers ──
  if (els.btnEdit) {
    els.btnEdit.addEventListener("click", () => {
      requestAction("open_editor", "edit-layout");
    });
  }

  if (els.btnMute) {
    els.btnMute.addEventListener("click", () => {
      els.btnMute.classList.toggle("active");
      console.log("[notch] mute toggled:", els.btnMute.classList.contains("active"));
    });
  }

  if (els.btnHud) {
    els.btnHud.addEventListener("click", () => {
      els.btnHud.classList.toggle("active");
      console.log("[notch] HUD toggled:", els.btnHud.classList.contains("active"));
    });
  }

  if (els.btnMode) {
    els.btnMode.addEventListener("click", () => {
      els.btnMode.classList.toggle("active");
      const isChat = els.btnMode.classList.contains("active");
      els.btnMode.querySelector(".btn-label").textContent = isChat ? "Grid" : "Chat";
      console.log("[notch] mode:", isChat ? "chat" : "grid");
    });
  }

  if (els.btnOllamaRefresh) {
    els.btnOllamaRefresh.addEventListener("click", pollOllama);
  }

  if (els.btnSteamToggle) {
    els.btnSteamToggle.addEventListener("click", () => {
      requestAction("launch_steam", "gaming-focus");
    });
  }

  if (els.btnCompanionFocus) {
    els.btnCompanionFocus.addEventListener("click", () => {
      requestAction("query_status", "focus-mode");
    });
  }

  if (els.btnDevTerminal) {
    els.btnDevTerminal.addEventListener("click", () => {
      requestAction("open_terminal", "dev-launch");
    });
  }

  if (els.btnDevEditor) {
    els.btnDevEditor.addEventListener("click", () => {
      requestAction("open_editor", "dev-launch");
    });
  }

  // Confirmation card buttons.
  if (els.btnConfirmDeny) {
    els.btnConfirmDeny.addEventListener("click", () => resolveConfirm(false));
  }
  if (els.btnConfirmApprove) {
    els.btnConfirmApprove.addEventListener("click", () => resolveConfirm(true));
  }

  // Drag handle double-click toggles collapse (handled by desktop, stubbed here).
  const drag = document.querySelector(".drag-handle");
  if (drag) {
    drag.addEventListener("dblclick", () => {
      console.log("[notch] collapse toggle (dblclick)");
    });
  }
}

init();
