"""Fournisseur déterministe reproduisant les règles du prototype Node."""

import re
import unicodedata
from pathlib import Path
from typing import Any

import yaml

from app.intake.provider import LLMProvider
from app.referentials import load_cities, load_motif_specialties, resolve_covered_location
from app.schemas import IntakeResult

CONFIG_DIR = Path(__file__).resolve().parents[2] / "config"

LANGUAGE_ALIASES = {
    "fr": (
        "francais",
        "french",
        "français",
        "on parle francais",
        "on parle français",
        "je parle francais",
        "we speak francais",
        "parlant français",
    ),
    "en": ("anglais", "english", "we speak english"),
    "es": ("espagnol", "espanol", "spanish", "hablamos español"),
    "it": ("italien", "italiano", "italian"),
    "pt": ("portugais", "portuguese", "portugues"),
}

MOCK_TRANSLATIONS = {
    "fr": {
        "delay_question": (
            "Pour quand souhaitez-vous ce rendez-vous (tout de suite, dans les 5 heures, "
            "dans la journée, ou un créneau précis) ?"
        ),
        "delay_replies": ["Tout de suite (< 1h)", "Dans les 5 heures", "Dans la journée", "Demain"],
        "location_question": "Dans quelle ville êtes-vous actuellement ?",
        "unsupported_destination": (
            "Désolé, {city} n'est pas encore couvert par notre réseau de praticiens locaux."
        ),
        "gps_blocked": (
            "Demande non validée : changement de position non vérifié. "
            "Cliquez sur « Nouvelle demande » pour recommencer."
        ),
        "no_results": (
            "Votre demande est complète, mais aucun praticien local ne correspond "
            "exactement à ces critères pour le moment."
        ),
        "network_error": (
            "Impossible de joindre l’API. Le service peut être démarré ou indisponible."
        ),
        "emergency_title": "Urgence détectée",
        "emergency_instruction": (
            "Appelez immédiatement les numéros ci-dessous. "
            "Ne cherchez pas de praticien sur cette page."
        ),
        "emergency_numbers": "Numéros d’urgence :",
        "results_heading": "Professionnels recommandés",
        "select_practitioner": "Sélectionner ce praticien",
        "selected": "Sélectionné",
        "spoken_language": "Langue parlée",
        "other_languages": "Autres langues parlées",
    },
    "en": {
        "delay_question": (
            "When would you like this appointment (right away, within 5 hours, today, "
            "or at a specific time)?"
        ),
        "delay_replies": ["Right away (< 1h)", "Within 5 hours", "Today", "Tomorrow"],
        "location_question": "Which city are you currently in?",
        "unsupported_destination": (
            "Sorry, {city} is not yet covered by our local practitioner network."
        ),
        "gps_blocked": (
            "Request not validated: the location change could not be verified. "
            "Click “New request” to start again."
        ),
        "no_results": "No local practitioners are available for these exact criteria.",
        "network_error": "Unable to reach the API. The service may be stopped or unavailable.",
        "emergency_title": "Emergency detected",
        "emergency_instruction": (
            "Call the numbers below immediately. Do not search for a practitioner on this page."
        ),
        "emergency_numbers": "Emergency numbers:",
        "results_heading": "Recommended professionals",
        "select_practitioner": "Select this practitioner",
        "selected": "Selected",
        "spoken_language": "Spoken language",
        "other_languages": "Other languages spoken",
    },
    "es": {
        "delay_question": (
            "¿Para cuándo desea esta cita (ahora mismo, dentro de 5 horas, durante el día "
            "o en un horario concreto)?"
        ),
        "delay_replies": ["Ahora mismo (< 1 h)", "Dentro de 5 horas", "Durante el día", "Mañana"],
        "location_question": "¿En qué ciudad se encuentra actualmente?",
        "unsupported_destination": (
            "Lo sentimos, nuestra red de profesionales locales aún no cubre {city}."
        ),
        "gps_blocked": (
            "Solicitud no validada: no se pudo verificar el cambio de ubicación. "
            "Haga clic en «Nueva solicitud» para empezar de nuevo."
        ),
        "no_results": "No hay profesionales locales disponibles para estos criterios exactos.",
        "network_error": (
            "No se puede conectar con la API. El servicio puede estar detenido o no disponible."
        ),
        "emergency_title": "Emergencia detectada",
        "emergency_instruction": (
            "Llame inmediatamente a los números indicados. No busque un profesional en esta página."
        ),
        "emergency_numbers": "Números de emergencia:",
        "results_heading": "Profesionales recomendados",
        "select_practitioner": "Seleccionar a este profesional",
        "selected": "Seleccionado",
        "spoken_language": "Idioma hablado",
        "other_languages": "Otros idiomas hablados",
    },
    "it": {
        "delay_question": (
            "Per quando desidera questo appuntamento (subito, entro 5 ore, in giornata "
            "o in una fascia oraria precisa)?"
        ),
        "delay_replies": ["Subito (< 1 ora)", "Entro 5 ore", "In giornata", "Domani"],
        "location_question": "In quale città si trova attualmente?",
        "unsupported_destination": (
            "Spiacenti, {city} non è ancora coperta dalla nostra rete di professionisti locali."
        ),
        "gps_blocked": (
            "Richiesta non convalidata: non è stato possibile verificare il cambio di posizione. "
            "Fai clic su «Nuova richiesta» per ricominciare."
        ),
        "no_results": "Nessun professionista locale è disponibile per questi criteri esatti.",
        "network_error": (
            "Impossibile raggiungere l’API. Il servizio potrebbe essere "
            "arrestato o non disponibile."
        ),
        "emergency_title": "Emergenza rilevata",
        "emergency_instruction": (
            "Chiama subito i numeri indicati. Non cercare un professionista su questa pagina."
        ),
        "emergency_numbers": "Numeri di emergenza:",
        "results_heading": "Professionisti consigliati",
        "select_practitioner": "Seleziona questo professionista",
        "selected": "Selezionato",
        "spoken_language": "Lingua parlata",
        "other_languages": "Altre lingue parlate",
    },
    "pt": {
        "delay_question": (
            "Para quando deseja esta consulta (imediatamente, dentro de 5 horas, durante "
            "o dia ou num horário específico)?"
        ),
        "delay_replies": ["Imediatamente (< 1 h)", "Dentro de 5 horas", "Durante o dia", "Amanhã"],
        "location_question": "Em que cidade se encontra atualmente?",
        "unsupported_destination": (
            "Lamentamos, {city} ainda não está coberta pela nossa rede de profissionais locais."
        ),
        "gps_blocked": (
            "Pedido não validado: não foi possível verificar a alteração da localização. "
            "Clique em «Novo pedido» para recomeçar."
        ),
        "no_results": "Não há profissionais locais disponíveis para estes critérios exatos.",
        "network_error": (
            "Não foi possível contactar a API. O serviço pode estar parado ou indisponível."
        ),
        "emergency_title": "Emergência detetada",
        "emergency_instruction": (
            "Ligue imediatamente para os números abaixo. Não procure um profissional nesta página."
        ),
        "emergency_numbers": "Números de emergência:",
        "results_heading": "Profissionais recomendados",
        "select_practitioner": "Selecionar este profissional",
        "selected": "Selecionado",
        "spoken_language": "Idioma falado",
        "other_languages": "Outros idiomas falados",
    },
    "de": {
        "delay_question": (
            "Wann möchten Sie den Termin (sofort, innerhalb von 5 Stunden, heute oder "
            "zu einer bestimmten Zeit)?"
        ),
        "delay_replies": ["Sofort (< 1 Std.)", "Innerhalb von 5 Stunden", "Heute", "Morgen"],
        "location_question": "In welcher Stadt befinden Sie sich derzeit?",
        "unsupported_destination": (
            "Leider wird {city} noch nicht von unserem lokalen Ärztenetzwerk abgedeckt."
        ),
        "gps_blocked": (
            "Anfrage nicht bestätigt: Der Standortwechsel konnte nicht überprüft werden. "
            "Klicken Sie auf „Neue Anfrage“, um neu zu beginnen."
        ),
        "no_results": "Für diese genauen Kriterien sind keine lokalen Fachkräfte verfügbar.",
        "network_error": (
            "Die API ist nicht erreichbar. Der Dienst ist möglicherweise "
            "gestoppt oder nicht verfügbar."
        ),
        "emergency_title": "Notfall erkannt",
        "emergency_instruction": (
            "Rufen Sie sofort die unten angegebenen Nummern an. "
            "Suchen Sie auf dieser Seite nicht nach einer Fachkraft."
        ),
        "emergency_numbers": "Notrufnummern:",
        "results_heading": "Empfohlene Fachkräfte",
        "select_practitioner": "Diese Fachkraft auswählen",
        "selected": "Ausgewählt",
        "spoken_language": "Gesprochene Sprache",
        "other_languages": "Weitere gesprochene Sprachen",
    },
    "ar": {
        "delay_question": "متى ترغب في هذا الموعد (فورًا، خلال 5 ساعات، اليوم، أم في وقت محدد)؟",
        "delay_replies": ["فورًا (أقل من ساعة)", "خلال 5 ساعات", "اليوم", "غدًا"],
        "location_question": "في أي مدينة تقيم حاليًا؟",
        "unsupported_destination": (
            "عذرًا، لا تشمل شبكة مقدمي الرعاية المحليين لدينا مدينة {city} حتى الآن."
        ),
        "gps_blocked": (
            "لم يتم التحقق من الطلب: تعذر تأكيد تغيير الموقع. "
            "انقر على «طلب جديد» للبدء من جديد."
        ),
        "no_results": "لا يتوفر مقدمو رعاية محليون لهذه المعايير المحددة.",
        "network_error": "تعذر الاتصال بواجهة برمجة التطبيقات. قد تكون الخدمة متوقفة أو غير متاحة.",
        "emergency_title": "تم اكتشاف حالة طارئة",
        "emergency_instruction": "اتصل فورًا بالأرقام أدناه. لا تبحث عن مقدم رعاية في هذه الصفحة.",
        "emergency_numbers": "أرقام الطوارئ:",
        "results_heading": "مقدمو الرعاية الموصى بهم",
        "select_practitioner": "اختر مقدم الرعاية هذا",
        "selected": "تم الاختيار",
        "spoken_language": "اللغة التي يتحدث بها",
        "other_languages": "لغات أخرى يتحدث بها",
    },
}

SPECIALTY_ALIASES = {
    "pediatrics": (
        "pediatre",
        "pédiatre",
        "pour mon enfant",
        "bebe",
        "bébé",
        "baby",
        "mon fils",
        "mon fils",
    ),
    "dentist": ("dentiste", "mal aux dents", "douleur dentaire", "dent"),
    "ent": ("angine", "mal a la gorge", "sore throat", "garganta"),
    "general_practice": (
        "medecin generaliste",
        "médecin généraliste",
        "mal de gorge",
        "gros mal de gorge",
        "fievre",
        "fièvre",
    ),
    "dermatology": (
        "dermato",
        "dermatologue",
        "dermatologist",
        "peau",
        "skin",
    ),
}


def normalize(text: str) -> str:
    """Uniformise accents et casse pour rendre les règles prévisibles."""
    decomposed = unicodedata.normalize("NFD", text)
    return "".join(char for char in decomposed if not unicodedata.combining(char)).lower()


class MockProvider(LLMProvider):
    """Implémentation locale sans appel réseau ni texte envoyé à un fournisseur externe."""

    def __init__(self) -> None:
        with (CONFIG_DIR / "intake_terms.yaml").open("r", encoding="utf-8") as source:
            self.terms: dict[str, Any] = yaml.safe_load(source)

    async def extract(
        self,
        message: str,
        previous: IntakeResult | None = None,
    ) -> IntakeResult:
        previous = previous or IntakeResult()
        value = normalize(message)
        cities = load_cities()

        location = previous.location
        country = previous.country
        for city, details in cities.items():
            aliases = [normalize(alias) for alias in details["aliases"]]
            if any(alias in value for alias in aliases):
                location = city
                country = details["country"]
                break
        for suburb in ("Pontoise", "Cergy"):
            if normalize(suburb) in value:
                location = "Paris"
                country = cities["Paris"]["country"]
                break
        if location:
            location, country, _ = resolve_covered_location(
                location, country, message
            )

        language = previous.language
        language_confirmed = previous.language_confirmed
        confidence: dict[str, float] = {}
        for label, aliases in LANGUAGE_ALIASES.items():
            if any(normalize(alias) in value for alias in aliases):
                language = label
                language_confirmed = True
                confidence["language"] = 0.9
                break

        motive = previous.motive
        for label, aliases in self.terms["motives"].items():
            if any(normalize(alias) in value for alias in aliases):
                motive = label
                confidence["motive"] = 0.85
                break

        specialty = previous.specialty
        for code, aliases in SPECIALTY_ALIASES.items():
            if any(normalize(alias) in value for alias in aliases):
                specialty = code
                confidence["specialty"] = 0.9
                break

        age = previous.age
        age_match = re.search(
            r"(?:fils|garcon|enfant|child|son).{0,20}?(\d{1,2})\s*(?:ans|years)",
            value,
        )
        if age_match:
            age = int(age_match.group(1))
            confidence["age"] = 0.9

        for_who = previous.for_who
        if re.search(r"\b(fils|garcon|enfant|mineur|child|son)\b", value):
            for_who = f"Mineur, {age} ans" if age is not None else "Enfant"
            confidence["for_who"] = 0.85
        elif re.search(r"\b(moi|je|myself)\b", value):
            for_who = "Adulte"

        patient_relation = previous.patient_relation
        if re.search(r"\b(fils|garcon|enfant|bebe|daughter|son|child)\b", value):
            patient_relation = "child"

        delay = previous.delay
        normalized_delays = {
            "1h": (
                "tout de suite",
                "right away",
                "right now",
                "ahora mismo",
                "subito",
                "imediatamente",
            ),
            "5h": ("5 heu", "5h", "5 heures"),
            "demain": ("demain", "tomorrow", "mañana", "domani", "amanhã"),
        }
        for delay_label, aliases in normalized_delays.items():
            if any(normalize(alias) in value for alias in aliases):
                delay = delay_label
                confidence["delay"] = 0.95
                break

        for label, aliases in self.terms["delays"].items():
            if delay is None and any(normalize(alias) in value for alias in aliases):
                delay = label
                confidence["delay"] = 0.9
                break

        mapping = load_motif_specialties()
        pediatric_terms = (
            "pour mon enfant",
            "pour mon fils",
            "pour ma fille",
            "mon bebe",
            "mon bébé",
            "baby",
            "fils",
            "fille",
            "enfant",
            "bébé",
            "bebe",
        )
        dermatology_requested = any(
            normalize(alias) in value
            for alias in SPECIALTY_ALIASES["dermatology"]
        )
        if dermatology_requested:
            specialty = "dermatology"
        elif any(term in value for term in pediatric_terms):
            specialty = "pediatrics"
        elif (
            previous.specialty == "pediatrics"
            and motive == "Fièvre"
            and not any(
                explicit in value
                for explicit in (
                    "mal aux dents",
                    "dermato",
                    "dermatologue",
                    "mal de gorge",
                    "angine",
                )
            )
        ):
            specialty = "pediatrics"
        elif motive in mapping:
            specialty = mapping[motive][0]

        return IntakeResult(
            location=location,
            country=country,
            language=language,
            for_who=for_who,
            age=age,
            motive=motive,
            specialty=specialty,
            delay=delay,
            emergency=False,
            confiance=confidence,
            patient_relation=patient_relation,
            language_confirmed=language_confirmed,
            preferred_language=language,
        )
