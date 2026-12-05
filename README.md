# MyBakup
AI Intake and Smart Matching. Le projet vise donc à construire un prototype en deux étapes pour rendre la mise en relation entre les voyageurs et les professionnels de santé plus pertinente, plus fluide et plus fiable.

## Prototype

Le démonstrateur présente un chatbot, l'extraction des informations de demande, la détection d'urgence et un classement explicable des praticiens fictifs.

```sh
npm start
```

Ouvrir ensuite `http://localhost:3000`.

## Tests

```sh
npm test
```

## API locale

- `POST /api/intake` avec `{ "message": "...", "request": {} }`
- `POST /api/match` avec `{ "request": {...} }`
- `GET /api/practitioners`

Les données patients et praticiens utilisées pour la démonstration sont fictives. En mode fallback local, l'extraction reste sur le backend; si le provider Mistral est activé, le texte de la demande est transmis à l'API Mistral.

## Accessibilité et sobriété

Le menu `Aa` permet de choisir une taille de texte (A− à A++), une police de lecture et un contraste renforcé; les préférences sont conservées dans le navigateur. Le lien d’évitement clavier, les annonces `aria-live`, le mode Éco-Roaming sombre et la prise en charge du mouvement réduit complètent ces aides. Elles améliorent l’usage, mais ne constituent pas une certification complète RGAA/WCAG.

## Documentation technique

- [Dossier technique AI Matching](docs/DOSSIER_TECHNIQUE_IA_MATCHING.md)
- [Guide de soutenance — questions techniques du jury](docs/GUIDE_SOUTENANCE_QUESTIONS_JURY.md)

Vérification ciblée des contrastes : `python scripts/check_contrast.py`.
