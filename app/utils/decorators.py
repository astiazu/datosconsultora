"""Decoradores de autorización y autenticación (sesión Flask-Login y PyJWT).

Centraliza controles de cuenta activa, roles RBAC, habilitación de features
por plan comercial y protección de endpoints API mediante tokens ``Bearer``
JWT (con soporte híbrido opcional para sesión web validando CSRF).
"""

from __future__ import annotations

from functools import wraps

from flask import current_app, flash, g, jsonify, redirect, request, url_for
from flask_login import current_user

from app.extensions import csrf, db
from app.models import User
from app.services.jwt_service import (
    JWTError,
    decode_access_token,
    extract_bearer_token,
)


def active_required(f):
    """Exige que la cuenta autenticada en Flask-Login esté activa.

    Args:
        f: Función vista de Flask a decorar.

    Returns:
        Función envuelta que cierra sesión si la cuenta está inactiva.
    """

    @wraps(f)
    def wrapper(*args, **kwargs):
        if not current_user.is_active_account:
            flash("Cuenta inactiva", "error")
            return redirect(url_for("auth.logout"))
        return f(*args, **kwargs)

    return wrapper


def role_required(role_name: str):
    """Exige que el usuario autenticado posea un rol específico o sea admin.

    Args:
        role_name: Nombre del rol requerido (ej. ``admin``).

    Returns:
        Decorador aplicable a vistas de Flask.
    """

    def decorator(f):
        @wraps(f)
        def wrapper(*args, **kwargs):
            if not current_user.is_authenticated:
                flash("Iniciá sesión para acceder.", "error")
                return redirect(url_for("auth.login"))
            roles = [ur.role.nombre for ur in current_user.roles]
            if role_name not in roles and not current_user.is_admin:
                flash("No tenés permisos para acceder a esta sección.", "error")
                return redirect(url_for("dashboard.dashboard_user"))
            return f(*args, **kwargs)

        return wrapper

    return decorator


def feature_required(feature_name: str):
    """Exige que el plan vigente del usuario incluya la feature solicitada.

    Args:
        feature_name: Clave de feature del modelo ``Plan`` (``historial``,
            ``motor_semantico``, ``agentes`` o ``actividad_completa``).

    Returns:
        Decorador que redirige a ``planes.mi_plan`` si el plan no habilita
        la funcionalidad.
    """

    def decorator(f):
        @wraps(f)
        def wrapper(*args, **kwargs):
            from app.services.plan_service import obtener_plan_usuario

            user_plan = obtener_plan_usuario(current_user)
            plan_obj = user_plan.obtener_plan_obj()
            if not plan_obj or not plan_obj.tiene_feature(feature_name):
                plan_minimo = {
                    "historial": "Plata",
                    "motor_semantico": "Plata",
                    "agentes": "Oro",
                    "actividad_completa": "Oro",
                }.get(feature_name, "Oro")
                flash(
                    f"Esta función está disponible a partir del plan {plan_minimo}. "
                    "Mejorá tu plan para acceder.",
                    "error",
                )
                return redirect(url_for("planes.mi_plan"))
            return f(*args, **kwargs)

        return wrapper

    return decorator


def _authenticate_jwt_request() -> tuple[User | None, str | None]:
    """Valida el header ``Authorization: Bearer <token>`` de la request actual.

    Returns:
        Tupla ``(usuario, mensaje_error)``. Si la autenticación es exitosa,
        ``mensaje_error`` es ``None`` y se populan ``g.jwt_payload`` y
        ``g.jwt_user``.
    """
    token = extract_bearer_token(request.headers.get("Authorization"))
    if not token:
        return None, "Token Bearer faltante o malformado."

    try:
        payload = decode_access_token(token)
        user_id = int(payload.sub)
    except (JWTError, ValueError) as exc:
        return None, str(exc)

    user = db.session.get(User, user_id)
    if user is None or not user.is_active_account:
        return None, "Usuario inexistente o cuenta inactiva."

    g.jwt_payload = payload
    g.jwt_user = user
    return user, None


def jwt_required(f):
    """Protege un endpoint JSON exigiendo un token ``Authorization: Bearer``.

    Expone el usuario autenticado en ``g.jwt_user`` y sus claims validados en
    ``g.jwt_payload``.

    Args:
        f: Función endpoint de Flask.

    Returns:
        Función envuelta que devuelve HTTP 401 JSON si el token no es válido.
    """

    @wraps(f)
    def wrapper(*args, **kwargs):
        user, err = _authenticate_jwt_request()
        if err or user is None:
            return jsonify({"success": False, "error": err}), 401
        g.api_user = user
        return f(*args, **kwargs)

    return wrapper


def jwt_or_login_required(f):
    """Permite autenticación híbrida para ``/api/*``: Bearer JWT o sesión web.

    - Si llega header ``Authorization``, exige un JWT válido (inmune a CSRF).
    - Si no llega ``Authorization``, acepta la sesión de ``Flask-Login``
      verificando CSRF explícitamente en métodos mutables cuando CSRF está
      habilitado.

    Expone el usuario autenticado en ``g.api_user``.

    Args:
        f: Función endpoint de Flask (decorada con ``@csrf.exempt`` para
            delegar la protección CSRF condicional a este decorador).

    Returns:
        Función envuelta con respuesta HTTP 401 JSON ante falta de credenciales.
    """

    @wraps(f)
    def wrapper(*args, **kwargs):
        if request.headers.get("Authorization"):
            user, err = _authenticate_jwt_request()
            if err or user is None:
                return jsonify({"success": False, "error": err}), 401
            g.api_user = user
            return f(*args, **kwargs)

        if current_user.is_authenticated:
            if not getattr(current_user, "is_active_account", True):
                return jsonify({"success": False, "error": "Cuenta inactiva."}), 403
            if (
                current_app.config.get("WTF_CSRF_ENABLED", True)
                and request.method in {"POST", "PUT", "PATCH", "DELETE"}
            ):
                csrf.protect()
            g.api_user = current_user
            return f(*args, **kwargs)

        return (
            jsonify(
                {
                    "success": False,
                    "error": "Autenticación requerida (Bearer JWT o sesión activa).",
                }
            ),
            401,
        )

    return wrapper
