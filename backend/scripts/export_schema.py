"""Exporte les modèles Pydantic vers un JSON Schema consommable hors Python."""

import json
import sys
from pathlib import Path

# Le lanceur Python ajoute le dossier scripts, pas nécessairement la racine backend au sys.path.
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.schemas import IntakeResult  # noqa: E402


def main() -> None:
    # Le chemin est relatif au dépôt backend afin que le script fonctionne depuis tous les shells.
    output = Path(__file__).resolve().parents[1] / "schemas" / "intake.schema.json"
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(
        json.dumps(IntakeResult.model_json_schema(), indent=2, ensure_ascii=False) + "\n",
        encoding="utf-8",
    )
    print(output)


if __name__ == "__main__":
    main()
