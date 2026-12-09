import assert from "node:assert/strict";
import { readFile } from "node:fs/promises";
import test from "node:test";

const source = await readFile(new URL("../public/texts.js", import.meta.url), "utf8");
const appSource = await readFile(new URL("../public/app.js", import.meta.url), "utf8");
const htmlSource = await readFile(new URL("../public/index.html", import.meta.url), "utf8");
const styleSource = await readFile(new URL("../public/styles.css", import.meta.url), "utf8");
const { texts } = await import(
  `data:text/javascript;base64,${Buffer.from(source).toString("base64")}`,
);

test("quick-start, eco, appointment and handover copy exists in every locale", () => {
  const requiredKeys = [
    "ecoToggle",
    "ecoBadge",
    "skipToRequest",
    "accessibilityMenu",
    "accessibilityOptions",
    "textSize",
    "contrastReadability",
    "accessibilityReset",
    "textSmaller",
    "textStandard",
    "textLarger",
    "textLargest",
    "readableFont",
    "highContrast",
    "quickStartLabel",
    "quickStartFever",
    "quickStartDental",
    "quickStartGeneral",
    "quickStartEmergency",
    "slotCaption",
    "addCalendar",
    "liaisonTitle",
    "liaisonDisclaimer",
    "liaisonOriginal",
    "locationGpsWaiting",
    "locationDetected",
    "serviceAreaAvailable",
    "locationGpsError",
    "locationPlaceholder",
    "bookingAutomationTitle",
    "bookingAutomationDisclaimer",
    "bookingTimelineT0",
    "bookingTimelineScheduled",
    "bookingTimelineWhatsapp",
    "bookingTimelineCall",
    "bookingEscalationStatus",
    "bookingEscalate",
    "bookingVoiceUnsupported",
    "bookingVoiceDemoPlayed",
    "mapDescription",
    "mapShow",
    "mapHide",
    "mapSelect",
  ];

  for (const [locale, copy] of Object.entries(texts)) {
    for (const key of requiredKeys) {
      assert.equal(typeof copy[key], "string", `${locale}.${key} must be translated`);
    }
    assert.deepEqual(
      Object.keys(copy.quickStartPrompts).sort(),
      ["dental", "emergency", "fever", "general"],
      `${locale} must define every quick-start prompt`,
    );
  }
});

test("location actions, server escalation and accessibility sliders are wired", () => {
  assert.match(htmlSource, /id="text-size-range"[^>]*min="90"[^>]*max="140"[^>]*step="5"/);
  assert.match(htmlSource, /id="contrast-range"[^>]*min="100"[^>]*max="150"[^>]*step="10"/);
  assert.match(appSource, /\/api\/location\/reverse-geocode\?/);
  assert.match(appSource, /timeout: 35000/);
  assert.match(appSource, /bookingAutomationTitle/);
  assert.match(appSource, /\/api\/bookings\/\$\{encodeURIComponent\(currentBooking\.id\)\}/);
  assert.match(appSource, /bookingCallScript/);
  assert.doesNotMatch(appSource, /https:\/\/wa\.me\//);
  assert.doesNotMatch(appSource, /href="tel:\$\{escapeHtml\(phone\)\}"/);
});

test("Leaflet map is bound to GeoJSON recommendations and can be collapsed in eco mode", () => {
  assert.match(htmlSource, /leaflet@1\.9\.4\/dist\/leaflet\.css/);
  assert.match(htmlSource, /leaflet@1\.9\.4\/dist\/leaflet\.js/);
  assert.match(htmlSource, /id="practitioner-map"/);
  assert.match(appSource, /patient_location_geojson/);
  assert.match(appSource, /practitioners_geojson/);
  assert.match(appSource, /fitBounds/);
  assert.match(appSource, /mapEcoExpanded/);
});

test("interface language is distinct from the practitioner's requested language", () => {
  assert.match(appSource, /interface_language: explicitInterfaceLanguage/);
  assert.match(appSource, /!explicitInterfaceLanguage/);
});

test("the assistant grid collapses to a single column on narrow screens", () => {
  assert.match(styleSource, /@media \(max-width: 900px\)[\s\S]*?\.assistant-grid[\s\S]*?flex-direction: column !important/);
});
