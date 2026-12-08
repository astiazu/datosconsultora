"""Esquemas Pydantic v2 para autenticación, usuarios y tokens PyJWT.

Define los contratos de validación de registro, inicio de sesión, lectura
segura desde modelos SQLAlchemy 2.0 (``from_attributes=True``) y payload
estándar de tokens JWT.
"""

from __future__ import annotations

from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator


class UserRegisterSchema(BaseModel):
    """Payload de registro de un nuevo usuario.

    Attributes:
        nombre: Nombre completo del usuario.
        email: Correo electrónico normalizado en minúsculas.
        telefono: Número de teléfono o WhatsApp.
        password: Contraseña en texto plano (mínimo 8 caracteres).
    """

    nombre: str = Field(..., min_length=2, max_length=100)
    email: str = Field(..., min_length=5, max_length=120)
    telefono: str = Field(..., min_length=6, max_length=30)
    password: str = Field(..., min_length=8, max_length=128)

    @field_validator("email")
    @classmethod
    def normalize_email(cls, value: str) -> str:
        """Valida formato básico de correo y lo normaliza en minúsculas.

        Args:
            value: Correo ingresado por el cliente.

        Returns:
            Correo limpio sin espacios y en minúsculas.

        Raises:
            ValueError: Si no contiene ``@`` ni un dominio válido.
        """
        cleaned = value.strip().lower()
        if "@" not in cleaned or "." not in cleaned.split("@")[-1]:
            raise ValueError("El email ingresado no tiene un formato válido.")
        return cleaned

    @field_validator("nombre", "telefono")
    @classmethod
    def strip_required_text(cls, value: str) -> str:
        """Elimina espacios sobrantes y rechaza cadenas vacías.

        Args:
            value: Texto recibido en el payload.

        Returns:
            Cadena recortada.

        Raises:
            ValueError: Si queda vacía tras recortar espacios.
        """
        cleaned = value.strip()
        if not cleaned:
            raise ValueError("El campo no puede estar vacío.")
        return cleaned


class UserLoginSchema(BaseModel):
    """Payload de inicio de sesión con correo y contraseña."""

    email: str = Field(..., min_length=5, max_length=120)
    password: str = Field(..., min_length=1, max_length=128)

    @field_validator("email")
    @classmethod
    def normalize_email(cls, value: str) -> str:
        """Normaliza el email en minúsculas sin espacios externos.

        Args:
            value: Email recibido.

        Returns:
            Email normalizado.
        """
        return value.strip().lower()


class UserReadSchema(BaseModel):
    """Representación pública y segura de un modelo ORM ``User``.

    Excluye explícitamente ``password_hash`` y soporta construcción directa
    mediante ``UserReadSchema.model_validate(user_orm)``.
    """

    model_config = ConfigDict(from_attributes=True)

    id: int
    nombre: str
    email: str
    telefono: str
    is_admin: bool
    is_active_account: bool
    email_verificado: bool
    telefono_verificado: bool
    creado: datetime


class JWTPayloadSchema(BaseModel):
    """Estructura tipada de claims para tokens emitidos con PyJWT.

    Attributes:
        sub: Identificador del usuario (subject) como cadena.
        email: Correo del usuario autenticado.
        role: Rol principal del portador (``admin`` o ``usuario``).
        plan: Nombre del plan activo (ej. ``free``, ``plata``, ``oro``).
        iat: Timestamp UNIX de emisión.
        exp: Timestamp UNIX de expiración.
    """

    sub: str = Field(..., min_length=1)
    email: str
    role: Literal["admin", "usuario"] = "usuario"
    plan: str = "free"
    iat: int
    exp: int
