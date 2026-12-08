# Documentación Técnica — DatosConsultora

Esta carpeta centraliza el análisis técnico completo, los hallazgos de auditoría, el plan de mejoras y la bitácora evolutiva del repositorio **DatosConsultora**.

## Resumen Ejecutivo

**DatosConsultora** es una plataforma SaaS desarrollada en **Python + Flask** orientada a servicios de inteligencia artificial aplicada para el mercado argentino. Su núcleo combina:

1. **Transcripción y traducción de audio/video** vía Groq Whisper (`whisper-large-v3`) y Groq LLM.
2. **Análisis de sentimientos y Motor de Interpretación Conversacional (MIC)** con detección de ironía, sarcasmo e intención en lenguaje rioplatense (Groq LLM con `openai/gpt-oss-20b` y `openai/gpt-oss-120b`).
3. **Extracción y conectores de redes sociales** (Facebook, Instagram, X, WhatsApp) mediante 4 mecanismos: pegado manual con `text_cleaner`, Playwright headless, carga de HTML guardado ("Plan B") y un worker asíncrono con `instaloader`.
4. **Agente de Monitoreo de Marca / Reputación** con evolución temporal, barrido web en DuckDuckGo (`ddgs`) y generación de informes en Markdown.
5. **Agente de Monitoreo Judicial** (MEV-SCBA automatizado con Playwright + Córdoba SAC con enlace directo).
6. **Gestión SaaS**: autenticación local + Google OAuth, verificación por email/WhatsApp, planes escalonados (`free`, `bronce`, `plata`, `oro`, `lifetime`), panel de administración y donaciones con **Mercado Pago** (webhook firmado con HMAC-SHA256).

> **Nota sobre Pydantic:** aunque Pydantic aparece en el entorno como dependencia transitiva de los SDKs `groq` y `openai`, **el código propio del proyecto no importa Pydantic**. La capa de dominio del MIC y del monitor utiliza `@dataclass` estándar de Python y validaciones manuales sobre `dict`.

---

## Índice de Documentos

| Documento | Contenido |
|---|---|
| [BITACORA.md](./BITACORA.md) | Registro cronológico de análisis, hallazgos, decisiones y próximos pasos. |
| [CONVENCIONES.md](./CONVENCIONES.md) | Reglas de código: Google Style Docstrings, docstring de scripts, SQLAlchemy 2.0 y Pydantic v2. |
| [01_ARQUITECTURA_Y_STACK.md](./01_ARQUITECTURA_Y_STACK.md) | Stack real, arquitectura por capas, mapa de 14 Blueprints, workers y deploy en Render. |
| [02_BASE_DE_DATOS_Y_MODELOS.md](./02_BASE_DE_DATOS_Y_MODELOS.md) | Los 21 modelos SQLAlchemy, diagrama ER, migraciones ad-hoc y problemas de persistencia. |
| [03_MOTOR_MIC_Y_CONECTORES.md](./03_MOTOR_MIC_Y_CONECTORES.md) | Arquitectura del MIC, prompts, proveedores LLM, conectores de redes y agentes. |
| [04_SEGURIDAD_BUGS_Y_DEUDA_TECNICA.md](./04_SEGURIDAD_BUGS_Y_DEUDA_TECNICA.md) | Auditoría priorizada: vulnerabilidades críticas, bugs confirmados y deuda técnica. |
| [05_PLAN_DE_MEJORAS.md](./05_PLAN_DE_MEJORAS.md) | Hoja de ruta ejecutable por fases (seguridad, estabilidad, arquitectura y escalabilidad). |
| [06_INFRAESTRUCTURA_DOCKER.md](./06_INFRAESTRUCTURA_DOCKER.md) | Guía de Docker Compose, `uv`, PostgreSQL, Redis, Celery y `pytest` en `dev-emi`. |

---

## Semáforo de Estado General (Auditoría Inicial)

| Área | Estado | Observación principal |
|---|---|---|
| **Funcionalidad core (MVP)** | Funcional | Flujo web completo en producción (Render + PostgreSQL). |
| **Seguridad** | Crítico | RCE por deserialización `pickle` en sesiones de Instagram, Stored XSS en informes Markdown, archivo de sesión committeado en Git. |
| **Arquitectura de ejecución** | Riesgo alto | Playwright y llamadas LLM con `time.sleep(62)` corren síncronamente dentro de requests Flask/Gunicorn. |
| **Base de datos y migraciones** | Riesgo medio | Sin Alembic; migraciones manuales dispersas; borrado de usuarios incompleto rompe integridad en PostgreSQL. |
| **Testing y CI** | Deficiente | `pytest.ini` no apunta a `app/tests/`, tests duplicados/desactualizados y sin pipeline CI. |
| **Higiene del repositorio** | Mejorable | `app.zip` (~1 MB), dumps `codigos_*.txt` (~550 KB), `sesion_instagram.b64.txt` e informes de clientes reales versionados en Git. |
