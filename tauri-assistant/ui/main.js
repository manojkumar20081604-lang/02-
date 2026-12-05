/* ============================================================
   Main window controller — desktop surface.
   Initialises StateManager, renders the avatar with state
   glow, builds HUD cards, and logs transitions.
   ============================================================ */

import { stateManager } from "./state-manager.js";
import { buildHUDGrid, STATE_CONFIGS } from "./hud-cards.js";

const STATES = ["idle", "listening", "thinking", "speaking", "working", "interrupted"];

const els = {
  status: document.getElementById("main-status"),
  avatarWrap: document.querySelector(".avatar-glow") || null,
  eventList: document.getElementById("event-list"),
  btnNotch: document.getElementById("btn-notch-open"),
  btnNotify: document.getElementById("btn-notify"),
};

function setStatus(text) {
  if (els.status) els.status.textContent = text;
}

function setAvatarGlow(state) {
  if (!els.avatarWrap) return;
  els.avatarWrap.className = "avatar-glow";
  if (state) els.avatarWrap.classList.add(`state-${state}`);
}

function renderLog(log) {
  if (!els.eventList) return;
  els.eventList.innerHTML = "";
  for (const entry of log) {
    const li = document.createElement("li");
    const route = document.createElement("span");
    route.className = "route";
    route.textContent = `${entry.from ?? "—"} → ${entry.to ?? "—"}`;
    const reason = document.createElement("span");
    reason.className = "reason";
    reason.textContent = entry.reason ?? "";
    const time = document.createElement("time");
    time.className = "time";
    const ts = entry.atMs ? new Date(entry.atMs) : new Date();
    time.dateTime = ts.toISOString();
    time.textContent = ts.toLocaleTimeString();
    li.append(route, reason, time);
    els.eventList.prepend(li);
  }
}

async function openNotch() {
  try {
    const { WebviewWindow } = window.__TAURI__.core;
    // Notch window is declared in tauri.conf.json; open it by label.
    const notch = WebviewWindow.getByLabel("notch");
    if (notch) {
      await notch.show();
      await notch.setFocus();
    } else {
      console.warn("[main] notch window label not found");
    }
  } catch (err) {
    console.error("[main] could not open notch:", err);
  }
}

async function sendNotify() {
  try {
    await stateManager.transition("listening", "notify-button");
  } catch (_) {}
}

async function init() {
  await stateManager.init();

  setStatus(stateManager.getState());
  setAvatarGlow(stateManager.getState());
  renderLog(stateManager.getLog());

  // React to every backend transition.
  stateManager.onStateChange((state, log) => {
    setStatus(state);
    setAvatarGlow(state);
    renderLog(log);
  });

  // Build HUD cards for all assistant states.
  buildHUDGrid("hud-grid", STATES);

  // Window controls.
  if (els.btnNotch) els.btnNotch.addEventListener("click", openNotch);
  if (els.btnNotify) els.btnNotify.addEventListener("click", sendNotify);
}

init();
