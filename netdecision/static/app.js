"use strict";

const labels = {
  physical_link: "Check the physical link",
  bgp_session: "Check the BGP session",
  route_policy: "Check route policy",
  review: "Request engineer review",
};

const form = document.querySelector("#incident-form");
const evidence = document.querySelector("#evidence");
const analyze = document.querySelector("#analyze");
const clear = document.querySelector("#clear");
const error = document.querySelector("#error");
const count = document.querySelector("#evidence-count");
const result = document.querySelector("#result");
const status = document.querySelector("#result-status");
const sampleButtons = [...document.querySelectorAll("[data-sample]")];
const setText = (id, value) => { document.getElementById(id).textContent = value; };
let samples = {};

function showError(message = "") {
  error.hidden = !message;
  error.textContent = message;
  evidence.setAttribute("aria-invalid", String(Boolean(message)));
}

function showStatus(title, detail) {
  result.hidden = true;
  status.hidden = false;
  setText("status-title", title);
  setText("status-detail", detail);
}

function refreshEvidence(activeSample = "") {
  count.textContent = `${evidence.value.length.toLocaleString()} / ${evidence.maxLength.toLocaleString()}`;
  clear.disabled = !evidence.value;
  sampleButtons.forEach((button) => {
    button.setAttribute("aria-pressed", String(button.dataset.sample === activeSample));
  });
  showError();
  showStatus("Ready to analyze", "Analyze the evidence to compare Laya with the rules baseline.");
}

function loadSample(id) {
  evidence.value = samples[id];
  refreshEvidence(id);
}

function setBusy(busy) {
  analyze.disabled = busy;
  clear.disabled = busy || !evidence.value;
  evidence.readOnly = busy;
  sampleButtons.forEach((button) => {
    button.disabled = busy || !samples[button.dataset.sample];
  });
  setText("analyze-label", busy ? "Analyzing locally…" : "Analyze incident");
}

function showResult(data) {
  status.hidden = true;
  result.hidden = false;
  document.querySelector("#recommendation").classList.toggle("review", data.recommendation === "review");
  setText("runbook-title", labels[data.recommendation]);
  setText("runbook", data.runbook);
  setText("model-choice", labels[data.laya]);
  setText("rules-choice", labels[data.rules]);
  setText("agreement", data.laya === data.rules
    ? "Both methods selected the same next step."
    : "The methods disagreed, so NetDecision recommends engineer review.");

  const list = document.querySelector("#score-list");
  list.replaceChildren();
  for (const [id, score] of Object.entries(data.scores)) {
    const label = document.createElement("dt");
    const value = document.createElement("dd");
    label.textContent = labels[id];
    value.textContent = score.toFixed(3);
    list.append(label, value);
  }
  if (window.matchMedia("(max-width: 700px)").matches) {
    document.querySelector(".result-panel").scrollIntoView({ block: "start" });
  }
}

async function initializeSamples() {
  try {
    const response = await fetch("/api/examples");
    if (!response.ok) throw new Error("Sample evidence could not be loaded.");
    const data = await response.json();
    samples = data.samples;
    evidence.maxLength = data.maxEvidence;
    if (!evidence.value) loadSample("timer-expiry");
    setBusy(analyze.disabled);
  } catch {
    showError("Sample evidence is unavailable. You can paste your own observations.");
  }
}

evidence.addEventListener("input", () => refreshEvidence());
sampleButtons.forEach((button) => {
  button.addEventListener("click", () => loadSample(button.dataset.sample));
});
clear.addEventListener("click", () => {
  evidence.value = "";
  refreshEvidence();
  evidence.focus();
});

form.addEventListener("submit", async (event) => {
  event.preventDefault();
  if (analyze.disabled) return;
  const snapshot = evidence.value.trim();
  if (!snapshot) {
    showError("Enter some evidence or choose a sample.");
    evidence.focus();
    return;
  }
  showError();
  setBusy(true);
  showStatus("Analyzing incident…", "Laya and the Python rules are reading the same evidence.");
  try {
    const response = await fetch("/api/triage", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ evidence: snapshot }),
    });
    const data = await response.json();
    if (!response.ok) {
      showError(data.error);
      showStatus("Analysis unavailable", "Review the evidence and try again.");
      return;
    }
    showResult(data);
  } catch {
    showError("Could not reach the local workspace. Check that NetDecision is running.");
    showStatus("Analysis unavailable", "Your evidence is still in the editor.");
  } finally {
    setBusy(false);
  }
});

initializeSamples();
