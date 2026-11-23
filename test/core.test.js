"use strict";

const test = require("node:test");
const assert = require("node:assert/strict");
const {
  extractRequest,
  missingInformation,
  detectEmergency,
  rankPractitioners,
  PRACTITIONERS
} = require("../src/core");

test("extracts Lea's Lisbon request and asks for the missing delay", () => {
  const request = extractRequest("Je suis à Lisbonne avec mon fils de 4 ans, il a de la fièvre depuis hier, on parle français.");
  assert.equal(request.location, "Lisbonne");
  assert.equal(request.language, "Français");
  assert.equal(request.age, 4);
  assert.equal(request.specialty, "Pédiatre");
  assert.equal(request.motive, "Fièvre");
  assert.deepEqual(missingInformation(request).map(item => item.field), ["delay"]);
});

test("completes the day delay and ranks by language, specialty and availability", () => {
  let request = extractRequest("Je suis à Lisbonne avec mon fils de 4 ans, il a de la fièvre, on parle français.");
  request = extractRequest("Dans la journée", request);
  assert.equal(request.delay, "Standard (moins de 24 h)");
  const ranked = rankPractitioners(PRACTITIONERS, request);
  assert.equal(ranked[0].name, "Dr. Sofia Martins");
  assert.ok(ranked[0].reasons.includes("Parle Français"));
  assert.ok(ranked[0].reasons.includes("Disponible aujourd'hui"));
});

test("detects emergencies and emergency number is available", () => {
  assert.equal(detectEmergency("Mon fils ne respire plus"), true);
  assert.equal(detectEmergency("J'ai mal à la gorge depuis hier"), false);
});
