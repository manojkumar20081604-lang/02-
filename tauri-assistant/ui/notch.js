/* ============================================================
   Notch window controller — connects to the same backend
   StateManager event stream as the desktop surface.
   Click-through when collapsed.
   ============================================================ */

const { invoke, listen, WebviewWindow } = window.__TAURI__.core;

const STATE_EVENT = "assistant-state-changed";

const els = {
  notch: document.getElementById("notch"),
  avatarWrap: document.getElementById("avatar-wrap"),
  stateLabel: document.getElementById("state-label"),
  btnExpand: document.getElementById("btn-expand"),
  btnCollapse: document.getElementById("btn-collapse"),
  collapseHandle: document.getElementById("collapse-handle"),
};

let currentState = "idle";
let collapsed = false;

function setState(state) {
  currentState = state;
  if (els.stateLabel) els.stateLabel.textContent =
    state.charAt(0).toUpperCase() + state.slice(1);
  if (els.avatarWrap) {
    els.avatarWrap.className = "avatar-glow";
    if (state) els.avatarWrap.classList.add(`state-${state}`);
  }
}

function toggleCollapse(force) {
  const next = force !== undefined ? force : !collapsed;
  collapsed = next;
  if (els.notch) {
    if (collapsed) {
      els.notch.classList.add("collapsed");
    } else {
      els.notch.classList.remove("collapsed");
    }
  }
  // Click-through: ignore cursor events when collapsed so the notch
  // passes input to windows behind it.
  if (WebviewWindow) {
    const win = WebviewWindow.getByLabel("notch");
    if (win) {
      win.setIgnoreCursorEvents(collapsed);
    }
  }
}

async function init() {
  // Listen to backend transitions (same bus as desktop).
  await listen(STATE_EVENT, (event) => {
    const payload = event.payload || {};
    const { to } = payload;
    if (to) setState(to);
  });

  // Initial state fetch.
  try {
    const state = await invoke("get_assistant_state");
    setState(state);
  } catch (_) {}

  // Click-through initial state.
  toggleCollapse(collapsed);

  // Controls.
  if (els.btnCollapse) {
    els.btnCollapse.addEventListener("click", () => toggleCollapse(true));
  }
  if (els.btnExpand) {
    els.btnExpand.addEventListener("click", () => toggleCollapse(false));
  }

  // Drag handle double-click toggles collapse.
  if (els.collapseHandle) {
    els.collapseHandle.addEventListener("dblclick", () => toggleCollapse());
  }
}

init();
