"use strict";

const form = document.querySelector("#incident-form");
const picker = document.querySelector("#workflow");
const sampleGroup = document.querySelector("#samples");
const evidence = document.querySelector("#evidence");
const analyze = document.querySelector("#analyze");
const clear = document.querySelector("#clear");
const error = document.querySelector("#error");
const count = document.querySelector("#evidence-count");
const result = document.querySelector("#result");
const status = document.querySelector("#result-status");
const setText = (id, value) => { document.getElementById(id).textContent = value; };
const drafts = new Map();
let workflows = {};
let workflowId = "";
let activeSample = "";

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

function refreshEvidence(sampleId = "") {
  activeSample = sampleId;
  count.textContent = `${evidence.value.length.toLocaleString()} / ${evidence.maxLength.toLocaleString()}`;
  clear.disabled = !evidence.value;
  sampleGroup.querySelectorAll("button").forEach((button) => {
    button.setAttribute("aria-pressed", String(button.dataset.sample === activeSample));
  });
  showError();
  showStatus("Ready to analyze", "Analyze the evidence to compare Laya with the rules baseline.");
}

function switchWorkflow(nextId) {
  if (workflowId) drafts.set(workflowId, { evidence: evidence.value, activeSample });
  const workflow = workflows[nextId];
  const firstSample = workflow.samples[0];
  const keepEditor = !workflowId && evidence.value !== "";
  const draft = drafts.get(nextId) ?? {
    evidence: keepEditor ? evidence.value : firstSample.evidence,
    activeSample: keepEditor ? "" : firstSample.id,
  };

  workflowId = nextId;
  picker.value = nextId;
  evidence.value = draft.evidence;
  evidence.placeholder = workflow.placeholder;
  setText("evidence-hint", workflow.hint);
  sampleGroup.replaceChildren(...workflow.samples.map((sample) => {
    const button = document.createElement("button");
    button.type = "button";
    button.dataset.sample = sample.id;
    button.textContent = sample.label;
    button.addEventListener("click", () => {
      evidence.value = sample.evidence;
      refreshEvidence(sample.id);
    });
    return button;
  }));
  refreshEvidence(draft.activeSample);
}

function setBusy(busy) {
  analyze.disabled = busy;
  picker.disabled = busy;
  clear.disabled = busy || !evidence.value;
  evidence.readOnly = busy;
  sampleGroup.querySelectorAll("button").forEach((button) => {
    button.disabled = busy;
  });
  setText("analyze-label", busy ? "Analyzing locally…" : "Analyze incident");
}

function showResult(data) {
  const labels = workflows[workflowId].titles;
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

async function initializeWorkflows() {
  try {
    const response = await fetch("/api/workflows");
    if (!response.ok) throw new Error("Workflows could not be loaded.");
    const data = await response.json();
    workflows = data.workflows;
    picker.replaceChildren(...Object.entries(workflows).map(([id, workflow]) => new Option(workflow.name, id)));
    evidence.maxLength = data.maxEvidence;
    switchWorkflow(picker.value);
    setBusy(false);
  } catch {
    picker.replaceChildren(new Option("Workflows unavailable"));
    showError("Reload the page to reconnect to the local workspace.");
  }
}

picker.addEventListener("change", () => switchWorkflow(picker.value));
evidence.addEventListener("input", () => refreshEvidence());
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
      body: JSON.stringify({ evidence: snapshot, workflow: workflowId }),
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

initializeWorkflows();
