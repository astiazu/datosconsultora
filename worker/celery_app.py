# worker/celery_app.py
"""
Configuración central de Celery + Redis para DatosConsultora.

No modifica el código existente de `app/` (rama main); provee el punto de
entrada para ejecutar tareas asíncronas y periódicas en contenedores dedicados.

Uso:
    celery -A worker.celery_app:celery_app worker --loglevel=info
    celery -A worker.celery_app:celery_app beat --loglevel=info
"""
from __future__ import annotations

import os
from celery import Celery, Task


def _make_celery() -> Celery:
    broker_url = os.environ.get("CELERY_BROKER_URL", "redis://redis:6379/0")
    result_backend = os.environ.get("CELERY_RESULT_BACKEND", "redis://redis:6379/1")

    class FlaskContextTask(Task):
        """Ejecuta cada tarea dentro del app_context de Flask (carga diferida)."""

        _flask_app = None

        def __call__(self, *args, **kwargs):
            if FlaskContextTask._flask_app is None:
                from app import app as flask_app
                FlaskContextTask._flask_app = flask_app
            with FlaskContextTask._flask_app.app_context():
                return self.run(*args, **kwargs)

    celery = Celery(
        "datosconsultora",
        broker=broker_url,
        backend=result_backend,
        task_cls=FlaskContextTask,
    )

    celery.conf.update(
        task_serializer="json",
        result_serializer="json",
        accept_content=["json"],
        timezone="UTC",
        enable_utc=True,
        worker_prefetch_multiplier=1,
        task_acks_late=True,
        task_track_started=True,
        broker_connection_retry_on_startup=True,
    )
    return celery


celery_app = _make_celery()


@celery_app.task(name="worker.celery_app.ping")
def ping() -> dict[str, str]:
    """Tarea de smoke-test para verificar conectividad Redis <-> Celery."""
    return {"status": "pong"}
