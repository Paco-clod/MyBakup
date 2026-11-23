"""Abstraction du fournisseur de langage."""

from typing import Protocol

from app.schemas import IntakeResult


class LLMProvider(Protocol):
    """Contrat stable permettant de remplacer plus tard le mock ou une API distante."""

    async def extract(
        self,
        message: str,
        previous: IntakeResult | None = None,
    ) -> IntakeResult:
        """Structure une demande sans générer de diagnostic."""
        ...
