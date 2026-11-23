"use strict";

const LOCATIONS = {
  lisbonne: { city: "Lisbonne", country: "Portugal", emergency: ["112"], latitude: 38.7223, longitude: -9.1393 },
  portugal: { city: "Lisbonne", country: "Portugal", emergency: ["112"], latitude: 38.7223, longitude: -9.1393 },
  lisbon: { city: "Lisbonne", country: "Portugal", emergency: ["112"], latitude: 38.7223, longitude: -9.1393 },
  paris: { city: "Paris", country: "France", emergency: ["112", "15", "18"], latitude: 48.8566, longitude: 2.3522 }
};

const PRACTITIONERS = [
  { id: "pt-1", name: "Dr. Sofia Martins", specialty: "Pédiatre", languages: ["Français", "Portugais", "Anglais"], city: "Lisbonne", country: "Portugal", address: "Rua da Esperança, 12", latitude: 38.7280, longitude: -9.1480, availability: "Aujourd'hui", experienceYears: 14, availableToday: true },
  { id: "pt-2", name: "Dr. Miguel Rocha", specialty: "Pédiatre", languages: ["Portugais", "Anglais"], city: "Lisbonne", country: "Portugal", address: "Avenida de Roma, 40", latitude: 38.7443, longitude: -9.1356, availability: "Demain", experienceYears: 18, availableToday: false },
  { id: "pt-3", name: "Dr. Léa Bernard", specialty: "Médecin généraliste", languages: ["Français", "Anglais", "Portugais"], city: "Lisbonne", country: "Portugal", address: "Praça das Flores, 8", latitude: 38.7169, longitude: -9.1496, availability: "Aujourd'hui", experienceYears: 9, availableToday: true }
];

function normalize(text) {
  return String(text || "").normalize("NFD").replace(/[\u0300-\u036f]/g, "").toLowerCase();
}

function detectEmergency(text) {
  const value = normalize(text);
  return /\b(urgence|emergency|accident|douleur thoracique|chest pain|ne respire plus|difficulte a respirer|perte de connaissance|inconscient|hemorragie|saignement abondant)\b/.test(value);
}

function getLocation(text) {
  const value = normalize(text);
  for (const [name, location] of Object.entries(LOCATIONS)) {
    if (value.includes(name)) return { ...location };
  }
  return null;
}

function extractRequest(text, previous = {}) {
  const value = normalize(text);
  const location = getLocation(value);
  let language = previous.language || null;
  if (/\bfrancais\b|\bfrench\b/.test(value)) language = "Français";
  else if (/\banglais\b|\benglish\b/.test(value)) language = "Anglais";
  else if (/\bportugais\b|\bportuguese\b/.test(value)) language = "Portugais";

  let age = previous.age ?? null;
  const ageMatch = value.match(/(?:fils|garcon|enfant|child|son|mineur).{0,20}?(\d{1,2})\s*(?:ans|ans|years|years old|year)/);
  if (ageMatch) age = Number(ageMatch[1]);

  const emergency = detectEmergency(value) || Boolean(previous.emergency);
  let delay = previous.delay || null;
  if (/(dans les 5 heures|5 heures|5h|urgent)/.test(value)) delay = "Urgent (moins de 5 h)";
  else if (/(dans la journee|aujourd'hui|today|moins de 24|standard)/.test(value)) delay = "Standard (moins de 24 h)";

  let motive = previous.motive || null;
  if (/(fievre|fever)/.test(value)) motive = "Fièvre";
  else if (/(mal a la gorge|sore throat|angine|orc|orl)/.test(value)) motive = "Mal à la gorge";
  else if (/(douleur|pain)/.test(value) && !detectEmergency(value)) motive = "Douleur";

  let specialty = previous.specialty || null;
  if (age !== null && age < 18) specialty = "Pédiatre";
  else if (motive === "Mal à la gorge") specialty = "ORL";
  else if (motive === "Fièvre") specialty = "Médecin généraliste";

  let forWho = previous.forWho || null;
  if (/\b(fils|enfant|mineur|child|son)\b/.test(value)) forWho = age !== null ? `Mineur, ${age} ans` : "Enfant";
  else if (/\bmoi\b|\bje\b|\bmyself\b/.test(value)) forWho = "Adulte";

  return {
    location: location ? location.city : (previous.location || null),
    country: location ? location.country : (previous.country || null),
    language,
    age,
    forWho,
    motive,
    specialty,
    delay,
    emergency
  };
}

function missingInformation(request) {
  const missing = [];
  if (!request.location) missing.push({ field: "location", question: "Dans quelle ville êtes-vous actuellement ?" });
  if (!request.delay) missing.push({ field: "delay", question: "Souhaitez-vous un rendez-vous dans les 5 heures ou dans la journée ?" });
  return missing;
}

function haversineKm(a, b) {
  const toRad = value => value * Math.PI / 180;
  const dLat = toRad(b.latitude - a.latitude);
  const dLon = toRad(b.longitude - a.longitude);
  const lat1 = toRad(a.latitude);
  const lat2 = toRad(b.latitude);
  const h = Math.sin(dLat / 2) ** 2 + Math.cos(lat1) * Math.cos(lat2) * Math.sin(dLon / 2) ** 2;
  return 6371 * 2 * Math.atan2(Math.sqrt(h), Math.sqrt(1 - h));
}

function rankPractitioners(practitioners, request) {
  const center = getLocation(String(request.location || "")) || LOCATIONS.lisbonne;
  return practitioners
    .filter(practitioner => !request.country || !practitioner.country || practitioner.country === request.country)
    .map(practitioner => {
      const reasons = [];
      let score = 0;

      if (request.language && practitioner.languages.includes(request.language)) {
        score += 30;
        reasons.push(`Parle ${request.language}`);
      }
      if (request.specialty && practitioner.specialty === request.specialty) {
        score += 25;
        reasons.push(`Spécialité : ${request.specialty}`);
      } else if (!request.specialty) {
        score += 10;
      }
      if (practitioner.availableToday) {
        score += 20;
        reasons.push("Disponible aujourd'hui");
      } else if (request.delay !== "Urgent (moins de 5 h)") {
        score += 8;
      }

      const distance = haversineKm(center, practitioner);
      if (distance <= 5) {
        score += 15;
        reasons.push(`${distance.toFixed(1)} km`);
      } else if (distance <= 15) {
        score += 8;
        reasons.push(`${distance.toFixed(1)} km`);
      }

      const experience = Number(practitioner.experienceYears) || 0;
      score += Math.min(10, experience / 2);
      if (experience >= 10) reasons.push(`${experience} ans d'expérience`);

      return { ...practitioner, distanceKm: Number(distance.toFixed(1)), score: Number(score.toFixed(1)), reasons };
    })
    .sort((a, b) => b.score - a.score || a.distanceKm - b.distanceKm);
}

module.exports = {
  PRACTITIONERS,
  LOCATIONS,
  extractRequest,
  missingInformation,
  detectEmergency,
  getLocation,
  haversineKm,
  rankPractitioners
};
