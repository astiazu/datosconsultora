"""Sanitización HTML basada en ``nh3`` para prevenir ataques Stored XSS.

Limpia el HTML generado a partir de archivos Markdown (informes del Agente de
Monitoreo de Marca que incluyen citas scrapeadas de redes sociales y salida
de LLMs) antes de renderizarlo en plantillas Jinja2 con el filtro ``| safe``.
"""

from __future__ import annotations

import nh3

ALLOWED_MARKDOWN_TAGS: set[str] = {
    "a",
    "b",
    "blockquote",
    "br",
    "code",
    "del",
    "div",
    "em",
    "h1",
    "h2",
    "h3",
    "h4",
    "h5",
    "h6",
    "hr",
    "i",
    "li",
    "ol",
    "p",
    "pre",
    "s",
    "span",
    "strong",
    "table",
    "tbody",
    "td",
    "th",
    "thead",
    "tr",
    "u",
    "ul",
}

ALLOWED_MARKDOWN_ATTRIBUTES: dict[str, set[str]] = {
    "a": {"href", "title"},
    "th": {"align", "colspan", "rowspan"},
    "td": {"align", "colspan", "rowspan"},
    "code": {"class"},
}

ALLOWED_URL_SCHEMES: set[str] = {"http", "https", "mailto"}


def sanitize_markdown_html(raw_html: str) -> str:
    """Sanitiza HTML producido por Markdown eliminando etiquetas y eventos XSS.

    Bloquea ``<script>``, ``<iframe>``, manejadores ``on*``, URLs
    ``javascript:`` y atributos peligrosos, preservando el formato visual
    seguro de informes (encabezados, tablas, listas, citas y enlaces HTTP/S).

    Args:
        raw_html: Cadena HTML cruda producida por ``markdown.markdown()``.

    Returns:
        HTML seguro apto para renderizarse en plantilla con ``| safe``.
    """
    if not raw_html:
        return ""

    return nh3.clean(
        raw_html,
        tags=ALLOWED_MARKDOWN_TAGS,
        attributes=ALLOWED_MARKDOWN_ATTRIBUTES,
        url_schemes=ALLOWED_URL_SCHEMES,
        link_rel="noopener noreferrer nofollow",
    )
