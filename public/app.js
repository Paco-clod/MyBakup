import { texts } from "./texts.js";

const messages = document.querySelector("#messages");
const results = document.querySelector("#results");
const emergencyBanner = document.querySelector("#emergency");
const expandedBanner = document.querySelector("#expanded");
const form = document.querySelector("#chat");
const input = document.querySelector("#message");
const sendButton = form.querySelector("button");

let currentRequest = {};
let busy = false;

document.querySelector("#chat-heading").textContent = texts.chatHeading;
document.querySelector("#results-heading").textContent = texts.resultsHeading;
document.querySelector("#initial-message").textContent = texts.initialMessage;
document.querySelector(".send-button").textContent = texts.send;
document.querySelector("#disclaimer").textContent = texts.disclaimer;
input.placeholder = texts.placeholder;

function addMessage(text, type) {
  const message = document.createElement("p");
  message.className = `message ${type}`;
  message.textContent = text;
  messages.appendChild(message);
  messages.scrollTop = messages.scrollHeight;
}

function setBusy(isBusy, label) {
  busy = isBusy;
  sendButton.disabled = isBusy;
  input.disabled = isBusy;
  if (isBusy) {
    results.className = "results-state";
    results.innerHTML = `<span class="loading">${label}</span>`;
  }
}

async function readJson(response) {
  if (!response.ok) {
    throw new Error(`HTTP ${response.status}`);
  }
  return response.json();
}

async function postJson(url, body) {
  const controller = new AbortController();
  const timeout = window.setTimeout(() => controller.abort(), 15000);
  try {
    const response = await fetch(url, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(body),
      signal: controller.signal,
    });
    return await readJson(response);
  } finally {
    window.clearTimeout(timeout);
  }
}

function escapeHtml(value) {
  const element = document.createElement("span");
  element.textContent = String(value ?? "");
  return element.innerHTML;
}

function renderEmergency(numbers) {
  emergencyBanner.hidden = false;
  emergencyBanner.innerHTML = `
    <strong>${texts.emergencyTitle}</strong>
    ${texts.emergencyInstruction}
    ${numbers.length ? `<br><strong>Numéros : ${numbers.map(escapeHtml).join(", ")}</strong>` : ""}
  `;
  expandedBanner.hidden = true;
  results.hidden = true;
}

function renderResults(data) {
  emergencyBanner.hidden = true;
  results.hidden = false;
  expandedBanner.hidden = !data.expanded;
  expandedBanner.textContent = data.expanded ? texts.expanded : "";

  if (!data.results.length) {
    results.textContent = texts.noResults;
    return;
  }

  results.className = "";
  results.innerHTML = data.results.map((match) => {
    const practitioner = match.praticien;
    const details = Object.entries(match.details);
    const criterionBars = details.map(([name, detail]) => {
      const percentage = detail.weight
        ? Math.max(0, Math.min(100, (detail.points / detail.weight) * 100))
        : 0;
      return `
        <div class="criterion-row">
          <span>${escapeHtml(name)}</span>
          <div class="bar" aria-hidden="true">
            <div class="bar-fill" style="width:${percentage}%"></div>
          </div>
          <span>${Math.round(detail.points * 10) / 10}/${detail.weight}</span>
        </div>
      `;
    }).join("");

    return `
      <article class="practitioner-card">
        <div class="card-header">
          <div>
            <h3 class="practitioner-name">${escapeHtml(practitioner.name)}</h3>
            <p class="meta">${escapeHtml(practitioner.specialty)}</p>
            <p class="meta">${escapeHtml(practitioner.city)} · ${escapeHtml(practitioner.country)} · ${match.distanceKm ?? "—"} km</p>
          </div>
          <div class="score" aria-label="Score global : ${match.score} sur 100">
            ${match.score}<small>/100</small>
          </div>
        </div>
        <div class="badges" aria-label="Informations pratiques">
          ${practitioner.languages.map((language) =>
            `<span class="badge">${escapeHtml(language)}</span>`
          ).join("")}
          <span class="badge">${escapeHtml(practitioner.availability)}</span>
        </div>
        <div class="criteria" aria-label="Détail du score">
          ${criterionBars}
        </div>
        <p class="explanation">${escapeHtml(match.explanation)}</p>
      </article>
    `;
  }).join("");
}

async function runMatch() {
  setBusy(true, texts.loadingMatch);
  try {
    const data = await postJson("/api/match", { request: currentRequest });
    if (data.emergency) {
      renderEmergency(data.emergency_numbers || []);
    } else {
      renderResults(data);
    }
  } catch (error) {
    results.hidden = false;
    results.className = "results-state";
    results.textContent = `${texts.network} (${error.name === "AbortError" ? "délai dépassé" : "connexion refusée"})`;
  } finally {
    setBusy(false, "");
  }
}

form.addEventListener("submit", async (event) => {
  event.preventDefault();
  if (busy) return;

  const text = input.value.trim();
  if (!text) {
    input.focus();
    return;
  }

  addMessage(text, "user");
  input.value = "";
  setBusy(true, texts.loadingIntake);

  try {
    const data = await postJson("/api/intake", {
      message: text,
      request: currentRequest,
    });
    currentRequest = data.intake;

    if (data.intake.emergency) {
      renderEmergency(data.emergency_numbers || []);
      addMessage(
        `${texts.emergencyTitle}. ${texts.emergencyInstruction} ${data.emergency_numbers.join(", ")}`,
        "bot",
      );
      return;
    }

    emergencyBanner.hidden = true;
    results.hidden = false;

    if (data.missing_questions?.length) {
      addMessage(data.missing_questions[0].question, "bot");
      results.textContent = data.missing_questions[0].question;
      return;
    }

    addMessage(texts.complete, "bot");
    await runMatch();
  } catch (error) {
    addMessage(texts.unavailable, "bot");
    results.hidden = false;
    results.className = "results-state";
    results.textContent = texts.network;
  } finally {
    setBusy(false, "");
  }
});
