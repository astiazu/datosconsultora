# 05. Plan de Mejoras Recomendado (Hoja de Ruta)

Hoja de ruta priorizada por impacto y riesgo, pensada para mejorar el proyecto de forma incremental sin romper la operación en producción.

---

## Fase 0 — Contención y Seguridad Inmediata (1–2 días)

**Objetivo:** cerrar vulnerabilidades críticas explotables y fuga de datos antes de sumar nuevas features.

1. **Eliminar RCE en sesiones de Instagram (`S-01`):**
   - Reemplazar la carga de sesiones `.pkl` de Instaloader en `app/services/scraper/proveedores/instagram_instaloader.py` y `app/routes/plata.py`.
   - Aceptar únicamente un JSON plano con las cookies mínimas requeridas (`sessionid`, `csrftoken`, `ds_user_id`) e inyectarlas en `loader.context._session.cookies` sin invocar `pickle`.
   - Cifrar `storage_state_json` en `SesionPlataforma` y `SesionJurisdiccion` usando `cryptography.fernet` con una clave en variable de entorno (`SESSION_ENCRYPTION_KEY`).
2. **Limpiar secretos e informes del repositorio (`S-02`):**
   - Revocar la sesión de Instagram asociada a `sesion_instagram.b64.txt`.
   - Eliminar `sesion_instagram.b64.txt` e `informes/informe_inicial_martin_porretti_*.md` del repo, sumar `informes/` y `*.b64.txt` a `.gitignore`, y purgar historial con `git filter-repo` si el repo es compartido/público.
3. **Mitigar Stored XSS en informes (`S-03`):**
   - Agregar `nh3` (o `bleach`) y sanitizar `contenido_html` en `app/routes/monitor.py` antes de renderizarlo con `| safe`.
4. **Cerrar bypass de autorización y cuotas (`S-04`):**
   - Agregar `@feature_required("historial")` a `app/routes/historial.py`.
   - Agregar `@feature_required("motor_semantico")` a todas las rutas de `app/routes/plata.py`.
   - Validar `puede_analizar(current_user)` y ejecutar `registrar_uso_analisis(current_user)` en `POST /dashboard/monitor/<id>/generar-informe`.
   - Sumar `Flask-Limiter` en `/login`, `/registro`, `/verificar-whatsapp` y `/api/analisis`.

---

## Fase 1 — Estabilización, Corrección de Bugs y Limpieza (3–5 días)

**Objetivo:** dejar el codebase sano, testeable y libre de archivos residuales.

1. **Corregir bugs confirmados:**
   - **`POST /api/analisis` (`B-01`):** normalizar `datos_crudos` con `post_id`, `comment_id`, `user_id`, `user_name` y `date` (o que `FacebookAdapter` acepte defaults seguros).
   - **`admin_usuario_delete` (`B-02`):** borrar también `MarcaSnapshot`, `MarcaMonitoreada`, `ExtraccionJob`, `SesionPlataforma` y `ConversationRecord` (y definir `cascade` en las relaciones del ORM).
   - **`GroqLLMClient.analizar_sentimientos` (`B-04`):** corregir el fallback de lote fallido para respetar el esquema `numero/sentimiento/confianza/resumen_corto` y mantener `len(resultados_lotes) == idx_lote`.
   - **`Conversation.get_participant` (`B-05`):** corregir indentación dentro de la clase.
   - **`ScraperService` (`B-06`):** arreglar o eliminar el fallback muerto (líneas 596-607), deduplicar `UI_REGEX` y sacar palabras de clientes específicos (`villa dolores`, `provincia de córdoba`).
   - **Aislamiento de informes (`B-09`):** pasar `carpeta_informes=str(_base_user() / "informes")` en `monitor.py` → `InformeService.generar()`.
   - **`init_db` y `run.py` (`B-11`):** eliminar `app = create_app()` + `init_db(app)` del nivel de módulo de `app/__init__.py` (crear un `wsgi.py` dedicado para Gunicorn: `web: gunicorn wsgi:app --timeout 300`), y sembrar planes en `init_db()`.
2. **Limpieza del repositorio y dependencias:**
   - Eliminar `app.zip`, todos los `codigos*.txt`, `analisis_sentimientos.old`, `app/services/plata/conversation_service.py`, `app/mic/domain/value_objects/analysis_context.py`, y renombrar `app/mic/builders/init.py` → `__init__.py`.
   - Mover scripts útiles de `test_mios/` a `scripts/` y descartar los obsoletos.
   - Separar `requirements.txt` (producción: quitar `pytest`, `pytest-cov`, `openai-whisper`, `openai` si no se usan; agregar `nh3`, `Flask-Migrate`, `Flask-Limiter`, `cryptography`, `instaloader` solo en `requirements-worker.txt`) y `requirements-dev.txt`.
   - Unificar versión de Python en `.python-version` y `runtime.txt` (recomendado: `3.12.x`).
3. **Reparar la suite de tests (`B-12`):**
   - Corregir `pytest.ini` (`testpaths = app/tests app/services/agentes/monitor/tests`).
   - Limpiar la duplicación en `app/tests/test_flask_analysis.py` y usar fixtures con SQLite en memoria/temporal.

---

## Fase 2 — Arquitectura de Producción: Migraciones, Cola de Tareas y Storage (1–2 semanas)

**Objetivo:** eliminar los cuellos de botella estructurales que impiden escalar en Render.

1. **Migraciones formales con Alembic (`Flask-Migrate`):**
   - Reemplazar `db.create_all()` + `_migrar_donation()` + scripts `test_mios/migrar_*.py` por migraciones versionadas.
   - Modularizar `app/models.py` en un paquete `app/models/` por dominio (`user.py`, `billing.py`, `analysis.py`, `monitor.py`, `judicial.py`).
   - Migrar columnas JSON en PostgreSQL a `JSONB` y agregar índices en columnas de consulta frecuente (`user_id`, `estado`, `fecha`, `proximo_intento`).
2. **Desacoplar tareas lentas de Flask (Cola de jobs / Workers):**
   - Mover fuera del ciclo HTTP de Flask:
     - `InformeService.generar()` (tarda minutos por `ddgs` + `time.sleep(62)`).
     - `MonitorAgent.correr()` con IA (tarda minutos por `time.sleep(20)` por trozo).
     - `ScraperService.extraer_de_url()` (Playwright headless).
   - Opciones según presupuesto:
     - **Liviana (sin Redis):** reutilizar el patrón de tabla de cola en PostgreSQL (como `ExtraccionJob`) con un worker unificado y polling/HTMX en frontend.
     - **Estándar:** **Celery** o **RQ (Redis Queue)** + `render.yaml` declarando `web`, `worker` y `cron`.
3. **Storage persistente externo (S3 / Cloudflare R2 / Cloudinary):**
   - Migrar avatares, archivos multimedia temporales, exports HTML Plan B e informes `.md` fuera del filesystem efímero de Render (o almacenar el contenido Markdown del informe directamente en una tabla `MarcaInforme` en PostgreSQL).
   - Implementar limpieza automática de archivos temporales después de transcribir.
4. **Ciclo SaaS completo:**
   - Implementar reseteo mensual automático (o *lazy reset* por `periodo_consumo = "YYYY-MM"` en `UserPlan`, sin depender de cron externo).
   - Implementar flujo real de recuperación de contraseña usando `PasswordResetToken` con expiración (ej. 1 hora) y agregar expiración a `EmailVerificationToken`.
   - Evaluar reemplazar o rediseñar la verificación de WhatsApp (o integrarla vía webhook de WhatsApp Cloud API / Twilio si es requisito real de negocio).

---

## Fase 3 — Calidad, Contratos con Pydantic, Observabilidad y Escalabilidad (Continuo)

**Objetivo:** profesionalizar la operación y facilitar el crecimiento del equipo.

1. **Adoptar Pydantic v2 donde más valor aporta:**
   - **Validación de respuestas del LLM (`groq_llm.py`):** reemplazar las ~100 líneas de validación manual de dicts en `_analizar_semantica_lote()` y `analizar_sentimientos()` por esquemas `BaseModel` de Pydantic (e idealmente `response_format` estructurado).
   - **Validación de requests/responses de la API (`/api/*`)** y **configuración tipada (`pydantic-settings`)** para fallar rápido si faltan variables de entorno al arrancar.
2. **Arreglar `TokenMonitor` y observabilidad:**
   - Usar `client.chat.completions.with_raw_response.create(...)` para leer headers reales `x-ratelimit-*` de Groq.
   - Reemplazar todos los `print(...)` por `logging` estructurado (JSON en producción) y eliminar el volcado de prompts/respuestas completas a stdout.
   - Centralizar auditoría usando `app/utils/logs.py` (`registrar_log`) en lugar de instanciar `ActivityLog` repetidamente.
   - Agregar endpoint `GET /health` para healthchecks de Render.
3. **Desacoplar vertical de "Monitoreo de Marca" del sesgo político:**
   - Parametrizar el tipo de perfil monitoreado (`marca_comercial`, `candidato_politico`, `figura_publica`) para elegir dinámicamente los sufijos de búsqueda web (`web_search.py`) y el prompt del informe (`informe_inicial_prompt.txt`).
4. **Integración Continua (GitHub Actions):**
   - Pipeline automático en cada PR/push: `ruff check`, `pytest` (unitarios sin Groq) y verificación de seguridad (`pip-audit` / `bandit`).
5. **Pagos recurrentes:**
   - Integrar suscripciones de Mercado Pago (`preapproval`) para automatizar upgrades a Plata/Oro y manejo de renovaciones/cancelaciones vía webhook.
