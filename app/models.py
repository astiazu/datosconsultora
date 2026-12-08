"""Modelos ORM de DatosConsultora en SQLAlchemy 2.0 (modo síncrono).

Define las 22 entidades persistentes de la plataforma utilizando anotaciones
tipadas ``Mapped`` / ``DynamicMapped``, ``mapped_column`` multilínea con
comentarios de tipo SQL y restricciones, y relaciones bidireccionales
``back_populates`` sobre ``db.Model`` (respaldado por ``DeclarativeBase`` en
``app.extensions``).

Mantiene los nombres de tablas, columnas, relaciones dinámicas y métodos
auxiliares de la rama ``main`` para preservar compatibilidad completa con las
rutas Flask, templates Jinja2 y workers existentes.
"""

from __future__ import annotations

import json
from datetime import datetime
from typing import Any

from flask_login import UserMixin
from sqlalchemy import (
    Boolean,
    DateTime,
    Float,
    ForeignKey,
    Integer,
    String,
    Text,
    UniqueConstraint,
    func,
    select,
)
from sqlalchemy.orm import DynamicMapped, Mapped, mapped_column, relationship
from werkzeug.security import check_password_hash, generate_password_hash

from app.extensions import db
from app.utils.datetime_utils import utc_now


class User(UserMixin, db.Model):
    """Cuenta de usuario registrada en la plataforma.

    Soporta autenticación tradicional con email/contraseña y acceso vía
    Google OAuth 2.0 (``google_id``).

    Attributes:
        id                   : Identificador único del usuario.
        nombre               : Nombre completo visible.
        email                : Correo electrónico único en minúsculas.
        telefono             : Número de teléfono/WhatsApp del usuario.
        password_hash        : Hash seguro de contraseña (``None`` en usuarios solo Google).
        google_id            : Identificador ``sub`` de Google OAuth (único, opcional).
        is_admin             : Indica privilegios de administrador del sistema.
        is_active_account    : Indica si la cuenta puede iniciar sesión.
        email_verificado     : Indica si el correo fue confirmado.
        telefono_verificado  : Indica si el teléfono fue confirmado.
        creado               : Fecha y hora UTC de alta.
    """

    __tablename__ = "user"

    id: Mapped[int] = mapped_column(
        Integer,              # Tipo de dato: INTEGER
        primary_key=True,     # Es primary key
    )
    nombre: Mapped[str] = mapped_column(
        String(100),          # Tipo de dato: VARCHAR(100)
        nullable=False,       # No puede ser nulo
    )
    email: Mapped[str] = mapped_column(
        String(120),          # Tipo de dato: VARCHAR(120)
        unique=True,          # Valor único por usuario
        nullable=False,       # No puede ser nulo
        index=True,           # Índice para búsquedas por email
    )
    telefono: Mapped[str] = mapped_column(
        String(30),           # Tipo de dato: VARCHAR(30)
        nullable=False,       # No puede ser nulo
    )
    password_hash: Mapped[str | None] = mapped_column(
        String(200),          # Tipo de dato: VARCHAR(200)
        nullable=True,        # Puede ser nulo (usuarios solo Google OAuth)
    )
    google_id: Mapped[str | None] = mapped_column(
        String(100),          # Tipo de dato: VARCHAR(100)
        unique=True,          # Valor único (sub de Google)
        nullable=True,        # Puede ser nulo
    )
    is_admin: Mapped[bool] = mapped_column(
        Boolean,              # Tipo de dato: BOOLEAN
        default=False,        # Valor por defecto: False
    )
    is_active_account: Mapped[bool] = mapped_column(
        Boolean,              # Tipo de dato: BOOLEAN
        default=True,         # Valor por defecto: True
    )
    email_verificado: Mapped[bool] = mapped_column(
        Boolean,              # Tipo de dato: BOOLEAN
        default=False,        # Valor por defecto: False
    )
    telefono_verificado: Mapped[bool] = mapped_column(
        Boolean,              # Tipo de dato: BOOLEAN
        default=False,        # Valor por defecto: False
    )
    creado: Mapped[datetime] = mapped_column(
        DateTime,             # Tipo de dato: DATETIME / TIMESTAMP
        default=utc_now,      # Valor por defecto: fecha/hora UTC actual
    )

    # --- Relaciones 1:1 ---
    profile: Mapped[UserProfile | None] = relationship(
        back_populates="user",
        uselist=False,
        cascade="all, delete-orphan",
    )
    user_plan: Mapped[UserPlan | None] = relationship(
        back_populates="user",
        uselist=False,
        cascade="all, delete-orphan",
    )

    # --- Relaciones 1:N (dinámicas para compatibilidad con rutas y templates) ---
    roles: DynamicMapped[UserRole] = relationship(
        back_populates="user",
        lazy="dynamic",
        cascade="all, delete-orphan",
    )
    activity_logs: DynamicMapped[ActivityLog] = relationship(
        back_populates="user",
        lazy="dynamic",
    )
    whatsapp_verifications: DynamicMapped[WhatsAppVerification] = relationship(
        back_populates="user",
        lazy="dynamic",
        cascade="all, delete-orphan",
    )
    files: DynamicMapped[UserFile] = relationship(
        back_populates="user",
        lazy="dynamic",
        cascade="all, delete-orphan",
    )
    transcriptions: DynamicMapped[Transcription] = relationship(
        back_populates="user",
        lazy="dynamic",
        cascade="all, delete-orphan",
    )
    assistants: DynamicMapped[Assistant] = relationship(
        back_populates="user",
        lazy="dynamic",
        cascade="all, delete-orphan",
    )
    analysis_sessions: DynamicMapped[AnalysisSession] = relationship(
        back_populates="user",
        lazy="dynamic",
        cascade="all, delete-orphan",
    )
    donations: DynamicMapped[Donation] = relationship(
        back_populates="user",
        lazy="dynamic",
        cascade="all, delete-orphan",
    )
    expedientes_monitoreados: DynamicMapped[ExpedienteMonitoreado] = relationship(
        back_populates="user",
        lazy="dynamic",
        cascade="all, delete-orphan",
    )
    sesiones_jurisdiccion: DynamicMapped[SesionJurisdiccion] = relationship(
        back_populates="user",
        lazy="dynamic",
        cascade="all, delete-orphan",
    )
    conversation_records: DynamicMapped[ConversationRecord] = relationship(
        back_populates="user",
        lazy="dynamic",
        cascade="all, delete-orphan",
    )
    sesiones_plataforma: DynamicMapped[SesionPlataforma] = relationship(
        back_populates="user",
        lazy="dynamic",
        cascade="all, delete-orphan",
    )
    extracciones: DynamicMapped[ExtraccionJob] = relationship(
        back_populates="user",
        lazy="dynamic",
        cascade="all, delete-orphan",
    )
    marcas_monitoreadas: DynamicMapped[MarcaMonitoreada] = relationship(
        back_populates="user",
        lazy="dynamic",
        cascade="all, delete-orphan",
    )

    def set_password(self, pw: str) -> None:
        """Hashea y almacena la contraseña del usuario.

        Args:
            pw: Contraseña en texto plano.
        """
        self.password_hash = generate_password_hash(pw)

    def check_password(self, pw: str) -> bool:
        """Valida una contraseña en texto plano contra el hash almacenado.

        Args:
            pw: Contraseña ingresada por el usuario.

        Returns:
            ``True`` si coincide; ``False`` si no coincide o si la cuenta es
            exclusiva de Google OAuth sin contraseña.
        """
        if not self.password_hash:
            return False
        return check_password_hash(self.password_hash, pw)


class ContactSettings(db.Model):
    """Configuración global de marca y datos de contacto del sitio.

    Almacena la información corporativa inyectada en las plantillas públicas y
    del panel mediante el context processor global.

    Attributes:
        id            : Identificador único del registro de configuración.
        email1        : Correo electrónico principal de contacto.
        email2        : Segundo correo electrónico opcional.
        email3        : Tercer correo electrónico opcional.
        whatsapp      : Número de WhatsApp comercial (formato internacional).
        telefono_fijo : Teléfono fijo comercial opcional.
        marca         : Nombre visible de la marca.
        slogan        : Frase institucional del sitio.
        texto_home    : Texto libre editable para la portada.
    """

    __tablename__ = "contact_settings"

    id: Mapped[int] = mapped_column(
        Integer,              # Tipo de dato: INTEGER
        primary_key=True,     # Es primary key
    )
    email1: Mapped[str | None] = mapped_column(
        String(120),          # Tipo de dato: VARCHAR(120)
        default="hola@datosconsultora.ar",  # Valor por defecto
    )
    email2: Mapped[str | None] = mapped_column(
        String(120),          # Tipo de dato: VARCHAR(120)
        default="",           # Valor por defecto: cadena vacía
    )
    email3: Mapped[str | None] = mapped_column(
        String(120),          # Tipo de dato: VARCHAR(120)
        default="",           # Valor por defecto: cadena vacía
    )
    whatsapp: Mapped[str | None] = mapped_column(
        String(30),           # Tipo de dato: VARCHAR(30)
        default="5491100000000",  # Valor por defecto
    )
    telefono_fijo: Mapped[str | None] = mapped_column(
        String(30),           # Tipo de dato: VARCHAR(30)
        default="",           # Valor por defecto: cadena vacía
    )
    marca: Mapped[str | None] = mapped_column(
        String(120),          # Tipo de dato: VARCHAR(120)
        default="DatosConsultora",  # Valor por defecto
    )
    slogan: Mapped[str | None] = mapped_column(
        String(250),          # Tipo de dato: VARCHAR(250)
        default="Transformamos datos, procesos y negocios con IA",  # Valor por defecto
    )
    texto_home: Mapped[str | None] = mapped_column(
        Text,                 # Tipo de dato: TEXT
        default="",           # Valor por defecto: cadena vacía
    )


class Role(db.Model):
    """Rol RBAC asignable a usuarios del sistema.

    Attributes:
        id          : Identificador único del rol.
        nombre      : Nombre único del rol (ej. ``admin``, ``usuario``).
        descripcion : Descripción legible de permisos del rol.
    """

    __tablename__ = "role"

    id: Mapped[int] = mapped_column(
        Integer,              # Tipo de dato: INTEGER
        primary_key=True,     # Es primary key
    )
    nombre: Mapped[str] = mapped_column(
        String(50),           # Tipo de dato: VARCHAR(50)
        unique=True,          # Valor único
        nullable=False,       # No puede ser nulo
    )
    descripcion: Mapped[str | None] = mapped_column(
        String(200),          # Tipo de dato: VARCHAR(200)
        nullable=True,        # Puede ser nulo
    )


class UserRole(db.Model):
    """Tabla intermedia de asignación entre ``User`` y ``Role``.

    Attributes:
        id      : Identificador único de la asignación.
        user_id : Clave foránea al usuario (``user.id``).
        role_id : Clave foránea al rol asignado (``role.id``).
    """

    __tablename__ = "user_role"

    id: Mapped[int] = mapped_column(
        Integer,              # Tipo de dato: INTEGER
        primary_key=True,     # Es primary key
    )
    user_id: Mapped[int | None] = mapped_column(
        Integer,              # Tipo de dato: INTEGER
        ForeignKey("user.id"),  # Clave foránea a user.id
        nullable=True,        # Puede ser nulo
        index=True,           # Índice para consultas por usuario
    )
    role_id: Mapped[int | None] = mapped_column(
        Integer,              # Tipo de dato: INTEGER
        ForeignKey("role.id"),  # Clave foránea a role.id
        nullable=True,        # Puede ser nulo
        index=True,           # Índice para consultas por rol
    )

    user: Mapped[User | None] = relationship(back_populates="roles")
    role: Mapped[Role | None] = relationship()


class ActivityLog(db.Model):
    """Registro de auditoría de eventos relevantes de seguridad y operación.

    Attributes:
        id      : Identificador único del registro de log.
        user_id : Clave foránea al usuario actor (``None`` en intentos anónimos).
        accion  : Código corto del evento (ej. ``login``, ``registro``).
        detalle : Descripción legible de lo ocurrido.
        fecha   : Fecha y hora UTC del evento.
        ip      : Dirección IP remota desde la que se originó la acción.
    """

    __tablename__ = "activity_log"

    id: Mapped[int] = mapped_column(
        Integer,              # Tipo de dato: INTEGER
        primary_key=True,     # Es primary key
    )
    user_id: Mapped[int | None] = mapped_column(
        Integer,              # Tipo de dato: INTEGER
        ForeignKey("user.id"),  # Clave foránea a user.id
        nullable=True,        # Puede ser nulo (ej. login fallido inexistente)
        index=True,           # Índice para filtrar logs por usuario
    )
    accion: Mapped[str] = mapped_column(
        String(200),          # Tipo de dato: VARCHAR(200)
        nullable=False,       # No puede ser nulo
        index=True,           # Índice para filtrar por tipo de acción
    )
    detalle: Mapped[str | None] = mapped_column(
        String(500),          # Tipo de dato: VARCHAR(500)
        nullable=True,        # Puede ser nulo
    )
    fecha: Mapped[datetime] = mapped_column(
        DateTime,             # Tipo de dato: DATETIME / TIMESTAMP
        default=utc_now,      # Valor por defecto: fecha/hora UTC actual
        index=True,           # Índice para ordenamiento cronológico
    )
    ip: Mapped[str | None] = mapped_column(
        String(50),           # Tipo de dato: VARCHAR(50)
        nullable=True,        # Puede ser nulo
    )

    user: Mapped[User | None] = relationship(back_populates="activity_logs")


class UserProfile(db.Model):
    """Información profesional y avatar extendido de un ``User``.

    Attributes:
        id      : Identificador único del perfil.
        user_id : Clave foránea al usuario propietario (``user.id``).
        empresa : Nombre de la empresa u organización.
        cargo   : Cargo o rol laboral del usuario.
        pais    : País de residencia u operación.
        avatar  : Nombre de archivo del avatar guardado.
    """

    __tablename__ = "user_profile"

    id: Mapped[int] = mapped_column(
        Integer,              # Tipo de dato: INTEGER
        primary_key=True,     # Es primary key
    )
    user_id: Mapped[int | None] = mapped_column(
        Integer,              # Tipo de dato: INTEGER
        ForeignKey("user.id"),  # Clave foránea a user.id
        nullable=True,        # Puede ser nulo
        index=True,           # Índice para búsqueda por usuario
    )
    empresa: Mapped[str | None] = mapped_column(
        String(120),          # Tipo de dato: VARCHAR(120)
        nullable=True,        # Puede ser nulo
    )
    cargo: Mapped[str | None] = mapped_column(
        String(120),          # Tipo de dato: VARCHAR(120)
        nullable=True,        # Puede ser nulo
    )
    pais: Mapped[str | None] = mapped_column(
        String(120),          # Tipo de dato: VARCHAR(120)
        nullable=True,        # Puede ser nulo
    )
    avatar: Mapped[str | None] = mapped_column(
        String(200),          # Tipo de dato: VARCHAR(200)
        nullable=True,        # Puede ser nulo
    )

    user: Mapped[User | None] = relationship(back_populates="profile")


class EmailVerificationToken(db.Model):
    """Token de un solo uso para verificar la dirección de email de un usuario.

    Attributes:
        id      : Identificador único del token.
        user_id : Clave foránea al usuario propietario (``user.id``).
        token   : Token criptográfico único enviado por correo.
        creado  : Fecha y hora UTC de emisión.
        usado   : Indica si el token ya fue consumido o invalidado.
    """

    __tablename__ = "email_verification_token"

    id: Mapped[int] = mapped_column(
        Integer,              # Tipo de dato: INTEGER
        primary_key=True,     # Es primary key
    )
    user_id: Mapped[int | None] = mapped_column(
        Integer,              # Tipo de dato: INTEGER
        ForeignKey("user.id"),  # Clave foránea a user.id
        nullable=True,        # Puede ser nulo
        index=True,           # Índice para invalidación por usuario
    )
    token: Mapped[str] = mapped_column(
        String(200),          # Tipo de dato: VARCHAR(200)
        unique=True,          # Valor único
        nullable=False,       # No puede ser nulo
    )
    creado: Mapped[datetime] = mapped_column(
        DateTime,             # Tipo de dato: DATETIME / TIMESTAMP
        default=utc_now,      # Valor por defecto: fecha/hora UTC actual
    )
    usado: Mapped[bool] = mapped_column(
        Boolean,              # Tipo de dato: BOOLEAN
        default=False,        # Valor por defecto: False
    )

    user: Mapped[User | None] = relationship()


class PasswordResetToken(db.Model):
    """Token de un solo uso para el flujo de recuperación de contraseña.

    Attributes:
        id      : Identificador único del token.
        user_id : Clave foránea al usuario solicitante (``user.id``).
        token   : Token criptográfico único de recuperación.
        creado  : Fecha y hora UTC de generación.
        usado   : Indica si el token ya fue utilizado o invalidado.
    """

    __tablename__ = "password_reset_token"

    id: Mapped[int] = mapped_column(
        Integer,              # Tipo de dato: INTEGER
        primary_key=True,     # Es primary key
    )
    user_id: Mapped[int | None] = mapped_column(
        Integer,              # Tipo de dato: INTEGER
        ForeignKey("user.id"),  # Clave foránea a user.id
        nullable=True,        # Puede ser nulo
        index=True,           # Índice para búsqueda por usuario
    )
    token: Mapped[str] = mapped_column(
        String(200),          # Tipo de dato: VARCHAR(200)
        unique=True,          # Valor único
        nullable=False,       # No puede ser nulo
    )
    creado: Mapped[datetime] = mapped_column(
        DateTime,             # Tipo de dato: DATETIME / TIMESTAMP
        default=utc_now,      # Valor por defecto: fecha/hora UTC actual
    )
    usado: Mapped[bool] = mapped_column(
        Boolean,              # Tipo de dato: BOOLEAN
        default=False,        # Valor por defecto: False
    )

    user: Mapped[User | None] = relationship()


class WhatsAppVerification(db.Model):
    """Código numérico de 6 dígitos para verificación manual de WhatsApp.

    Attributes:
        id      : Identificador único del registro de verificación.
        user_id : Clave foránea al usuario (``user.id``).
        codigo  : Código numérico de 6 dígitos generado.
        creado  : Fecha y hora UTC de generación.
        usado   : Indica si el código ya fue validado o reemplazado.
    """

    __tablename__ = "whats_app_verification"

    id: Mapped[int] = mapped_column(
        Integer,              # Tipo de dato: INTEGER
        primary_key=True,     # Es primary key
    )
    user_id: Mapped[int | None] = mapped_column(
        Integer,              # Tipo de dato: INTEGER
        ForeignKey("user.id"),  # Clave foránea a user.id
        nullable=True,        # Puede ser nulo
        index=True,           # Índice para búsqueda por usuario
    )
    codigo: Mapped[str] = mapped_column(
        String(6),            # Tipo de dato: VARCHAR(6)
        nullable=False,       # No puede ser nulo
    )
    creado: Mapped[datetime] = mapped_column(
        DateTime,             # Tipo de dato: DATETIME / TIMESTAMP
        default=utc_now,      # Valor por defecto: fecha/hora UTC actual
    )
    usado: Mapped[bool] = mapped_column(
        Boolean,              # Tipo de dato: BOOLEAN
        default=False,        # Valor por defecto: False
    )

    user: Mapped[User | None] = relationship(back_populates="whatsapp_verifications")


class UserFile(db.Model):
    """Metadatos de un archivo multimedia o documento subido por un usuario.

    Attributes:
        id       : Identificador único del archivo.
        user_id  : Clave foránea al usuario propietario (``user.id``).
        filename : Nombre original sanitizado del archivo.
        filepath : Ruta física en almacenamiento local.
        tipo     : Categoría del archivo (ej. ``audio``, ``video``).
        fecha    : Fecha y hora UTC de carga.
    """

    __tablename__ = "user_file"

    id: Mapped[int] = mapped_column(
        Integer,              # Tipo de dato: INTEGER
        primary_key=True,     # Es primary key
    )
    user_id: Mapped[int | None] = mapped_column(
        Integer,              # Tipo de dato: INTEGER
        ForeignKey("user.id"),  # Clave foránea a user.id
        nullable=True,        # Puede ser nulo
        index=True,           # Índice para listado por usuario
    )
    filename: Mapped[str | None] = mapped_column(
        String(200),          # Tipo de dato: VARCHAR(200)
        nullable=True,        # Puede ser nulo
    )
    filepath: Mapped[str | None] = mapped_column(
        String(300),          # Tipo de dato: VARCHAR(300)
        nullable=True,        # Puede ser nulo
    )
    tipo: Mapped[str | None] = mapped_column(
        String(50),           # Tipo de dato: VARCHAR(50)
        nullable=True,        # Puede ser nulo
    )
    fecha: Mapped[datetime] = mapped_column(
        DateTime,             # Tipo de dato: DATETIME / TIMESTAMP
        default=utc_now,      # Valor por defecto: fecha/hora UTC actual
    )

    user: Mapped[User | None] = relationship(back_populates="files")


class Transcription(db.Model):
    """Transcripción de audio/video asociada a un usuario y a su archivo origen.

    Attributes:
        id      : Identificador único de la transcripción.
        user_id : Clave foránea al usuario propietario (``user.id``).
        file_id : Clave foránea al archivo fuente (``user_file.id``).
        texto   : Texto completo transcripto.
        fecha   : Fecha y hora UTC de generación.
    """

    __tablename__ = "transcription"

    id: Mapped[int] = mapped_column(
        Integer,              # Tipo de dato: INTEGER
        primary_key=True,     # Es primary key
    )
    user_id: Mapped[int | None] = mapped_column(
        Integer,              # Tipo de dato: INTEGER
        ForeignKey("user.id"),  # Clave foránea a user.id
        nullable=True,        # Puede ser nulo
        index=True,           # Índice para consultas por usuario
    )
    file_id: Mapped[int | None] = mapped_column(
        Integer,              # Tipo de dato: INTEGER
        ForeignKey("user_file.id"),  # Clave foránea a user_file.id
        nullable=True,        # Puede ser nulo
    )
    texto: Mapped[str | None] = mapped_column(
        Text,                 # Tipo de dato: TEXT
        nullable=True,        # Puede ser nulo
    )
    fecha: Mapped[datetime] = mapped_column(
        DateTime,             # Tipo de dato: DATETIME / TIMESTAMP
        default=utc_now,      # Valor por defecto: fecha/hora UTC actual
        index=True,           # Índice para historial y conteo mensual
    )

    user: Mapped[User | None] = relationship(back_populates="transcriptions")
    file: Mapped[UserFile | None] = relationship()


class Assistant(db.Model):
    """Definición de asistente IA personalizado (reservado para futura expansión).

    Attributes:
        id          : Identificador único del asistente.
        user_id     : Clave foránea al usuario creador (``user.id``).
        nombre      : Nombre asignado al asistente.
        descripcion : Descripción de propósito o prompt base.
        creado      : Fecha y hora UTC de creación.
    """

    __tablename__ = "assistant"

    id: Mapped[int] = mapped_column(
        Integer,              # Tipo de dato: INTEGER
        primary_key=True,     # Es primary key
    )
    user_id: Mapped[int | None] = mapped_column(
        Integer,              # Tipo de dato: INTEGER
        ForeignKey("user.id"),  # Clave foránea a user.id
        nullable=True,        # Puede ser nulo
        index=True,           # Índice para búsqueda por usuario
    )
    nombre: Mapped[str | None] = mapped_column(
        String(120),          # Tipo de dato: VARCHAR(120)
        nullable=True,        # Puede ser nulo
    )
    descripcion: Mapped[str | None] = mapped_column(
        String(300),          # Tipo de dato: VARCHAR(300)
        nullable=True,        # Puede ser nulo
    )
    creado: Mapped[datetime] = mapped_column(
        DateTime,             # Tipo de dato: DATETIME / TIMESTAMP
        default=utc_now,      # Valor por defecto: fecha/hora UTC actual
    )

    user: Mapped[User | None] = relationship(back_populates="assistants")


class AnalysisSession(db.Model):
    """Registro persistido de un análisis de sentimientos del flujo básico.

    Attributes:
        id                : Identificador único de la sesión de análisis.
        user_id           : Clave foránea al usuario propietario (``user.id``).
        fecha             : Fecha y hora UTC de ejecución.
        red_social        : Plataforma detectada (ej. ``facebook``, ``instagram``).
        contexto          : Contexto opcional ingresado por el usuario.
        total_comentarios : Cantidad de comentarios procesados.
        resultado_json    : Resultado completo serializado como cadena JSON.
    """

    __tablename__ = "analysis_session"

    id: Mapped[int] = mapped_column(
        Integer,              # Tipo de dato: INTEGER
        primary_key=True,     # Es primary key
    )
    user_id: Mapped[int | None] = mapped_column(
        Integer,              # Tipo de dato: INTEGER
        ForeignKey("user.id"),  # Clave foránea a user.id
        nullable=True,        # Puede ser nulo
        index=True,           # Índice para consultas por usuario
    )
    fecha: Mapped[datetime] = mapped_column(
        DateTime,             # Tipo de dato: DATETIME / TIMESTAMP
        default=utc_now,      # Valor por defecto: fecha/hora UTC actual
        index=True,           # Índice para historial y conteo mensual
    )
    red_social: Mapped[str | None] = mapped_column(
        String(50),           # Tipo de dato: VARCHAR(50)
        nullable=True,        # Puede ser nulo
    )
    contexto: Mapped[str | None] = mapped_column(
        String(500),          # Tipo de dato: VARCHAR(500)
        nullable=True,        # Puede ser nulo
    )
    total_comentarios: Mapped[int | None] = mapped_column(
        Integer,              # Tipo de dato: INTEGER
        nullable=True,        # Puede ser nulo
    )
    resultado_json: Mapped[str | None] = mapped_column(
        Text,                 # Tipo de dato: TEXT (JSON serializado)
        nullable=True,        # Puede ser nulo
    )

    user: Mapped[User | None] = relationship(back_populates="analysis_sessions")

    def obtener_resultado(self) -> dict[str, Any]:
        """Deserializa ``resultado_json`` a un diccionario Python.

        Returns:
            Diccionario con los resultados del análisis o ``{}`` si es nulo o
            contiene JSON inválido.
        """
        if not self.resultado_json:
            return {}
        try:
            return json.loads(self.resultado_json)
        except (TypeError, ValueError):
            return {}


class Plan(db.Model):
    """Catálogo de planes comerciales configurables desde el panel admin.

    Attributes:
        id                         : Identificador único del plan.
        nombre                     : Clave interna única (``free``, ``bronce``, ``plata``, ``oro``, ``lifetime``).
        display_name               : Nombre comercial visible en la UI.
        descripcion                : Descripción comercial del plan.
        precio_mensual             : Precio de suscripción mensual en ARS.
        precio_anual               : Precio de suscripción anual en ARS.
        precio_lifetime            : Precio de pago único vitalicio (opcional).
        es_lifetime                : Indica si es un plan de acceso vitalicio.
        activo                     : Indica si el plan se muestra disponible.
        orden                      : Posición de ordenamiento visual.
        incluye_historial          : Habilita el módulo de historial.
        incluye_motor_semantico    : Habilita el Motor Semántico (MIC) y Monitor.
        incluye_agentes            : Habilita el módulo de Agentes Judiciales.
        incluye_actividad_completa : Habilita auditoría de actividad completa.
        limite_transcripciones_mes : Cuota mensual de transcripciones.
        limite_analisis_mes        : Cuota mensual de análisis.
        icono                      : Clase CSS de Bootstrap Icons para la UI.
        color                      : Variante de color Bootstrap para badges.
    """

    __tablename__ = "plan"

    id: Mapped[int] = mapped_column(
        Integer,              # Tipo de dato: INTEGER
        primary_key=True,     # Es primary key
    )
    nombre: Mapped[str] = mapped_column(
        String(50),           # Tipo de dato: VARCHAR(50)
        unique=True,          # Valor único
        nullable=False,       # No puede ser nulo
    )
    display_name: Mapped[str] = mapped_column(
        String(100),          # Tipo de dato: VARCHAR(100)
        nullable=False,       # No puede ser nulo
    )
    descripcion: Mapped[str | None] = mapped_column(
        Text,                 # Tipo de dato: TEXT
        default="",           # Valor por defecto: cadena vacía
    )
    precio_mensual: Mapped[float] = mapped_column(
        Float,                # Tipo de dato: FLOAT
        default=0.0,          # Valor por defecto: 0.0
    )
    precio_anual: Mapped[float] = mapped_column(
        Float,                # Tipo de dato: FLOAT
        default=0.0,          # Valor por defecto: 0.0
    )
    precio_lifetime: Mapped[float | None] = mapped_column(
        Float,                # Tipo de dato: FLOAT
        nullable=True,        # Puede ser nulo
    )
    es_lifetime: Mapped[bool] = mapped_column(
        Boolean,              # Tipo de dato: BOOLEAN
        default=False,        # Valor por defecto: False
    )
    activo: Mapped[bool] = mapped_column(
        Boolean,              # Tipo de dato: BOOLEAN
        default=True,         # Valor por defecto: True
    )
    orden: Mapped[int] = mapped_column(
        Integer,              # Tipo de dato: INTEGER
        default=0,            # Valor por defecto: 0
    )

    # Features incluidas
    incluye_historial: Mapped[bool] = mapped_column(
        Boolean,              # Tipo de dato: BOOLEAN
        default=False,        # Valor por defecto: False
    )
    incluye_motor_semantico: Mapped[bool] = mapped_column(
        Boolean,              # Tipo de dato: BOOLEAN
        default=False,        # Valor por defecto: False
    )
    incluye_agentes: Mapped[bool] = mapped_column(
        Boolean,              # Tipo de dato: BOOLEAN
        default=False,        # Valor por defecto: False
    )
    incluye_actividad_completa: Mapped[bool] = mapped_column(
        Boolean,              # Tipo de dato: BOOLEAN
        default=False,        # Valor por defecto: False
    )

    # Límites mensuales de uso
    limite_transcripciones_mes: Mapped[int] = mapped_column(
        Integer,              # Tipo de dato: INTEGER
        default=5,            # Valor por defecto: 5
    )
    limite_analisis_mes: Mapped[int] = mapped_column(
        Integer,              # Tipo de dato: INTEGER
        default=3,            # Valor por defecto: 3
    )

    # Metadatos visuales
    icono: Mapped[str | None] = mapped_column(
        String(50),           # Tipo de dato: VARCHAR(50)
        default="bi-award",   # Valor por defecto: bi-award
    )
    color: Mapped[str | None] = mapped_column(
        String(20),           # Tipo de dato: VARCHAR(20)
        default="secondary",  # Valor por defecto: secondary
    )

    def tiene_feature(self, feature: str) -> bool:
        """Indica si el plan habilita una funcionalidad específica.

        Args:
            feature: Clave lógica de la feature (``historial``,
                ``motor_semantico``, ``agentes`` o ``actividad_completa``).

        Returns:
            ``True`` si el plan incluye la feature; ``False`` en caso contrario.
        """
        features_map = {
            "historial": self.incluye_historial,
            "motor_semantico": self.incluye_motor_semantico,
            "agentes": self.incluye_agentes,
            "actividad_completa": self.incluye_actividad_completa,
        }
        return bool(features_map.get(feature, False))


class UserPlan(db.Model):
    """Suscripción activa, límites y contadores de consumo de un usuario.

    Attributes:
        id                        : Identificador único de la suscripción.
        user_id                   : Clave foránea única al usuario (``user.id``).
        plan_id                   : Clave foránea al catálogo ``plan.id``.
        plan                      : Nombre legacy del plan (compatibilidad).
        consumo_transcripciones   : Contador de transcripciones consumidas.
        consumo_analisis          : Contador de análisis consumidos.
        limite_transcripciones    : Límite de transcripciones (legacy/caché).
        limite_analisis           : Límite de análisis (legacy/caché).
        fecha_inicio              : Fecha y hora UTC de inicio de suscripción.
        fecha_fin                 : Fecha y hora UTC de vencimiento (opcional).
        es_lifetime               : Indica acceso vitalicio sin vencimiento.
        fecha_expiracion_cafecito : Vencimiento del badge por donación Cafecito.
    """

    __tablename__ = "user_plan"

    id: Mapped[int] = mapped_column(
        Integer,              # Tipo de dato: INTEGER
        primary_key=True,     # Es primary key
    )
    user_id: Mapped[int | None] = mapped_column(
        Integer,              # Tipo de dato: INTEGER
        ForeignKey("user.id"),  # Clave foránea a user.id
        unique=True,          # Relación 1:1 con User
        nullable=True,        # Puede ser nulo
        index=True,           # Índice para consultas por usuario
    )
    plan_id: Mapped[int | None] = mapped_column(
        Integer,              # Tipo de dato: INTEGER
        ForeignKey("plan.id"),  # Clave foránea a plan.id
        nullable=True,        # Puede ser nulo
    )
    plan: Mapped[str | None] = mapped_column(
        String(120),          # Tipo de dato: VARCHAR(120)
        default="bronce",     # Valor por defecto: bronce (legacy)
    )
    consumo_transcripciones: Mapped[int] = mapped_column(
        Integer,              # Tipo de dato: INTEGER
        default=0,            # Valor por defecto: 0
    )
    consumo_analisis: Mapped[int] = mapped_column(
        Integer,              # Tipo de dato: INTEGER
        default=0,            # Valor por defecto: 0
    )
    limite_transcripciones: Mapped[int] = mapped_column(
        Integer,              # Tipo de dato: INTEGER
        default=5,            # Valor por defecto: 5
    )
    limite_analisis: Mapped[int] = mapped_column(
        Integer,              # Tipo de dato: INTEGER
        default=3,            # Valor por defecto: 3
    )
    fecha_inicio: Mapped[datetime] = mapped_column(
        DateTime,             # Tipo de dato: DATETIME / TIMESTAMP
        default=utc_now,      # Valor por defecto: fecha/hora UTC actual
    )
    fecha_fin: Mapped[datetime | None] = mapped_column(
        DateTime,             # Tipo de dato: DATETIME / TIMESTAMP
        nullable=True,        # Puede ser nulo
    )
    es_lifetime: Mapped[bool] = mapped_column(
        Boolean,              # Tipo de dato: BOOLEAN
        default=False,        # Valor por defecto: False
    )
    fecha_expiracion_cafecito: Mapped[datetime | None] = mapped_column(
        DateTime,             # Tipo de dato: DATETIME / TIMESTAMP
        nullable=True,        # Puede ser nulo
    )

    user: Mapped[User | None] = relationship(back_populates="user_plan")
    plan_obj: Mapped[Plan | None] = relationship()

    def obtener_plan_obj(self) -> Plan | None:
        """Resuelve el objeto ``Plan`` vigente del usuario.

        Returns:
            El ``Plan`` vinculado o el plan ``bronce`` como fallback.
        """
        if self.plan_obj is not None:
            return self.plan_obj
        return db.session.scalars(
            select(Plan).where(Plan.nombre == "bronce").limit(1)
        ).first()

    def puede_usar_feature(self, feature: str) -> bool:
        """Verifica si el plan del usuario incluye una feature determinada.

        Args:
            feature: Nombre lógico de la funcionalidad a consultar.

        Returns:
            ``True`` si el usuario tiene acceso; ``False`` en caso contrario.
        """
        plan = self.obtener_plan_obj()
        return plan.tiene_feature(feature) if plan else False

    def tiene_badge_cafecito(self) -> bool:
        """Indica si el usuario posee el reconocimiento de donante activo.

        Returns:
            ``True`` si ``fecha_expiracion_cafecito`` es posterior a ``utc_now()``.
        """
        if not self.fecha_expiracion_cafecito:
            return False
        return utc_now() < self.fecha_expiracion_cafecito

    def consumo_transcripciones_mes(self) -> int:
        """Cuenta las transcripciones registradas durante el mes UTC actual.

        Returns:
            Número de filas en ``Transcription`` desde el inicio del mes.
        """
        inicio_mes = utc_now().replace(day=1, hour=0, minute=0, second=0, microsecond=0)
        stmt = select(func.count(Transcription.id)).where(
            Transcription.user_id == self.user_id,
            Transcription.fecha >= inicio_mes,
        )
        return int(db.session.scalar(stmt) or 0)

    def consumo_analisis_mes(self) -> int:
        """Cuenta los análisis registrados durante el mes UTC actual.

        Returns:
            Número de filas en ``AnalysisSession`` desde el inicio del mes.
        """
        inicio_mes = utc_now().replace(day=1, hour=0, minute=0, second=0, microsecond=0)
        stmt = select(func.count(AnalysisSession.id)).where(
            AnalysisSession.user_id == self.user_id,
            AnalysisSession.fecha >= inicio_mes,
        )
        return int(db.session.scalar(stmt) or 0)


class Donation(db.Model):
    """Registro de donaciones únicas ('Invitame un cafecito') vía Mercado Pago.

    Attributes:
        id                 : Identificador único de la donación.
        user_id            : Clave foránea al usuario donante (``user.id``).
        monto              : Importe económico de la donación.
        moneda             : Código ISO de moneda (por defecto ``ARS``).
        mp_payment_id      : ID único del pago confirmado por Mercado Pago.
        mp_preference_id   : ID de preferencia Checkout Pro de Mercado Pago.
        external_reference : Referencia externa única generada por la app.
        estado             : Estado del pago (``pending``, ``approved``, ``rejected``).
        mensaje            : Mensaje opcional dejado por el donante.
        fecha              : Fecha y hora UTC de creación.
    """

    __tablename__ = "donation"

    id: Mapped[int] = mapped_column(
        Integer,              # Tipo de dato: INTEGER
        primary_key=True,     # Es primary key
    )
    user_id: Mapped[int | None] = mapped_column(
        Integer,              # Tipo de dato: INTEGER
        ForeignKey("user.id"),  # Clave foránea a user.id
        nullable=True,        # Puede ser nulo
        index=True,           # Índice para consultas por usuario
    )
    monto: Mapped[float] = mapped_column(
        Float,                # Tipo de dato: FLOAT
        nullable=False,       # No puede ser nulo
    )
    moneda: Mapped[str] = mapped_column(
        String(10),           # Tipo de dato: VARCHAR(10)
        default="ARS",        # Valor por defecto: ARS
    )
    mp_payment_id: Mapped[str | None] = mapped_column(
        String(100),          # Tipo de dato: VARCHAR(100)
        unique=True,          # Valor único para idempotencia de pagos
        nullable=True,        # Puede ser nulo hasta confirmación webhook
    )
    mp_preference_id: Mapped[str | None] = mapped_column(
        String(100),          # Tipo de dato: VARCHAR(100)
        nullable=True,        # Puede ser nulo
    )
    external_reference: Mapped[str] = mapped_column(
        String(100),          # Tipo de dato: VARCHAR(100)
        unique=True,          # Valor único para reconciliación webhook
        nullable=False,       # No puede ser nulo
    )
    estado: Mapped[str] = mapped_column(
        String(50),           # Tipo de dato: VARCHAR(50)
        default="pending",    # Valor por defecto: pending
    )
    mensaje: Mapped[str] = mapped_column(
        String(500),          # Tipo de dato: VARCHAR(500)
        default="",           # Valor por defecto: cadena vacía
    )
    fecha: Mapped[datetime] = mapped_column(
        DateTime,             # Tipo de dato: DATETIME / TIMESTAMP
        default=utc_now,      # Valor por defecto: fecha/hora UTC actual
    )

    user: Mapped[User | None] = relationship(back_populates="donations")


class ExpedienteMonitoreado(db.Model):
    """Expediente judicial configurado por un usuario para seguimiento periódico.

    Attributes:
        id              : Identificador único del expediente monitoreado.
        user_id         : Clave foránea al usuario propietario (``user.id``).
        jurisdiccion    : Código de jurisdicción (ej. ``mev_scba``, ``cordoba_sac``).
        nombre          : Alias legible asignado por el usuario.
        parametros_json : Filtros específicos de la jurisdicción en JSON.
        activo          : Indica si el expediente sigue activo para el worker.
        creado          : Fecha y hora UTC de alta.
    """

    __tablename__ = "expediente_monitoreado"

    id: Mapped[int] = mapped_column(
        Integer,              # Tipo de dato: INTEGER
        primary_key=True,     # Es primary key
    )
    user_id: Mapped[int] = mapped_column(
        Integer,              # Tipo de dato: INTEGER
        ForeignKey("user.id"),  # Clave foránea a user.id
        nullable=False,       # No puede ser nulo
        index=True,           # Índice para consultas por usuario
    )
    jurisdiccion: Mapped[str] = mapped_column(
        String(50),           # Tipo de dato: VARCHAR(50)
        nullable=False,       # No puede ser nulo
    )
    nombre: Mapped[str] = mapped_column(
        String(200),          # Tipo de dato: VARCHAR(200)
        nullable=False,       # No puede ser nulo
    )
    parametros_json: Mapped[str] = mapped_column(
        Text,                 # Tipo de dato: TEXT (JSON serializado)
        default="{}",         # Valor por defecto: objeto JSON vacío
    )
    activo: Mapped[bool] = mapped_column(
        Boolean,              # Tipo de dato: BOOLEAN
        default=True,         # Valor por defecto: True
    )
    creado: Mapped[datetime] = mapped_column(
        DateTime,             # Tipo de dato: DATETIME / TIMESTAMP
        default=utc_now,      # Valor por defecto: fecha/hora UTC actual
    )

    user: Mapped[User] = relationship(back_populates="expedientes_monitoreados")
    estados: DynamicMapped[ExpedienteEstado] = relationship(
        back_populates="expediente_monitoreado",
        lazy="dynamic",
        cascade="all, delete-orphan",
    )

    def parametros(self) -> dict[str, Any]:
        """Devuelve los parámetros específicos de búsqueda deserializados.

        Returns:
            Diccionario con los campos de la jurisdicción o ``{}`` si falla el parseo.
        """
        try:
            return json.loads(self.parametros_json or "{}")
        except (TypeError, ValueError):
            return {}

    def set_parametros(self, datos: dict[str, Any]) -> None:
        """Serializa y almacena los parámetros específicos del expediente.

        Args:
            datos: Diccionario de parámetros definidos por la jurisdicción.
        """
        self.parametros_json = json.dumps(datos, ensure_ascii=False)


class ExpedienteEstado(db.Model):
    """Último estado detectado de un expediente monitoreado.

    Attributes:
        id                        : Identificador único del estado guardado.
        expediente_monitoreado_id : Clave foránea a ``expediente_monitoreado.id``.
        expediente_id_externo     : Número o identificador de la causa en el portal.
        caratula                  : Carátula judicial del expediente.
        estado                    : Estado procesal informado por el portal.
        fecha_inicio              : Fecha de inicio declarada en el portal.
        ultima_novedad            : Último movimiento o proveído detectado.
        actualizado               : Fecha y hora UTC de última actualización.
    """

    __tablename__ = "expediente_estado"

    id: Mapped[int] = mapped_column(
        Integer,              # Tipo de dato: INTEGER
        primary_key=True,     # Es primary key
    )
    expediente_monitoreado_id: Mapped[int] = mapped_column(
        Integer,              # Tipo de dato: INTEGER
        ForeignKey("expediente_monitoreado.id"),  # Clave foránea al expediente
        nullable=False,       # No puede ser nulo
        index=True,           # Índice para consultas por expediente
    )
    expediente_id_externo: Mapped[str | None] = mapped_column(
        String(100),          # Tipo de dato: VARCHAR(100)
        nullable=True,        # Puede ser nulo
    )
    caratula: Mapped[str | None] = mapped_column(
        String(300),          # Tipo de dato: VARCHAR(300)
        nullable=True,        # Puede ser nulo
    )
    estado: Mapped[str | None] = mapped_column(
        String(200),          # Tipo de dato: VARCHAR(200)
        nullable=True,        # Puede ser nulo
    )
    fecha_inicio: Mapped[str | None] = mapped_column(
        String(100),          # Tipo de dato: VARCHAR(100)
        nullable=True,        # Puede ser nulo
    )
    ultima_novedad: Mapped[str | None] = mapped_column(
        String(300),          # Tipo de dato: VARCHAR(300)
        nullable=True,        # Puede ser nulo
    )
    actualizado: Mapped[datetime] = mapped_column(
        DateTime,             # Tipo de dato: DATETIME / TIMESTAMP
        default=utc_now,      # Valor por defecto: fecha/hora UTC actual
    )

    expediente_monitoreado: Mapped[ExpedienteMonitoreado] = relationship(
        back_populates="estados"
    )


class SesionJurisdiccion(db.Model):
    """Estado de sesión (cookies/localStorage) subido para portales judiciales.

    Attributes:
        id                 : Identificador único de la sesión.
        user_id            : Clave foránea al usuario propietario (``user.id``).
        jurisdiccion       : Código de jurisdicción (ej. ``mev_scba``).
        storage_state_json : Contenido ``storage_state`` de Playwright en JSON.
        actualizado        : Fecha y hora UTC de última carga.
        expirada           : Marca si el portal rechazó la sesión en el worker.
    """

    __tablename__ = "sesion_jurisdiccion"
    __table_args__ = (
        UniqueConstraint(
            "user_id", "jurisdiccion", name="uq_sesion_user_jurisdiccion"
        ),
    )

    id: Mapped[int] = mapped_column(
        Integer,              # Tipo de dato: INTEGER
        primary_key=True,     # Es primary key
    )
    user_id: Mapped[int] = mapped_column(
        Integer,              # Tipo de dato: INTEGER
        ForeignKey("user.id"),  # Clave foránea a user.id
        nullable=False,       # No puede ser nulo
        index=True,           # Índice para consultas por usuario
    )
    jurisdiccion: Mapped[str] = mapped_column(
        String(50),           # Tipo de dato: VARCHAR(50)
        nullable=False,       # No puede ser nulo
    )
    storage_state_json: Mapped[str | None] = mapped_column(
        Text,                 # Tipo de dato: TEXT (JSON storage_state)
        nullable=True,        # Puede ser nulo
    )
    actualizado: Mapped[datetime] = mapped_column(
        DateTime,             # Tipo de dato: DATETIME / TIMESTAMP
        default=utc_now,      # Valor por defecto: fecha/hora UTC actual
    )
    expirada: Mapped[bool] = mapped_column(
        Boolean,              # Tipo de dato: BOOLEAN
        default=False,        # Valor por defecto: False
    )

    user: Mapped[User] = relationship(back_populates="sesiones_jurisdiccion")


class ConversationRecord(db.Model):
    """Persistencia JSON de una ``Conversation`` del MIC y su análisis semántico.

    Attributes:
        id                 : Identificador único del registro en base de datos.
        user_id            : Clave foránea al usuario propietario (``user.id``).
        conversation_id    : Identificador lógico de la entidad ``Conversation``.
        source             : Fuente de origen (``facebook``, ``instagram``, ``x``, etc.).
        title              : Título descriptivo de la conversación.
        total_messages     : Total de mensajes incluidos en la conversación.
        total_participants : Total de participantes únicos detectados.
        conversation_json  : Entidad ``Conversation`` serializada a JSON.
        resultado_json     : Resultado del Motor Semántico serializado a JSON.
        contexto           : Contexto acotado (hasta 500 caracteres).
        estado             : Estado del registro (``pendiente`` o ``analizada``).
        fecha              : Fecha y hora UTC de guardado.
    """

    __tablename__ = "conversation_record"

    id: Mapped[int] = mapped_column(
        Integer,              # Tipo de dato: INTEGER
        primary_key=True,     # Es primary key
    )
    user_id: Mapped[int] = mapped_column(
        Integer,              # Tipo de dato: INTEGER
        ForeignKey("user.id"),  # Clave foránea a user.id
        nullable=False,       # No puede ser nulo
        index=True,           # Índice para consultas por usuario
    )
    conversation_id: Mapped[str] = mapped_column(
        String(100),          # Tipo de dato: VARCHAR(100)
        nullable=False,       # No puede ser nulo
    )
    source: Mapped[str | None] = mapped_column(
        String(50),           # Tipo de dato: VARCHAR(50)
        nullable=True,        # Puede ser nulo
    )
    title: Mapped[str | None] = mapped_column(
        String(200),          # Tipo de dato: VARCHAR(200)
        nullable=True,        # Puede ser nulo
    )
    total_messages: Mapped[int | None] = mapped_column(
        Integer,              # Tipo de dato: INTEGER
        nullable=True,        # Puede ser nulo
    )
    total_participants: Mapped[int | None] = mapped_column(
        Integer,              # Tipo de dato: INTEGER
        nullable=True,        # Puede ser nulo
    )
    conversation_json: Mapped[str] = mapped_column(
        Text,                 # Tipo de dato: TEXT (Conversation JSON)
        nullable=False,       # No puede ser nulo
    )
    resultado_json: Mapped[str | None] = mapped_column(
        Text,                 # Tipo de dato: TEXT (AnalysisResult JSON)
        nullable=True,        # Puede ser nulo hasta ejecutarse el análisis
    )
    contexto: Mapped[str | None] = mapped_column(
        String(500),          # Tipo de dato: VARCHAR(500)
        nullable=True,        # Puede ser nulo
    )
    estado: Mapped[str] = mapped_column(
        String(50),           # Tipo de dato: VARCHAR(50)
        default="pendiente",  # Valor por defecto: pendiente
    )
    fecha: Mapped[datetime] = mapped_column(
        DateTime,             # Tipo de dato: DATETIME / TIMESTAMP
        default=utc_now,      # Valor por defecto: fecha/hora UTC actual
        index=True,           # Índice para ordenamiento en historial
    )

    user: Mapped[User] = relationship(back_populates="conversation_records")

    def obtener_resultado(self) -> dict[str, Any]:
        """Deserializa ``resultado_json`` a un diccionario Python.

        Returns:
            Diccionario con el análisis semántico o ``{}`` si no existe o es inválido.
        """
        if not self.resultado_json:
            return {}
        try:
            return json.loads(self.resultado_json)
        except (TypeError, ValueError):
            return {}


class SesionPlataforma(db.Model):
    """Sesión autenticada de una red social asociada a un usuario.

    Attributes:
        id                 : Identificador único de la sesión.
        user_id            : Clave foránea al usuario propietario (``user.id``).
        plataforma         : Nombre de la red social (ej. ``instagram``).
        storage_state_json : Credenciales/cookies serializadas de la plataforma.
        actualizado        : Fecha y hora UTC de última actualización.
        expirada           : Indica si la sesión dejó de ser válida.
    """

    __tablename__ = "sesion_plataforma"
    __table_args__ = (
        UniqueConstraint("user_id", "plataforma", name="uq_sesion_plataforma_user"),
    )

    id: Mapped[int] = mapped_column(
        Integer,              # Tipo de dato: INTEGER
        primary_key=True,     # Es primary key
    )
    user_id: Mapped[int] = mapped_column(
        Integer,              # Tipo de dato: INTEGER
        ForeignKey("user.id"),  # Clave foránea a user.id
        nullable=False,       # No puede ser nulo
        index=True,           # Índice para consultas por usuario
    )
    plataforma: Mapped[str] = mapped_column(
        String(50),           # Tipo de dato: VARCHAR(50)
        nullable=False,       # No puede ser nulo
    )
    storage_state_json: Mapped[str | None] = mapped_column(
        Text,                 # Tipo de dato: TEXT (sesión serializada)
        nullable=True,        # Puede ser nulo
    )
    actualizado: Mapped[datetime] = mapped_column(
        DateTime,             # Tipo de dato: DATETIME / TIMESTAMP
        default=utc_now,      # Valor por defecto: fecha/hora UTC actual
    )
    expirada: Mapped[bool] = mapped_column(
        Boolean,              # Tipo de dato: BOOLEAN
        default=False,        # Valor por defecto: False
    )

    user: Mapped[User] = relationship(back_populates="sesiones_plataforma")


class ExtraccionJob(db.Model):
    """Trabajo en cola para extracción asíncrona de comentarios de redes sociales.

    Attributes:
        id                     : Identificador único del job.
        user_id                : Clave foránea al usuario solicitante (``user.id``).
        plataforma             : Plataforma objetivo (ej. ``instagram``).
        url                    : URL de la publicación a extraer.
        contexto               : Contexto opcional para el análisis posterior.
        estado                 : Estado del job (``cola``, ``progreso``, ``pausa_rate_limit``, ``captcha``, ``completado``, ``fallido``).
        total_extraido         : Cantidad acumulada de comentarios extraídos.
        checkpoint_json        : Estado intermedio de reanudación en JSON.
        error                  : Mensaje de error en caso de falla o pausa.
        proximo_intento        : Fecha y hora UTC habilitada para reintentar.
        conversation_record_id : Clave foránea a ``conversation_record.id`` resultante.
        creado                 : Fecha y hora UTC de creación del job.
        actualizado            : Fecha y hora UTC de último avance.
    """

    __tablename__ = "extraccion_job"

    id: Mapped[int] = mapped_column(
        Integer,              # Tipo de dato: INTEGER
        primary_key=True,     # Es primary key
    )
    user_id: Mapped[int] = mapped_column(
        Integer,              # Tipo de dato: INTEGER
        ForeignKey("user.id"),  # Clave foránea a user.id
        nullable=False,       # No puede ser nulo
        index=True,           # Índice para consultas por usuario
    )
    plataforma: Mapped[str] = mapped_column(
        String(50),           # Tipo de dato: VARCHAR(50)
        nullable=False,       # No puede ser nulo
    )
    url: Mapped[str] = mapped_column(
        String(500),          # Tipo de dato: VARCHAR(500)
        nullable=False,       # No puede ser nulo
    )
    contexto: Mapped[str] = mapped_column(
        String(500),          # Tipo de dato: VARCHAR(500)
        default="",           # Valor por defecto: cadena vacía
    )
    estado: Mapped[str] = mapped_column(
        String(50),           # Tipo de dato: VARCHAR(50)
        default="cola",       # Valor por defecto: cola
        index=True,           # Índice para polling de jobs pendientes
    )
    total_extraido: Mapped[int] = mapped_column(
        Integer,              # Tipo de dato: INTEGER
        default=0,            # Valor por defecto: 0
    )
    checkpoint_json: Mapped[str] = mapped_column(
        Text,                 # Tipo de dato: TEXT (JSON de checkpoint)
        default="{}",         # Valor por defecto: objeto JSON vacío
    )
    error: Mapped[str | None] = mapped_column(
        String(500),          # Tipo de dato: VARCHAR(500)
        nullable=True,        # Puede ser nulo
    )
    proximo_intento: Mapped[datetime | None] = mapped_column(
        DateTime,             # Tipo de dato: DATETIME / TIMESTAMP
        nullable=True,        # Puede ser nulo
        index=True,           # Índice para reintentos diferidos
    )
    conversation_record_id: Mapped[int | None] = mapped_column(
        Integer,              # Tipo de dato: INTEGER
        ForeignKey("conversation_record.id"),  # Clave foránea al resultado MIC
        nullable=True,        # Puede ser nulo hasta completar
    )
    creado: Mapped[datetime] = mapped_column(
        DateTime,             # Tipo de dato: DATETIME / TIMESTAMP
        default=utc_now,      # Valor por defecto: fecha/hora UTC actual
    )
    actualizado: Mapped[datetime] = mapped_column(
        DateTime,             # Tipo de dato: DATETIME / TIMESTAMP
        default=utc_now,      # Valor por defecto: fecha/hora UTC actual
    )

    user: Mapped[User] = relationship(back_populates="extracciones")

    def checkpoint(self) -> dict[str, Any]:
        """Devuelve el checkpoint serializado de la última ejecución parcial.

        Returns:
            Diccionario de checkpoint o ``{}`` si está vacío o corrupto.
        """
        try:
            return json.loads(self.checkpoint_json or "{}")
        except (TypeError, ValueError):
            return {}

    def set_checkpoint(self, datos: dict[str, Any]) -> None:
        """Persiste el diccionario de checkpoint como JSON UTF-8.

        Args:
            datos: Estado parcial de extracción a guardar.
        """
        self.checkpoint_json = json.dumps(datos, ensure_ascii=False)


class MarcaMonitoreada(db.Model):
    """Marca, candidato o producto seguido por el Agente de Monitoreo de Marca.

    Attributes:
        id             : Identificador único de la marca monitoreada.
        user_id        : Clave foránea al usuario propietario (``user.id``).
        nombre         : Nombre visible de la marca o figura.
        platform       : Red social objetivo (``facebook``, ``instagram`` o ``x``).
        url            : URL de perfil o publicación monitoreada.
        keywords_json  : Lista de palabras clave de riesgo en JSON.
        ultimo_export  : Ruta al último archivo HTML Plan B cargado.
        ultimo_informe : Ruta al último informe ``.md`` generado.
        ultima_corrida : Fecha y hora UTC de la última ejecución del monitor.
        activo         : Indica si la marca continúa en monitoreo activo.
        creado         : Fecha y hora UTC de alta.
    """

    __tablename__ = "marca_monitoreada"

    id: Mapped[int] = mapped_column(
        Integer,              # Tipo de dato: INTEGER
        primary_key=True,     # Es primary key
    )
    user_id: Mapped[int] = mapped_column(
        Integer,              # Tipo de dato: INTEGER
        ForeignKey("user.id"),  # Clave foránea a user.id
        nullable=False,       # No puede ser nulo
        index=True,           # Índice para consultas por usuario
    )
    nombre: Mapped[str] = mapped_column(
        String(200),          # Tipo de dato: VARCHAR(200)
        nullable=False,       # No puede ser nulo
    )
    platform: Mapped[str] = mapped_column(
        String(20),           # Tipo de dato: VARCHAR(20)
        nullable=False,       # No puede ser nulo
    )
    url: Mapped[str] = mapped_column(
        String(500),          # Tipo de dato: VARCHAR(500)
        default="",           # Valor por defecto: cadena vacía
    )
    keywords_json: Mapped[str] = mapped_column(
        Text,                 # Tipo de dato: TEXT (lista JSON)
        default="[]",         # Valor por defecto: lista JSON vacía
    )
    ultimo_export: Mapped[str | None] = mapped_column(
        String(500),          # Tipo de dato: VARCHAR(500)
        nullable=True,        # Puede ser nulo
    )
    ultimo_informe: Mapped[str | None] = mapped_column(
        String(500),          # Tipo de dato: VARCHAR(500)
        nullable=True,        # Puede ser nulo
    )
    ultima_corrida: Mapped[datetime | None] = mapped_column(
        DateTime,             # Tipo de dato: DATETIME / TIMESTAMP
        nullable=True,        # Puede ser nulo hasta primera corrida
    )
    activo: Mapped[bool] = mapped_column(
        Boolean,              # Tipo de dato: BOOLEAN
        default=True,         # Valor por defecto: True
    )
    creado: Mapped[datetime] = mapped_column(
        DateTime,             # Tipo de dato: DATETIME / TIMESTAMP
        default=utc_now,      # Valor por defecto: fecha/hora UTC actual
    )

    user: Mapped[User] = relationship(back_populates="marcas_monitoreadas")
    snapshots: DynamicMapped[MarcaSnapshot] = relationship(
        back_populates = "marca", 
        lazy = "dynamic",
        cascade = "all, delete-orphan",
    )

    def keywords(self) -> list[str]:
        """Devuelve la lista de palabras clave configuradas para la marca.

        Returns:
            Lista de keywords o lista vacía si el JSON es inválido.
        """
        try:
            return json.loads(self.keywords_json or "[]")
        except (TypeError, ValueError):
            return []

    def set_keywords(self, lista: list[str]) -> None:
        """Serializa y almacena la lista de keywords de la marca.

        Args:
            lista: Lista de cadenas con palabras clave a monitorear.
        """
        self.keywords_json = json.dumps(lista, ensure_ascii=False)


class MarcaSnapshot(db.Model):
    """Instantánea periódica de métricas de sentimiento para una marca.

    Cada fila corresponde a una corrida del agente y alimenta el gráfico
    temporal de evolución de clima digital.

    Attributes:
        id                 : Identificador único del snapshot.
        marca_id           : Clave foránea a ``marca_monitoreada.id``.
        fecha              : Fecha y hora UTC de la captura.
        total_comentarios  : Total de comentarios relevados en la corrida.
        comentarios_nuevos : Cantidad de comentarios nuevos respecto a la corrida previa.
        pct_positivo       : Porcentaje de comentarios positivos (0-100).
        pct_neutro         : Porcentaje de comentarios neutros (0-100).
        pct_negativo       : Porcentaje de comentarios negativos (0-100).
        riesgos_json       : Lista de alertas/riesgos detectados en JSON.
        metodo             : Método de extracción utilizado (``url``, ``plan_b_html``).
    """

    __tablename__ = "marca_snapshot"

    id: Mapped[int] = mapped_column(
        Integer,              # Tipo de dato: INTEGER
        primary_key=True,     # Es primary key
    )
    marca_id: Mapped[int] = mapped_column(
        Integer,              # Tipo de dato: INTEGER
        ForeignKey("marca_monitoreada.id"),  # Clave foránea a marca_monitoreada.id
        nullable=False,       # No puede ser nulo
        index=True,           # Índice para consultas de serie temporal
    )
    fecha: Mapped[datetime] = mapped_column(
        DateTime,             # Tipo de dato: DATETIME / TIMESTAMP
        default=utc_now,      # Valor por defecto: fecha/hora UTC actual
        index=True,           # Índice para ordenamiento cronológico
    )
    total_comentarios: Mapped[int] = mapped_column(
        Integer,              # Tipo de dato: INTEGER
        default=0,            # Valor por defecto: 0
    )
    comentarios_nuevos: Mapped[int] = mapped_column(
        Integer,              # Tipo de dato: INTEGER
        default=0,            # Valor por defecto: 0
    )
    pct_positivo: Mapped[float] = mapped_column(
        Float,                # Tipo de dato: FLOAT
        default=0.0,          # Valor por defecto: 0.0
    )
    pct_neutro: Mapped[float] = mapped_column(
        Float,                # Tipo de dato: FLOAT
        default=0.0,          # Valor por defecto: 0.0
    )
    pct_negativo: Mapped[float] = mapped_column(
        Float,                # Tipo de dato: FLOAT
        default=0.0,          # Valor por defecto: 0.0
    )
    riesgos_json: Mapped[str] = mapped_column(
        Text,                 # Tipo de dato: TEXT (lista JSON de riesgos)
        default="[]",         # Valor por defecto: lista JSON vacía
    )
    metodo: Mapped[str] = mapped_column(
        String(50),           # Tipo de dato: VARCHAR(50)
        default="",           # Valor por defecto: cadena vacía
    )

    marca: Mapped[MarcaMonitoreada] = relationship(back_populates="snapshots")
