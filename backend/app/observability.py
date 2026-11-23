"""Observabilité structurée sans journalisation du texte brut des utilisateurs."""

import json
import logging

logger = logging.getLogger("mybakup.backend")


def log_intake_event(metadata: dict[str, object]) -> None:
    """Émet un événement JSON avec uniquement des métadonnées techniques autorisées."""
    logger.info(json.dumps(metadata, ensure_ascii=False, sort_keys=True))
