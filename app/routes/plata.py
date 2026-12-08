"""Rutas del panel Plan Plata y cola de extracción asíncrona de Instagram.

Todas las vistas de este blueprint exigen autenticación (``@login_required``)
y plan con acceso a ``motor_semantico`` (``@feature_required("motor_semantico")``).
La carga de sesión de Instagram acepta exclusivamente JSON de cookies
validadas y las almacena cifradas en reposo mediante Fernet (sin ``pickle``).
"""

from __future__ import annotations

import json
import logging

from flask import Blueprint, flash, jsonify, redirect, render_template, request, url_for
from flask_login import current_user, login_required
from sqlalchemy import func, select

from app.extensions import db
from app.models import ExtraccionJob, SesionPlataforma
from app.services.scraper.proveedores.instagram_instaloader import (
    validar_cookies_instagram,
)
from app.utils.crypto import encrypt_secret
from app.utils.datetime_utils import utc_now
from app.utils.decorators import feature_required

logger = logging.getLogger(__name__)

plata_bp = Blueprint("plata", __name__, url_prefix="/plata")

MAX_JOBS_POR_DIA = 2


@plata_bp.route("/")
@login_required
@feature_required("motor_semantico")
def dashboard():
    """Renderiza el dashboard principal del Plan Plata."""
    return render_template("plata/dashboard.html")


@plata_bp.route("/motor-semantico")
@login_required
@feature_required("motor_semantico")
def motor_semantico():
    """Renderiza la vista del Motor Semántico."""
    return render_template("plata/motor_semantico.html")


@plata_bp.route("/nueva-conversacion")
@login_required
@feature_required("motor_semantico")
def nueva_conversacion():
    """Renderiza la vista de creación de una nueva conversación."""
    return render_template("plata/nueva_conversacion.html")


@plata_bp.route("/mis-archivos")
@login_required
@feature_required("motor_semantico")
def mis_archivos():
    """Renderiza la vista de archivos del usuario en Plan Plata."""
    return render_template("plata/mis_archivos.html")


@plata_bp.route("/historial")
@login_required
@feature_required("motor_semantico")
def historial():
    """Renderiza el historial de conversaciones del Plan Plata."""
    return render_template("plata/historial.html")


@plata_bp.route("/estadisticas")
@login_required
@feature_required("motor_semantico")
def estadisticas():
    """Renderiza las estadísticas agregadas del Plan Plata."""
    return render_template("plata/estadisticas.html")


@plata_bp.route("/extraccion", methods=["GET", "POST"])
@login_required
@feature_required("motor_semantico")
def extraccion():
    """Lista trabajos de extracción de Instagram o encola uno nuevo.

    Returns:
        Template ``plata/extraccion.html`` en GET o redirección tras encolar
        un job respetando ``MAX_JOBS_POR_DIA``.
    """
    if request.method == "POST":
        url = request.form.get("url", "").strip()
        contexto = request.form.get("contexto", "").strip()
        if not url or "instagram.com" not in url:
            flash(
                "Pegá una URL válida de Instagram (instagram.com/p/... o /reel/...).",
                "error",
            )
            return redirect(url_for("plata.extraccion"))

        hoy = utc_now().replace(hour=0, minute=0, second=0, microsecond=0)
        jobs_hoy = (
            db.session.scalar(
                select(func.count(ExtraccionJob.id)).where(
                    ExtraccionJob.user_id == current_user.id,
                    ExtraccionJob.creado >= hoy,
                )
            )
            or 0
        )
        if jobs_hoy >= MAX_JOBS_POR_DIA:
            flash(
                f"Límite de {MAX_JOBS_POR_DIA} extracciones por día alcanzado "
                "(política anti-bloqueo).",
                "error",
            )
            return redirect(url_for("plata.extraccion"))

        job = ExtraccionJob(
            user_id=current_user.id,
            plataforma="instagram",
            url=url,
            contexto=contexto,
        )
        db.session.add(job)
        db.session.commit()
        flash(
            f"Extracción #{job.id} en cola. El worker la procesará con ritmo humano.",
            "success",
        )
        return redirect(url_for("plata.extraccion"))

    sesion = db.session.scalars(
        select(SesionPlataforma).where(
            SesionPlataforma.user_id == current_user.id,
            SesionPlataforma.plataforma == "instagram",
        )
    ).first()
    jobs = db.session.scalars(
        select(ExtraccionJob)
        .where(ExtraccionJob.user_id == current_user.id)
        .order_by(ExtraccionJob.creado.desc())
        .limit(20)
    ).all()
    return render_template("plata/extraccion.html", sesion=sesion, jobs=jobs)


@plata_bp.route("/extraccion/sesion", methods=["POST"])
@login_required
@feature_required("motor_semantico")
def subir_sesion_instagram():
    """Valida y guarda cifrada una sesión de Instagram en formato JSON de cookies.

    Rechaza archivos ``pickle``/binarios arbitrarios y almacena únicamente
    las cookies permitidas serializadas a JSON y cifradas con Fernet.

    Returns:
        Redirección a ``plata.extraccion`` con mensaje flash de resultado.
    """
    archivo = request.files.get("session_file")
    if not archivo or not archivo.filename:
        flash("Seleccioná el archivo sesion_instagram.json.", "error")
        return redirect(url_for("plata.extraccion"))

    try:
        contenido_raw = archivo.read().decode("utf-8")
        cookies_limpias = validar_cookies_instagram(contenido_raw)
        payload_cifrado = encrypt_secret(
            json.dumps(cookies_limpias, ensure_ascii=False)
        )
    except (UnicodeDecodeError, ValueError) as exc:
        logger.warning("Sesión de Instagram rechazada para user %s: %s", current_user.id, exc)
        flash(
            "El archivo no es un JSON de cookies válido de Instagram "
            "(debe incluir al menos 'sessionid').",
            "error",
        )
        return redirect(url_for("plata.extraccion"))

    try:
        sesion = db.session.scalars(
            select(SesionPlataforma).where(
                SesionPlataforma.user_id == current_user.id,
                SesionPlataforma.plataforma == "instagram",
            )
        ).first()
        if sesion is None:
            sesion = SesionPlataforma(user_id=current_user.id, plataforma="instagram")
            db.session.add(sesion)

        sesion.storage_state_json = payload_cifrado
        sesion.expirada = False
        sesion.actualizado = utc_now()
        db.session.commit()
        flash("Sesión de Instagram conectada y cifrada correctamente.", "success")
    except Exception:
        db.session.rollback()
        logger.exception("Error de DB guardando sesión de Instagram")
        flash("No pudimos guardar la sesión. Intentá nuevamente.", "error")

    return redirect(url_for("plata.extraccion"))


@plata_bp.route("/extraccion/progreso")
@login_required
@feature_required("motor_semantico")
def progreso_extraccion():
    """Devuelve en JSON el estado de los jobs activos del usuario actual."""
    activos = db.session.scalars(
        select(ExtraccionJob).where(
            ExtraccionJob.user_id == current_user.id,
            ExtraccionJob.estado.in_(["cola", "progreso", "pausa_rate_limit"]),
        )
    ).all()
    return jsonify(
        [
            {"id": j.id, "estado": j.estado, "total_extraido": j.total_extraido}
            for j in activos
        ]
    )


@plata_bp.route("/extraccion/<int:job_id>")
@login_required
@feature_required("motor_semantico")
def detalle_extraccion(job_id: int):
    """Muestra el detalle de un trabajo de extracción y su conversación asociada.

    Args:
        job_id: Clave primaria del ``ExtraccionJob``.

    Returns:
        Template ``plata/extraccion_detalle.html`` o redirección si no pertenece
        al usuario autenticado.
    """
    job = db.get_or_404(ExtraccionJob, job_id)
    if job.user_id != current_user.id:
        flash("No tenés permisos sobre esa extracción.", "error")
        return redirect(url_for("plata.extraccion"))

    conversation = None
    participants: dict[str, str] = {}
    if job.conversation_record_id:
        from app.services.plata.conversation_repository import ConversationRepository

        data = ConversationRepository().obtener(
            job.conversation_record_id, current_user.id
        )
        if data:
            conversation = data["conversation"]
            participants = {
                p.participant_id: p.display_name for p in conversation.participants
            }

    return render_template(
        "plata/extraccion_detalle.html",
        job=job,
        conversation=conversation,
        participants=participants,
    )
