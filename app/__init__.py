"""Fábrica principal e inicialización de la aplicación Flask DatosConsultora.

Construye la instancia de Flask utilizando configuración tipada de Pydantic
(``app.config.Settings``) y extensiones SQLAlchemy 2.0 (``app.extensions``),
registra los 14 Blueprints y ejecuta la inicialización idempotente de la base
de datos.
"""

from __future__ import annotations

import logging
import os

from dotenv import load_dotenv
from flask import Flask
from sqlalchemy import inspect, select, text

from app.config import Settings, get_settings
from app.extensions import Base, csrf, db, login_manager, mail

load_dotenv()

logger = logging.getLogger(__name__)


def create_app(settings: Settings | None = None) -> Flask:
    """Crea y configura una instancia de la aplicación Flask.

    Args:
        settings: Instancia opcional de ``Settings``. Si es ``None``, se lee y
            valida automáticamente desde el entorno y ``.env``.

    Returns:
        Instancia de ``Flask`` lista para servir requests o ejecutar tests.

    Raises:
        RuntimeError: Si ``SECRET_KEY`` no está configurada en el entorno.
    """
    app = Flask(__name__)
    cfg = settings or get_settings()
    app.config.from_mapping(cfg.to_flask_config())

    if not app.config["SECRET_KEY"]:
        raise RuntimeError("SECRET_KEY es obligatoria; configurala en el entorno.")

    if not os.path.isabs(app.config["UPLOAD_FOLDER"]):
        app.config["UPLOAD_FOLDER"] = os.path.join(
            app.instance_path, app.config["UPLOAD_FOLDER"]
        )
    os.makedirs(app.config["UPLOAD_FOLDER"], exist_ok=True)

    db.init_app(app)
    login_manager.init_app(app)
    mail.init_app(app)
    csrf.init_app(app)

    # OAuth de Google (opcional: si authlib no está instalado o falla el init,
    # la app arranca igual con GOOGLE_ENABLED=False).
    try:
        from app.services.google_oauth_service import init_oauth

        init_oauth(app)
    except Exception as exc:
        app.config["GOOGLE_ENABLED"] = False
        logger.warning(
            "No se pudo inicializar OAuth de Google: %s. "
            "El login con Google quedará deshabilitado.",
            exc,
        )

    from app.models import ContactSettings, User

    @login_manager.user_loader
    def load_user(user_id: str) -> User | None:
        """Carga el usuario autenticado por clave primaria con SQLAlchemy 2.0.

        Args:
            user_id: Identificador serializado de Flask-Login.

        Returns:
            Instancia de ``User`` si existe; ``None`` en caso contrario.
        """
        return db.session.get(User, int(user_id))

    @app.context_processor
    def inject_contact() -> dict[str, ContactSettings | None]:
        """Inyecta la configuración global de contacto en todos los templates.

        Returns:
            Diccionario con la clave ``contact`` para Jinja2.
        """
        cs = db.session.scalars(select(ContactSettings).limit(1)).first()
        return {"contact": cs}

    from app.routes.admin import admin_bp
    from app.routes.agentes import agentes_bp
    from app.routes.api import api_bp
    from app.routes.auth import auth_bp
    from app.routes.cafecito import cafecito_bp
    from app.routes.dashboard import dashboard_bp
    from app.routes.historial import historial_bp
    from app.routes.monitor import monitor_bp
    from app.routes.planes import planes_bp
    from app.routes.plata import plata_bp
    from app.routes.public import public_bp
    from app.routes.servicios import servicios_bp
    from app.routes.verificacion import verificacion_bp
    from app.routes.webhook import webhook_bp

    app.register_blueprint(public_bp)
    app.register_blueprint(auth_bp)
    app.register_blueprint(dashboard_bp)
    app.register_blueprint(admin_bp, url_prefix="/admin")
    app.register_blueprint(servicios_bp)
    app.register_blueprint(verificacion_bp)
    app.register_blueprint(cafecito_bp)
    app.register_blueprint(webhook_bp)
    csrf.exempt(webhook_bp)
    app.register_blueprint(planes_bp)
    app.register_blueprint(historial_bp)
    app.register_blueprint(agentes_bp)
    app.register_blueprint(api_bp)
    app.register_blueprint(plata_bp)
    app.register_blueprint(monitor_bp)

    return app


def _migrar_donation() -> None:
    """Aplica migración idempotente de columnas faltantes en ``donation``.

    Agrega ``external_reference`` y ``mp_preference_id`` si la tabla proviene
    de un esquema previo y crea el índice único sobre ``external_reference``.
    """
    insp = inspect(db.engine)
    if "donation" not in insp.get_table_names():
        return

    cols = [c["name"] for c in insp.get_columns("donation")]
    columnas_necesarias = {
        "external_reference": "VARCHAR(100)",
        "mp_preference_id": "VARCHAR(100)",
    }

    for col, tipo in columnas_necesarias.items():
        if col not in cols:
            try:
                db.session.execute(
                    text(f"ALTER TABLE donation ADD COLUMN {col} {tipo}")
                )
                db.session.commit()
                logger.info("Columna '%s' agregada a donation.", col)
            except Exception as exc:
                db.session.rollback()
                logger.warning("Migración de '%s' omitida: %s", col, exc)

    try:
        insp2 = inspect(db.engine)
        cols2 = [c["name"] for c in insp2.get_columns("donation")]
        if "external_reference" in cols2:
            if db.engine.dialect.name == "postgresql":
                db.session.execute(
                    text(
                        """
                        UPDATE donation
                        SET external_reference = 'legacy-' || id::text
                        WHERE external_reference IS NULL
                        """
                    )
                )
            else:
                db.session.execute(
                    text(
                        """
                        UPDATE donation
                        SET external_reference = 'legacy-' || CAST(id AS TEXT)
                        WHERE external_reference IS NULL
                        """
                    )
                )
            db.session.commit()
    except Exception as exc:
        db.session.rollback()
        logger.warning("No se pudo poblar external_reference legacy: %s", exc)

    try:
        idx_existentes = [i["name"] for i in insp.get_indexes("donation")]
        if "uq_donation_external_reference" not in idx_existentes:
            db.session.execute(
                text(
                    "CREATE UNIQUE INDEX uq_donation_external_reference "
                    "ON donation (external_reference)"
                )
            )
            db.session.commit()
            logger.info("Índice único external_reference creado.")
    except Exception as exc:
        db.session.rollback()
        logger.warning("No se pudo crear índice único en donation: %s", exc)


def init_db(flask_app: Flask) -> None:
    """Inicializa el esquema de base de datos y los registros semilla básicos.

    Crea las tablas faltantes, ejecuta la migración idempotente de ``donation``
    y asegura la existencia de ``ContactSettings``, roles base (``admin`` y
    ``usuario``) y el usuario administrador inicial.

    Args:
        flask_app: Instancia de ``Flask`` sobre la que se abrirá el contexto.

    Raises:
        RuntimeError: Si falta ``ADMIN_PASSWORD`` al crear el usuario admin
            inicial por primera vez.
    """
    from app.models import ContactSettings, Role, User

    with flask_app.app_context():
        db.create_all()
        _migrar_donation()

        if db.session.scalars(select(ContactSettings).limit(1)).first() is None:
            db.session.add(ContactSettings())

        if (
            db.session.scalars(select(Role).where(Role.nombre == "admin")).first()
            is None
        ):
            db.session.add(Role(nombre="admin", descripcion="Administrador del sistema"))
            db.session.add(Role(nombre="usuario", descripcion="Usuario estándar"))

        if (
            db.session.scalars(
                select(User).where(User.email == "admin@datosconsultora.ar")
            ).first()
            is None
        ):
            admin_pw = os.environ.get("ADMIN_PASSWORD")
            if not admin_pw:
                raise RuntimeError(
                    "ADMIN_PASSWORD es obligatoria al crear el administrador inicial."
                )
            admin_user = User(
                nombre="Admin",
                email="admin@datosconsultora.ar",
                telefono="5491100000000",
                is_admin=True,
                is_active_account=True,
                email_verificado=True,
                telefono_verificado=True,
            )
            admin_user.set_password(admin_pw)
            db.session.add(admin_user)

        db.session.commit()


# Instancia a nivel de módulo mantenida por compatibilidad con `gunicorn app:app`.
app = create_app()

with app.app_context():
    init_db(app)

__all__ = [
    "Base",
    "Settings",
    "app",
    "create_app",
    "csrf",
    "db",
    "get_settings",
    "init_db",
    "login_manager",
    "mail",
]
