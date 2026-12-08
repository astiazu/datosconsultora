"""Configuración tipada de DatosConsultora mediante Pydantic Settings.

Este módulo reemplaza la lectura dispersa de ``os.environ`` por un modelo
validado con ``pydantic-settings`` v2. Centraliza la configuración de Flask,
SQLAlchemy 2.0 (PostgreSQL/SQLite), correo SMTP, cookies de sesión, Redis,
Celery y PyJWT.
"""

from __future__ import annotations

from typing import Any

from pydantic import Field, computed_field
from pydantic_settings import BaseSettings, SettingsConfigDict


def normalize_database_url(database_url: str | None) -> str:
    """Normaliza la URI de base de datos al driver SQLAlchemy 2.0 + psycopg v3.

    Convierte prefijos heredados de Render/Heroku (``postgres://`` o
    ``postgresql://``) a ``postgresql+psycopg://``. Si no se provee URL,
    utiliza SQLite local por defecto.

    Args:
        database_url: Cadena de conexión proveniente del entorno o ``None``.

    Returns:
        URI lista para ``SQLALCHEMY_DATABASE_URI``.
    """
    if not database_url:
        return "sqlite:///datosconsultora.db"

    normalized = database_url.strip()
    if normalized.startswith("postgres://"):
        normalized = normalized.replace("postgres://", "postgresql://", 1)
    if normalized.startswith("postgresql://"):
        normalized = normalized.replace("postgresql://", "postgresql+psycopg://", 1)
    return normalized


class Settings(BaseSettings):
    """Configuración validada de la aplicación a partir del entorno y ``.env``.

    Attributes:
        SECRET_KEY         : Clave secreta obligatoria para sesiones Flask y CSRF.
        ADMIN_PASSWORD     : Contraseña inicial del usuario administrador.
        DATABASE_URL       : URI de PostgreSQL en producción/Docker; si es ``None``
                             usa SQLite local.
        UPLOAD_FOLDER      : Carpeta destino de archivos subidos por usuarios.
        MAX_CONTENT_LENGTH : Tamaño máximo de carga HTTP en bytes (200 MB).
        MAIL_SERVER        : Servidor SMTP para correo saliente.
        MAIL_PORT          : Puerto del servidor SMTP.
        MAIL_USE_TLS       : Habilita STARTTLS en conexiones SMTP.
        MAIL_USE_SSL       : Habilita SSL implícito en conexiones SMTP.
        MAIL_USERNAME      : Usuario de autenticación SMTP.
        MAIL_PASSWORD      : Contraseña o App Password SMTP.
        MAIL_DEFAULT_SENDER     : Remitente por defecto para emails salientes.
        SESSION_COOKIE_SECURE   : Marca la cookie de sesión como solo HTTPS.
        SESSION_COOKIE_HTTPONLY : Impide acceso a la cookie desde JavaScript.
        SESSION_COOKIE_SAMESITE : Política SameSite para cookies de sesión.
        REDIS_URL               : URL de conexión a Redis.
        CELERY_BROKER_URL       : URL del broker Redis para Celery.
        CELERY_RESULT_BACKEND   : URL del backend de resultados para Celery.
        JWT_SECRET_KEY          : Clave de firma para tokens PyJWT (fallback a
                                    ``SECRET_KEY`` si no se configura).
        JWT_ALGORITHM           : Algoritmo criptográfico de firma JWT.
        JWT_EXPIRATION_MINUTES  : Tiempo de vida de los tokens JWT en minutos.
    """

    model_config = SettingsConfigDict(
        env_file = ".env",           # path del archivo .env
        env_file_encoding = "utf-8", # codificación del archivo .env
        extra = "ignore",            # ignorar variables no definidas
        case_sensitive = False,      # no distinguir mayúsculas de minúsculas
    )

    # --- Flask / Seguridad ---
    SECRET_KEY     : str | None = Field(default=None)
    ADMIN_PASSWORD : str | None = Field(default=None)
    UPLOAD_FOLDER       : str = Field(default="uploads")
    MAX_CONTENT_LENGTH  : int = Field(default=200 * 1024 * 1024, gt=0)

    # --- Base de datos ---
    DATABASE_URL: str | None = Field(default=None)

    # --- Correo SMTP ---
    MAIL_SERVER  : str = Field(default="smtp.gmail.com")
    MAIL_PORT    : int = Field(default=587, ge=1, le=65535)
    MAIL_USE_TLS : bool = Field(default=True)
    MAIL_USE_SSL : bool = Field(default=False)
    MAIL_USERNAME: str | None = Field(default=None)
    MAIL_PASSWORD: str | None = Field(default=None)
    
    MAIL_DEFAULT_SENDER: str = Field(
        default="DatosConsultora <noreply@datosconsultora.ar>"
    )

    # --- Cookies de sesión ---
    SESSION_COOKIE_SECURE: bool = Field(default=True)
    SESSION_COOKIE_HTTPONLY: bool = Field(default=True)
    SESSION_COOKIE_SAMESITE: str = Field(default="Lax")

    # --- Redis & Celery ---
    REDIS_URL: str = Field(default="redis://redis:6379/0")
    CELERY_BROKER_URL: str = Field(default="redis://redis:6379/0")
    CELERY_RESULT_BACKEND: str = Field(default="redis://redis:6379/1")

    # --- PyJWT ---
    JWT_SECRET_KEY: str | None = Field(default=None)
    JWT_ALGORITHM: str = Field(default="HS256")
    JWT_EXPIRATION_MINUTES: int = Field(default=60, ge=1)

    @computed_field  # type: ignore[prop-decorator]
    @property
    def SQLALCHEMY_DATABASE_URI(self) -> str:
        """Devuelve la URI SQLAlchemy normalizada para el engine actual.

        Returns:
            Cadena de conexión compatible con SQLAlchemy 2.0.
        """
        return normalize_database_url(self.DATABASE_URL)

    @computed_field  # type: ignore[prop-decorator]
    @property
    def SQLALCHEMY_ENGINE_OPTIONS(self) -> dict[str, Any]:
        """Construye las opciones del pool SQLAlchemy 2.0.

        Incluye ``pool_pre_ping`` y ``pool_recycle`` para prevenir cortes SSL
        en conexiones PostgreSQL gestionadas (Render/Docker).

        Returns:
            Diccionario de opciones para ``create_engine``.
        """
        is_postgres = self.SQLALCHEMY_DATABASE_URI.startswith("postgresql")
        return {
            "pool_pre_ping": True,
            "pool_recycle": 280,
            "pool_timeout": 30,
            "connect_args": (
                {
                    "connect_timeout": 10,
                    "keepalives": 1,
                    "keepalives_idle": 30,
                    "keepalives_interval": 10,
                    "keepalives_count": 5,
                }
                if is_postgres
                else {}
            ),
        }

    def to_flask_config(self) -> dict[str, Any]:
        """Exporta las claves de configuración esperadas por ``Flask.config``.

        Returns:
            Diccionario en mayúsculas listo para ``app.config.from_mapping``.
        """
        return {
            "SECRET_KEY": self.SECRET_KEY,
            "SQLALCHEMY_DATABASE_URI": self.SQLALCHEMY_DATABASE_URI,
            "SQLALCHEMY_ENGINE_OPTIONS": self.SQLALCHEMY_ENGINE_OPTIONS,
            "UPLOAD_FOLDER": self.UPLOAD_FOLDER,
            "MAX_CONTENT_LENGTH": self.MAX_CONTENT_LENGTH,
            "MAIL_SERVER": self.MAIL_SERVER,
            "MAIL_PORT": self.MAIL_PORT,
            "MAIL_USE_TLS": self.MAIL_USE_TLS,
            "MAIL_USE_SSL": self.MAIL_USE_SSL,
            "MAIL_USERNAME": self.MAIL_USERNAME,
            "MAIL_PASSWORD": self.MAIL_PASSWORD,
            "MAIL_DEFAULT_SENDER": self.MAIL_DEFAULT_SENDER,
            "SESSION_COOKIE_SECURE": self.SESSION_COOKIE_SECURE,
            "SESSION_COOKIE_HTTPONLY": self.SESSION_COOKIE_HTTPONLY,
            "SESSION_COOKIE_SAMESITE": self.SESSION_COOKIE_SAMESITE,
            "REDIS_URL": self.REDIS_URL,
            "CELERY_BROKER_URL": self.CELERY_BROKER_URL,
            "CELERY_RESULT_BACKEND": self.CELERY_RESULT_BACKEND,
            "JWT_SECRET_KEY": self.JWT_SECRET_KEY or self.SECRET_KEY,
            "JWT_ALGORITHM": self.JWT_ALGORITHM,
            "JWT_EXPIRATION_MINUTES": self.JWT_EXPIRATION_MINUTES,
        }


def get_settings() -> Settings:
    """Instancia y valida la configuración actual desde el entorno.

    Returns:
        Objeto ``Settings`` con las variables de entorno validadas.
    """
    return Settings()
