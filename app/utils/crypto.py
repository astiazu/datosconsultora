"""Utilidades de cifrado simétrico en reposo para sesiones sensibles.

Emplea ``cryptography.fernet.Fernet`` para cifrar credenciales de sesión de
terceros (cookies de plataformas o portales judiciales) antes de persistirlas
en PostgreSQL/SQLite. Los valores cifrados llevan el prefijo ``fernet:`` para
mantener compatibilidad de lectura durante migraciones graduales.
"""

from __future__ import annotations

import base64
import hashlib
import os

from cryptography.fernet import Fernet, InvalidToken

FERNET_PREFIX = "fernet:"


def _resolve_fernet_key(secret: str | None = None) -> bytes:
    """Deriva una clave válida de 32 bytes base64-urlsafe para Fernet.

    Prioriza ``secret`` explícito, luego ``SESSION_ENCRYPTION_KEY`` y por
    último ``SECRET_KEY`` del entorno. Si el material provisto ya es una clave
    Fernet válida de 32 bytes codificada en base64-urlsafe, se usa tal cual;
    en caso contrario se deriva determinísticamente con SHA-256.

    Args:
        secret: Clave o passphrase opcional.

    Returns:
        Clave lista para instanciar ``Fernet(key)``.

    Raises:
        RuntimeError: Si no existe ninguna clave configurada.
    """
    raw = (
        secret
        or os.environ.get("SESSION_ENCRYPTION_KEY")
        or os.environ.get("SECRET_KEY")
    )
    if not raw:
        raise RuntimeError(
            "Se requiere SESSION_ENCRYPTION_KEY o SECRET_KEY para cifrar sesiones."
        )

    raw_bytes = raw.encode("utf-8")
    try:
        decoded = base64.urlsafe_b64decode(raw_bytes)
        if len(decoded) == 32:
            return raw_bytes
    except Exception:
        pass

    digest = hashlib.sha256(raw_bytes).digest()
    return base64.urlsafe_b64encode(digest)


def encrypt_secret(plaintext: str, secret: str | None = None) -> str:
    """Cifra una cadena sensible usando Fernet y agrega prefijo identificador.

    Args:
        plaintext: Contenido en texto plano (ej. JSON de cookies).
        secret: Clave opcional para sobrescribir la del entorno.

    Returns:
        Cadena cifrada con prefijo ``fernet:``.
    """
    fernet = Fernet(_resolve_fernet_key(secret))
    token = fernet.encrypt(plaintext.encode("utf-8")).decode("ascii")
    return f"{FERNET_PREFIX}{token}"


def decrypt_secret(stored_value: str, secret: str | None = None) -> str:
    """Descifra una cadena almacenada con ``encrypt_secret``.

    Si el valor no tiene prefijo ``fernet:`` (datos legacy previos a la
    migración), se devuelve intacto para permitir transición sin cortes.

    Args:
        stored_value: Valor leído de la base de datos.
        secret: Clave opcional para sobrescribir la del entorno.

    Returns:
        Texto plano original.

    Raises:
        ValueError: Si el token cifrado está corrupto o la clave no coincide.
    """
    if not stored_value.startswith(FERNET_PREFIX):
        return stored_value

    token = stored_value[len(FERNET_PREFIX) :].encode("ascii")
    fernet = Fernet(_resolve_fernet_key(secret))
    try:
        return fernet.decrypt(token).decode("utf-8")
    except InvalidToken as exc:
        raise ValueError("No se pudo descifrar la sesión almacenada.") from exc
