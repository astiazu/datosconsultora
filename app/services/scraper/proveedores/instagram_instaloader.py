"""Conector de extracción de comentarios de Instagram vía Instaloader.

Ejecuta la extracción con ritmo humano, checkpoints incrementales y detección
de bloqueos/rate-limits.

Seguridad (Fase 0):
    Elimina completamente la deserialización ``pickle`` (``load_session_from_file``)
    que permitía ejecución remota de código (RCE). Solo acepta sesiones en
    formato JSON de cookies válidas e inyecta las cookies directamente en la
    sesión HTTP de Instaloader.
"""

from __future__ import annotations

import json
import os
import random
import re
import time
from typing import Any, Callable

import instaloader
from instaloader.exceptions import ConnectionException, LoginRequiredException

from app.utils.crypto import decrypt_secret

necesita_sesion = True

ALLOWED_INSTAGRAM_COOKIES: set[str] = {
    "sessionid",
    "csrftoken",
    "ds_user_id",
    "mid",
    "ig_did",
    "rur",
    "datr",
    "shbid",
    "shbts",
}

# ---------- Política de ritmo (anti-bloqueo) ----------
DELAY_COMENTARIO = (
    float(os.environ.get("SCRAPER_DELAY_MIN", "2")),
    float(os.environ.get("SCRAPER_DELAY_MAX", "7")),
)
PAUSA_MEDIA_EVERY = (20, 40)
PAUSA_MEDIA_SEGS = (60, 120)
PAUSA_LARGA_EVERY = (200, 300)
PAUSA_LARGA_SEGS = (300, 600)
CHECKPOINT_EVERY = 50
MAX_COMENTARIOS_POR_JOB = int(os.environ.get("SCRAPER_MAX_COMENTARIOS", "500"))


class RateLimitDetectado(Exception):
    """Error 429 o throttling: pausar el job y reintentar más tarde."""


class SesionInvalida(Exception):
    """Sesión expirada, corrupta o login requerido: solicitar nueva carga."""


class BloqueoDetectado(Exception):
    """Captcha, challenge o bloqueo duro: detener sin reintento automático."""


def extraer_shortcode(url: str) -> str:
    """Extrae el shortcode de una URL pública de post, reel o TV de Instagram.

    Args:
        url: URL completa de la publicación en Instagram.

    Returns:
        Shortcode alfanumérico de la publicación.

    Raises:
        ValueError: Si la URL no coincide con ``/p/``, ``/reel/`` o ``/tv/``.
    """
    match = re.search(r"(?:/p/|/reel/|/tv/)([A-Za-z0-9_-]+)", url)
    if not match:
        raise ValueError("URL de Instagram no válida (se espera /p/... o /reel/...).")
    return match.group(1)


def validar_cookies_instagram(contenido_json: str) -> dict[str, str]:
    """Valida y normaliza un archivo JSON de cookies de Instagram sin ``pickle``.

    Acepta dos formatos JSON seguros:
        1. Diccionario plano ``{"sessionid": "...", "csrftoken": "..."}``.
        2. Lista exportada por navegador/Playwright:
           ``[{"name": "sessionid", "value": "..."}, ...]`` o
           ``{"cookies": [{"name": "...", "value": "..."}]}``.

    Args:
        contenido_json: Contenido UTF-8 del archivo JSON cargado por el usuario.

    Returns:
        Diccionario depurado ``{nombre_cookie: valor}`` restringido a cookies
        permitidas de Instagram.

    Raises:
        ValueError: Si el contenido no es JSON válido, no contiene cookies de
            texto válidas o falta ``sessionid``.
    """
    try:
        parsed: Any = json.loads(contenido_json)
    except (TypeError, ValueError) as exc:
        raise ValueError(
            "La sesión debe ser un archivo JSON válido de cookies (no pickle/base64)."
        ) from exc

    raw_cookies: dict[str, str] = {}

    if isinstance(parsed, dict) and isinstance(parsed.get("cookies"), list):
        parsed = parsed["cookies"]

    if isinstance(parsed, dict):
        for key, value in parsed.items():
            if (
                isinstance(key, str)
                and key in ALLOWED_INSTAGRAM_COOKIES
                and isinstance(value, str)
                and value.strip()
            ):
                raw_cookies[key] = value.strip()
    elif isinstance(parsed, list):
        for item in parsed:
            if not isinstance(item, dict):
                continue
            name = item.get("name")
            value = item.get("value")
            if (
                isinstance(name, str)
                and name in ALLOWED_INSTAGRAM_COOKIES
                and isinstance(value, str)
                and value.strip()
            ):
                raw_cookies[name] = value.strip()
    else:
        raise ValueError("Formato JSON de cookies no reconocido.")

    if not raw_cookies.get("sessionid"):
        raise ValueError(
            "El archivo JSON de sesión debe incluir una cookie 'sessionid' válida."
        )

    return raw_cookies


def _cargar_loader(sesion_almacenada: str) -> instaloader.Instaloader:
    """Construye una instancia de Instaloader cargando cookies JSON de forma segura.

    Args:
        sesion_almacenada: JSON de cookies (en claro o cifrado con ``fernet:``).

    Returns:
        Instancia de ``instaloader.Instaloader`` autenticada mediante cookies.

    Raises:
        SesionInvalida: Si no se puede descifrar o validar el JSON de cookies.
    """
    try:
        sesion_json = decrypt_secret(sesion_almacenada)
        cookies = validar_cookies_instagram(sesion_json)
    except ValueError as exc:
        raise SesionInvalida(str(exc)) from exc

    loader = instaloader.Instaloader(
        download_pictures=False,
        download_videos=False,
        download_video_thumbnails=False,
        download_comments=False,
        save_metadata=False,
        quiet=True,
    )

    for name, value in cookies.items():
        loader.context._session.cookies.set(name, value, domain=".instagram.com")

    if "csrftoken" in cookies:
        loader.context._session.headers.update({"X-CSRFToken": cookies["csrftoken"]})

    return loader


def _es_rate_limit(mensaje: str) -> bool:
    """Detecta señales de rate limit o throttling en mensajes de error.

    Args:
        mensaje: Texto de la excepción recibida.

    Returns:
        ``True`` si el mensaje indica límite temporal de velocidad.
    """
    m = mensaje.lower()
    return any(
        k in m
        for k in (
            "429",
            "rate",
            "too many",
            "throttle",
            "try again later",
            "temporarily",
            "blocked",
        )
    )


def _es_captcha_o_bloqueo(mensaje: str) -> bool:
    """Detecta captcha, challenge o bloqueo duro en mensajes de error.

    Args:
        mensaje: Texto de la excepción recibida.

    Returns:
        ``True`` si el mensaje indica desafío de seguridad o bloqueo.
    """
    m = mensaje.lower()
    return any(
        k in m
        for k in (
            "captcha",
            "challenge",
            "checkpoint",
            "suspicious",
            "verify your identity",
            "security code",
        )
    )


def extraer(
    sesion_almacenada: str,
    url: str,
    checkpoint: dict[str, Any] | None = None,
    on_checkpoint: Callable[[dict[str, Any], int], None] | None = None,
) -> dict[str, Any]:
    """Extrae comentarios de Instagram con ritmo humano y reanudación.

    Args:
        sesion_almacenada: Cookies JSON (en claro o cifradas con Fernet).
        url: URL de la publicación objetivo.
        checkpoint: Estado guardado ``{"ultimo_id": str, "comentarios": [...]}``
            de una ejecución anterior.
        on_checkpoint: Callback invocado cada ``CHECKPOINT_EVERY`` comentarios
            para persistir progreso incremental.

    Returns:
        Diccionario con las claves ``comentarios`` y ``checkpoint``.

    Raises:
        SesionInvalida: Si la sesión es inválida o expiró.
        RateLimitDetectado: Si Instagram responde con 429 o throttling.
        BloqueoDetectado: Si se detecta captcha, challenge o error bloqueante.
    """
    checkpoint = checkpoint or {}
    shortcode = extraer_shortcode(url)
    loader = _cargar_loader(sesion_almacenada)

    try:
        post = instaloader.Post.from_shortcode(loader.context, shortcode)
        comentarios = list(checkpoint.get("comentarios", []))
        vistos = {c["id"] for c in comentarios}
        ultimo_id = checkpoint.get("ultimo_id")
        saltando = ultimo_id is not None

        nuevos = 0
        contados = 0
        prox_media = contados + random.randint(*PAUSA_MEDIA_EVERY)
        prox_larga = contados + random.randint(*PAUSA_LARGA_EVERY)

        for comment in post.get_comments():
            cid = str(comment.id)

            if saltando:
                if cid == ultimo_id:
                    saltando = False
                continue
            if cid in vistos:
                continue

            comentarios.append(
                {
                    "id": cid,
                    "usuario": comment.owner.username,
                    "texto": comment.text,
                    "fecha": comment.created_at_utc.isoformat(),
                    "likes": comment.likes_count,
                }
            )
            vistos.add(cid)
            ultimo_id = cid
            nuevos += 1
            contados += 1

            if nuevos % CHECKPOINT_EVERY == 0 and on_checkpoint:
                on_checkpoint(
                    {"ultimo_id": ultimo_id, "comentarios": comentarios},
                    len(comentarios),
                )

            if len(comentarios) >= MAX_COMENTARIOS_POR_JOB:
                break

            if contados >= prox_larga:
                time.sleep(random.uniform(*PAUSA_LARGA_SEGS))
                prox_larga = contados + random.randint(*PAUSA_LARGA_EVERY)
            elif contados >= prox_media:
                time.sleep(random.uniform(*PAUSA_MEDIA_SEGS))
                prox_media = contados + random.randint(*PAUSA_MEDIA_EVERY)
            else:
                time.sleep(random.uniform(*DELAY_COMENTARIO))

        chk = {"ultimo_id": ultimo_id, "comentarios": comentarios}
        if on_checkpoint:
            on_checkpoint(chk, len(comentarios))
        return {"comentarios": comentarios, "checkpoint": chk}

    except LoginRequiredException as exc:
        raise SesionInvalida(str(exc)) from exc

    except ConnectionException as exc:
        msg = str(exc)
        if _es_captcha_o_bloqueo(msg):
            raise BloqueoDetectado(msg) from exc
        if _es_rate_limit(msg):
            raise RateLimitDetectado(msg) from exc
        raise BloqueoDetectado(msg) from exc

    except SesionInvalida:
        raise

    except Exception as exc:
        msg = str(exc)
        err_type = type(exc).__name__
        if _es_captcha_o_bloqueo(msg) or "login" in msg.lower():
            raise BloqueoDetectado(f"{err_type}: {msg}") from exc
        if _es_rate_limit(msg):
            raise RateLimitDetectado(f"{err_type}: {msg}") from exc
        raise BloqueoDetectado(f"{err_type}: {msg}") from exc
