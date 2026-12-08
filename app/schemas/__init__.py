"""Esquemas Pydantic v2 para validación de contratos y serialización ORM.

Centraliza los modelos de entrada/salida (DTOs) utilizados por las rutas
Flask, la API JSON, los workers Celery y la validación de respuestas LLM.
"""

from app.schemas.analysis import (
    AnalysisRequestSchema,
    SemanticBatchSchema,
    SemanticItemSchema,
)
from app.schemas.auth import (
    JWTPayloadSchema,
    UserLoginSchema,
    UserReadSchema,
    UserRegisterSchema,
)
from app.schemas.monitor import MarcaCreateSchema, MarcaSnapshotSchema

__all__ = [
    "AnalysisRequestSchema",
    "JWTPayloadSchema",
    "MarcaCreateSchema",
    "MarcaSnapshotSchema",
    "SemanticBatchSchema",
    "SemanticItemSchema",
    "UserLoginSchema",
    "UserReadSchema",
    "UserRegisterSchema",
]
