/* ============================================================
   HUD Cards — interactive per-state cards for the desktop
   surface. Clicking a card requests that transition from the
   Rust backend via StateManager.
   ============================================================ */

export const STATE_CONFIGS = {
  idle: { label: "Idle", action: "Rest", icon: "◉", color: "#88c999" },
  listening: { label: "Listening", action: "Listen", icon: "◐", color: "#ff9da7" },
  thinking: { label: "Thinking", action: "Think", icon: "◑", color: "#ffb86b" },
  speaking: { label: "Speaking", action: "Speak", icon: "◒", color: "#b39ddb" },
  working: { label: "Working", action: "Work", icon: "◓", color: "#90caf9" },
  interrupted: { label: "Interrupted", action: "Barge In", icon: "⚡", color: "#ff6b6b" },
};

export function createHUDCard(state, config = {}) {
  const merged = { ...STATE_CONFIGS[state], ...config };
  const card = document.createElement("div");
  card.className = `hud-card hud-${state}`;
  card.dataset.state = state;

  const icon = document.createElement("div");
  icon.className = "hud-icon";
  icon.textContent = merged.icon;

  const label = document.createElement("div");
  label.className = "hud-label";
  label.textContent = merged.label;

  const trigger = document.createElement("button");
  trigger.className = "hud-trigger";
  trigger.textContent = merged.action;
  trigger.addEventListener("click", async () => {
    trigger.disabled = true;
    try {
      await stateManager.transition(state, "hud-card");
    } finally {
      trigger.disabled = false;
    }
  });

  card.appendChild(icon);
  card.appendChild(label);
  card.appendChild(trigger);
  return card;
}

export function buildHUDGrid(containerId, states) {
  const container = document.getElementById(containerId);
  if (!container) return;
  container.innerHTML = "";
  for (const state of states) {
    container.appendChild(createHUDCard(state));
  }
}
