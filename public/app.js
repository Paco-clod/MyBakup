import { texts } from "./texts.js";

const API_BASE = "http://127.0.0.1:8000";
const messages = document.querySelector("#chat-messages");
const results = document.querySelector("#results");
const emergencyBanner = document.querySelector("#emergency");
const bookingTracking = document.querySelector("#booking-tracking");
const expandedBanner = document.querySelector("#expanded");
const quickReplies = document.querySelector("#quick-replies");
const resultCount = document.querySelector("#result-count");
const form = document.querySelector("#chat-form");
const input = document.querySelector("#message-input");
const sendButton = document.querySelector("#send-btn");
const resetButton = document.querySelector("#reset-button");
const languageSelect = document.querySelector("#language-select");
const dictationButton = document.querySelector("#voice-btn");
const ecoToggle = document.querySelector("#eco-toggle");
const ecoToggleLabel = document.querySelector("#eco-toggle-label");
const ecoStatusBadge = document.querySelector("#eco-status-badge");
const accessibilityMenu = document.querySelector(".accessibility-menu");
const readableFontToggle = document.querySelector("#readable-font-toggle");
const textSizeRange = document.querySelector("#text-size-range");
const textSizeValue = document.querySelector("#text-size-value");
const contrastRange = document.querySelector("#contrast-range");
const contrastValue = document.querySelector("#contrast-value");
const accessibilityReset = document.querySelector("#accessibility-reset");
const quickStarts = document.querySelector(".quick-starts");
const mapPanel = document.querySelector("#practitioner-map-panel");
const mapCanvas = document.querySelector("#practitioner-map");
const mapToggle = document.querySelector("#map-toggle");

let currentRequest = {};
let busy = false;
let locale = "fr";
let copy = texts.fr;
let recognition = null;
let isDictating = false;
let securityBlocked = false;
let resultsMode = "placeholder";
let pressTimer = null;
let longPressStarted = false;
let ignoreNextVoiceClick = false;
let gpsAttemptCount = 0;
let activeMatches = [];
let currentBooking = null;
let currentBookingIndex = -1;
let bookingCreationPending = false;
let bookingPending = false;
let ecoMode = false;
let explicitInterfaceLanguage = null;
let bookingStatusTimer = null;
let leafletMap = null;
let mapData = null;
let mapEcoExpanded = false;

function loadAccessibilityPreferences() {
  const defaults = { textScale: 100, contrast: 100, readableFont: false };
  try {
    const saved = JSON.parse(localStorage.getItem("mybakup-accessibility") || "{}");
    const oldScales = { 0.9: 90, 1: 100, 1.12: 110, 1.25: 125 };
    const textScale = Number.isFinite(saved.textScale)
      ? (saved.textScale < 2 ? oldScales[saved.textScale] || 100 : saved.textScale)
      : defaults.textScale;
    return {
      textScale: textScale >= 90 && textScale <= 140 && textScale % 5 === 0
        ? textScale
        : defaults.textScale,
      contrast: [100, 110, 120, 130, 140, 150].includes(saved.contrast)
        ? saved.contrast
        : saved.highContrast === true ? 150 : defaults.contrast,
      readableFont: saved.readableFont === true,
    };
  } catch {
    return defaults;
  }
}

let accessibilityPreferences = loadAccessibilityPreferences();

function renderAccessibilityPreferences() {
  const { textScale, contrast, readableFont } = accessibilityPreferences;
  document.documentElement.style.fontSize = `${textScale}%`;
  document.body.style.setProperty("--accessibility-font-scale", String(textScale / 100));
  document.body.style.setProperty("--accessibility-contrast", String(contrast / 100));
  document.body.classList.toggle("accessible-font", readableFont);
  document.body.classList.toggle("accessible-contrast", contrast > 100);
  textSizeRange.value = String(textScale);
  textSizeValue.value = `${textScale}%`;
  textSizeValue.textContent = `${textScale}%`;
  contrastRange.value = String(contrast);
  contrastValue.value = `${contrast}%`;
  contrastValue.textContent = `${contrast}%`;
  readableFontToggle.checked = readableFont;
}

function saveAccessibilityPreferences() {
  try {
    localStorage.setItem("mybakup-accessibility", JSON.stringify(accessibilityPreferences));
  } catch {
    // Apply preferences for this page even when persistent storage is unavailable.
  }
  renderAccessibilityPreferences();
}

function loadEcoMode() {
  try {
    return localStorage.getItem("mybakup-eco-mode") === "true";
  } catch {
    return false;
  }
}

function renderEcoToggle() {
  ecoToggle.classList.toggle("is-active", ecoMode);
  ecoToggle.setAttribute("aria-pressed", String(ecoMode));
  ecoToggleLabel.textContent = ecoMode ? copy.ecoToggleActive : copy.ecoToggle;
  ecoStatusBadge.hidden = !ecoMode;
  syncMapEcoMode();
  document.querySelector('meta[name="theme-color"]')
    .setAttribute("content", ecoMode ? "#0F172A" : "#FFFFFF");
}

const speechLocaleByLanguage = {
  fr: "fr-FR",
  en: "en-US",
  es: "es-ES",
  it: "it-IT",
  pt: "pt-PT",
  de: "de-DE",
  ar: "ar-SA",
};

const emergencyLanguageByCountry = {
  France: "fr",
  Portugal: "pt",
  Espagne: "es",
  Italie: "it",
  Allemagne: "de",
  "Royaume-Uni": "en",
  Qatar: "ar",
};

const bookingCallScript =
  "Bonjour Docteur {name}, ici l’assistant automatique MyBakup. Vous avez une demande de consultation urgente confirmée. Merci de répondre 1 pour accepter ou 2 pour décliner.";

const languageAliases = {
  fr: ["fr", "french", "français", "francais", "francese", "französisch", "francês", "الفرنسية"],
  en: ["en", "english", "anglais", "inglés", "inglese", "inglês", "englisch", "الإنجليزية"],
  es: ["es", "spanish", "espagnol", "español", "espanol", "spanisch", "espanhol", "الإسبانية"],
  it: ["it", "italian", "italien", "italiano", "italienisch", "italiana", "الإيطالية"],
  pt: ["pt", "portuguese", "portugais", "português", "portugues", "portugiesisch", "البرتغالية"],
  de: ["de", "german", "allemand", "deutsch", "alemán", "alemao", "tedesco", "الألمانية"],
  ar: ["ar", "arabic", "arabe", "árabe", "العربية", "عربي"],
};

function applyLocale(nextLocale, syncSelector = true) {
  if (!texts[nextLocale]) return;
  locale = nextLocale;
  copy = texts[locale];
  if (syncSelector && [...languageSelect.options].some((option) => option.value === locale)) {
    languageSelect.value = locale;
  }
  document.documentElement.lang = locale;
  document.documentElement.dir = locale === "ar" ? "rtl" : "ltr";
  document.title = `MyBakup — ${copy.assistantTitle}`;
  document.querySelectorAll("[data-i18n]").forEach((element) => {
    const value = copy[element.dataset.i18n];
    if (typeof value === "string") element.textContent = value;
  });
  renderEcoToggle();
  document.querySelectorAll("[data-i18n-aria-label]").forEach((element) => {
    const value = copy[element.dataset.i18nAriaLabel];
    if (typeof value === "string") element.setAttribute("aria-label", value);
  });
  input.placeholder = copy.placeholder;
  ecoToggle.setAttribute("aria-label", copy.ecoToggleAria);
  dictationButton.title = copy.voiceStart;
  dictationButton.setAttribute("aria-label", isDictating ? copy.voiceStop : copy.voiceStart);
  sendButton.title = copy.send;
  sendButton.setAttribute("aria-label", copy.send);
  if (resultsMode === "placeholder") results.textContent = copy.resultsPlaceholder;
  const reassuranceTitle = document.querySelector("#reassurance-title");
  if (reassuranceTitle) reassuranceTitle.textContent = copy.reassuranceTitle;
  const reassuranceList = document.querySelector(".reassurance-list");
  if (reassuranceList) {
    reassuranceList.innerHTML = copy.reassuranceItems
      .map((item) => `<li>${escapeHtml(item)}</li>`)
      .join("");
  }
}

function applyDetectedLanguage(data) {
  const detected = data.detected_language || data.intake?.detected_language;
  if (
    !explicitInterfaceLanguage
    && detected
    && texts[detected]
    && detected !== locale
  ) {
    applyLocale(detected);
  }
}

function normalizeLanguage(value) {
  return String(value ?? "")
    .normalize("NFD")
    .replace(/[\u0300-\u036f]/g, "")
    .trim()
    .toLowerCase();
}

function languageCode(value) {
  const normalized = normalizeLanguage(value);
  return Object.entries(languageAliases).find(([, aliases]) =>
    aliases.some((alias) => normalizeLanguage(alias) === normalized)
  )?.[0] || null;
}

ecoMode = loadEcoMode();
document.body.classList.toggle("eco-mode", ecoMode);
renderAccessibilityPreferences();
applyLocale(locale);
document.querySelector("#initial-message").textContent = copy.initialMessage;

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
  sendButton.disabled = isBusy || bookingPending;
  input.disabled = isBusy || bookingPending;
  resetButton.disabled = isBusy;
  dictationButton.disabled = isBusy || bookingPending;
  if (isBusy) {
    resultsMode = "loading";
    results.className = "results-state";
    results.innerHTML = `<span class="loading">${escapeHtml(label)}</span>`;
  }
}

function setBookingPending(isPending) {
  bookingPending = isPending;
  sendButton.disabled = busy || bookingPending;
  input.disabled = busy || bookingPending;
  dictationButton.disabled = busy || bookingPending;
}

function showQuickReplies(labels, actions = []) {
  const replies = labels.filter((label) => typeof label === "string" && label.trim());
  if (!replies.length) {
    hideQuickReplies();
    return;
  }
  quickReplies.hidden = false;
  quickReplies.innerHTML = replies.map((label, index) =>
    `<button type="button" class="quick-reply-chip" data-reply="${escapeHtml(label)}"${actions[index] ? ` data-reply-action="${escapeHtml(actions[index])}"` : ""}>${escapeHtml(label)}</button>`
  ).join("");
}

function hideQuickReplies() {
  quickReplies.hidden = true;
  quickReplies.innerHTML = "";
}

function teleconsultFallbackHtml() {
  const pharmacyUrl = "https://www.google.com/maps/search/pharmacy+near+me";
  return `
    <article class="teleconsult-card">
      <h3>${escapeHtml(copy.fallbackTitle)}</h3>
      <p>${escapeHtml(copy.fallbackBody)}</p>
      <a href="${pharmacyUrl}" target="_blank" rel="noopener noreferrer">${escapeHtml(copy.findPharmacy)}</a>
    </article>
  `;
}

function renderNoPractitioners(
  message,
  preserveQuickReplies = false,
  offerTeleconsult = true,
) {
  resultsMode = "message";
  if (!preserveQuickReplies) hideQuickReplies();
  emergencyBanner.hidden = true;
  expandedBanner.hidden = true;
  resultCount.hidden = true;
  results.hidden = false;
  results.className = "results-state";
  results.innerHTML = `${escapeHtml(message || copy.gpsBlocked)}${
    offerTeleconsult ? teleconsultFallbackHtml() : ""
  }`;
}

function renderGpsWaiting() {
  resultsMode = "message";
  results.hidden = false;
  results.className = "results-state";
  results.textContent = copy.gpsWaiting;
}

function resetPractitionerMap() {
  if (leafletMap) {
    leafletMap.remove();
    leafletMap = null;
  }
  mapData = null;
  mapPanel.hidden = true;
  mapCanvas.hidden = false;
  mapToggle.hidden = true;
}

function syncMapEcoMode() {
  mapToggle.hidden = !ecoMode || !mapData;
  mapToggle.textContent = mapEcoExpanded ? copy.mapHide : copy.mapShow;
  mapToggle.setAttribute("aria-pressed", String(mapEcoExpanded));
  if (!mapData) return;
  const shouldShow = !ecoMode || mapEcoExpanded;
  mapCanvas.hidden = !shouldShow;
  if (shouldShow) {
    drawPractitionerMap();
  } else if (leafletMap) {
    leafletMap.remove();
    leafletMap = null;
  }
}

function renderPractitionerMap(patientFeature, featureCollection) {
  const features = featureCollection?.features || [];
  if (!window.L || !patientFeature?.geometry?.coordinates || features.length === 0) {
    resetPractitionerMap();
    return;
  }
  mapData = { patientFeature, features };
  mapPanel.hidden = false;
  mapEcoExpanded = !ecoMode;
  syncMapEcoMode();
}

function drawPractitionerMap() {
  if (!mapData || mapCanvas.hidden || !window.L) return;
  if (leafletMap) leafletMap.remove();

  leafletMap = window.L.map(mapCanvas, { scrollWheelZoom: false });
  window.L.tileLayer("https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png", {
    maxZoom: 19,
    attribution: '&copy; <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a>',
  }).addTo(leafletMap);

  const bounds = [];
  const patientCoordinates = mapData.patientFeature.geometry.coordinates;
  const patientPoint = [patientCoordinates[1], patientCoordinates[0]];
  window.L.circleMarker(patientPoint, {
    radius: 9,
    color: "#075985",
    weight: 2,
    fillColor: "#0EA5E9",
    fillOpacity: 0.95,
  }).bindPopup(escapeHtml(mapData.patientFeature.properties.city || "")).addTo(leafletMap);
  bounds.push(patientPoint);

  mapData.features.forEach((feature) => {
    const coordinates = feature.geometry?.coordinates;
    const properties = feature.properties || {};
    if (!Array.isArray(coordinates) || coordinates.length !== 2) return;
    const point = [coordinates[1], coordinates[0]];
    const matchIndex = activeMatches.findIndex(
      (match) => match.praticien.id === properties.id,
    );
    const popup = `
      <strong>${escapeHtml(properties.name || "")}</strong><br>
      ${escapeHtml(properties.specialty || "")}<br>
      ${escapeHtml(properties.score ?? "—")}/100 · ${escapeHtml(properties.distanceKm ?? "—")} km
      ${matchIndex >= 0 ? `<br><button type="button" data-map-match-index="${matchIndex}">${escapeHtml(copy.mapSelect)}</button>` : ""}
    `;
    window.L.marker(point).bindPopup(popup).addTo(leafletMap);
    bounds.push(point);
  });

  leafletMap.fitBounds(bounds, { padding: [28, 28], maxZoom: 14 });
  window.requestAnimationFrame(() => leafletMap?.invalidateSize());
}

mapToggle.addEventListener("click", () => {
  if (!ecoMode || !mapData) return;
  mapEcoExpanded = !mapEcoExpanded;
  syncMapEcoMode();
});

mapPanel.addEventListener("click", (event) => {
  const button = event.target.closest("[data-map-match-index]");
  if (!button) return;
  const selectButton = results.querySelector(
    `.select-practitioner[data-match-index="${button.dataset.mapMatchIndex}"]`,
  );
  selectButton?.click();
});

function renderGpsRetry() {
  resultsMode = "message";
  results.hidden = false;
  results.className = "results-state";
  results.innerHTML = `
    ${escapeHtml(copy.gpsRetryOffer)}
    <br><button type="button" class="gps-retry-btn" data-gps-retry>${escapeHtml(copy.gpsRetry)}</button>
  `;
}

function stopDictation() {
  if (pressTimer !== null) {
    window.clearTimeout(pressTimer);
    pressTimer = null;
  }
  longPressStarted = false;
  const activeRecognition = recognition;
  recognition = null;
  isDictating = false;
  dictationButton.classList.remove("is-recording");
  dictationButton.setAttribute("aria-pressed", "false");
  dictationButton.title = copy.voiceStart;
  dictationButton.setAttribute("aria-label", copy.voiceStart);
  if (!activeRecognition) return;
  try {
    activeRecognition.stop();
  } catch {
    // Recognition may already have stopped.
  }
}

function startDictation() {
  if (busy || isDictating) return;
  const SpeechRecognition =
    window.SpeechRecognition || window.webkitSpeechRecognition;
  if (!SpeechRecognition) {
    addMessage(copy.voiceUnsupported, "bot");
    return;
  }

  const instance = new SpeechRecognition();
  instance.lang = speechLocaleByLanguage[locale] || "en-US";
  instance.interimResults = true;
  instance.continuous = true;

  const initialText = input.value.trim();
  instance.onresult = (event) => {
    let transcript = "";
    for (let index = event.resultIndex; index < event.results.length; index += 1) {
      transcript += event.results[index][0].transcript;
    }
    input.value = initialText
      ? `${initialText}${initialText.endsWith(" ") ? "" : " "}${transcript}`
      : transcript;
  };
  instance.onerror = () => {
    if (recognition === instance) stopDictation();
  };
  instance.onend = () => {
    if (recognition !== instance) return;
    recognition = null;
    isDictating = false;
    dictationButton.classList.remove("is-recording");
    dictationButton.setAttribute("aria-pressed", "false");
    dictationButton.title = copy.voiceStart;
    dictationButton.setAttribute("aria-label", copy.voiceStart);
  };

  try {
    instance.start();
    recognition = instance;
    isDictating = true;
    dictationButton.classList.add("is-recording");
    dictationButton.setAttribute("aria-pressed", "true");
    dictationButton.title = copy.voiceStop;
    dictationButton.setAttribute("aria-label", copy.voiceStop);
    input.focus();
  } catch {
    addMessage(copy.voiceUnsupported, "bot");
  }
}

function resetInterface() {
  stopBookingStatusPolling();
  currentRequest = {};
  securityBlocked = false;
  gpsAttemptCount = 0;
  activeMatches = [];
  resetPractitionerMap();
  currentBooking = null;
  currentBookingIndex = -1;
  bookingCreationPending = false;
  setBookingPending(false);
  stopDictation();
  messages.innerHTML = "";
  addMessage(copy.initialMessage, "bot");
  emergencyBanner.hidden = true;
  emergencyBanner.innerHTML = "";
  bookingTracking.hidden = true;
  bookingTracking.innerHTML = "";
  document.querySelectorAll(".journey li").forEach((step) => {
    step.classList.remove("is-current");
    step.removeAttribute("aria-current");
  });
  expandedBanner.hidden = true;
  resultCount.hidden = true;
  hideQuickReplies();
  quickStarts.hidden = false;
  results.hidden = false;
  resultsMode = "placeholder";
  results.className = "results-state";
  results.innerHTML = "";
  results.textContent = copy.resultsPlaceholder;
  input.value = "";
  input.focus();
}

async function resetAll() {
  if (busy) return;
  setBusy(true, copy.resetting);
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
  resultsMode = "message";
  resetPractitionerMap();
  emergencyBanner.hidden = false;
  const emergencyLanguage =
    emergencyLanguageByCountry[currentRequest.country] || locale;
  const localEmergencyCopy = texts[emergencyLanguage] || copy;
  const callLinks = numbers.map((number) => {
    const dialNumber = String(number).replace(/[^\d+]/g, "");
    const label = copy.emergencyCall.replace("{number}", number);
    return `<a class="emergency-call-btn" href="tel:${escapeHtml(dialNumber)}">${escapeHtml(label)}</a>`;
  }).join("");
  emergencyBanner.innerHTML = `
    <strong>${escapeHtml(copy.emergencyTitle)}</strong>
    ${escapeHtml(copy.emergencyInstruction)}
    ${numbers.length ? `<br><strong>${escapeHtml(copy.emergencyNumbers)} ${numbers.map(escapeHtml).join(", ")}</strong>` : ""}
    ${callLinks}
    <div class="emergency-phrase">
      <strong>${escapeHtml(copy.emergencyPhraseTitle)}</strong>
      <p lang="${escapeHtml(emergencyLanguage)}" dir="${emergencyLanguage === "ar" ? "rtl" : "ltr"}">${escapeHtml(localEmergencyCopy.emergencyPhrase)}</p>
    </div>
    <br><button type="button" class="cancel-alert">${escapeHtml(copy.cancelAlert)}</button>
  `;
  expandedBanner.hidden = true;
  resultCount.hidden = true;
  results.hidden = true;
  hideQuickReplies();
  emergencyBanner.querySelector(".cancel-alert").addEventListener("click", resetAll);
}

function renderResults(data) {
  resultsMode = data.results?.length ? "cards" : "message";
  emergencyBanner.hidden = true;
  results.hidden = false;
  expandedBanner.hidden = !data.expanded;
  expandedBanner.textContent = data.expanded ? copy.expanded : "";
  hideQuickReplies();

  if (!data.results?.length) {
    resetPractitionerMap();
    resultCount.hidden = true;
    results.className = "results-state";
    results.innerHTML = `${escapeHtml(data.chat_message || copy.noResults)}${teleconsultFallbackHtml()}`;
    return;
  }

  activeMatches = data.results;
  renderPractitionerMap(
    data.patient_location_geojson,
    data.practitioners_geojson,
  );
  resultCount.hidden = false;
  resultCount.textContent = `${data.results.length} ${
    data.results.length === 1 ? copy.resultCount : copy.resultsCount
  }`;
  results.className = "";
  results.innerHTML = data.results.map((match, index) => {
    const practitioner = match.praticien;
    const requestedLanguage =
      currentRequest.language || currentRequest.preferred_language
      || currentRequest.detected_language || locale;
    const requestedCode = languageCode(requestedLanguage) || locale;
    const requestedName = copy.languageNames[requestedCode] || String(requestedLanguage);
    const practitionerLanguages = practitioner.languages || [];
    const practitionerLanguageCodes = practitionerLanguages
      .map(languageCode)
      .filter(Boolean);
    const speaksRequested = practitionerLanguageCodes.includes(requestedCode);
    const otherLanguageNames = [...new Set(
      practitionerLanguages
        .filter((language) => languageCode(language) !== requestedCode)
        .map((language) => {
          const code = languageCode(language);
          return code ? copy.languageNames[code] : language;
        }),
    )];
    const criteria = Object.entries(match.details).map(([name, detail]) => {
      const percentage = detail.weight
        ? Math.max(0, Math.min(100, (detail.points / detail.weight) * 100))
        : 0;
      return `
        <div class="criterion-row">
          <span>${escapeHtml(copy.criterionLabels[name] || name)}</span>
          <div class="bar" aria-hidden="true"><div class="bar-fill" style="width:${percentage}%"></div></div>
          <span>${Math.round(detail.points * 10) / 10}/${detail.weight}</span>
        </div>
      `;
    }).join("");
    const appointmentSlots = (match.available_slots || []).map((slot) => {
      const start = new Date(slot.starts_at);
      const label = new Intl.DateTimeFormat(locale, {
        weekday: "short",
        hour: "2-digit",
        minute: "2-digit",
        timeZone: slot.timezone,
      }).format(start);
      return `<button type="button" class="slot-choice" data-match-index="${index}" data-slot-start="${escapeHtml(slot.starts_at)}">${escapeHtml(label)}</button>`;
    }).join("");

    return `
      <article class="practitioner-card">
        <div class="card-header">
          <div>
            <h3 class="practitioner-name">${escapeHtml(practitioner.name)}</h3>
            <p class="meta">${escapeHtml(practitioner.specialty)}</p>
            <p class="meta">${escapeHtml(practitioner.city)} · ${escapeHtml(practitioner.country)} · ${match.distanceKm ?? "—"} km</p>
          </div>
          <div class="score" aria-label="${escapeHtml(copy.globalScore)}: ${match.score} / 100">${match.score}<small>/100</small></div>
        </div>
        <div class="language-details">
          <p class="spoken-language ${speaksRequested ? "speaks-requested" : "does-not-speak-requested"}">
            <span><strong>${escapeHtml(copy.spokenLanguage)}:</strong> ${escapeHtml(requestedName)}</span>
            <span class="language-match-badge">${escapeHtml(speaksRequested ? copy.languageMatched : copy.languageNotMatched)}</span>
          </p>
          ${otherLanguageNames.length ? `
            <p class="other-languages"><strong>${escapeHtml(copy.otherLanguages)}:</strong> ${otherLanguageNames.map(escapeHtml).join(", ")}</p>
          ` : ""}
        </div>
        <div class="badges">
          <span class="badge">${escapeHtml(practitioner.availability)}</span>
        </div>
        <div class="criteria" aria-label="${escapeHtml(copy.scoreDetails)}">${criteria}</div>
        <p class="explanation">${escapeHtml(copy.matchExplanation)}</p>
        <div class="appointment-slots">
          <span class="slot-caption">${escapeHtml(copy.slotCaption)}</span>
          ${appointmentSlots}
        </div>
        <button type="button" class="select-practitioner" data-match-index="${index}">
          ${escapeHtml(copy.selectPractitioner)}
        </button>
      </article>
    `;
  }).join("");

  results.querySelectorAll(".select-practitioner, .slot-choice").forEach((button) => {
    button.addEventListener("click", () => {
      const match = activeMatches[Number(button.dataset.matchIndex)];
      const slotStart = button.dataset.slotStart || match?.available_slots?.[0]?.starts_at;
      void startBooking(Number(button.dataset.matchIndex), slotStart);
    });
  });
}

function markConfirmationStep() {
  document.querySelectorAll(".journey li").forEach((step, index) => {
    const active = index === 3;
    step.classList.toggle("is-current", active);
    if (active) step.setAttribute("aria-current", "step");
    else step.removeAttribute("aria-current");
  });
}

function formatContactPhone(phone) {
  const digits = String(phone || "").replace(/\D/g, "");
  if (digits.startsWith("33") && digits.length === 11) {
    const nationalNumber = digits.slice(3);
    return `+33 ${nationalNumber[0]} ${nationalNumber.slice(1).match(/.{1,2}/g).join(" ")}`;
  }
  return phone || "";
}

function renderAutomationEvent(event, practitionerName) {
  const phone = formatContactPhone(event.phone || currentBooking.contactPhone);
  const eventText = {
    push_email: copy.bookingTimelineT0.replace("{name}", practitionerName),
    sla_scheduled: copy.bookingTimelineScheduled,
    whatsapp_business: copy.bookingTimelineWhatsapp.replace("{phone}", phone),
    automated_voice_call: copy.bookingTimelineCall.replace("{phone}", phone),
  }[event.type];
  if (!eventText) return "";
  return `<li class="automation-event automation-event-${escapeHtml(event.status)}">${escapeHtml(eventText)}</li>`;
}

function renderBookingPending() {
  const name = currentBooking.practitioner.name;
  const phone = formatContactPhone(currentBooking.contactPhone || currentBooking.practitioner.phone);
  const events = currentBooking.automationEvents || [];
  const timeline = events
    .map((event) => renderAutomationEvent(event, name))
    .filter(Boolean)
    .join("");
  bookingTracking.hidden = false;
  bookingTracking.innerHTML = `
    <h4>${escapeHtml(copy.bookingPendingTitle.replace("{name}", name))}</h4>
    <p>${escapeHtml(copy.bookingPendingDetail)}</p>
    <section class="booking-automation" aria-live="polite">
      <h5>${escapeHtml(copy.bookingAutomationTitle)}</h5>
      <ol class="automation-timeline">${timeline}</ol>
      <p class="automation-disclaimer">${escapeHtml(copy.bookingAutomationDisclaimer)}</p>
      ${currentBooking.escalated ? `<p class="booking-automation-status" data-booking-notice>${escapeHtml(copy.bookingEscalationStatus.replace("{phone}", phone))}</p>` : ""}
      <p data-voice-notice hidden></p>
    </section>
    <div class="booking-actions">
      ${currentBooking.escalated ? "" : `<button type="button" data-booking-action="escalate">${escapeHtml(copy.bookingEscalate)}</button>`}
      <button type="button" data-booking-action="accept">${escapeHtml(copy.bookingAccept)}</button>
      <button type="button" data-booking-action="decline">${escapeHtml(copy.bookingDecline)}</button>
    </div>
  `;
}

function translatedMotive(motive, targetLanguage) {
  const normalized = normalizeLanguage(motive);
  const categories = [
    [/dent|tooth|diente|zahn|dente/, "dental"],
    [/fever|fievre|fiebre|febbre|febre|fieber|حمى/, "fever"],
    [/sore throat|mal a la garganta|mal di gola|dor de garganta|halsschmerzen|mal a la gorge|angine/, "throat"],
    [/pain|douleur|dolor|schmerz|dolore|dor|ألم/, "pain"],
    [/general|medecin|doctor|medico|arzt|طبيب/, "general"],
  ];
  const category = categories.find(([pattern]) => pattern.test(normalized))?.[1];
  const translations = {
    fr: { fever: "Fièvre", dental: "Douleur dentaire", throat: "Mal à la gorge", pain: "Douleur", general: "Consultation de médecine générale" },
    en: { fever: "Fever", dental: "Dental pain", throat: "Sore throat", pain: "Pain", general: "General medical consultation" },
    es: { fever: "Fiebre", dental: "Dolor dental", throat: "Dolor de garganta", pain: "Dolor", general: "Consulta de medicina general" },
    it: { fever: "Febbre", dental: "Dolore dentale", throat: "Mal di gola", pain: "Dolore", general: "Visita di medicina generale" },
    pt: { fever: "Febre", dental: "Dor dentária", throat: "Dor de garganta", pain: "Dor", general: "Consulta de medicina geral" },
    de: { fever: "Fieber", dental: "Zahnschmerzen", throat: "Halsschmerzen", pain: "Schmerzen", general: "Allgemeinmedizinische Sprechstunde" },
    ar: { fever: "حمى", dental: "ألم الأسنان", throat: "التهاب الحلق", pain: "ألم", general: "استشارة طب عام" },
  };
  return category ? translations[targetLanguage]?.[category] || motive : motive;
}

function stopBookingStatusPolling() {
  if (bookingStatusTimer !== null) {
    window.clearInterval(bookingStatusTimer);
    bookingStatusTimer = null;
  }
}

async function refreshBookingAutomation() {
  if (!currentBooking || currentBooking.status !== "pending") return;
  const response = await fetch(
    `${API_BASE}/api/bookings/${encodeURIComponent(currentBooking.id)}`,
  );
  if (!response.ok) throw new Error(`Booking refresh failed (${response.status})`);
  const data = await response.json();
  const nextEvents = data.automation_events || [];
  if (JSON.stringify(nextEvents) !== JSON.stringify(currentBooking.automationEvents || [])) {
    currentBooking.automationEvents = nextEvents;
    currentBooking.escalated = data.escalated;
    currentBooking.contactPhone = data.contact_phone;
    renderBookingPending();
  }
}

function startBookingStatusPolling() {
  stopBookingStatusPolling();
  bookingStatusTimer = window.setInterval(() => {
    void refreshBookingAutomation().catch((error) => {
      console.error("Could not refresh the booking automation timeline.", error);
    });
  }, 5000);
}

function renderBookingAccepted() {
  const practitionerLanguage =
    emergencyLanguageByCountry[currentBooking.practitioner.country]
    || languageCode(currentBooking.practitioner.languages?.[0])
    || "en";
  const motive = currentRequest.motive || currentRequest.specialty || "";
  bookingTracking.hidden = false;
  bookingTracking.innerHTML = `
    <h4>${escapeHtml(copy.bookingAcceptedTitle)}</h4>
    <p>${escapeHtml(copy.bookingAcceptedDetail)}</p>
    <div class="liaison-card">
      <strong>${escapeHtml(copy.liaisonTitle)}</strong>
      <p><strong>${escapeHtml(copy.liaisonOriginal)}:</strong> ${escapeHtml(motive)}</p>
      <p><strong>${escapeHtml(copy.liaisonMotive)}:</strong> ${escapeHtml(translatedMotive(motive, practitionerLanguage))}</p>
      <p>${escapeHtml(copy.liaisonDisclaimer)}</p>
    </div>
    <div class="booking-actions">
      <button type="button" data-booking-action="calendar">${escapeHtml(copy.addCalendar)}</button>
      <button type="button" data-booking-action="payment">${escapeHtml(copy.bookingPayment)}</button>
      <button type="button" data-booking-action="insurance">${escapeHtml(copy.bookingInsurance)}</button>
    </div>
    <p class="booking-payment-notice" data-payment-notice hidden>${escapeHtml(copy.bookingPaymentNotice)}</p>
  `;
}

function escapeCalendarText(value) {
  return String(value ?? "")
    .replace(/\\/g, "\\\\")
    .replace(/\n/g, "\\n")
    .replace(/,/g, "\\,")
    .replace(/;/g, "\\;");
}

function downloadCalendarEvent() {
  if (!currentBooking?.slotStart || currentBooking.status !== "accepted") return;
  const start = new Date(currentBooking.slotStart);
  const end = new Date(start.getTime() + 60 * 60 * 1000);
  const toUtc = (date) => date.toISOString().replace(/[-:]/g, "").replace(/\.\d{3}Z$/, "Z");
  const practitioner = currentBooking.practitioner;
  const event = [
    "BEGIN:VCALENDAR",
    "VERSION:2.0",
    "PRODID:-//MyBakup//Appointment//EN",
    "BEGIN:VEVENT",
    `UID:${crypto.randomUUID()}@mybakup`,
    `DTSTAMP:${toUtc(new Date())}`,
    `DTSTART:${toUtc(start)}`,
    `DTEND:${toUtc(end)}`,
    `SUMMARY:${escapeCalendarText(`MyBakup — ${practitioner.name} — ${practitioner.specialty}`)}`,
    `LOCATION:${escapeCalendarText(`${practitioner.address}, ${practitioner.city}`)}`,
    `DESCRIPTION:${escapeCalendarText(currentRequest.motive || currentRequest.specialty || "")}`,
    "END:VEVENT",
    "END:VCALENDAR",
    "",
  ].join("\r\n");
  const url = URL.createObjectURL(new Blob([event], { type: "text/calendar;charset=utf-8" }));
  const link = document.createElement("a");
  link.href = url;
  link.download = "mybakup-rendez-vous.ics";
  link.click();
  window.setTimeout(() => URL.revokeObjectURL(url), 1000);
}

async function startBooking(index, slotStart) {
  const match = activeMatches[index];
  if (
    !match
    || !slotStart
    || securityBlocked
    || bookingCreationPending
    || currentBooking?.status === "pending"
    || currentBooking?.status === "accepted"
  ) return;
  bookingCreationPending = true;
  setBookingPending(true);
  currentBookingIndex = index;
  currentBooking = null;
  results.querySelectorAll(".select-practitioner").forEach((button) => {
    button.disabled = true;
  });
  markConfirmationStep();
  bookingTracking.hidden = false;
  bookingTracking.textContent = copy.loadingIntake;
  try {
    const data = await postJson("/api/bookings", {
      practitioner_id: match.praticien.id,
      request: currentRequest,
      slot_start: slotStart,
    });
    currentBooking = {
      id: data.id,
      status: data.status,
      escalated: false,
      practitioner: data.practitioner,
      contactPhone: data.practitioner.phone,
      slotStart: data.slot_start,
      automationEvents: data.automation_events || [],
      dispatchMode: data.dispatch_mode,
    };
    renderBookingPending();
    startBookingStatusPolling();
    addMessage(
      copy.bookingPendingTitle.replace("{name}", data.practitioner.name),
      "bot",
    );
  } catch {
    bookingTracking.textContent = copy.bookingError;
    setBookingPending(false);
    results.querySelectorAll(".select-practitioner").forEach((button) => {
      button.disabled = false;
    });
  } finally {
    bookingCreationPending = false;
  }
}

function speakEscalation() {
  const phrase = bookingCallScript.replaceAll(
    "{name}",
    currentBooking.practitioner.name,
  );
  const notice = bookingTracking.querySelector("[data-voice-notice]");
  if (!("speechSynthesis" in window) || !window.SpeechSynthesisUtterance) {
    if (notice) {
      notice.hidden = false;
      notice.textContent = copy.bookingVoiceUnsupported;
    }
    return;
  }
  const utterance = new window.SpeechSynthesisUtterance(phrase);
  utterance.lang = "fr-FR";
  utterance.onerror = () => {
    if (notice) {
      notice.hidden = false;
      notice.textContent = copy.bookingVoiceUnsupported;
    }
  };
  try {
    window.speechSynthesis.cancel();
    window.speechSynthesis.speak(utterance);
  } catch {
    if (notice) {
      notice.hidden = false;
      notice.textContent = copy.bookingVoiceUnsupported;
    }
  }
  if (notice) {
    notice.hidden = false;
    notice.textContent = copy.bookingVoiceDemoPlayed;
  }
}

async function escalateCurrentBooking() {
  if (!currentBooking) return;
  const buttons = bookingTracking.querySelectorAll("button");
  buttons.forEach((button) => { button.disabled = true; });
  try {
    const data = await postJson(
      `/api/bookings/${encodeURIComponent(currentBooking.id)}/escalate`,
      {},
    );
    currentBooking.escalated = data.escalated;
    currentBooking.contactPhone = data.contact_phone;
    currentBooking.automationEvents = data.automation_events || [];
    renderBookingPending();
    speakEscalation();
  } catch {
    renderBookingPending();
    const notice = document.createElement("p");
    notice.textContent = copy.bookingError;
    bookingTracking.appendChild(notice);
  }
}

async function respondToCurrentBooking(decision) {
  if (!currentBooking) return;
  bookingTracking.querySelectorAll("button").forEach((button) => { button.disabled = true; });
  try {
    const data = await postJson(
      `/api/bookings/${encodeURIComponent(currentBooking.id)}/response`,
      { decision },
    );
    currentBooking.status = data.status;
    if (data.status === "accepted") {
      stopBookingStatusPolling();
      renderBookingAccepted();
      setBookingPending(false);
      addMessage(copy.bookingAcceptedTitle, "bot");
      return;
    }

    stopBookingStatusPolling();
    addMessage(copy.bookingDeclined, "bot");
    const nextIndex = currentBookingIndex + 1;
    if (nextIndex < activeMatches.length) {
      addMessage(copy.bookingNext, "bot");
      await startBooking(
        nextIndex,
        activeMatches[nextIndex].available_slots?.[0]?.starts_at,
      );
      return;
    }
    bookingTracking.innerHTML = `
      <h4>${escapeHtml(copy.bookingFallback)}</h4>
      ${teleconsultFallbackHtml()}
    `;
    bookingTracking.hidden = false;
    results.innerHTML = teleconsultFallbackHtml();
    setBookingPending(false);
  } catch {
    renderBookingPending();
    const notice = document.createElement("p");
    notice.textContent = copy.bookingError;
    bookingTracking.appendChild(notice);
  }
}

function prepareInsuranceSummary() {
  if (!currentBooking || currentBooking.status !== "accepted") return;
  const content = [
    copy.bookingInsurance,
    copy.bookingAcceptedTitle,
    `${currentBooking.practitioner.name} — ${currentRequest.location || ""}`,
    new Date().toLocaleString(locale),
    "",
    copy.bookingInsuranceDisclaimer,
    copy.bookingPaymentNotice,
  ].join("\n");
  const url = URL.createObjectURL(new Blob([content], { type: "text/plain;charset=utf-8" }));
  const link = document.createElement("a");
  link.href = url;
  link.download = "mybakup-recapitulatif-mutuelle.txt";
  link.click();
  window.setTimeout(() => URL.revokeObjectURL(url), 1000);
}

bookingTracking.addEventListener("click", (event) => {
  const button = event.target.closest("button[data-booking-action]");
  if (!button) return;
  if (button.dataset.bookingAction === "escalate") void escalateCurrentBooking();
  if (button.dataset.bookingAction === "accept") void respondToCurrentBooking("accepted");
  if (button.dataset.bookingAction === "decline") void respondToCurrentBooking("declined");
  if (button.dataset.bookingAction === "payment") {
    const notice = bookingTracking.querySelector("[data-payment-notice]");
    if (notice) notice.hidden = false;
  }
  if (button.dataset.bookingAction === "insurance") prepareInsuranceSummary();
  if (button.dataset.bookingAction === "calendar") downloadCalendarEvent();
});

async function runMatch() {
  setBusy(true, copy.loadingMatch);
  try {
    const data = await postJson("/api/match", { request: currentRequest });
    if (data.emergency) {
      renderEmergency(data.emergency_numbers || []);
    } else if (data.status === "security_blocked") {
      securityBlocked = true;
      renderNoPractitioners(data.chat_message || copy.gpsBlocked, false, false);
    } else {
      renderResults(data);
      if (data.chat_message) {
        addMessage(data.chat_message, "bot");
      } else if (data.results?.length) {
        addMessage(copy.complete, "bot");
      }
    }
  } catch (error) {
    results.hidden = false;
    results.className = "results-state";
    results.textContent = `${copy.network} (${error.name === "AbortError" ? copy.timeout : copy.apiUnavailable})`;
  } finally {
    setBusy(false, "");
  }
}

async function submitGpsResult(gpsVerified, coords = null, showBlockedMessage = true) {
  setBusy(true, copy.gpsValidating);
  try {
    const data = await postJson("/api/intake", {
      message: gpsVerified ? "Validation GPS de ma nouvelle position" : "Refus de la validation GPS",
      request: currentRequest,
      gps_verified: gpsVerified,
      coords,
      interface_language: explicitInterfaceLanguage,
      eco_mode: ecoMode,
    });
    applyDetectedLanguage(data);
    currentRequest = data.intake;

    if (data.status === "security_blocked") {
      securityBlocked = true;
      if (showBlockedMessage) addMessage(data.chat_message, "bot");
      renderNoPractitioners(data.results_status_message, false, false);
      return;
    }

    if (data.status === "destination_unavailable") {
      renderNoPractitioners(data.chat_message);
      return;
    }

    if (data.status === "active") {
      addMessage(`${copy.gpsValidated} ${copy.gpsMatch}`, "bot");
      await runMatch();
    }
  } catch {
    if (!gpsVerified) {
      securityBlocked = true;
      renderNoPractitioners(copy.gpsBlocked, false, false);
    } else {
      currentRequest = {
        ...currentRequest,
        status: "security_blocked",
        security_blocked: true,
        gps_verified: false,
      };
      showGpsBlockedMessage(copy.gpsError);
    }
  } finally {
    setBusy(false, "");
  }
}

results.addEventListener("click", (event) => {
  if (!event.target.closest("[data-gps-retry]")) return;
  triggerNativeGps();
});

function triggerNativeGps() {
  if (!navigator.geolocation) {
    rejectGps(copy.gpsUnsupported);
    return;
  }
  gpsAttemptCount += 1;
  renderGpsWaiting();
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
          1: copy.gpsDenied,
          2: copy.gpsUnavailable,
          3: copy.gpsTimeout,
        };
        if (error.code === 3 && gpsAttemptCount === 1) {
          renderGpsRetry();
          return;
        }
        rejectGps(errorMessages[error.code] || copy.gpsError);
      },
      {
        enableHighAccuracy: true,
        timeout: 35000,
      },
    );
  } catch {
    rejectGps(copy.gpsError);
  }
}

function rejectGps(reason) {
  showGpsBlockedMessage(reason);
  submitGpsResult(false, null, false);
}

function showGpsBlockedMessage(reason = "") {
  securityBlocked = true;
  addMessage(`${reason ? `${reason} ` : ""}${copy.gpsBlocked}`, "bot");
  renderNoPractitioners(copy.gpsBlocked, false, false);
}

async function submitMessage(text, displayText = text, locationDetails = null) {
  if (!text.trim() || busy) return;
  const submittedText = text.trim();
  if (currentBooking && currentBooking.status !== "pending") {
    currentBooking = null;
    currentBookingIndex = -1;
    bookingTracking.hidden = true;
    bookingTracking.innerHTML = "";
    document.querySelectorAll(".journey li").forEach((step) => {
      step.classList.remove("is-current");
      step.removeAttribute("aria-current");
    });
  }
  activeMatches = [];
  input.value = "";
  input.placeholder = copy.placeholder;
  stopDictation();
  if (securityBlocked) {
    addMessage(displayText, "user");
    quickStarts.hidden = true;
    hideQuickReplies();
    addMessage(
      copy.gpsBlocked,
      "bot",
    );
    renderNoPractitioners(
      copy.gpsBlocked,
    );
    return;
  }
  addMessage(displayText, "user");
  quickStarts.hidden = true;
  hideQuickReplies();
  const typedNoForPendingSwitch =
    currentRequest.status === "pending_context_switch"
    && /^(?:non|no|nao|nein|لا)(?:\b|[\s,.!]|$)/i.test(submittedText);
  setBusy(true, copy.loadingIntake);

  try {
    const data = await postJson("/api/intake", {
      message: submittedText,
      request: currentRequest,
      reset: false,
      eco_mode: ecoMode,
      interface_language: explicitInterfaceLanguage,
      ...(locationDetails ? {
        detected_city: locationDetails.city,
        detected_country: locationDetails.country,
        detected_address: locationDetails.address,
        coords: locationDetails.coords,
      } : {}),
    });
    applyDetectedLanguage(data);
    currentRequest = data.intake;

    if (data.service_area) {
      addMessage(copy.serviceAreaAvailable.replace("{area}", data.service_area), "bot");
    }
    if (data.chat_message) {
      addMessage(data.chat_message, "bot");
    }

    if (data.status === "security_blocked") {
      securityBlocked = true;
      renderNoPractitioners(data.results_status_message, false, false);
      return;
    }

    if (data.status === "destination_unavailable") {
      renderNoPractitioners(data.chat_message);
      return;
    }

    if (Array.isArray(data.quick_replies) && data.quick_replies.length) {
      showQuickReplies(data.quick_replies, data.quick_reply_actions || []);
    } else {
      hideQuickReplies();
    }

    if (data.action === "trigger_native_gps") {
      hideQuickReplies();
      gpsAttemptCount = 0;
      triggerNativeGps();
      return;
    }
    if (typedNoForPendingSwitch) {
      gpsAttemptCount = 0;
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
        false,
      );
      return;
    }

    if (data.action === "extract_and_match") {
      await runMatch();
      return;
    }

    if (data.intake.emergency) {
      renderEmergency(data.emergency_numbers || []);
      addMessage(copy.emergencyChat, "bot");
      return;
    }

    emergencyBanner.hidden = true;
    results.hidden = false;

    if (data.missing_questions?.length) {
      const question = data.missing_questions[0];
      if (!data.chat_message) addMessage(question.question, "bot");
      results.hidden = true;
      results.textContent = "";
      if (question.field === "delay" && !data.quick_replies?.length) {
        showQuickReplies([
          copy.quickImmediate,
          copy.quickFiveHours,
          copy.quickToday,
          copy.quickTomorrow,
        ]);
      }
      return;
    }

    await runMatch();
  } catch (error) {
    addMessage(copy.unavailable, "bot");
    results.hidden = false;
    results.className = "results-state";
    results.textContent = `${copy.network} (${error.name === "AbortError" ? copy.timeout : copy.apiUnavailable})`;
  } finally {
    setBusy(false, "");
  }
}

function detectCityFromGps() {
  if (!navigator.geolocation) {
    addMessage(copy.gpsUnsupported, "bot");
    return;
  }
  addMessage(copy.locationGpsWaiting, "bot");
  navigator.geolocation.getCurrentPosition(
    async ({ coords }) => {
      try {
        const query = new URLSearchParams({
          lat: String(coords.latitude),
          lon: String(coords.longitude),
        });
        const response = await fetch(
          `${API_BASE}/api/location/reverse-geocode?${query.toString()}`,
        );
        if (!response.ok) throw new Error(`Location lookup failed (${response.status})`);
        const place = await response.json();
        const detectedCity = place.detected_city || place.city;
        if (typeof detectedCity !== "string" || !detectedCity.trim()) {
          throw new Error("Location lookup returned no city");
        }
        const address = place.address || detectedCity;
        const displayText = copy.locationDetected.replace("{address}", address);
        void submitMessage(place.city || detectedCity, displayText, {
          city: detectedCity,
          country: place.detected_country || place.country || "",
          address,
          coords: { lat: coords.latitude, lon: coords.longitude },
        });
      } catch {
        addMessage(copy.locationGpsError, "bot");
        input.placeholder = copy.locationPlaceholder;
        input.focus();
      }
    },
    (error) => {
      const message = error.code === error.PERMISSION_DENIED
        ? copy.gpsDenied
        : error.code === error.POSITION_UNAVAILABLE
          ? copy.gpsUnavailable
          : error.code === error.TIMEOUT
            ? copy.gpsTimeout
            : copy.gpsError;
      addMessage(message, "bot");
      input.placeholder = copy.locationPlaceholder;
      input.focus();
    },
    { enableHighAccuracy: true, timeout: 35000, maximumAge: 60000 },
  );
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
  const action = button.dataset.replyAction;
  hideQuickReplies();
  if (action === "detect_location") {
    quickStarts.hidden = true;
    detectCityFromGps();
    return;
  }
  if (action === "enter_location") {
    quickStarts.hidden = true;
    input.placeholder = copy.locationPlaceholder;
    input.focus();
    return;
  }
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

quickStarts.addEventListener("click", (event) => {
  const button = event.target.closest("button[data-quick-start]");
  if (!button || busy) return;
  const prompt = copy.quickStartPrompts[button.dataset.quickStart];
  if (prompt) void submitMessage(prompt);
});

ecoToggle.addEventListener("click", () => {
  ecoMode = !ecoMode;
  mapEcoExpanded = !ecoMode;
  document.body.classList.toggle("eco-mode", ecoMode);
  try {
    localStorage.setItem("mybakup-eco-mode", String(ecoMode));
  } catch {
    // Keep the current mode active for this page even if storage is unavailable.
  }
  renderEcoToggle();
});

textSizeRange.addEventListener("input", () => {
  accessibilityPreferences.textScale = Number(textSizeRange.value);
  saveAccessibilityPreferences();
});

contrastRange.addEventListener("input", () => {
  accessibilityPreferences.contrast = Number(contrastRange.value);
  saveAccessibilityPreferences();
});

readableFontToggle.addEventListener("change", () => {
  accessibilityPreferences.readableFont = readableFontToggle.checked;
  saveAccessibilityPreferences();
});

accessibilityReset.addEventListener("click", () => {
  accessibilityPreferences = { textScale: 100, contrast: 100, readableFont: false };
  saveAccessibilityPreferences();
});

document.addEventListener("click", (event) => {
  if (accessibilityMenu.open && !accessibilityMenu.contains(event.target)) {
    accessibilityMenu.open = false;
  }
});

document.addEventListener("keydown", (event) => {
  if (event.key === "Escape" && accessibilityMenu.open) {
    accessibilityMenu.open = false;
    accessibilityMenu.querySelector("summary").focus();
  }
});

dictationButton.addEventListener("pointerdown", (event) => {
  if (event.button !== undefined && event.button !== 0) return;
  try {
    dictationButton.setPointerCapture(event.pointerId);
  } catch {
    // Pointer capture is unavailable in a few older browsers.
  }
  pressTimer = window.setTimeout(() => {
    pressTimer = null;
    longPressStarted = true;
    startDictation();
  }, 300);
});

function finishVoicePress(suppressClick) {
  if (pressTimer !== null) {
    window.clearTimeout(pressTimer);
    pressTimer = null;
  }
  if (!longPressStarted) return;
  longPressStarted = false;
  if (isDictating) stopDictation();
  ignoreNextVoiceClick = suppressClick;
}

dictationButton.addEventListener("pointerup", () => finishVoicePress(true));
dictationButton.addEventListener("pointercancel", () => finishVoicePress(false));

dictationButton.addEventListener("click", () => {
  if (ignoreNextVoiceClick) {
    ignoreNextVoiceClick = false;
    return;
  }
  if (isDictating) stopDictation();
  else startDictation();
});

languageSelect.addEventListener("change", () => {
  explicitInterfaceLanguage = languageSelect.value;
  applyLocale(languageSelect.value);
  addMessage(copy.languageChanged, "bot");
});

document.querySelector(".menu-toggle").addEventListener("click", (event) => {
  const menu = document.querySelector("#nav-links");
  const open = menu.classList.toggle("open");
  event.currentTarget.setAttribute("aria-expanded", String(open));
});
