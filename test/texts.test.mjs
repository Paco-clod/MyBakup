import assert from "node:assert/strict";
import { readFile } from "node:fs/promises";
import test from "node:test";

const source = await readFile(new URL("../public/texts.js", import.meta.url), "utf8");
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
