"""Servicio de emisión y verificación de tokens JWT mediante PyJWT.

Encapsula la creación y decodificación de tokens ``Bearer`` para la API
JSON (``/api/*``), validando el payload contra ``JWTPayloadSchema`` (Pydantic v2)
y utilizando los parámetros ``JWT_SECRET_KEY``, ``JWT_ALGORITHM`` y
``JWT_EXPIRATION_MINUTES`` de la configuración de Flask.
"""

from __future__ import annotations

import time
from typing import TYPE_CHECKING

import jwt
from flask import current_app
from pydantic import ValidationError

from app.schemas.auth import JWTPayloadSchema

if TYPE_CHECKING:
    from app.models import User


class JWTError(Exception):
    """Error lanzado cuando un token JWT falta, expiró o es inválido."""


def _get_jwt_config() -> tuple[str, str, int]:
    """Obtiene la configuración activa de JWT desde ``current_app.config``.

    Returns:
        Tupla ``(secret_key, algorithm, expiration_minutes)``.

    Raises:
        RuntimeError: Si no existe clave de firma JWT configurada.
    """
    secret = current_app.config.get("JWT_SECRET_KEY") or current_app.config.get(
        "SECRET_KEY"
    )
    if not secret:
        raise RuntimeError("JWT_SECRET_KEY o SECRET_KEY es obligatoria para firmar JWT.")
    algorithm = str(current_app.config.get("JWT_ALGORITHM", "HS256"))
    exp_minutes = int(current_app.config.get("JWT_EXPIRATION_MINUTES", 60))
    return str(secret), algorithm, exp_minutes


def create_access_token(
    user: User,
    plan_name: str = "free",
    expires_minutes: int | None = None,
) -> str:
    """Emite un token de acceso JWT firmado para un usuario autenticado.

    Args:
        user: Instancia ORM ``User`` autenticada.
        plan_name: Nombre del plan vigente del usuario (ej. ``free``, ``plata``).
        expires_minutes: Sobrescritura opcional de expiración en minutos.

    Returns:
        Token JWT compacto en formato string.
    """
    secret, algorithm, default_minutes = _get_jwt_config()
    ttl_minutes = default_minutes if expires_minutes is None else expires_minutes
    now = int(time.time())

    payload = JWTPayloadSchema(
        sub=str(user.id),
        email=user.email,
        role="admin" if user.is_admin else "usuario",
        plan=plan_name,
        iat=now,
        exp=now + (ttl_minutes * 60),
    )
    return jwt.encode(payload.model_dump(), secret, algorithm=algorithm)


def decode_access_token(token: str) -> JWTPayloadSchema:
    """Verifica firma, expiración y estructura Pydantic de un token JWT.

    Args:
        token: Token JWT crudo (sin el prefijo ``Bearer ``).

    Returns:
        Instancia validada de ``JWTPayloadSchema``.

    Raises:
        JWTError: Si el token expiró, tiene firma inválida o claims malformados.
    """
    secret, algorithm, _ = _get_jwt_config()
    try:
        raw_claims = jwt.decode(
            token,
            secret,
            algorithms=[algorithm],
            options={"require": ["sub", "exp", "iat"]},
        )
        return JWTPayloadSchema.model_validate(raw_claims)
    except jwt.ExpiredSignatureError as exc:
        raise JWTError("El token JWT ha expirado.") from exc
    except jwt.InvalidTokenError as exc:
        raise JWTError("Token JWT inválido.") from exc
    except ValidationError as exc:
        raise JWTError("El payload del token JWT es inválido.") from exc


def extract_bearer_token(auth_header: str | None) -> str | None:
    """Extrae el token desde un encabezado HTTP ``Authorization: Bearer <token>``.

    Args:
        auth_header: Valor crudo del header ``Authorization`` o ``None``.

    Returns:
        Token JWT si el header sigue el formato ``Bearer <token>``; ``None`` en
        caso contrario.
    """
    if not auth_header:
        return None
    scheme, _, token = auth_header.strip().partition(" ")
    if scheme.lower() != "bearer" or not token.strip():
        return None
    return token.strip()
