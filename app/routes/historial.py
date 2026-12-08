"""Rutas del historial unificado de transcripciones y análisis de sentimientos.

Todas las vistas requieren autenticación y un plan con la feature ``historial``
habilitada (Plan Plata o superior), verificando además la propiedad de cada
registro consultado.
"""

from __future__ import annotations

from flask import Blueprint, flash, redirect, render_template, request, url_for
from flask_login import current_user, login_required
from sqlalchemy import select

from app.extensions import db
from app.models import AnalysisSession, Transcription
from app.utils.decorators import feature_required

historial_bp = Blueprint("historial", __name__)


@historial_bp.route("/dashboard/historial")
@login_required
@feature_required("historial")
def mi_historial():
    """Renderiza el historial combinado de transcripciones y análisis del usuario.

    Returns:
        Template ``historial.html`` filtrado por ``todos``, ``transcripciones``
        o ``analisis``.
    """
    filtro = request.args.get("filtro", "todos")

    transcripciones = db.session.scalars(
        select(Transcription)
        .where(Transcription.user_id == current_user.id)
        .order_by(Transcription.fecha.desc())
    ).all()

    analisis = db.session.scalars(
        select(AnalysisSession)
        .where(AnalysisSession.user_id == current_user.id)
        .order_by(AnalysisSession.fecha.desc())
    ).all()

    historial_combinado = []

    if filtro in ("todos", "transcripciones"):
        for t in transcripciones:
            texto = t.texto or ""
            historial_combinado.append(
                {
                    "tipo": "transcripcion",
                    "fecha": t.fecha,
                    "titulo": f"Transcripción: {t.file.filename if t.file else 'Archivo'}",
                    "resumen": texto[:150] + "..." if len(texto) > 150 else texto,
                    "id": t.id,
                    "detalle": t,
                }
            )

    if filtro in ("todos", "analisis"):
        for a in analisis:
            resultado = a.obtener_resultado()
            estadisticas = resultado.get("estadisticas", {})
            resumen = resultado.get("resumen_general", "Análisis de sentimientos")
            historial_combinado.append(
                {
                    "tipo": "analisis",
                    "fecha": a.fecha,
                    "titulo": f"Análisis: {a.red_social.upper() if a.red_social else 'Red Social'}",
                    "resumen": resumen[:150] + "..." if len(resumen) > 150 else resumen,
                    "id": a.id,
                    "detalle": a,
                    "estadisticas": estadisticas,
                }
            )

    historial_combinado.sort(key=lambda x: x["fecha"], reverse=True)

    return render_template(
        "historial.html",
        historial=historial_combinado,
        filtro=filtro,
        total_transcripciones=len(transcripciones),
        total_analisis=len(analisis),
    )


@historial_bp.route("/dashboard/historial/transcripcion/<int:transcription_id>")
@login_required
@feature_required("historial")
def ver_transcripcion(transcription_id: int):
    """Muestra el detalle de una transcripción perteneciente al usuario actual.

    Args:
        transcription_id: Clave primaria de ``Transcription``.

    Returns:
        Template ``ver_transcripcion.html`` o redirección si no le pertenece.
    """
    transcription = db.get_or_404(Transcription, transcription_id)
    if transcription.user_id != current_user.id:
        flash("No tenés permisos para ver esta transcripción", "error")
        return redirect(url_for("historial.mi_historial"))

    return render_template("ver_transcripcion.html", transcription=transcription)


@historial_bp.route("/dashboard/historial/analisis/<int:analysis_id>")
@login_required
@feature_required("historial")
def ver_analisis(analysis_id: int):
    """Muestra el detalle de un análisis perteneciente al usuario actual.

    Args:
        analysis_id: Clave primaria de ``AnalysisSession``.

    Returns:
        Template ``ver_analisis.html`` o redirección si no le pertenece.
    """
    analysis = db.get_or_404(AnalysisSession, analysis_id)
    if analysis.user_id != current_user.id:
        flash("No tenés permisos para ver este análisis", "error")
        return redirect(url_for("historial.mi_historial"))

    resultado = analysis.obtener_resultado()
    return render_template("ver_analisis.html", analysis=analysis, resultado=resultado)
