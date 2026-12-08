"""Esquemas Pydantic v2 para solicitudes y resultados del motor de análisis.

Reemplaza gradualmente las validaciones manuales sobre diccionarios tanto en
el endpoint ``POST /api/analisis`` como en el parseo de respuestas JSON
devueltas por Groq LLM en el Motor de Interpretación Conversacional (MIC).
"""

from __future__ import annotations

from typing import Any, Literal

from pydantic import BaseModel, Field, field_validator, model_validator

OrigenRedSocial = Literal["facebook", "instagram", "x"]
SentimentLabel = Literal["positive", "negative", "neutral"]
ToneLabel = Literal[
    "positive",
    "negative",
    "neutral",
    "ironic_positive",
    "ironic_negative",
    "sarcastic",
    "mixed",
    "ambiguous",
]
IronyPolarity = Literal["positive", "negative", "neutral", "none"]


class AnalysisRequestSchema(BaseModel):
    """Contrato de entrada para ``POST /api/analisis``.

    Attributes:
        origen: Red social de origen (``facebook``, ``instagram`` o ``x``).
        comentarios: Lista no vacía de textos o diccionarios de comentarios.
        contexto: Descripción opcional del post o campaña analizada.
    """

    origen: OrigenRedSocial = "facebook"
    comentarios: list[str | dict[str, Any]] = Field(..., min_length=1)
    contexto: str = Field(default="", max_length=2000)

    @field_validator("origen", mode="before")
    @classmethod
    def normalize_origen(cls, value: Any) -> Any:
        """Normaliza el origen a minúsculas antes de validar contra el literal.

        Args:
            value: Valor crudo recibido en JSON.

        Returns:
            Cadena en minúsculas si era ``str``; el valor original si no.
        """
        if isinstance(value, str):
            return value.strip().lower()
        return value


class SemanticItemSchema(BaseModel):
    """Contrato tipado de un análisis semántico individual producido por el LLM.

    Asegura rangos válidos para ``confidence`` y corrige de forma defensiva
    ``irony_polarity`` cuando ``irony`` es ``False``.
    """

    message_id: str
    sentiment: SentimentLabel
    tone: ToneLabel
    irony: bool
    sarcasm: bool
    irony_polarity: IronyPolarity = "none"
    confidence: float = Field(..., ge=0.0, le=1.0)
    literal_meaning: str = Field(default="", max_length=300)
    inferred_meaning: str = Field(default="", max_length=300)
    evidence: list[str] = Field(default_factory=list)

    @model_validator(mode="after")
    def enforce_irony_consistency(self) -> SemanticItemSchema:
        """Garantiza que ``irony_polarity`` sea ``none`` si no hay ironía.

        Returns:
            La propia instancia validada y normalizada.
        """
        if not self.irony and self.irony_polarity != "none":
            self.irony_polarity = "none"
        return self


class SemanticBatchSchema(BaseModel):
    """Respuesta estructurada de un lote semántico devuelto por Groq LLM."""

    analyses: list[SemanticItemSchema] = Field(..., min_length=1)
