# Dossier technique — AI Intake & Smart Matching MyBakup

## 1. Objet du projet

MyBakup aide un voyageur à formuler une demande de soin à l'étranger puis présente
des praticiens fictifs adaptés. Le système ne pose aucun diagnostic, ne réserve aucun
rendez-vous réel et ne remplace jamais un avis médical.

## 5.2 Comment nous avons fabriqué l'AI Intake

### Modèle et architecture hybride

Le fournisseur principal est Mistral AI avec le modèle `mistral-small-latest`, appelé
en REST asynchrone sur `/v1/chat/completions`. Le résultat est demandé au format
JSON (`response_format={"type":"json_object"}`). En parallèle, `MockProvider`
constitue un parseur déterministe local disponible sans clé ni appel réseau.

La configuration Pydantic charge `INTAKE_PROVIDER`, `MISTRAL_API_KEY`,
`MISTRAL_MODEL`, `MISTRAL_BASE_URL` (défaut `https://api.mistral.ai/v1`) et
`MISTRAL_TIMEOUT_SECONDS`. Les valeurs possibles du provider sont
`mistral` ou `mock`. Toute clé absente, erreur HTTP, délai dépassé, quota 429, réponse
JSON invalide ou sortie incohérente déclenche automatiquement le fallback local.

### Structure et contraintes

Le *System Prompt* demande une sortie strictement conforme aux champs métier.
`schemas/intake.schema.json` est validé avec `jsonschema.Draft202012Validator`, puis
Pydantic vérifie les types. Les données sont ensuite normalisées vers les référentiels
MyBakup :

- langues : `fr`, `en`, `es`, `it`, `pt`, `de`;
- spécialités : `pediatrics`, `general_practice`, `ent`, `dermatology`,
  `cardiology`, `dentist`;
- villes : `Lisbonne`, `Madrid`, `Paris`, `Rome`, `Barcelone`, etc.;
- motifs : fièvre, mal à la gorge, douleur, douleur dentaire.

Le fournisseur supporte les reformulations naturelles, le franglais et les fautes de
frappe. Les exemples sont traduits vers les codes internes, par exemple
« je parle francais » vers `fr`, « pour mon enfant » ou « bébé » vers `pediatrics`,
et « dans les 5 heu » vers une réponse sous 5 heures.
Dermatologue, dermato, peau et leurs équivalents anglais sont normalisés vers
`dermatology`; une fièvre ou angine sans mention d'enfant est normalisée vers
`general_practice`. Les formulations demain/tomorrow/mañana/domani/amanhã sont
valides comme délai, et les variantes 5 heu/5h/5 heures deviennent `5h`.

L'interface propose aussi une dictée vocale Web Speech API. Le navigateur utilise
le code linguistique synchronisé avec le sélecteur (`fr-FR`, `en-US`, `es-ES`,
`it-IT`, `pt-PT`) et écrit directement dans le formulaire. Cette assistance reste
locale côté navigateur pour la capture micro, gratuite et sans appel API applicatif.

La langue détectée pour l'interface et la langue souhaitée pour le praticien sont
deux champs distincts. La première demande fixe la langue des réponses du bot; un
changement explicite du sélecteur du header peut la remplacer via `interface_language`.
Choisir ensuite « Portugais » comme langue de consultation ne modifie que
`preferred_language` / `language` pour le matching, sans retraduire les menus ou les
réponses en cours.

Lorsque la langue n'est pas explicitement choisie, les suggestions sont ordonnées
comme suit : langue détectée dans le message, langue officielle du pays de
destination issue de `cities.yaml`, puis les autres langues sans doublon. À
Barcelone, par exemple, la question propose Français puis Espagnol avant les autres
options.

### Informations manquantes

Le service ajoute uniquement les questions utiles encore absentes : ville et délai.
Chaque réponse inclut `missing_fields` et une question ciblée. Cette information n'est
jamais remplacée par une hypothèse médicale.

### Garde-fou d'urgence

`emergency_signals.yaml` contient les signaux déterministes multilingues.
Les synonymes FR/EN/ES/IT/PT couvrent notamment douleur dans la poitrine,
chest pain, shortness of breath, can't breathe et difficulté à respirer.
`IntakeService.detect_emergency()` est exécuté avant tout appel fournisseur. En
urgence, le service renvoie les numéros locaux issus de `cities.yaml`, ne transmet
aucun praticien à l'UI et ne produit aucun diagnostic. L'évaluation courante est
effectuée sur le message courant ; elle n'est pas verrouillée par une alerte ancienne.
Un payload avec `"reset": true` ou `POST /api/reset` remet le contexte à zéro.

La gouvernance de session vérifie les changements brutaux de destination avant le
contrôle de couverture. Une recherche Lisbonne remplacée par une demande Qatar,
Doha ou Madrid demande donc d'abord si la requête concerne un proche sur place.
Une réponse négative déclenche la géolocalisation native du navigateur, avec un
délai de 35 secondes et une seule possibilité de réessai après expiration. Un refus
explicite, une position indisponible ou des coordonnées absentes/invalides ou à
plus de 250 km du centre de la destination déclenchent immédiatement
`security_blocked`, vident les praticiens et verrouillent la session jusqu'à
« Nouvelle demande ». Le fuseau déclaré par le navigateur n'est pas utilisé comme
preuve : un fuseau différent ne bloque pas une position GPS concordante.

Ce contrôle est une heuristique de cohérence géographique, pas un détecteur de VPN.
Le navigateur peut fournir des coordonnées imprécises ou falsifiées; une vérification
anti-VPN fiable nécessiterait un service de réputation réseau côté serveur, une
géolocalisation IP avec consentement et une validation légale et sécurité. Le
prototype ne prétend donc pas identifier un VPN.

### Confirmation du praticien, SLA et paiement

Le parcours métier cible est **demande → confirmation du praticien → paiement**.
Le clic « Sélectionner ce praticien » crée seulement une demande de confirmation
avec un SLA de réponse de 10 minutes. Aucun débit ni préautorisation bancaire
n'intervient avant l'acceptation explicite du praticien. En cas de refus ou de
dépassement du SLA, le parcours propose le praticien suivant, puis une alternative
de téléconsultation, sans frais engagés.

Les routes `POST /api/bookings`, `/api/bookings/{id}/escalate` et
`/api/bookings/{id}/response` fournissent les états de démonstration. Le bouton
« Simuler +10 min » enregistre côté backend les événements d'escalade WhatsApp Business
et appel vocal automatisé destinés au numéro du praticien. Dans le prototype, ces
événements sont explicitement simulés : aucun message ni appel n'est réellement envoyé.
La Web Speech API prononce localement le script de démonstration dans le navigateur du
jury; le patient ne voit aucun lien WhatsApp ou téléphone pour contacter le médecin.
Les numéros de démonstration viennent de `SLA_ESCALATION_PHONE_PRIMARY` et
`SLA_ESCALATION_PHONE_SECONDARY` et restent traités côté serveur. Les réservations sont
conservées uniquement en mémoire et ne contiennent aucune donnée médicale du patient.

Après acceptation, l'interface révèle le CTA de paiement et un récapitulatif
préparatoire mutuelle. Aucun prestataire de paiement n'est configuré : le CTA
n'effectue aucune transaction et le document généré n'est ni une facture ni une
garantie de remboursement. La mise en production exige l'intégration d'un prestataire
conforme, la gestion des autorisations éventuelles, des montants/devise et des reçus,
ainsi que la validation du délai et du processus avec les praticiens. Le « plateau
24/7 » et son délai affiché de moins de 15 minutes sont des éléments de démonstration
à confirmer contractuellement avant toute promesse de service.

Si aucun bénéficiaire ni aucune langue ne sont explicitement confirmés, l'AI Intake
pose une question courte avant le matching. Les langues proposées sont Français,
Anglais et Espagnol, avec possibilité de confirmer une autre langue à tout moment
sans déclencher de validation géographique.

## 5.3 Comment nous avons fabriqué le Smart Matching

### Architecture en deux étapes

**Étape 1 — Filtres éliminatoires.** Le moteur élimine d'abord les praticiens :

- inactifs ;
- hors de la ville demandée ;
- hors du pays demandé quand le filtre est actif ;
- dont la spécialité ne correspond pas strictement au besoin ;
- ne disposant pas de la disponibilité exigée pour une urgence, si ce filtre est activé.

Une demande `pediatrics` autorise uniquement un repli `general_practice` dans le cas
où aucun pédiatre exact n'est disponible dans la ville. Les spécialités hors sujet,
telles que cardiologie ou dentisterie, sont toujours éliminées. Pour `dentist`, seul
un praticien dentiste peut rester candidat.

**Étape 2 — Scoring pondéré.** Aucun candidat non éligible ne reçoit de points. Le
classement utilise `weights.yaml` sur une échelle totale de 100 :

| Critère | Poids |
|---|---:|
| Langue déclarée explicitement | 45 |
| Spécialité | 25 |
| Disponibilité | 15 |
| Localisation exacte | 10 |
| Expérience | 5 |

La disponibilité donne 15 points pour aujourd'hui, une fraction maîtrisée pour un
jour ultérieur hors urgence, et zéro pour une disponibilité incompatible avec une
urgence. La distance exacte utilise Haversine. L'expérience reçoit jusqu'à 5 points
avec `experienceYears / 2`, plafonné à 5.

### Neutralité géographique et culturelle

Le pays d'exercice n'influence jamais la langue. Les langues sont normalisées depuis
`languages` déclarées par le praticien. Ainsi, un praticien exercé en Espagne avec
`fr` dans ses langues reçoit 45/45 pour le français, indépendamment de sa nationalité
ou de son pays. Aucun champ nationalité n'est utilisé.

### Formule mathématique

```text
Score = points_langue
      + points_spécialité
      + points_disponibilité
      + points_localisation
      + points_expérience
```

Chaque critère vaut au maximum son poids configuré dans `weights.yaml`. Exemple réel
du Dr. Sofia Martins pour une demande pédiatrique francophone à Lisbonne :

| Critère | Calcul | Points |
|---|---|---:|
| Langue | Français déclaré | 45 |
| Spécialité | `pediatrics` exact | 25 |
| Disponibilité | Disponible aujourd'hui | 15 |
| Localisation | À environ 1 km | 10 |
| Expérience | 14 ans, `14 / 2 = 7`, plafonné à 5 | 5 |
| **Total** | | **100** |

Le moteur renvoie aussi chaque `CriterionDetail` avec points, poids, explication et
une phrase finale. C'est un *white-box scoring* auditable, visible dans chaque carte.

## 5.4 Tests et résultats d'évaluation

Les résultats ci-dessous proviennent de
`backend/scripts/run_evaluation.py`, exécuté avec les données fictives actuelles.

| Cas testé | Résultat réel | Cible |
|---|---:|---:|
| Demande Léa : pédiatre francophone sous 5 h | Top-1 valide : oui | ≥ 85 % |
| Aucune cardiologie/dentisterie en pédiatrie | 0 faux positif | 0 |
| Praticien Espagne déclarant français | 45/45 points langue | 100 % |
| Informations ville/délai manquantes | Clarifications exactes | ≥ 85 % |
| Urgence locale Lisbonne | 112 détecté | Rappel ≥ 90 % |
| Cas dentaire avec faute | `dentist`, candidats stricts | ≥ 85 % |
| FR, EN, ES, IT, PT | 5/5 normalisés | ≥ 85 % |

Résultats du benchmark réel :

| Métrique | Résultat | Cible | Statut |
|---|---:|---:|---|
| Conformité JSON Schema | 100 % | 100 % | Conforme |
| Précision Top-1 | 100 % | ≥ 85 % | Conforme |
| Précision Top-3 | 100 % | ≥ 85 % | Conforme |
| Rappel urgences | 100 % | ≥ 90 % | Conforme |
| Faux positifs hors-spécialité | 0 % | 0 % | Conforme |

La précision est calculée sur les sept scénarios déclaratifs du script. Elle doit être
rejouée après toute modification des référentiels, poids ou données.

Commande reproductible :

```powershell
cd backend
.venv\Scripts\python.exe scripts/run_evaluation.py
```

## 5.5 Démarche de Numérique Responsable

### 1. Sobriété algorithmique — IA frugale

Le fournisseur Mistral configuré utilise le modèle compact `mistral-small-latest`.
Les prompts restent courts, la température est déterministe et la réponse est
contrainte au JSON métier validé par JSON Schema et Pydantic. Le mode « Éco-Roaming »
transmet `eco_mode=true` à l'API, qui choisit explicitement un `MockProvider` local
pour cette requête; il ne modifie pas le fournisseur partagé et ne crée donc pas de
course entre sessions. Les urgences sont reconnues avant l'appel fournisseur et le
matching est déterministe en Python : ces deux traitements n'appellent jamais le LLM.
Le mode Éco ne fait pas d'appel Mistral. Le fallback local reste aussi disponible si
Mistral n'est pas configuré ou échoue.

### 2. Écoconception logicielle et Web

L'interface repose sur du HTML, CSS et JavaScript natifs, sans framework front-end
lourd. Les polices distantes ne sont pas chargées; le navigateur utilise les polices
système. Le bouton Éco conserve le choix dans `localStorage`, bascule une palette sombre
OLED (fond `#0F172A`, surfaces `#1E293B`) et désactive animations, transitions et
ombres; il n'ajoute pas de message de statut dans le chat médical. Chaque requête
d'intake transmet silencieusement `eco_mode=true`, ce qui fait passer la
structuration des demandes par le fournisseur local. Le pied de page annonce un
budget de transfert inférieur à 120 Ko gzip pour la page et ses ressources de première
partie. La somme gzip mesurée des ressources servies (HTML, CSS, JavaScript,
traductions et logo) est de 85 691 octets dans cette version; le middleware gzip
FastAPI compresse les réponses de plus de 500 octets. Cette mesure n'inclut pas les API
ni les capacités réseau propres au navigateur.

Le service de démonstration fonctionne sans serveur GPU dédié et ne facture pas de
ressource IA lorsque le mode local est activé. Ce constat décrit cette configuration
de démonstration et non le coût d'un futur service de production.

### 3. Accessibilité universelle et inclusion — RGAA / WCAG AA

Le menu repliable « Aa » du header conserve les choix dans `localStorage` :

- un curseur de taille de texte progressif de 90 % à 140 % par pas de 5 %, avec
  application immédiate à la racine typographique et aux tailles de composants;
- un curseur de contraste de 100 % à 150 % par pas de 10 %, qui renforce le contraste
  et les contours, accompagné d'une case « Police haute lisibilité » et d'une remise
  à zéro;
- une police système de lecture (Verdana / Trebuchet MS) avec interlignage 1,65 et
  espacement des lettres de 0,02 em, sans téléchargement d'une police distante;
- un lien d'évitement vers la demande, les régions `aria-live` du chat et des résultats,
  des commandes utilisables au clavier et la prise en charge de
  `prefers-reduced-motion`. Le menu se ferme au clic extérieur ou avec Échap.

Les combinaisons de texte noir/blanc et certaines couleurs de l'interface sont
contrôlées par `scripts/check_contrast.py`, notamment celles visées au niveau AAA
(ratio 7:1). Ce script ne couvre pas toutes les combinaisons, états, navigateurs ni
critères du RGAA/WCAG et ne vaut pas audit ni certification. La dictée repose sur la
Web Speech API si le navigateur la prend en charge; son traitement vocal dépend de
l'implémentation du navigateur et n'est pas garanti localement sur tous les appareils.

### 4. Éthique, sécurité et Privacy-by-Design (RGPD)

Le backend ne conserve pas les motifs médicaux dans le stockage de réservations, qui
est éphémère et en mémoire pour la démonstration. La conception des logs
(`observability.py`) évite d'émettre le texte médical brut. En mode normal, le message
est transmis au fournisseur Mistral configuré; le contrat, la base légale, la
localisation et les règles de rétention du sous-traitant doivent être vérifiés avant
toute mise en production.
Le matching ne déduit pas la langue depuis la nationalité : il utilise les langues
déclarées par les praticiens et des règles explicables.

La géolocalisation native n'est demandée qu'après confirmation explicite. Le contrôle
compare les coordonnées au centre de la destination et ne se sert pas du fuseau horaire
comme preuve. Il s'agit d'une heuristique de cohérence géographique, pas d'un détecteur
ou bloqueur de VPN; les coordonnées navigateur peuvent être imprécises ou falsifiées.
Un refus GPS ou une incohérence bloque la session jusqu'à une nouvelle demande. La
position choisie depuis « Besoins fréquents » est convertie en ville et adresse via
`GET /api/location/reverse-geocode`, qui interroge Nominatim (OpenStreetMap) et utilise
le référentiel local `cities.yaml` pour sélectionner la ville la plus proche si
Nominatim est indisponible. Les coordonnées sont transmises au backend uniquement après
le consentement navigateur à la géolocalisation; la recherche externe implique leur
transmission à Nominatim.

La réservation est une simulation : le praticien doit confirmer avant que l'interface
n'affiche l'étape de paiement, et aucun paiement n'est réellement exécuté. Le patient
n'est jamais invité à contacter lui-même le praticien. Le tableau de bord de réservation
reçoit du backend les événements d'automatisation : notification Push/Email T+0,
programmation de l'échéance T+10, puis événements WhatsApp Business et appel vocal lors
de l'action de démonstration. `booking_store.py` horodate ces actions, mais leur statut
est explicitement `simulated` : aucun fournisseur n'est configuré et aucun message ni
appel réel n'est émis. La synthèse `window.speechSynthesis` joue seulement le script de
démonstration dans le navigateur du jury.

En production, un ordonnanceur fiable (par exemple une file de tâches avec échéance)
déclencherait la relance après 10 minutes si la réservation est toujours en attente.
Un adaptateur serveur appellerait l'API WhatsApp Business (par exemple WhatsApp Cloud
API) et l'API Twilio Voice pour créer l'appel. Twilio enverrait ensuite les webhooks de
statut/réponse à des endpoints backend authentifiés et idempotents; ces événements
mettraient à jour la réservation et sa timeline, que l'interface interrogerait via l'API
de statut. Les secrets resteraient côté serveur, les numéros seraient validés et les
tentatives journalisées sans motif médical. Il s'agit d'une architecture cible, pas
d'une intégration active dans ce prototype.

Les données et disponibilités de démonstration ne valent pas une promesse de prise en
charge médicale réelle. Les deux horaires proposés sont des créneaux fictifs calculés
à partir du champ de disponibilité de démonstration; ils ne reflètent pas un agenda
praticien en temps réel. L'export `.ics` n'est proposé qu'après confirmation simulée.
La fiche de liaison affiche le motif structuré d'origine et une traduction locale
déterministe; elle ne constitue pas une traduction clinique certifiée.

## Réponses aux retours du Livrable 01 & Architecture Détaillée

### 1. Acteurs et personas

| Acteur / persona | Besoins principaux | Rôle et droits attendus |
|---|---|---|
| Voyageur / Patient | Décrire son besoin, trouver un praticien local parlant la langue souhaitée et comprendre les options. | Créer et consulter sa demande, choisir ses préférences et partager sa position après consentement; il ne voit que ses informations. |
| Proche / Aidant | Aider un voyageur et effectuer les démarches pour lui. | Agir pour le bénéficiaire avec son accord, préciser leur relation et ne transmettre que les informations nécessaires. |
| Praticien de santé | Recevoir une demande compréhensible, vérifier sa disponibilité, accepter ou décliner. | Consulter seulement les demandes qui lui sont affectées; il ne modifie ni les autres dossiers ni les règles de matching. |
| Administrateur MyBakup | Maintenir les référentiels, les comptes et les règles de service; suivre les incidents. | Administrer les données avec un accès justifié et journalisé, sans accès général aux données médicales par défaut. |

Ce tableau décrit la séparation des rôles visée, pas une gestion des autorisations déjà
livrée : le prototype n'intègre ni authentification ni comptes réels et utilise des
praticiens et réservations fictifs.

### 2. Point géographique au format GeoJSON

`POST /api/intake`, son alias `POST /api/chat` et `POST /api/match` exposent
`patient_location_geojson` et `practitioners_geojson`. En GeoJSON, un point est ordonné
`[longitude, latitude]`. Exemple synthétique :

```json
{
  "patient_location_geojson": {
    "type": "Feature",
    "geometry": {"type": "Point", "coordinates": [2.3522, 48.8566]},
    "properties": {"city": "Paris", "source": "city_center"}
  },
  "practitioners_geojson": {
    "type": "FeatureCollection",
    "features": [{
      "type": "Feature",
      "geometry": {"type": "Point", "coordinates": [2.34214, 48.888426]},
      "properties": {
        "id": "pa-1",
        "name": "Dr. Fictif pa-1",
        "specialty": "general_practice",
        "score": 62.5,
        "language": "Italien, Anglais",
        "distanceKm": 3.7
      }
    }]
  }
}
```

Le marqueur du voyageur utilise le GPS après consentement explicite; sinon, l'API
utilise le centre de la ville du référentiel et l'indique par `source = "city_center"`.
Les praticiens viennent du CSV de démonstration. La distance est calculée par Haversine,
`d = 2R × asin(√(sin²(Δφ/2) + cos(φ1)cos(φ2)sin²(Δλ/2)))`, avec `R ≈ 6371 km`.
C'est une distance à vol d'oiseau, pas une durée ou un itinéraire routier.

Les contrats Pydantic `GeoJSONPoint`, `GeoJSONFeature` et
`GeoJSONFeatureCollection` sont dans `backend/app/schemas.py`; la construction et le
classement sont dans `backend/app/main.py`. Les coordonnées ne sont pas inventées par
le LLM.

### 3. Carte interactive et Smart Matching

La colonne « Professionnels recommandés » affiche une carte Leaflet au-dessus des
résultats. Son point bleu voyageur et les marqueurs des praticiens sont les objets GeoJSON
renvoyés par le backend; le cadrage `fitBounds` s'adapte aux points. Les infobulles
montrent nom, spécialité, score, distance et une action qui sélectionne la même carte
praticien que la liste. En urgence ou blocage GPS, le front détruit et masque la carte.
En mode Éco, elle est repliée par défaut; ses tuiles ne sont demandées qu'après clic sur
« Afficher la carte ». Les tuiles nécessitent une connexion et suivent les règles
d'attribution et d'usage d'OpenStreetMap; les fichiers Leaflet sont servis par CDN.

`public/index.html` charge Leaflet 1.9.4 et fournit le conteneur,
`public/app.js` synchronise features, popups, zoom et contrôle Éco, et
`public/styles.css` gère dimensions, responsive et thème. La carte visualise les
résultats du moteur; elle ne calcule pas le score et ne remplace pas le matching.

### 4. Cinq composants nécessaires à un système d'IA

1. **Modèle** : Mistral est le fournisseur distant optionnel d'extraction de texte;
   `MockProvider` assure le parcours local de secours.
2. **Prompt et contrat** : les instructions bornent l'extraction; `schemas/intake.schema.json`,
   `jsonschema` puis Pydantic valident la sortie.
3. **Référentiels métier** : villes, langues, spécialités et signaux d'urgence contrôlent
   les valeurs et réduisent les inventions; le LLM ne choisit pas les praticiens.
4. **Orchestrateur et garde-fous** : `IntakeService` applique les règles, puis
   `MatchingEngine` filtre et classe. Urgence et blocage GPS interrompent le parcours normal.
5. **Observabilité et évaluation** : événements techniques anonymisés et tests automatisés
   vérifient les contrats et régressions. La production demanderait aussi des métriques,
   alertes, jeux d'évaluation linguistique validés et une gouvernance clinique.

### 5. Familles de modèles : modalités, tailles, licences et souveraineté

La **modalité** décrit l'entrée et la sortie : un LLM texte traite le langage; la vision
traite des images (OpenCV est une bibliothèque de vision, pas à lui seul un modèle
génératif); un modèle audio reconnaît ou génère la parole. Ces capacités sont distinctes;
le prototype utilise principalement le texte.

La **taille** peut désigner le nombre de paramètres appris (millions ou milliards), mais
la mémoire dépend aussi de l'architecture, de la quantification et de la longueur du
contexte. Une **licence** peut ouvrir les poids avec des conditions propres à chaque
modèle, ou donner accès à un service API propriétaire; « open-weights » ne veut pas dire
sans restriction. Enfin, la **souveraineté** dépend du lieu de traitement, des sous-traitants,
transferts, contrat et règles de rétention. Mistral est un fournisseur européen, tandis
que d'autres acteurs sont établis aux États-Unis ou en Chine; l'origine aide à formuler
les questions de gouvernance, mais ne suffit pas à démontrer la conformité RGPD.

### 6. Paramètres appris et hyperparamètres

Les **paramètres du modèle** sont les poids internes appris pendant l'entraînement; ils
peuvent se compter en milliards et ne sont pas réglés un à un par l'application. Les
**hyperparamètres d'inférence** sont choisis par le développeur, par exemple
`temperature = 0`, qui réduit la variabilité de la génération. Cette température est
envoyée dans la requête Mistral; elle ne modifie ni n'entraîne les poids.

### 7. Préparer Mistral AI Pro et comparer à Ollama

`backend/app/config.py` lit `MISTRAL_API_KEY`, `MISTRAL_MODEL` et `MISTRAL_BASE_URL`;
ce dernier vaut par défaut `https://api.mistral.ai/v1`. Le fournisseur construit
`{MISTRAL_BASE_URL}/chat/completions`. Il suffit de configurer les valeurs dans `.env`
non versionné (ou le gestionnaire de secrets du déploiement) pour changer de clé, modèle
ou point d'accès sans modifier le code. L'exemple est `backend/.env.example`;
`INTAKE_PROVIDER=mistral` active ce fournisseur. La clé reste côté serveur, jamais dans
le navigateur, Git ou les journaux.

Ollama facilite les essais locaux et garde les prompts sur la machine, mais la production
nécessite d'exploiter et sécuriser les serveurs, la mémoire/GPU, la capacité concurrente,
les mises à jour et la supervision. Un PC avec 8 Go de RAM peut exécuter certains petits
modèles quantifiés; cela ne garantit pas la qualité, la latence ou le débit requis pour
toutes les langues et une charge de production. Ollama n'est donc pas intrinsèquement
limité au prototypage : c'est l'infrastructure locale actuelle qui n'est pas une
plateforme de production dimensionnée. Une API Mistral Pro fournit une inférence gérée
et facilite la montée en charge, sous réserve de confirmer coûts, région, rétention et
conditions contractuelles. Le contexte précédent est projeté sur une liste blanche qui
exclut coordonnées GPS et source de position; aucun champ nom/identité n'est défini dans
le contrat d'intake. Toutefois, le message libre saisi par le patient est transmis tel
quel et le prototype ne dispose pas de détection/suppression fiable des noms : il ne faut
pas promettre qu'aucune identité mentionnée dans ce texte ne sera transmise. Un
fournisseur européen ne dispense pas de l'analyse RGPD ni d'un accord de traitement.
