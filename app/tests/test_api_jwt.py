"""Tests de integración para autenticación PyJWT y validación Pydantic en ``/api/*``.

Verifica emisión de tokens en ``POST /api/auth/login``, validación en
``GET /api/auth/me``, control de roles en ``GET /api/tokens/status``, rechazo
de tokens expirados/inválidos y protección híbrida en ``POST /api/analisis``
con CSRF activo.
"""

from __future__ import annotations

import os
import tempfile

import pytest

from app import create_app, db
from app.config import Settings
from app.models import Plan, User, UserPlan
from app.services.jwt_service import create_access_token


@pytest.fixture(scope="function")
def jwt_app():
    """Instancia Flask aislada con CSRF habilitado para probar Bearer JWT.

    Yields:
        Tupla ``(app, client, user_normal, user_admin)``.
    """
    db_fd, db_path = tempfile.mkstemp(suffix=".db")
    cfg = Settings(
        SECRET_KEY="jwt-test-secret-key-de-mas-de-treinta-y-dos-bytes!",
        JWT_SECRET_KEY="jwt-signing-secret-key-de-mas-de-treinta-y-dos-bytes!",
        ADMIN_PASSWORD="admin-test-password",
        DATABASE_URL=f"sqlite:///{db_path}",
        SESSION_COOKIE_SECURE=False,
    )
    flask_app = create_app(settings=cfg)
    # Mantenemos WTF_CSRF_ENABLED=True para probar que Bearer JWT opera sin CSRF
    flask_app.config.update({"TESTING": True, "WTF_CSRF_ENABLED": True})

    with flask_app.app_context():
        db.engine.dispose()
        db.create_all()

        plan_plata = Plan(
            nombre="plata",
            display_name="Plata",
            incluye_historial=True,
            incluye_motor_semantico=True,
            limite_transcripciones_mes=100,
            limite_analisis_mes=50,
        )
        normal = User(
            nombre="Cliente API",
            email="cliente@api.ar",
            telefono="5491100003333",
            is_admin=False,
            is_active_account=True,
        )
        normal.set_password("ClaveSegura123!")

        admin = User(
            nombre="Admin API",
            email="admin@api.ar",
            telefono="5491100004444",
            is_admin=True,
            is_active_account=True,
        )
        admin.set_password("AdminSegura123!")

        inactivo = User(
            nombre="Inactivo",
            email="inactivo@api.ar",
            telefono="5491100005555",
            is_active_account=False,
        )
        inactivo.set_password("ClaveSegura123!")

        db.session.add_all([plan_plata, normal, admin, inactivo])
        db.session.flush()
        db.session.add(UserPlan(user_id=normal.id, plan_id=plan_plata.id, plan="plata"))
        db.session.add(UserPlan(user_id=admin.id, plan_id=plan_plata.id, plan="plata"))
        db.session.commit()

        yield flask_app, flask_app.test_client(), normal, admin

        db.session.remove()
        db.drop_all()
        db.engine.dispose()

    os.close(db_fd)
    os.unlink(db_path)


def test_api_login_y_auth_me_con_jwt(jwt_app):
    """Emite JWT válido en /api/auth/login y permite consultar /api/auth/me."""
    _, client, _, _ = jwt_app

    resp = client.post(
        "/api/auth/login",
        json={"email": "CLIENTE@API.AR", "password": "ClaveSegura123!"},
    )
    assert resp.status_code == 200
    body = resp.get_json()
    assert body["success"] is True
    assert body["token_type"] == "bearer"
    assert body["user"]["email"] == "cliente@api.ar"
    assert "password_hash" not in body["user"]

    token = body["access_token"]
    resp_me = client.get(
        "/api/auth/me", headers={"Authorization": f"Bearer {token}"}
    )
    assert resp_me.status_code == 200
    me_body = resp_me.get_json()
    assert me_body["user"]["email"] == "cliente@api.ar"
    assert me_body["plan"] == "plata"
    assert me_body["role"] == "usuario"


def test_api_login_rechaza_credenciales_invalidas_y_cuenta_inactiva(jwt_app):
    """Devuelve 401 ante password errónea y 403 ante cuenta desactivada."""
    _, client, _, _ = jwt_app

    resp_bad = client.post(
        "/api/auth/login",
        json={"email": "cliente@api.ar", "password": "wrong"},
    )
    assert resp_bad.status_code == 401

    resp_inactive = client.post(
        "/api/auth/login",
        json={"email": "inactivo@api.ar", "password": "ClaveSegura123!"},
    )
    assert resp_inactive.status_code == 403


def test_api_rechaza_jwt_ausente_invalido_y_expirado(jwt_app):
    """Rechaza con 401 requests sin token, con token corrupto o expirado."""
    flask_app, client, normal, _ = jwt_app

    assert client.get("/api/auth/me").status_code == 401
    assert (
        client.get(
            "/api/auth/me", headers={"Authorization": "Bearer token-falso"}
        ).status_code
        == 401
    )

    with flask_app.app_context():
        expired_token = create_access_token(normal, plan_name="plata", expires_minutes=-1)

    resp_exp = client.get(
        "/api/auth/me", headers={"Authorization": f"Bearer {expired_token}"}
    )
    assert resp_exp.status_code == 401
    assert "expirado" in resp_exp.get_json()["error"].lower()


def test_api_tokens_status_y_analisis_protegidos_por_jwt(jwt_app):
    """Valida RBAC admin en /api/tokens/status y validación Pydantic en /api/analisis."""
    flask_app, client, normal, admin = jwt_app

    # Sin autenticación -> 401 JSON
    resp_unauth = client.post(
        "/api/analisis", json={"origen": "facebook", "comentarios": ["hola"]}
    )
    assert resp_unauth.status_code == 401

    with flask_app.app_context():
        user_token = create_access_token(normal, plan_name="plata")
        admin_token = create_access_token(admin, plan_name="plata")

    # /api/tokens/status: usuario normal -> 403, admin -> 200
    assert (
        client.get(
            "/api/tokens/status", headers={"Authorization": f"Bearer {user_token}"}
        ).status_code
        == 403
    )
    resp_admin = client.get(
        "/api/tokens/status", headers={"Authorization": f"Bearer {admin_token}"}
    )
    assert resp_admin.status_code == 200
    assert "current" in resp_admin.get_json()

    # /api/analisis con JWT válido pero payload inválido (comentarios vacíos) -> 400 Pydantic
    resp_bad_payload = client.post(
        "/api/analisis",
        headers={"Authorization": f"Bearer {user_token}"},
        json={"origen": "instagram", "comentarios": []},
    )
    assert resp_bad_payload.status_code == 400
    assert resp_bad_payload.get_json()["success"] is False
