import { texts } from "./texts.js";

const API_BASE = "http://127.0.0.1:8000";
const messages = document.querySelector("#chat-messages");
const results = document.querySelector("#results");
const emergencyBanner = document.querySelector("#emergency");
const expandedBanner = document.querySelector("#expanded");
const quickReplies = document.querySelector("#quick-replies");
const resultCount = document.querySelector("#result-count");
const form = document.querySelector("#chat-form");
const input = document.querySelector("#message-input");
const sendButton = document.querySelector("#send-btn");
const resetButton = document.querySelector("#reset-button");
const languageSelect = document.querySelector("#language-select");
const dictationButton = document.querySelector("#voice-btn");

let currentRequest = {};
let busy = false;
let locale = "fr";
let recognition = null;
let isDictating = false;
let securityBlocked = false;

document.querySelector("#chat-heading").textContent = texts.chatHeading;
document.querySelector("#results-heading").textContent = texts.resultsHeading;
document.querySelector("#initial-message").textContent = texts.initialMessage;
input.placeholder = texts.placeholder;

function escapeHtml(value) {
  const element = document.createElement("span");
  element.textContent = String(value ?? "");
  return element.innerHTML;
}

function addMessage(text, type) {
  const message = document.createElement("p");
  message.className = `message message-bubble ${type}`;
  message.textContent = text;
  messages.appendChild(message);
  messages.scrollTop = messages.scrollHeight;
}

async function postJson(path, body) {
  const controller = new AbortController();
  const timeout = window.setTimeout(() => controller.abort(), 15000);
  try {
    const response = await fetch(`${API_BASE}${path}`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(body),
      signal: controller.signal,
    });
    if (!response.ok) throw new Error(`HTTP ${response.status}`);
    return await response.json();
  } finally {
    window.clearTimeout(timeout);
  }
}

function setBusy(isBusy, label) {
  busy = isBusy;
  sendButton.disabled = isBusy;
  input.disabled = isBusy;
  resetButton.disabled = isBusy;
  if (isBusy) {
    results.className = "results-state";
    results.innerHTML = `<span class="loading">${escapeHtml(label)}</span>`;
  }
}

function showQuickReplies(labels) {
  const replies = labels.filter((label) => typeof label === "string" && label.trim());
  if (!replies.length) {
    hideQuickReplies();
    return;
  }
  quickReplies.hidden = false;
  quickReplies.innerHTML = replies.map((label) =>
    `<button type="button" class="quick-reply-chip" data-reply="${escapeHtml(label)}">${escapeHtml(label)}</button>`
  ).join("");
}

function hideQuickReplies() {
  quickReplies.hidden = true;
  quickReplies.innerHTML = "";
}

function renderNoPractitioners(message, preserveQuickReplies = false) {
  if (!preserveQuickReplies) hideQuickReplies();
  emergencyBanner.hidden = true;
  expandedBanner.hidden = true;
  resultCount.hidden = true;
  results.hidden = false;
  results.className = "results-state";
  results.textContent =
    message ||
    "Demande non validée : changement de position non vérifié. Aucun praticien disponible.";
}

function stopDictation() {
  if (!recognition) return;
  try {
    recognition.stop();
  } catch {
    // Le navigateur peut déjà avoir fermé la reconnaissance.
  }
  recognition = null;
  isDictating = false;
  dictationButton.classList.remove("is-recording");
  dictationButton.setAttribute("aria-pressed", "false");
  dictationButton.setAttribute("aria-label", "Commencer la dictée vocale");
}

function startDictation() {
  const SpeechRecognition =
    window.SpeechRecognition || window.webkitSpeechRecognition;
  if (!SpeechRecognition) {
    addMessage("La dictée vocale n’est pas prise en charge par ce navigateur.", "bot");
    return;
  }

  const localeByLanguage = {
    fr: "fr-FR",
    en: "en-US",
    es: "es-ES",
    it: "it-IT",
    pt: "pt-PT",
  };

  recognition = new SpeechRecognition();
  recognition.lang = localeByLanguage[languageSelect.value] || "fr-FR";
  recognition.interimResults = true;
  recognition.continuous = true;

  const initialText = input.value.trim();
  let transcript = "";

  recognition.onresult = (event) => {
    transcript = "";
    for (let index = event.resultIndex; index < event.results.length; index += 1) {
      transcript += event.results[index][0].transcript;
    }
    input.value = initialText
      ? `${initialText}${initialText.endsWith(" ") ? "" : " "}${transcript}`
      : transcript;
  };

  recognition.onerror = () => {
    stopDictation();
  };

  recognition.onend = () => {
    isDictating = false;
    dictationButton.classList.remove("is-recording");
    dictationButton.setAttribute("aria-pressed", "false");
    dictationButton.setAttribute("aria-label", "Commencer la dictée vocale");
  };

  recognition.start();
  isDictating = true;
  dictationButton.classList.add("is-recording");
  dictationButton.setAttribute("aria-pressed", "true");
  dictationButton.setAttribute("aria-label", "Arrêter la dictée vocale");
  input.focus();
}

function resetInterface() {
  currentRequest = {};
  securityBlocked = false;
  locale = languageSelect.value;
  stopDictation();
  messages.innerHTML = "";
  addMessage(texts.initialMessage, "bot");
  emergencyBanner.hidden = true;
  emergencyBanner.innerHTML = "";
  expandedBanner.hidden = true;
  resultCount.hidden = true;
  hideQuickReplies();
  results.hidden = false;
  results.className = "results-state";
  results.innerHTML = "";
  results.textContent = texts.resultsPlaceholder;
  input.value = "";
  input.focus();
}

async function resetAll() {
  if (busy) return;
  setBusy(true, texts.resetting);
  try {
    await postJson("/api/reset", {});
  } catch {
    // Le reset local reste disponible même si l'API est momentanément indisponible.
  } finally {
    setBusy(false, "");
  }
  resetInterface();
}

function renderEmergency(numbers) {
  emergencyBanner.hidden = false;
  emergencyBanner.innerHTML = `
    <strong>${texts.emergencyTitle}</strong>
    ${texts.emergencyInstruction}
    ${numbers.length ? `<br><strong>Numéros d’urgence : ${numbers.map(escapeHtml).join(", ")}</strong>` : ""}
    <br><button type="button" class="cancel-alert">${texts.cancelAlert}</button>
  `;
  expandedBanner.hidden = true;
  resultCount.hidden = true;
  results.hidden = true;
  hideQuickReplies();
  emergencyBanner.querySelector(".cancel-alert").addEventListener("click", resetAll);
}

function renderResults(data) {
  emergencyBanner.hidden = true;
  results.hidden = false;
  expandedBanner.hidden = !data.expanded;
  expandedBanner.textContent = data.expanded ? texts.expanded : "";
  hideQuickReplies();

  if (!data.results?.length) {
    resultCount.hidden = true;
    results.className = "results-state";
    results.textContent = texts.noResults;
    return;
  }

  resultCount.hidden = false;
  resultCount.textContent = `${data.results.length} résultat${data.results.length > 1 ? "s" : ""}`;
  results.className = "";
  results.innerHTML = data.results.map((match) => {
    const practitioner = match.praticien;
    const criteria = Object.entries(match.details).map(([name, detail]) => {
      const percentage = detail.weight
        ? Math.max(0, Math.min(100, (detail.points / detail.weight) * 100))
        : 0;
      return `
        <div class="criterion-row">
          <span>${escapeHtml(name)}</span>
          <div class="bar" aria-hidden="true"><div class="bar-fill" style="width:${percentage}%"></div></div>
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
          <div class="score" aria-label="Score global : ${match.score} sur 100">${match.score}<small>/100</small></div>
        </div>
        <div class="badges">
          ${practitioner.languages.map((language) => `<span class="badge">${escapeHtml(language)}</span>`).join("")}
          <span class="badge">${escapeHtml(practitioner.availability)}</span>
        </div>
        <div class="criteria" aria-label="Détail du score">${criteria}</div>
        <p class="explanation">${escapeHtml(match.explanation)}</p>
        <button type="button" class="select-practitioner" data-practitioner="${escapeHtml(practitioner.name)}">
          ${texts.selectPractitioner}
        </button>
      </article>
    `;
  }).join("");

  results.querySelectorAll(".select-practitioner").forEach((button) => {
    button.addEventListener("click", () => {
      addMessage(`${texts.selectedPrefix}${button.dataset.practitioner}`, "bot");
      button.textContent = texts.selected;
      button.disabled = true;
    });
  });
}

async function runMatch() {
  setBusy(true, texts.loadingMatch);
  try {
    const data = await postJson("/api/match", { request: currentRequest });
    if (data.emergency) {
      renderEmergency(data.emergency_numbers || []);
    } else {
      renderResults(data);
      if (data.chat_message) {
        addMessage(data.chat_message, "bot");
      } else if (data.results?.length) {
        addMessage(texts.complete, "bot");
      }
    }
  } catch (error) {
    results.hidden = false;
    results.className = "results-state";
    results.textContent = `${texts.network} (${error.name === "AbortError" ? "délai dépassé" : "connexion refusée"})`;
  } finally {
    setBusy(false, "");
  }
}

async function submitGpsResult(gpsVerified, coords = null, showBlockedMessage = true) {
  setBusy(true, "Validation de la position...");
  try {
    const data = await postJson("/api/intake", {
      message: gpsVerified ? "Validation GPS de ma nouvelle position" : "Refus de la validation GPS",
      request: currentRequest,
      gps_verified: gpsVerified,
      coords,
    });
    currentRequest = data.intake;

    if (data.status === "security_blocked") {
      securityBlocked = true;
      if (showBlockedMessage) addMessage(data.chat_message, "bot");
      renderNoPractitioners(data.results_status_message);
      return;
    }

    if (data.status === "active") {
      addMessage("Position validée. Je relance la recherche pour cette nouvelle destination.", "bot");
      await runMatch();
    }
  } catch {
    if (!gpsVerified) {
      securityBlocked = true;
      renderNoPractitioners(
        "Demande non validée : changement de position non vérifié. "
          + "Cliquez sur « Nouvelle demande » pour recommencer.",
      );
    } else {
      addMessage(texts.unavailable, "bot");
      results.hidden = false;
      results.className = "results-state";
      results.textContent = texts.unavailable;
    }
  } finally {
    setBusy(false, "");
  }
}

function triggerNativeGps() {
  if (!navigator.geolocation) {
    rejectGps("La géolocalisation n'est pas prise en charge par ce navigateur.");
    return;
  }
  try {
    navigator.geolocation.getCurrentPosition(
      (position) => {
        submitGpsResult(true, {
          lat: position.coords.latitude,
          lon: position.coords.longitude,
        });
      },
      (error) => {
        const errorMessages = {
          1: "L'accès à la position a été refusé.",
          2: "La position actuelle n'est pas disponible.",
          3: "La demande de position a expiré.",
        };
        rejectGps(
          errorMessages[error.code] || "La position n'a pas pu être vérifiée.",
        );
      },
      {
        enableHighAccuracy: true,
        timeout: 8000,
      },
    );
  } catch {
    rejectGps("La position n'a pas pu être vérifiée.");
  }
}

function rejectGps(reason) {
  showGpsBlockedMessage(reason);
  submitGpsResult(false, null, false);
}

function showGpsBlockedMessage(reason = "") {
  securityBlocked = true;
  addMessage(
    `${reason ? `${reason} ` : ""}Demande non validée : changement de position non vérifié. `
      + "Cliquez sur « Nouvelle demande » pour recommencer.",
    "bot",
  );
  renderNoPractitioners(
    "Demande non validée : changement de position non vérifié. "
      + "Cliquez sur « Nouvelle demande » pour recommencer.",
  );
}

async function submitMessage(text) {
  if (busy || !text.trim()) return;
  const submittedText = text.trim();
  input.value = "";
  stopDictation();
  if (securityBlocked) {
    addMessage(submittedText, "user");
    hideQuickReplies();
    addMessage(
      "Demande non validée : changement de position non vérifié. Cliquez sur « Nouvelle demande » pour recommencer.",
      "bot",
    );
    renderNoPractitioners(
      "Demande non validée : changement de position non vérifié. Cliquez sur « Nouvelle demande » pour recommencer.",
    );
    return;
  }
  addMessage(submittedText, "user");
  hideQuickReplies();
  const typedNoForPendingSwitch =
    currentRequest.status === "pending_context_switch"
    && /^(?:non|no|nao|nein|لا)(?:\b|[\s,.!]|$)/i.test(submittedText);
  setBusy(true, texts.loadingIntake);

  try {
    const data = await postJson("/api/intake", {
      message: submittedText,
      request: currentRequest,
      reset: false,
    });
    currentRequest = data.intake;

    if (data.chat_message) {
      addMessage(data.chat_message, "bot");
    }

    if (data.status === "security_blocked") {
      securityBlocked = true;
      renderNoPractitioners(data.results_status_message);
      return;
    }

    if (data.status === "destination_unavailable") {
      renderNoPractitioners(data.chat_message);
      return;
    }

    if (Array.isArray(data.quick_replies) && data.quick_replies.length) {
      showQuickReplies(data.quick_replies);
    } else {
      hideQuickReplies();
    }

    if (data.action === "trigger_native_gps") {
      hideQuickReplies();
      triggerNativeGps();
      return;
    }
    if (typedNoForPendingSwitch) {
      triggerNativeGps();
      return;
    }

    if (
      data.status === "pending_context_switch"
      || data.status === "security_blocked"
    ) {
      renderNoPractitioners(
        data.status === "security_blocked"
          ? data.results_status_message
          : data.chat_message,
        data.status === "pending_context_switch",
      );
      return;
    }

    if (data.action === "extract_and_match") {
      await runMatch();
      return;
    }

    if (data.intake.emergency) {
      renderEmergency(data.emergency_numbers || []);
      addMessage(texts.emergencyChat, "bot");
      return;
    }

    emergencyBanner.hidden = true;
    results.hidden = false;

    if (data.missing_questions?.length) {
      const question = data.missing_questions[0];
      if (!data.chat_message) addMessage(question.question, "bot");
      results.textContent = question.question;
      if (question.field === "delay" && !data.quick_replies?.length) {
        showQuickReplies([
          texts.quickImmediate,
          texts.quickFiveHours,
          texts.quickToday,
          texts.quickTomorrow,
        ]);
      }
      return;
    }

    await runMatch();
  } catch (error) {
    addMessage(texts.unavailable, "bot");
    results.hidden = false;
    results.className = "results-state";
    results.textContent = `${texts.network} (${error.name === "AbortError" ? "délai dépassé" : "API indisponible"})`;
  } finally {
    setBusy(false, "");
  }
}

form.addEventListener("submit", (event) => {
  event.preventDefault();
  submitMessage(input.value);
});

input.addEventListener("keydown", (event) => {
  if (event.key !== "Enter" || event.shiftKey || event.isComposing) return;
  event.preventDefault();
  submitMessage(input.value);
});

quickReplies.addEventListener("click", (event) => {
  const button = event.target.closest("button[data-reply]");
  if (!button) return;

  const reply = button.dataset.reply;
  hideQuickReplies();
  if ([
    "Non, c'est pour moi",
    "Non, c’est pour moi",
    "No, it's for me",
    "No, it’s for me",
    "No, es para mí",
    "No, è per me",
    "Não, é para mim",
    "Nein, es ist für mich",
    "لا، إنه لي",
  ].includes(reply)) {
    input.value = "";
    stopDictation();
    addMessage(reply, "user");
    triggerNativeGps();
    return;
  }
  submitMessage(reply);
});

resetButton.addEventListener("click", resetAll);

dictationButton.addEventListener("click", () => {
  if (isDictating) stopDictation();
  else startDictation();
});

languageSelect.addEventListener("change", () => {
  locale = languageSelect.value;
  document.documentElement.lang = locale;
  addMessage(texts.languageChanged[locale], "bot");
});

document.querySelector(".menu-toggle").addEventListener("click", (event) => {
  const menu = document.querySelector("#nav-links");
  const open = menu.classList.toggle("open");
  event.currentTarget.setAttribute("aria-expanded", String(open));
});
