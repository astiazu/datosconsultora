# 04. Auditoría de Seguridad, Bugs y Deuda Técnica

Hallazgos verificados directamente sobre el código fuente, clasificados por severidad.

---

## 1. Vulnerabilidades de Seguridad

### [CRÍTICA] S-01 — Ejecución Remota de Código (RCE) vía `pickle` en sesiones de Instagram
- **Dónde:** `app/routes/plata.py` (líneas 99-135) y `app/services/scraper/proveedores/instagram_instaloader.py` (líneas 52-75).
- **Detalle:** La ruta `POST /plata/extraccion/sesion` acepta un archivo subido por el usuario y solo valida que sea base64 sintácticamente válido (`base64.b64decode(contenido, validate=True)`). Luego `scraper_worker.py` decodifica esos bytes a un archivo `.pkl` temporal y ejecuta `loader.load_session_from_file("", tmp.name)`. Internamente, Instaloader usa `pickle.load()`, lo que ejecuta código Python arbitrario embebido en el payload.
- **Impacto:** Cualquier usuario autenticado con Plan Plata+ puede ejecutar comandos arbitrarios en el servidor donde corre `scraper_worker.py` (acceso total a `DATABASE_URL`, `GROQ_API_KEY`, `MP_ACCESS_TOKEN`, etc.).
- **Mitigación:** Eliminar la carga de sesiones en formato `pickle`. Aceptar únicamente cookies en formato JSON estructurado (validando claves permitidas como `sessionid`, `csrftoken`, `ds_user_id`) y reconstruir la sesión manualmente en `loader.context._session.cookies.update(...)`.

### [CRÍTICA] S-02 — Credencial de sesión e informes reales de clientes committeados en Git
- **Dónde:**
  - `sesion_instagram.b64.txt` (raíz del repositorio, trackeado en Git).
  - `informes/informe_inicial_martin_porretti_2026-08-27.md` y `2026-08-28.md` (trackeados en Git).
- **Impacto:** Exposición de sesión activa/histórica de Instagram y filtración de informes estratégicos confidenciales de terceros en un repositorio potencialmente público o compartido.
- **Mitigación:** Revocar/rotar la sesión de Instagram inmediatamente, eliminar estos archivos del repo, agregar `informes/` y `*.b64.txt` a `.gitignore` y limpiar el historial de Git (`git filter-repo`).

### [ALTA] S-03 — Stored XSS en visualización de informes del Monitor
- **Dónde:** `app/routes/monitor.py` (líneas 313-316) y `app/templates/monitor_informe.html` (línea 91: `{{ contenido_html | safe }}`).
- **Detalle:** `markdown.markdown()` permite HTML embebido por defecto. El archivo `.md` contiene citas textuales extraídas de comentarios públicos en redes sociales y salida de LLM. Un comentario malicioso (o prompt injection) que incluya `<img src=x onerror=...>` o `<script>` se ejecutará en el navegador del usuario o administrador al abrir el informe.
- **Mitigación:** Sanitizar `contenido_html` con `nh3` o `bleach` antes de pasarlo al template con `| safe`.

### [ALTA] S-04 — Bypass de autorización por plan y cuota
- **Dónde:**
  - `app/routes/historial.py`: `mi_historial`, `ver_transcripcion`, `ver_analisis` **no tienen `@feature_required("historial")`** aunque los planes Free y Bronce tienen `incluye_historial=False`.
  - `app/routes/plata.py`: las 6 rutas `/plata/`, `/plata/motor-semantico`, `/plata/nueva-conversacion`, `/plata/mis-archivos`, `/plata/historial`, `/plata/estadisticas` **no tienen `@feature_required("motor_semantico")`**.
  - `app/routes/monitor.py` (`generar_informe`, líneas 202-283): **no valida `puede_analizar(current_user)` ni invoca `registrar_uso_analisis(current_user)`**. Un usuario Plata puede disparar infinitos informes (múltiples llamadas a `gpt-oss-20b` + `gpt-oss-120b` + 10 búsquedas web) sin consumir cuota.

### [MEDIA] S-05 — Verificación de WhatsApp trivialmente evadible
- **Dónde:** `app/routes/verificacion.py` (líneas 71-89).
- **Detalle:** La página `verificar_whatsapp.html` muestra el código de 6 dígitos al propio usuario (`codigo=wv.codigo`) y `/reenviar-codigo-whatsapp` lo imprime en un flash (`Nuevo código generado: {codigo}`). El usuario solo tiene que copiar el número que ve en pantalla y enviarlo al formulario sin haber enviado jamás un WhatsApp.

### [MEDIA] S-06 — Autenticación sin rate-limiting, sin expiración de tokens y riesgos en OAuth
- **Dónde:** `app/routes/auth.py`, `app/routes/verificacion.py`, `app/models.py`.
- **Detalle:**
  - No existe rate limiting (`Flask-Limiter`) en `/login`, `/registro`, `/api/analisis` ni `/verificar-whatsapp` (expuesto a fuerza bruta y abuso de cuota Groq).
  - `EmailVerificationToken` nunca expira (no valida ventana de tiempo desde `creado`).
  - `PasswordResetToken` existe en BD pero no hay flujo de recuperación de contraseña.
  - En `google_callback` (`auth.py` líneas 191-204): si existía una cuenta previa con el mismo email no verificado, vincula `google_id` sin marcar `email_verificado = True` ni invalidar un password previo potencialmente establecido por un atacante (pre-account takeover).
  - Sesiones de terceros (`SesionJurisdiccion`, `SesionPlataforma`) guardadas sin cifrar en BD.
  - `admin.py` y `auth.py` imprimen errores crudos (`str(e)`) en mensajes `flash()` al usuario (exposición de detalles internos en producción).

---

## 2. Bugs Funcionales Confirmados

### [ALTA] B-01 — `POST /api/analisis` crashea (`KeyError: 'post_id'`) para usuarios Plan Plata+
- **Dónde:** `app/routes/api.py` (líneas 65-70) → `app/services/analysis_service.py` (líneas 91-124) → `app/mic/adapters/facebook/facebook_adapter.py` (líneas 16-42).
- **Causa:** `api.py` arma `datos_crudos = {"comments": [{"text": c} ...]}` sin `post_id`, `user_id`, `user_name`, `comment_id`, ni `date`. Para usuarios `free`/`bronce` funciona porque `_extraer_comentarios()` solo lee `c["text"]`, pero para `plata`+ entra al MIC y `FacebookAdapter.convert()` lanza `KeyError: 'post_id'`.

### [ALTA] B-02 — Borrado de usuarios en `/admin` falla en PostgreSQL
- **Dónde:** `app/routes/admin.py` (`admin_usuario_delete`, líneas 119-194).
- **Causa:** Omite eliminar `ConversationRecord`, `SesionPlataforma`, `ExtraccionJob`, `MarcaMonitoreada` y `MarcaSnapshot` antes de `db.session.delete(user)`. En PostgreSQL fallará por violación de clave foránea.

### [ALTA] B-03 — Bloqueo de Gunicorn por operaciones pesadas síncronas dentro de Flask
- **Dónde:**
  - `app/routes/servicios.py` (LÓGICA 1: Playwright + transcripción de video con `pydub`).
  - `app/routes/monitor.py` (`correr_monitor`: Playwright + `MicAdapter` con `time.sleep(20)` por lote; `generar_informe`: 10 búsquedas `ddgs` + Playwright + chunks con `time.sleep(6)` + `time.sleep(62)`).
- **Impacto:** Bloquea el worker de Gunicorn durante 1 a 5+ minutos por request, provocando timeouts (502/504 en Render) y dejando el sitio inaccesible para otros usuarios si hay pocos workers.

### [ALTA] B-04 — Bug en manejo de lotes fallidos de `GroqLLMClient.analizar_sentimientos`
- **Dónde:** `app/services/analysis/groq_llm.py` (líneas 211-235).
- **Causa:** Cuando falla un lote de 15 comentarios:
  1. Agrega `len(lote)` dicts individuales a `resultados_lotes`, lo que hace que `len(resultados_lotes) >= idx_lote` sea siempre `True` para los lotes siguientes (si otro lote falla después, ya no se detecta).
  2. Rellena `analisis_individual` con el esquema semántico (`sentiment`, `tone`, `irony`, `message_id`) en vez del esquema de sentimientos (`numero`, `sentimiento`, `confianza`, `resumen_corto`) que espera el template.

### [MEDIA] B-05 — Método `Conversation.get_participant` mal indentado
- **Dónde:** `app/mic/domain/entities/conversation.py` (líneas 53-57).
- **Causa:** Está definido a nivel de módulo en lugar de como método de `Conversation`. Llamar `conversation.get_participant(...)` lanza `AttributeError`.

### [MEDIA] B-06 — Fallback de extracción muerto en `ScraperService`
- **Dónde:** `app/services/scraper_service.py` (líneas 596-607).
- **Causa:** El bloque `# Fallback genérico` recorre `<p>` y `<span>` y descarta ruido, pero nunca agrega los candidatos válidos a la lista `comentarios`.

### [MEDIA] B-07 — Transcripción sin chunking para archivos > 25 MB y uso de `pydub` sin FFmpeg
- **Dónde:** `app/routes/servicios.py` (líneas 56-57 y 149).
- **Causa:** `MAX_CONTENT_LENGTH` permite subir hasta 200 MB, pero `servicio_transcripcion()` envía el archivo directo a Groq Whisper (límite real ~25 MB) sin dividirlo. Por otro lado, LÓGICA 1 sí llama a `prepare_for_transcription()` (`pydub`), que depende de FFmpeg — ausente en Render plan gratuito.

### [MEDIA] B-08 — `TokenMonitor` no lee headers reales del SDK de Groq
- **Dónde:** `app/services/analysis/token_monitor.py` (líneas 147-153) y `groq_llm.py` (línea 158).
- **Causa:** `self.client.chat.completions.create(...)` devuelve un objeto `ChatCompletion` de Pydantic, que no expone `.headers` ni `.http_response` (para eso hay que usar `.with_raw_response.create(...)`). En la práctica `TokenMonitor` casi siempre recibe `{}` y nunca actualiza `limit_tokens` / `remaining_tokens`. Además, al ser singleton en memoria, no se comparte entre múltiples workers de Gunicorn.

### [MEDIA] B-09 — Sobrescritura multiusuario de informes en disco
- **Dónde:** `app/routes/monitor.py` (`generar_informe`, línea 265) y `app/services/agentes/monitor/informe_service.py` (línea 104).
- **Causa:** `InformeService.generar()` usa `carpeta_informes="informes"` por defecto en vez de `_base_user() / "informes"`. Dos usuarios que generen un informe para la misma marca el mismo día sobrescriben el mismo archivo.

### [MEDIA] B-10 — `servicio_analisis_sentimientos` degrada a usuarios Plata/Oro en pegado manual
- **Dónde:** `app/routes/servicios.py` (línea 317).
- **Causa:** En LÓGICA 3 (comentarios pegados sin URL), `user_plan_name = "bronce"` está hardcodeado incluso si el usuario tiene Plan Plata/Oro/Lifetime.

### [MEDIA] B-11 — `init_db` no siembra los planes por defecto y se ejecuta dos veces en `run.py`
- **Dónde:** `app/__init__.py` (líneas 217-255) y `run.py` (líneas 5-6).
- **Causa:** `init_db()` no llama a `inicializar_planes_por_defecto()`. Además, `app/__init__.py` crea la app e inicializa la BD al importarse el módulo, por lo que `run.py` ejecuta todo dos veces y los tests sufren acoplamiento al estado global.

### [BAJA] B-12 — Suite de tests mal configurada y duplicada
- **Dónde:** `pytest.ini` y `app/tests/test_flask_analysis.py`.
- **Causa:**
  - `pytest.ini` configura `testpaths = tests` en lugar de `app/tests`, dejando 15 archivos de test invisibles por defecto.
  - `app/tests/test_flask_analysis.py` tiene todo el archivo pegado dos veces (líneas 1-109 y 109-217), con sintaxis pegada en línea 109 (`...lower()# app/tests/...`).

---

## 3. Deuda Técnica e Higiene del Repositorio

| Categoría | Hallazgo concreto |
|---|---|
| **Archivos basura / dumps versionados** | `app.zip` (983 KB), `codigos_py_carpeta_app.txt` (282 KB), `codigos_html.txt` (222 KB), `codigos_py_carpeta_app_routes.txt` (83 KB), `codigos_monitor.txt` (37 KB), `codigos_py_carpeta_app_utils.txt`, `codigos_css.txt`, `codigos_py.txt`, `app/templates/codigos_html.txt`, `app/mic/providers/codigos.txt`, `app/templates/analisis_sentimientos.old`, `diagnosticar_facebook.py`. |
| **Carpeta `test_mios/`** | 12 scripts manuales ad-hoc (migraciones viejas, diagnósticos, login manual de Instagram) mezclados en el repo sin documentación ni tests reales. |
| **Archivos vacíos / typos** | `app/services/plata/conversation_service.py` (vacío), `app/mic/domain/value_objects/analysis_context.py` (vacío), `app/mic/builders/init.py` (falta `__` alrededor de `init`), `app/utils/decorators.py` (comentario `# decoratosrs.py`). |
| **Dependencias desalineadas** | Falta `instaloader` en `requirements.txt`. Sobran en producción `pytest`, `pytest-cov`, `openai`, `openai-whisper` (arrastra PyTorch y gigas innecesarios si se usa Groq Whisper). |
| **Versiones de Python contradictorias** | `.python-version` indica `3.12.11`, `runtime.txt` indica `python-3.11.9`. |
| **Duplicación de código** | `ActivityLog(...)` se instancia manualmente en `auth.py` y `admin.py` ignorando el helper `app/utils/logs.py` (`registrar_log`). `UI_REGEX` en `scraper_service.py` tiene 8 patrones duplicados. |
| **Logging inconsistente** | Mezcla masiva de `print(...)` (incluyendo volcado de respuestas completas del LLM en `groq_llm.py:162-164`) con `logging.getLogger()` y `current_app.logger`. |
| **Hardcoding de negocio** | `"villa dolores"` y `"provincia de córdoba"` en `scraper_service.py`; prompts de monitoreo atados a análisis político ("mochila familiar", "coimas") y referencias a clientes específicos en comentarios. |
| **Funcionalidades incompletas** | Reset de contraseña (`PasswordResetToken`), suscripciones recurrentes en Mercado Pago (`/planes/elegir/<plan>`), reseteo mensual automático de consumo, `Assistant` (sin rutas), y vistas `/plata/*` casi vacías (placeholders de 200-1300 bytes). |
| **Sin CI/CD ni linters** | No hay GitHub Actions, ni `ruff`/`black`/`mypy`, ni `render.yaml` / `Dockerfile` para reproducibilidad. |
