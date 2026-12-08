"""Tests de seguridad de Fase 0: anti-RCE pickle, cifrado, anti-XSS y cuotas.

Valida que:
    - No se aceptan payloads ``pickle``/base64 en sesiones de Instagram.
    - Las sesiones válidas en JSON se cifran con Fernet y se descifran bien.
    - ``sanitize_markdown_html`` elimina vectores Stored XSS (``<script>``,
      ``onerror``, ``javascript:``) preservando Markdown legítimo.
    - Los usuarios sin plan habilitado no pueden acceder a ``/dashboard/historial``
      ni a ``/plata/*``.
"""

from __future__ import annotations

import base64
import json
import os
import tempfile

import pytest

from app import create_app, db
from app.config import Settings
from app.models import Plan, User, UserPlan
from app.services.scraper.proveedores.instagram_instaloader import (
    SesionInvalida,
    _cargar_loader,
    validar_cookies_instagram,
)
from app.utils.crypto import FERNET_PREFIX, decrypt_secret, encrypt_secret
from app.utils.html_sanitizer import sanitize_markdown_html


@pytest.fixture(scope="function")
def sec_app():
    """Crea una app Flask aislada para validar controles de acceso de Fase 0.

    Yields:
        Tupla ``(app, client)`` configurada sobre SQLite temporal.
    """
    db_fd, db_path = tempfile.mkstemp(suffix=".db")
    cfg = Settings(
        SECRET_KEY="fase0-secret-key-para-tests-de-seguridad!!",
        ADMIN_PASSWORD="admin-test-password",
        DATABASE_URL=f"sqlite:///{db_path}",
        SESSION_COOKIE_SECURE=False,
    )
    flask_app = create_app(settings=cfg)
    flask_app.config.update({"TESTING": True, "WTF_CSRF_ENABLED": False})

    with flask_app.app_context():
        db.engine.dispose()
        db.create_all()
        plan_free = Plan(
            nombre="free",
            display_name="Free",
            incluye_historial=False,
            incluye_motor_semantico=False,
            limite_transcripciones_mes=3,
            limite_analisis_mes=2,
        )
        user = User(
            nombre="Usuario Free",
            email="free@test.ar",
            telefono="5491100002222",
            is_active_account=True,
        )
        user.set_password("Password123!")
        db.session.add_all([plan_free, user])
        db.session.flush()
        db.session.add(UserPlan(user_id=user.id, plan_id=plan_free.id, plan="free"))
        db.session.commit()

        yield flask_app, flask_app.test_client()

        db.session.remove()
        db.drop_all()
        db.engine.dispose()

    os.close(db_fd)
    os.unlink(db_path)


def test_instagram_rechaza_pickle_y_acepta_cookies_json():
    """Bloquea payloads pickle/base64 y acepta únicamente JSON de cookies."""
    # Payload simulando base64 de pickle (antiguo vector RCE)
    fake_pickle_b64 = base64.b64encode(b"\x80\x04\x95\x05\x00\x00\x00").decode("ascii")
    with pytest.raises(ValueError):
        validar_cookies_instagram(fake_pickle_b64)

    with pytest.raises(SesionInvalida):
        _cargar_loader(fake_pickle_b64)

    # JSON sin sessionid -> rechazado
    with pytest.raises(ValueError):
        validar_cookies_instagram(json.dumps({"csrftoken": "abc"}))

    # JSON válido (formato dict y formato lista navegador)
    cookies_dict = validar_cookies_instagram(
        json.dumps({"sessionid": "abc123", "csrftoken": "xyz", "maliciosa": "ignorar"})
    )
    assert cookies_dict == {"sessionid": "abc123", "csrftoken": "xyz"}

    cookies_list = validar_cookies_instagram(
        json.dumps([{"name": "sessionid", "value": "tok999"}])
    )
    assert cookies_list == {"sessionid": "tok999"}


def test_crypto_fernet_roundtrip_y_compatibilidad_legacy():
    """Cifra sesiones con prefijo Fernet y mantiene lectura de texto legacy."""
    secreto = "clave-secreta-de-prueba-fase-0"
    original = json.dumps({"sessionid": "secret-cookie"})
    cifrado = encrypt_secret(original, secret=secreto)

    assert cifrado.startswith(FERNET_PREFIX)
    assert "secret-cookie" not in cifrado
    assert decrypt_secret(cifrado, secret=secreto) == original

    # Valor legacy sin prefijo fernet:
    assert decrypt_secret('{"legacy": true}', secret=secreto) == '{"legacy": true}'


def test_sanitize_markdown_html_bloquea_stored_xss():
    """Elimina scripts, eventos inline y esquemas javascript: preservando tablas."""
    malicious_html = (
        "<h1>Informe</h1>"
        "<p>Cita: <script>alert('xss')</script>"
        "<img src=x onerror=alert(1)>"
        '<a href="javascript:alert(2)">click</a>'
        '<a href="https://datosconsultora.ar">sitio</a></p>'
        "<table><thead><tr><th>Col</th></tr></thead>"
        "<tbody><tr><td>OK</td></tr></tbody></table>"
    )
    cleaned = sanitize_markdown_html(malicious_html)

    assert "<script" not in cleaned
    assert "onerror" not in cleaned
    assert "javascript:" not in cleaned
    assert "<h1>Informe</h1>" in cleaned
    assert "<table>" in cleaned
    assert "https://datosconsultora.ar" in cleaned


def test_feature_required_bloquea_historial_y_plata_a_usuario_free(sec_app):
    """Un usuario plan free es redirigido a /planes/mi-plan en rutas pagas."""
    _, client = sec_app
    resp_login = client.post(
        "/login",
        data={"email": "free@test.ar", "password": "Password123!"},
        follow_redirects=False,
    )
    assert resp_login.status_code == 302

    for ruta_protegida in (
        "/dashboard/historial",
        "/plata/",
        "/plata/motor-semantico",
        "/plata/nueva-conversacion",
        "/plata/mis-archivos",
        "/plata/historial",
        "/plata/estadisticas",
    ):
        resp = client.get(ruta_protegida, follow_redirects=False)
        assert resp.status_code == 302, f"Ruta {ruta_protegida} debería redirigir"
        assert "/planes/mi-plan" in resp.headers.get("Location", "")
