const { invoke } = window.__TAURI__.core;
const { listen } = window.__TAURI__.event;

const currentEl = document.querySelector("#current");
const eventsEl = document.querySelector("#events");
const emptyEl = document.querySelector("#empty");
const countEl = document.querySelector("#count");

let transitionCount = 0;

function renderState(state) {
  currentEl.textContent = state;
  currentEl.dataset.state = state;
}

function addEvent(event) {
  transitionCount += 1;
  countEl.textContent = String(transitionCount);
  emptyEl.hidden = true;

  const item = document.createElement("li");

  const route = document.createElement("span");
  route.className = "route";
  route.textContent = `${event.from} → ${event.to}`;

  const reason = document.createElement("span");
  reason.className = "reason";
  reason.textContent = event.reason;

  const time = document.createElement("time");
  const timestamp = new Date(event.atMs);
  time.dateTime = timestamp.toISOString();
  time.textContent = timestamp.toLocaleTimeString();

  item.append(route, reason, time);
  eventsEl.prepend(item);
}

async function requestState(state, reason = "ui-button") {
  try {
    // The event listener below owns rendering and logging, so a transition
    // initiated here is not recorded twice.
    await invoke("set_assistant_state", {
      nextState: state,
      reason,
    });
  } catch (error) {
    console.error("[assistant] transition rejected:", error);
    window.alert(String(error));
  }
}

const sleep = (ms) => new Promise((resolve) => window.setTimeout(resolve, ms));

async function runDemo(button) {
  if (button.disabled) return;

  button.disabled = true;
  const sequence = ["listening", "thinking", "speaking", "idle"];

  try {
    for (const state of sequence) {
      await requestState(state, "demo-sequence");
      await sleep(700);
    }
  } finally {
    button.disabled = false;
  }
}

let sawTransition = false;

// Register before the initial fetch so no transition is missed after mount.
await listen("assistant-state-changed", (event) => {
  sawTransition = true;
  renderState(event.payload.to);
  addEvent(event.payload);
});

// If an event beat the initial read, it is newer than the returned snapshot.
const initialState = await invoke("get_assistant_state");
if (!sawTransition) {
  renderState(initialState);
}

// Only expose the controls once the listener and initial state are ready.
document.querySelectorAll("button[data-state]").forEach((button) => {
  button.addEventListener("click", () => requestState(button.dataset.state));
});

document.querySelector("#demo").addEventListener("click", (event) => {
  runDemo(event.currentTarget);
});
