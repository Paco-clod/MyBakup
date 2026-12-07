# Guide de soutenance — Questions techniques du jury

Cette fiche décrit le fonctionnement réel du prototype MyBakup. Les praticiens et rendez-vous sont fictifs : la confirmation, les événements d'escalade et les paiements sont simulés. Le patient ne contacte jamais lui-même le praticien depuis l'interface; aucun appel ni message WhatsApp réel n'est envoyé par ce prototype.

## 1. AI Intake hybride : Mistral AI et fallback déterministe

1. **Comment ça marche**  
   L'AI Intake transforme le texte du voyageur en champs structurés (motif, ville, délai, langue, etc.). Si une clé Mistral est configurée, le backend envoie la demande à `mistral-small-latest`, attend une sortie JSON et la valide. Si la clé manque ou que l'appel échoue, l'extraction locale prend le relais.
2. **Fichiers, technologies et fonctions**  
   `backend/app/intake/mistral_provider.py` contient `MistralProvider.extract`, l'appel REST asynchrone avec `httpx.AsyncClient`, le prompt et la validation `Draft202012Validator`. `backend/app/intake/mock_provider.py` contient le fallback déterministe; `backend/app/intake/service.py` orchestre la conversation et les garde-fous; `backend/schemas/intake.schema.json` définit la forme attendue de la sortie.
3. **Pourquoi ce choix**  
   Cette architecture combine la souplesse d'un modèle de langage avec une sortie contrôlée et une continuité de service en mode local. Elle évite une pile lourde comme LangChain ou PyTorch. Le mode fallback n'engendre pas de coût d'API, mais le coût de Mistral dépend de la configuration et de son offre : le prototype ne garantit pas un coût global nul. Le mode Mistral transmet le texte de la demande à un fournisseur externe; il ne faut donc pas présenter ce mode comme une absence totale de transfert de données.
4. **Réponse prête à l'oral**  
   *« Le LLM aide à comprendre une formulation libre, mais il ne décide pas seul du parcours : on valide strictement sa sortie et on conserve un parseur local de secours. La continuité est prévue, mais le mode Mistral implique bien un transfert du texte au fournisseur et doit être évalué au regard des exigences de confidentialité. »*

## 2. Détection d'urgence : garde-fou déterministe

1. **Comment ça marche**  
   Avant l'extraction habituelle, le service cherche des expressions de danger explicites dans le message normalisé. Lorsqu'un signal est détecté, le parcours est court-circuité et l'application affiche l'information d'urgence et le numéro configuré pour la ville ou le pays.
2. **Fichiers, technologies et fonctions**  
   `backend/config/emergency_signals.yaml` contient les expressions dans plusieurs langues; `backend/data/referentials/cities.yaml` fournit les référentiels locaux, notamment les numéros; `backend/app/intake/service.py` contient `detect_emergency`; `public/app.js` affiche la bannière et le lien d'appel `tel:`.
3. **Pourquoi ce choix**  
   Un contrôle déterministe est rapide, explicable et ne dépend pas de la disponibilité du LLM. Les expressions couvrent notamment le français, l'anglais, l'espagnol, l'italien, le portugais, l'allemand et l'arabe. Cela ne constitue ni un diagnostic ni une garantie de rappel de 100 % : les formulations implicites, ambiguës ou absentes du référentiel peuvent ne pas être reconnues.
4. **Réponse prête à l'oral**  
   *« Nous avons placé un garde-fou simple avant l'IA pour les signaux d'urgence connus. Il privilégie la rapidité et la prévisibilité, mais ne remplace ni un professionnel de santé ni les services d'urgence, et sa couverture linguistique n'est pas exhaustive. »*

## 3. Smart Matching en deux étapes et neutralité culturelle

1. **Comment ça marche**  
   Le moteur applique d'abord des filtres éliminatoires aux praticiens, puis attribue aux candidats un score explicable sur 100. Les critères et leurs contributions sont retournés pour rendre le classement compréhensible. Si aucun praticien ne parle la langue demandée, le moteur peut élargir explicitement la recherche sans cette contrainte.
2. **Fichiers, technologies et fonctions**  
   `backend/app/matching/engine.py` contient `MatchingEngine.rank`, `_filter` et `_score`; `backend/config/filters.yaml` configure les filtres; `backend/config/weights.yaml` définit les pondérations : langue 45, spécialité 25, disponibilité 15, proximité 10 et expérience 5.
3. **Pourquoi ce choix**  
   Séparer les filtres des préférences évite de compenser une incompatibilité clinique par un bon score secondaire. Le score pondéré est transparent et ajustable. Le classement s'appuie sur les spécialités, les langues, la disponibilité, la proximité et l'expérience déclarées; il n'utilise pas la nationalité du médecin comme critère. La langue demandée compte beaucoup, sans devenir systématiquement un filtre absolu.
4. **Réponse prête à l'oral**  
   *« On élimine d'abord les profils incompatibles selon les règles métier, puis on classe les candidats restants avec un score lisible. La langue pèse 45 points, mais une absence de correspondance peut déclencher un élargissement signalé; la nationalité n'entre pas dans le calcul. »*

## 4. Gouvernance de session et géolocalisation GPS

1. **Comment ça marche**  
   Après un besoin fréquent ou un premier message sans ville, l'interface demande la ville et propose « Détecter ma position » ou « Saisir ma ville ». Le GPS attend jusqu'à 35 secondes; les coordonnées sont converties en adresse par Nominatim (OpenStreetMap), avec sélection de la ville de référentiel la plus proche si le service est indisponible. Le contrôle distinct de changement de ville compare les coordonnées au référentiel avec Haversine et une tolérance de 250 km. Une demande pour un proche suit un traitement dédié.
2. **Fichiers, technologies et fonctions**  
   `public/app.js` appelle `navigator.geolocation.getCurrentPosition` avec un délai de 35 s; `backend/app/main.py` expose `GET /api/location/reverse-geocode` et `reverse_geocode_location`, qui interroge Nominatim puis utilise `backend/data/referentials/cities.yaml` en repli. `backend/app/intake/service.py` gère les états de session et `_gps_matches_destination` valide les coordonnées avec Haversine.
3. **Pourquoi ce choix**  
   La validation apporte un signal de cohérence géographique; Nominatim fournit une adresse lisible sans maintenir un service de géocodage. En échange, après consentement GPS, les coordonnées sont transmises au backend puis au service OpenStreetMap. Les coordonnées du navigateur ne prouvent pas l'identité ni la présence réelle.
4. **Réponse prête à l'oral**  
   *« Le GPS permet de repérer une incohérence grossière et de préremplir une ville, pas d'authentifier la position. Les coordonnées sont envoyées à Nominatim pour l'adresse; un repli local utilise la ville de référentiel la plus proche. Un VPN IP classique n'affecte pas directement le GPS, mais un appareil compromis peut falsifier ses coordonnées. Le prototype ne fait pas de contrôle ASN côté serveur. »*

## 5. Multilingue et reconnaissance vocale

1. **Comment ça marche**  
   La langue du premier message détermine les réponses du bot et la langue UI peut être remplacée explicitement au sélecteur du header. La langue demandée pour le praticien reste un critère métier séparé : choisir « Portugais » pour le médecin ne traduit pas l'interface ni la réponse courante. La saisie vocale s'appuie sur l'API Web Speech lorsqu'elle est disponible, avec démarrage/arrêt au clic ou par appui long.
2. **Fichiers, technologies et fonctions**  
   `public/texts.js` regroupe les traductions; `public/app.js` gère `SpeechRecognition || webkitSpeechRecognition`, les interactions vocales et la langue de reconnaissance; `backend/app/intake/service.py` détecte la langue et orchestre les messages. Mistral reçoit également une instruction de réponse dans la langue du message.
3. **Pourquoi ce choix**  
   Les textes d'interface connus restent traduits localement et le navigateur fournit une interaction vocale sans intégrer de SDK lourd. Toutefois, la prise en charge et le traitement de l'audio dépendent du navigateur et de son implémentation : le projet ne peut pas garantir que l'audio reste toujours sur l'appareil.
4. **Réponse prête à l'oral**  
   *« Les traductions de l'interface sont dans le dépôt et la dictée utilise l'API native du navigateur. La disponibilité et la confidentialité du traitement vocal varient selon le navigateur; je ne prétends donc pas que tout traitement audio est nécessairement local. »*

## 6. Réservation éthique et escalade SLA

1. **Comment ça marche**  
   Le backend crée la demande et enregistre une timeline T+0 (notification Push/Email en simulation), T+10 (échéance planifiée), puis les événements WhatsApp Business et appel vocal quand le jury déclenche l'escalade. Le navigateur joue uniquement une voix de démonstration locale. Les boutons d'acceptation et de refus sont des contrôles de démonstration; le patient n'a aucun lien d'appel ou de contact. Après confirmation simulée, l'interface affiche une fiche de liaison et un export calendrier `.ics`. En cas de refus, elle peut proposer un autre praticien ou la téléconsultation.
2. **Fichiers, technologies et fonctions**  
   `backend/app/booking_store.py` conserve l'état et les événements horodatés en mémoire; `backend/app/main.py` expose les routes de création, de lecture de timeline, d'escalade et de réponse. `public/app.js` rafraîchit la timeline depuis l'API, déclenche la simulation et joue le script avec `window.speechSynthesis`; l'export `.ics` est généré côté client. Les horaires sont construits avec `zoneinfo` et `tzdata`.
3. **Pourquoi ce choix**  
   Le parcours distingue clairement la demande de la confirmation et présente le principe produit : aucune somme ne doit être encaissée avant confirmation du médecin. La confirmation, l'escalade, les notifications, l'agenda et le paiement sont simulés. Cette architecture supprime une action médicale demandée au patient et centralise les tentatives dans le backend. Le numéro du praticien et les secrets d'intégration restent côté serveur.
4. **Réponse prête à l'oral**  
   *« Le prototype montre une timeline d'automatisation gérée par le backend, mais n'envoie pas réellement de notification ni d'appel. En production, un ordonnanceur déclencherait Twilio Voice et WhatsApp Cloud API après le SLA; leurs webhooks signés mettraient à jour la réservation. Le patient n'aurait toujours pas à contacter le praticien. »*

   **Flux cible en production :** à la création, le backend enregistre l'envoi initial et programme une tâche à T+10. Si la demande est toujours en attente, cette tâche appelle WhatsApp Cloud API pour livrer un modèle WhatsApp Business, puis Twilio Voice pour lancer l'appel robot avec les choix 1/2. Les webhooks Twilio de statut et de saisie DTMF sont vérifiés côté serveur, dédupliqués par identifiant fournisseur et enregistrés dans la timeline; la page récupère les mises à jour par `GET /api/bookings/{id}`. Le patient ne réalise aucune relance. Dans ce dépôt, ces envois sont seulement des événements `simulated`.

## 7. API et stack technique

1. **Comment ça marche**  
   Le backend expose les fonctions d'intake, de matching et de réservation par HTTP. Le navigateur sert une interface légère en HTML, CSS et JavaScript. Le dépôt comporte aussi un serveur Node distinct, hérité d'un circuit antérieur.
2. **Fichiers, technologies et fonctions**  
   `backend/app/main.py` définit l'application FastAPI et ses routes; Pydantic structure les données; Uvicorn sert l'application. `public/` contient le front Vanilla; `server.js` et `package.json` définissent le serveur Node et `npm start`; `.github/workflows/ci.yml` exécute Ruff et pytest dans le backend, tandis que `npm test` lance `node --test`.
3. **Pourquoi ce choix**  
   FastAPI/Pydantic rendent explicites les contrats de l'API; le front Vanilla évite une dépendance de framework pour ce prototype. Il faut distinguer les modes de lancement : `npm start` lance `server.js`, tandis que les routes actuelles de réservation et le service API sont portés par FastAPI.
4. **Réponse prête à l'oral**  
   *« Le chemin principal de l'API est FastAPI, avec des schémas Pydantic et une interface sans framework lourd. Le dépôt conserve aussi `server.js` comme serveur Node distinct; il ne faut pas confondre ce point d'entrée historique avec les routes FastAPI du parcours de réservation. »*

## 8. Numérique responsable, sobriété et confidentialité

1. **Comment ça marche**  
   Le menu « Aa » propose des curseurs progressifs de texte (90 à 140 %, pas de 5 %) et de contraste (100 à 150 %, pas de 10 %), une police de lecture et une remise à zéro; les préférences sont conservées dans `localStorage`. Le mode Éco bascule l'affichage sombre basse consommation (fond `#0F172A`, cartes `#1E293B`), supprime les ombres et animations, et transmet `eco_mode=true` à l'API pour utiliser le provider local. Le chat et les résultats utilisent des régions `aria-live`; le lien d'évitement et les commandes clavier aident à naviguer sans souris.
2. **Fichiers, technologies et fonctions**  
   `public/index.html`, `public/app.js`, `public/texts.js` et `public/styles.css` portent les curseurs typographiques et de contraste, la police lisible, le lien d’évitement et les régions `aria-live`. `localStorage` conserve les préférences; `scripts/check_contrast.py` contrôle certaines paires de couleurs.
3. **Pourquoi ce choix**  
   Le mode local évite les appels LLM non essentiels et peut convenir à une connexion limitée; la palette sombre adaptée aux écrans OLED et la suppression des animations/ombres participent à une présentation plus sobre.    Les réglages de texte et de lecture permettent une adaptation sans modifier le contenu médical. Le curseur applique un filtre de contraste progressif; il ne garantit pas à lui seul un ratio WCAG précis. Le script ne valide pas toutes les combinaisons; aucune conformité RGAA/WCAG complète ne peut être revendiquée sur cette seule base. Côté confidentialité, les journaux applicatifs n'enregistrent pas le message brut, mais le mode Mistral transmet le texte au fournisseur et la recherche d'adresse transmet les coordonnées à Nominatim après consentement.
4. **Réponse prête à l'oral**  
   *« La personne peut régler la taille de 90 à 140 %, augmenter le contraste jusqu'à 150 %, activer une police avec davantage d'espacement, naviguer au clavier et recevoir les mises à jour via aria-live. Le mode Éco ajoute un thème sombre OLED et coupe animations et ombres. Nous avons des vérifications ciblées, mais pas un audit complet ni une certification RGAA/WCAG. »*

   **Questions fréquentes du jury**

   - **Question :** « Le curseur de texte jusqu'à 140 % prouve-t-il le respect du zoom à 200 % ? »
     **Réponse :** « Non. Il permet un ajustement rapide, mais ne remplace pas un test complet de zoom à 200 % sur tous les écrans. Ce test doit faire partie de la recette accessibilité. »
   - **Question :** « La police proposée guérit-elle la dyslexie ? »
     **Réponse :** « Non. C’est une option de confort de lecture avec une police système, un interlignage plus grand et un espacement légèrement accru. Les besoins varient selon les personnes; l’option ne constitue ni traitement ni garantie d’accessibilité universelle. »
   - **Question :** « Pouvez-vous garantir le niveau AAA sur toute l’application ? »
     **Réponse :** « Non. Le curseur augmente le contraste visuel, mais ne calcule pas une garantie AAA pour chaque élément. Une conformité globale demanderait d’auditer toutes les pages, les états interactifs, les composants générés et les critères WCAG applicables. »
   - **Question :** « Comment les lecteurs d’écran sont-ils pris en compte ? »
     **Réponse :** « Le chat annonce les nouveaux messages avec `role=log` et `aria-live=polite`; les résultats utilisent une région de statut, et le lien d’évitement mène au formulaire. Il reste nécessaire de vérifier les annonces avec plusieurs lecteurs d’écran réels. »
