"""Esquemas Pydantic v2 para el Agente de Monitoreo de Marca.

Define los contratos de alta de marcas monitoreadas y serialización de
instantáneas de evolución temporal (``MarcaSnapshot``) desde SQLAlchemy 2.0.
"""

from __future__ import annotations

from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator


class MarcaCreateSchema(BaseModel):
    """Contrato de creación de una ``MarcaMonitoreada``.

    Attributes:
        nombre: Nombre visible de la marca, producto o figura a monitorear.
        platform: Red social objetivo (``facebook``, ``instagram`` o ``x``).
        url: URL opcional de la publicación o perfil.
        keywords: Lista de palabras clave para detección de clusters de riesgo.
    """

    nombre: str = Field(..., min_length=2, max_length=200)
    platform: Literal["facebook", "instagram", "x"] = "facebook"
    url: str = Field(default="", max_length=500)
    keywords: list[str] = Field(default_factory=list)

    @field_validator("nombre", "url")
    @classmethod
    def strip_strings(cls, value: str) -> str:
        """Recorta espacios en blanco al inicio y final.

        Args:
            value: Cadena a limpiar.

        Returns:
            Cadena recortada.
        """
        return value.strip()

    @field_validator("keywords", mode="before")
    @classmethod
    def parse_keywords(cls, value: str | list[str]) -> list[str]:
        """Acepta tanto una cadena separada por comas como una lista de strings.

        Args:
            value: Keywords en formato CSV o lista.

        Returns:
            Lista depurada de palabras clave no vacías.
        """
        if isinstance(value, str):
            return [k.strip() for k in value.split(",") if k.strip()]
        return [str(k).strip() for k in value if str(k).strip()]


class MarcaSnapshotSchema(BaseModel):
    """Serialización tipada de un modelo ORM ``MarcaSnapshot``."""

    model_config = ConfigDict(from_attributes=True)

    id: int
    marca_id: int
    fecha: datetime
    total_comentarios: int
    comentarios_nuevos: int
    pct_positivo: float
    pct_neutro: float
    pct_negativo: float
    metodo: str
