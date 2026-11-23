# MyBakup Backend

Backend Python FastAPI fictif pour l'AI Intake et le Smart Matching.

Toutes les données médicales, les praticiens et les patients sont fictifs.
Le système ne pose aucun diagnostic médical.

## Windows PowerShell

```powershell
cd backend
py -3.12 -m venv .venv
.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
python -m pip install -e ".[dev]"
Copy-Item .env.example .env
ruff check .
pytest
python -m uvicorn app.main:app --reload --host 127.0.0.1 --port 8000
```

## Provider d'intake

Par défaut, configurez `INTAKE_PROVIDER=mistral` et `MISTRAL_API_KEY` dans `.env`
pour utiliser Mistral. Sans clé, ou en cas d'échec réseau/quota/JSON, le backend
bascule automatiquement sur le parseur local déterministe. Utilisez
`INTAKE_PROVIDER=mock` pour désactiver Mistral explicitement.
