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
`MISTRAL_MODEL` et `MISTRAL_TIMEOUT_SECONDS`. Les valeurs possibles du provider sont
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
« Simuler +10 min » déclenche l'état d'escalade et la Web Speech API prononce
localement une consigne dans une langue déclarée par le praticien. Il s'agit d'une
simulation audible dans le navigateur, pas d'un appel téléphonique ni d'une
notification réellement transmise au médecin. Les réservations de démonstration
sont conservées uniquement en mémoire et ne contiennent aucune donnée médicale du
patient.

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

## 5.5 Numérique responsable & MLOps

### Sobriété algorithmique

Mistral utilise `mistral-small-latest`, un modèle compact. Les prompts sont courts et
la température est fixée à zéro pour la reproductibilité. Les urgences sont détectées
avant tout appel externe, et le matching ne contacte jamais Mistral. Le fallback local
rend la recherche disponible sans clé API ni appel facturé.

### Écoconception

Le front reste en HTML, CSS et JavaScript modulaires sans framework lourd. Le serveur
statique est léger. Les scripts `scripts/check_contrast.py` vérifient les contrastes
RGAA/WCAG et `scripts/extract_palette.py` documente l'identité visuelle. Le coût
infrastructure est limité à un processus FastAPI, sans GPU dédié ni cluster.

La dictée vocale utilise uniquement la Web Speech API du navigateur et sa
reconnaissance locale prise en charge par celui-ci ; aucune connexion spécifique
n'est facturée par MyBakup et aucun flux audio n'est envoyé à l'API FastAPI. Le budget
fonctionnel supplémentaire reste donc à 0 €.

### Gouvernance de session et géolocalisation

La géolocalisation native n'est demandée qu'après une confirmation explicite négative
concernant l'utilisation pour soi. Le navigateur fournit les coordonnées brutes au
front-end, qui les transmet au backend avec `gps_verified=true` ou `false`. L'appel
attend au plus 35 secondes; un seul réessai est proposé après `TIMEOUT`, tandis qu'un
refus explicite ou une incohérence avec le centre de la destination bloque la demande.
Un fuseau horaire différent ne constitue pas à lui seul une incohérence. Après un
refus ou une validation GPS incohérente, `security_blocked=true` verrouille toute la
session côté backend et front-end. Aucun nouveau message n'est traité et
`practitioners=[]` reste garanti jusqu'au clic sur « Nouvelle demande », seul moyen
de réinitialiser ce verrou. Cette mesure réduit les erreurs de destination; elle ne
détecte ni ne neutralise les VPN.

### MLOps, confidentialité et résilience

- fallback automatique mock/Mistral ;
- version du prompt et durée exposées dans les métadonnées ;
- évaluations reproductibles avec graine des données fictives ;
- logs structurés sans texte brut utilisateur ;
- aucune donnée patient réelle ;
- données stockées localement pour la démonstration ;
- souveraineté européenne à vérifier contractuellement pour Mistral AI ;
- secrets chargés depuis `.env`, interdit au dépôt Git.

### Éthique et équité

Le matching ne déduit aucun avantage linguistique du pays ou de la nationalité.
Les spécialistes sont filtrés avant le scoring. Les raisons sont affichées, les poids
sont externes et la spécialité exacte est prioritaire. Cette transparence réduit le
risque mais ne remplace pas une validation clinique et l'approbation des règles métier
avec MyBakup.
