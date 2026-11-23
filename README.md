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

Toutes les données patients et praticiens utilisées sont fictives. Aucune donnée n'est envoyée à un service externe.

## Documentation technique

- [Dossier technique AI Matching](docs/DOSSIER_TECHNIQUE_IA_MATCHING.md)
