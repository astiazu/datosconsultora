"""Endpoints JSON de la API protegidos con PyJWT y validación Pydantic v2.

Expone:
    - ``POST /api/auth/login``: emite un token Bearer JWT validando credenciales.
    - ``GET  /api/auth/me``: devuelve el perfil público del usuario del JWT.
    - ``POST /api/analisis``: ejecuta análisis de sentimientos/semántico (MIC)
      aceptando Bearer JWT o sesión Flask-Login (con validación CSRF en cookie).
    - ``GET  /api/tokens/status``: consulta consumo de tokens Groq (solo admin).
"""

from __future__ import annotations

from datetime import datetime
from uuid import uuid4

from flask import Blueprint, current_app, g, jsonify, request
from pydantic import ValidationError
from sqlalchemy import select

from app.extensions import csrf, db
from app.models import User
from app.schemas.analysis import AnalysisRequestSchema
from app.schemas.auth import UserLoginSchema, UserReadSchema
from app.services.analysis_service import AnalysisService
from app.services.jwt_service import create_access_token
from app.services.plan_service import (
    obtener_plan_usuario,
    puede_analizar,
    registrar_uso_analisis,
)
from app.utils.decorators import jwt_or_login_required, jwt_required

api_bp = Blueprint("api", __name__, url_prefix="/api")


@api_bp.route("/auth/login", methods=["POST"])
@csrf.exempt
def api_login():
    """Autentica un usuario por email/password y devuelve un access token JWT.

    Returns:
        Respuesta JSON con ``access_token``, ``token_type``, ``expires_in`` y
        datos públicos del usuario (HTTP 200), o error 400/401/403.
    """
    raw_data = request.get_json(silent=True)
    if not isinstance(raw_data, dict):
        return jsonify({"success": False, "error": "Body JSON inválido."}), 400

    try:
        creds = UserLoginSchema.model_validate(raw_data)
    except ValidationError as exc:
        return (
            jsonify(
                {
                    "success": False,
                    "error": "Datos de login inválidos.",
                    "details": exc.errors(),
                }
            ),
            400,
        )

    user = db.session.scalars(
        select(User).where(User.email == creds.email).limit(1)
    ).first()
    if user is None or not user.check_password(creds.password):
        return jsonify({"success": False, "error": "Credenciales inválidas."}), 401

    if not user.is_active_account:
        return jsonify({"success": False, "error": "Cuenta inactiva."}), 403

    user_plan = obtener_plan_usuario(user)
    plan_obj = user_plan.obtener_plan_obj()
    plan_nombre = plan_obj.nombre if plan_obj else "free"

    token = create_access_token(user=user, plan_name=plan_nombre)
    exp_minutes = int(current_app.config.get("JWT_EXPIRATION_MINUTES", 60))

    return (
        jsonify(
            {
                "success": True,
                "access_token": token,
                "token_type": "bearer",
                "expires_in": exp_minutes * 60,
                "user": UserReadSchema.model_validate(user).model_dump(mode="json"),
            }
        ),
        200,
    )


@api_bp.route("/auth/me", methods=["GET"])
@jwt_required
def api_me():
    """Devuelve los datos públicos y claims del usuario autenticado por JWT.

    Returns:
        Respuesta JSON con el usuario (``UserReadSchema``) y el plan del token.
    """
    return (
        jsonify(
            {
                "success": True,
                "user": UserReadSchema.model_validate(g.jwt_user).model_dump(
                    mode="json"
                ),
                "plan": g.jwt_payload.plan,
                "role": g.jwt_payload.role,
            }
        ),
        200,
    )


@api_bp.route("/analisis", methods=["POST"])
@csrf.exempt
@jwt_or_login_required
def analizar():
    """Ejecuta el análisis de comentarios validando payload, plan y cuota.

    Soporta autenticación vía ``Authorization: Bearer <jwt>`` o sesión web
    activa de Flask-Login (con validación CSRF). Normaliza ``datos_crudos``
    con los campos requeridos por los adapters del MIC (``post_id``,
    ``comment_id``, ``user_id``, ``user_name``, ``date``).

    Returns:
        Respuesta JSON con el resultado del análisis o código 400/401/429/500.
    """
    try:
        raw_data = request.get_json(silent=True)
        if not isinstance(raw_data, dict):
            return (
                jsonify(
                    {
                        "success": False,
                        "error": "Request body debe ser JSON válido.",
                    }
                ),
                400,
            )

        try:
            payload = AnalysisRequestSchema.model_validate(raw_data)
        except ValidationError as exc:
            return (
                jsonify(
                    {
                        "success": False,
                        "error": "Payload de análisis inválido.",
                        "details": exc.errors(),
                    }
                ),
                400,
            )

        now = datetime.now()
        comments_normalized = []
        for idx, item in enumerate(payload.comentarios, 1):
            if isinstance(item, str):
                comments_normalized.append(
                    {
                        "comment_id": str(idx),
                        "user_id": f"api_user_{idx}",
                        "user_name": f"Usuario {idx}",
                        "text": item,
                        "date": now,
                    }
                )
            else:
                comments_normalized.append(
                    {
                        "comment_id": str(item.get("comment_id", idx)),
                        "user_id": str(item.get("user_id", f"api_user_{idx}")),
                        "user_name": str(item.get("user_name", f"Usuario {idx}")),
                        "text": str(item.get("text", "")),
                        "date": item.get("date", now),
                    }
                )

        datos_crudos = {
            "post_id": f"api_{uuid4().hex}",
            "title": payload.contexto[:120] if payload.contexto else "Análisis API",
            "comments": comments_normalized,
        }

        usuario = g.api_user
        puede, _, limite = puede_analizar(usuario)
        if not puede:
            return (
                jsonify(
                    {
                        "success": False,
                        "error": f"Límite de {limite} análisis mensuales alcanzado. Mejorá tu plan.",
                    }
                ),
                429,
            )

        plan_obj = obtener_plan_usuario(usuario).obtener_plan_obj()
        user_plan = plan_obj.nombre if plan_obj else "free"

        service = AnalysisService()
        resultado = service.analizar(
            datos_crudos=datos_crudos,
            origen=payload.origen,
            user_plan=user_plan,
            contexto=payload.contexto,
        )

        if resultado.get("success"):
            registrar_uso_analisis(usuario)
            status_code = 200
        else:
            status_code = 400
        return jsonify(resultado), status_code

    except Exception as exc:
        current_app.logger.exception("Error interno en POST /api/analisis")
        return (
            jsonify(
                {
                    "success": False,
                    "error": f"Error interno del servidor: {exc}",
                }
            ),
            500,
        )


@api_bp.route("/tokens/status", methods=["GET"])
@csrf.exempt
@jwt_or_login_required
def token_status():
    """Devuelve el estado del consumo de tokens Groq (solo administradores).

    Returns:
        Resumen JSON de ``TokenMonitor`` (HTTP 200) o error 403 si no es admin.
    """
    if not getattr(g.api_user, "is_admin", False):
        return jsonify({"success": False, "error": "Solo administradores"}), 403

    from app.services.analysis.token_monitor import TokenMonitor

    monitor = TokenMonitor.get_instance()
    return jsonify(monitor.get_summary()), 200
