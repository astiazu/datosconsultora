"""Tests unitarios para SQLAlchemy 2.0, Pydantic Settings y esquemas Pydantic v2.

Verifica la normalización de configuración, las relaciones ``DynamicMapped`` y
``back_populates`` en ``app.models``, el borrado en cascada, la serialización
ORM -> Pydantic y el firmado/verificación básica de tokens con PyJWT.
"""

from __future__ import annotations

import os
import tempfile
import time

import jwt
import pytest
from pydantic import ValidationError
from sqlalchemy import select

from app import create_app, db
from app.config import Settings, normalize_database_url
from app.models import (
    ConversationRecord,
    ExpedienteEstado,
    ExpedienteMonitoreado,
    ExtraccionJob,
    MarcaMonitoreada,
    MarcaSnapshot,
    Plan,
    Role,
    SesionPlataforma,
    User,
    UserPlan,
    UserRole,
)
from app.schemas import (
    AnalysisRequestSchema,
    JWTPayloadSchema,
    MarcaCreateSchema,
    MarcaSnapshotSchema,
    SemanticItemSchema,
    UserReadSchema,
    UserRegisterSchema,
)


@pytest.fixture(scope="function")
def isolated_app():
    """Crea una instancia Flask aislada con SQLite temporal en SQLAlchemy 2.0.

    Yields:
        Instancia de ``Flask`` con esquema inicializado y limpieza automática.
    """
    db_fd, db_path = tempfile.mkstemp(suffix=".db")
    cfg = Settings(
        SECRET_KEY="test-secret-key",
        ADMIN_PASSWORD="test-admin-password",
        DATABASE_URL=f"sqlite:///{db_path}",
        SESSION_COOKIE_SECURE=False,
    )
    flask_app = create_app(settings=cfg)
    flask_app.config.update({"TESTING": True, "WTF_CSRF_ENABLED": False})

    with flask_app.app_context():
        db.engine.dispose()
        db.create_all()
        yield flask_app
        db.session.remove()
        db.drop_all()
        db.engine.dispose()

    os.close(db_fd)
    os.unlink(db_path)


def test_normalize_database_url_soporta_postgres_y_sqlite():
    """Normaliza URIs heredadas de Render a psycopg v3 y fallback SQLite."""
    assert normalize_database_url(None) == "sqlite:///datosconsultora.db"
    assert (
        normalize_database_url("postgres://u:p@host:5432/db")
        == "postgresql+psycopg://u:p@host:5432/db"
    )
    assert (
        normalize_database_url("postgresql://u:p@host:5432/db")
        == "postgresql+psycopg://u:p@host:5432/db"
    )


def test_settings_exporta_config_flask_y_jwt():
    """Settings valida defaults y construye el diccionario para Flask."""
    cfg = Settings(
        SECRET_KEY="mi-clave-secreta-de-al-menos-32-bytes!",
        JWT_SECRET_KEY=None,
        DATABASE_URL="postgresql://u:p@postgres:5432/appdb",
    )
    flask_cfg = cfg.to_flask_config()
    assert flask_cfg["SQLALCHEMY_DATABASE_URI"].startswith("postgresql+psycopg://")
    assert flask_cfg["SQLALCHEMY_ENGINE_OPTIONS"]["pool_pre_ping"] is True
    assert flask_cfg["JWT_SECRET_KEY"] == "mi-clave-secreta-de-al-menos-32-bytes!"
    assert flask_cfg["JWT_ALGORITHM"] == "HS256"


def test_modelos_sa2_relaciones_dinamicas_y_cascada(isolated_app):
    """Valida consultas SQLAlchemy 2.0, relaciones dinámicas y cascada en User."""
    with isolated_app.app_context():
        rol_admin = Role(nombre="admin", descripcion="Admin")
        plan_plata = Plan(
            nombre="plata",
            display_name="Plata",
            incluye_historial=True,
            incluye_motor_semantico=True,
        )
        user = User(
            nombre="Emi Test",
            email="emi@test.ar",
            telefono="5491100001111",
        )
        user.set_password("SuperSegura123")
        db.session.add_all([rol_admin, plan_plata, user])
        db.session.flush()

        db.session.add(UserRole(user_id=user.id, role_id=rol_admin.id))
        db.session.add(UserPlan(user_id=user.id, plan_id=plan_plata.id, plan="plata"))

        exp = ExpedienteMonitoreado(
            user_id=user.id, jurisdiccion="mev_scba", nombre="Causa 1"
        )
        db.session.add(exp)
        db.session.flush()
        db.session.add(
            ExpedienteEstado(
                expediente_monitoreado_id=exp.id,
                expediente_id_externo="EXT-1",
                caratula="Prueba c/ Test",
            )
        )

        marca = MarcaMonitoreada(
            user_id=user.id, nombre="Marca Demo", platform="instagram"
        )
        marca.set_keywords(["precio", "envio"])
        db.session.add(marca)
        db.session.flush()

        snap = MarcaSnapshot(
            marca_id=marca.id,
            total_comentarios=10,
            comentarios_nuevos=4,
            pct_positivo=60.0,
            pct_neutro=20.0,
            pct_negativo=20.0,
            metodo="plan_b_html",
        )
        conv = ConversationRecord(
            user_id=user.id,
            conversation_id="conv-1",
            source="instagram",
            title="Post Demo",
            conversation_json="{}",
        )
        sesion = SesionPlataforma(
            user_id=user.id, plataforma="instagram", storage_state_json="{}"
        )
        job = ExtraccionJob(
            user_id=user.id, plataforma="instagram", url="https://instagram.com/p/abc"
        )
        db.session.add_all([snap, conv, sesion, job])
        db.session.commit()

        # Verificar consultas SQLAlchemy 2.0 + relaciones dinámicas usadas en templates/rutas
        fetched = db.session.get(User, user.id)
        assert fetched is not None
        assert fetched.check_password("SuperSegura123") is True
        assert fetched.roles.count() == 1
        assert fetched.roles.filter_by(role_id=rol_admin.id).count() == 1
        assert len(exp.estados.all()) == 1
        assert len(marca.snapshots.order_by(MarcaSnapshot.fecha.asc()).all()) == 1

        # Verificar serialización directa ORM -> Pydantic v2
        user_dto = UserReadSchema.model_validate(fetched)
        assert user_dto.email == "emi@test.ar"
        assert not hasattr(user_dto, "password_hash")

        snap_dto = MarcaSnapshotSchema.model_validate(snap)
        assert snap_dto.pct_positivo == 60.0

        # Verificar cascada al eliminar usuario
        db.session.delete(fetched)
        db.session.commit()
        assert db.session.scalars(select(MarcaSnapshot)).all() == []
        assert db.session.scalars(select(ConversationRecord)).all() == []
        assert db.session.scalars(select(ExtraccionJob)).all() == []


def test_esquemas_pydantic_y_pyjwt_roundtrip():
    """Valida reglas de esquemas Pydantic v2 y emisión/verificación con PyJWT."""
    reg = UserRegisterSchema(
        nombre="  Emi  ",
        email="  EMI@Ejemplo.AR ",
        telefono=" 5491122334455 ",
        password="Password123!",
    )
    assert reg.email == "emi@ejemplo.ar"
    assert reg.nombre == "Emi"

    with pytest.raises(ValidationError):
        UserRegisterSchema(
            nombre="Emi",
            email="email-invalido",
            telefono="123456",
            password="Password123!",
        )

    req = AnalysisRequestSchema(origen="  Instagram ", comentarios=["Muy bueno"])
    assert req.origen == "instagram"

    item = SemanticItemSchema(
        message_id="1",
        sentiment="positive",
        tone="positive",
        irony=False,
        sarcasm=False,
        irony_polarity="negative",
        confidence=0.92,
    )
    assert item.irony_polarity == "none"

    marca_in = MarcaCreateSchema(
        nombre="  Mi Marca ", platform="facebook", keywords="calidad, entrega, "
    )
    assert marca_in.keywords == ["calidad", "entrega"]

    now = int(time.time())
    payload = JWTPayloadSchema(
        sub="42", email="emi@ejemplo.ar", role="admin", plan="oro", iat=now, exp=now + 60
    )
    test_jwt_secret = "clave-jwt-de-prueba-con-mas-de-32-bytes!"
    token = jwt.encode(payload.model_dump(), test_jwt_secret, algorithm="HS256")
    decoded = JWTPayloadSchema.model_validate(
        jwt.decode(token, test_jwt_secret, algorithms=["HS256"])
    )
    assert decoded.sub == "42"
    assert decoded.role == "admin"
