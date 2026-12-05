/* ============================================================
   State Manager — bridges Tauri backend (AssistantState +
   Tokio broadcast bus via Tauri events) to both UI surfaces.
   ============================================================ */

const { invoke, listen } = window.__TAURI__.core;

const STATE_EVENT = "assistant-state-changed";

export class StateManager {
  constructor() {
    this.state = "idle";
    this.listeners = new Set();
    this.transitionLog = [];
    this.initialized = false;
  }

  async init() {
    // Register listener BEFORE the initial fetch so no transition is missed.
    await listen(STATE_EVENT, (event) => {
      const payload = event.payload || {};
      const { from, to, reason, atMs } = payload;
      this.transitionLog.push({ from, to, reason, atMs });
      this.state = to || this.state;
      this.notifyListeners();
    });

    try {
      this.state = await invoke("get_assistant_state");
    } catch (err) {
      console.warn("[state-manager] get_assistant_state failed:", err);
    }

    this.initialized = true;
    this.notifyListeners();
  }

  getState() {
    return this.state;
  }

  async transition(nextState, reason = "ui") {
    try {
      return await invoke("set_assistant_state", { nextState, reason });
    } catch (err) {
      console.error("[state-manager] transition rejected:", err);
      throw err;
    }
  }

  onStateChange(callback) {
    this.listeners.add(callback);
    // Immediate callback with current state.
    try { callback(this.state, [...this.transitionLog]); } catch (_) {}
    return () => this.listeners.delete(callback);
  }

  notifyListeners() {
    const snapshot = { state: this.state, log: [...this.transitionLog] };
    for (const cb of this.listeners) {
      try { cb(snapshot.state, snapshot.log); } catch (err) {
        console.error("[state-manager] listener error:", err);
      }
    }
  }

  getLog() {
    return [...this.transitionLog].reverse();
  }
}

export const stateManager = new StateManager();
