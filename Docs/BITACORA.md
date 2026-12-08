# Bitácora Técnica — DatosConsultora

Registro cronológico y trazable de cada cambio realizado sobre la rama `dev-emi`.

## Regla de Registro (Convención Obligatoria)

> Ver también [CONVENCIONES.md](./CONVENCIONES.md) para las reglas de **Google Style Docstrings**, docstrings de scripts, **SQLAlchemy 2.0** (incluyendo el formato detallado de tablas con `Attributes:` alineados y `mapped_column` multilínea comentado) y **Pydantic v2**.

Cada cambio que realicemos en el proyecto **debe quedar documentado en esta bitácora** con los siguientes campos:

- **Fecha y Rama:** cuándo y en qué rama se aplicó.
- **Commit:** hash corto y completo del commit asociado (`git show <hash>`). *(Nota técnica: como el hash de Git se calcula sobre el contenido del commit, cada cambio se commitea primero y su hash real se registra inmediatamente en la bitácora.)*
- **Qué cambió:** resumen concreto del cambio.
- **Por qué:** motivación, problema detectado o riesgo que resuelve.
- **Cómo:** enfoque técnico o solución aplicada.
- **Dónde:** lista exacta de archivos creados, modificados o eliminados.

---

## Tabla Resumen de Commits

| # | Fecha | Commit | Tipo | Resumen |
|---|---|---|---|---|
| 001 | 2026-12-08 | `b575c5d` | `docs` | Auditoría inicial completa y creación de `Docs/` desde base `51441ba`. |
| 002 | 2026-12-08 | `35fd3dd` | `infra` | Infraestructura Docker + `uv`, PostgreSQL 16, Redis 7, Celery, `pytest`, `PyJWT` y `pydantic`. |
| 003 | 2026-12-08 | `aceb7f1` | `feat` | Flask + SQLAlchemy 2.0 (22 modelos documentados), Pydantic v2 (`config` + `schemas`) y `CONVENCIONES.md`. |

---

## Entrada #001 — Auditoría Inicial Completa y Creación de `Docs/`

- **Fecha:** 2026-12-08
- **Rama:** `dev-emi` (creada desde `main` en commit base `51441ba`)
- **Commit:** `b575c5d` (`b575c5d23a51e735125b6053310d3cc9078732af`)

### Qué cambió
Se realizó un relevamiento integral del repositorio y se creó la carpeta `Docs/` con 7 documentos técnicos que describen la arquitectura real, los modelos de base de datos, el motor MIC, los conectores de redes sociales, los agentes, la auditoría de seguridad/bugs y un plan de mejoras en 4 fases.

### Por qué
El repositorio contaba únicamente con un `README.md` mínimo y un `handoff.txt` desactualizado (julio 2026) que no reflejaba la evolución real del sistema (MIC, Plan Plata, worker de Instaloader, Agente Judicial, Agente de Monitoreo de Marca, Google OAuth, modelos `gpt-oss` en Groq). Era necesario tener una línea base verificada y trazable antes de intervenir el código para corregirlo y mejorarlo.

### Cómo
Se inspeccionaron directamente las rutas (`app/routes/`), modelos (`app/models.py`), núcleo (`app/__init__.py`), motor MIC (`app/mic/`), servicios (`app/services/`), workers (`worker/`), templates, scripts auxiliares y configuración de deploy/tests. A partir de la evidencia del código se redactó documentación modular con diagramas Mermaid y hallazgos priorizados por severidad.

### Dónde
Archivos creados:
- `Docs/README.md` — Índice general, resumen ejecutivo y semáforo de estado.
- `Docs/BITACORA.md` — Esta bitácora técnica con reglas de trazabilidad por commit.
- `Docs/01_ARQUITECTURA_Y_STACK.md` — Stack real (aclarando que no usa Pydantic directo sino `@dataclass`), arquitectura, 14 Blueprints, workers y variables de entorno.
- `Docs/02_BASE_DE_DATOS_Y_MODELOS.md` — Los 22 modelos SQLAlchemy, diagrama ER, migraciones ad-hoc y problemas de integridad/persistencia.
- `Docs/03_MOTOR_MIC_Y_CONECTORES.md` — Análisis del MIC, los 4 mecanismos de extracción de redes sociales, Agente de Monitoreo de Marca y Agente Judicial.
- `Docs/04_SEGURIDAD_BUGS_Y_DEUDA_TECNICA.md` — Auditoría priorizada: vulnerabilidades (RCE por `pickle`, secretos/informes en Git, Stored XSS, bypass de plan/cuota), 12 bugs confirmados y deuda técnica.
- `Docs/05_PLAN_DE_MEJORAS.md` — Hoja de ruta ejecutable en 4 fases (Fase 0 a Fase 3).

### Resumen de hallazgos críticos detectados (para próximas entradas)
- **Seguridad (Fase 0):**
  - `S-01`: RCE vía deserialización `pickle` en sesiones de Instagram (`app/routes/plata.py` + `app/services/scraper/proveedores/instagram_instaloader.py`).
  - `S-02`: `sesion_instagram.b64.txt` e `informes/informe_inicial_martin_porretti_*.md` versionados en Git.
  - `S-03`: Stored XSS en `app/templates/monitor_informe.html` (`{{ contenido_html | safe }}` sin sanitizar).
  - `S-04`: Falta `@feature_required` en `/dashboard/historial` y `/plata/*`; `generar_informe` no descuenta cuota.
- **Bugs y arquitectura (Fases 1 y 2):**
  - `B-01`: `POST /api/analisis` lanza `KeyError: 'post_id'` para Plan Plata+.
  - `B-02`: `admin_usuario_delete` omite borrar 5 tablas nuevas (falla por FK en PostgreSQL).
  - `B-03`: Playwright y `time.sleep(20)` / `time.sleep(62)` corren síncronamente dentro de Flask/Gunicorn.
  - `B-04`: Manejo de lotes fallidos roto en `GroqLLMClient.analizar_sentimientos`.
  - `B-05` a `B-12`: `Conversation.get_participant` mal indentado, fallback muerto en `ScraperService`, `pytest.ini` mal apuntado, `test_flask_analysis.py` duplicado, `init_db` duplicado y sin seeding de planes, `TokenMonitor` sin headers reales, filesystem efímero en Render y sin Alembic.

---

## Entrada #002 — Infraestructura Docker + `uv`, PostgreSQL, Redis, Celery, `pytest`, `PyJWT` y `pydantic`

- **Fecha:** 2026-12-08
- **Rama:** `dev-emi`
- **Commit:** `35fd3dd` (`35fd3ddd168b8471a5f9e88aaf56bf5eb8f23a9a`)

### Qué cambió
Se creó la infraestructura completa de contenedores y gestión de dependencias con `uv` sin modificar ningún archivo de aplicación proveniente de `main`. Incluye PostgreSQL 16, Redis 7, Celery (`worker` + `beat`), servicio de tests con `pytest`, y las librerías `PyJWT` y `pydantic` (`pydantic-settings`) listas para las próximas fases.

### Por qué
- Reproducir un entorno idéntico a producción (PostgreSQL + Redis + Python 3.12 + FFmpeg + Playwright) de forma aislada y rápida.
- Preparar la base asíncrona (**Celery + Redis**) necesaria para sacar de Flask/Gunicorn las tareas pesadas (Playwright, `MonitorAgent`, `InformeService`, extracciones).
- Acelerar builds e instalaciones con **`uv`** y lockfile determinístico (`uv.lock`), evitando descargar PyTorch (~2 GB) al mover `openai-whisper` a un extra opcional.
- Incorporar **`PyJWT`** (ausente en `main`) y **`pydantic` / `pydantic-settings`** (hasta ahora solo dependencia transitiva) para estandarizar autenticación JWT y validación tipada de datos/LLM en las siguientes fases.
- Habilitar la ejecución inmediata de **`pytest`** dentro de Docker sin tocar `pytest.ini` ni el código de `main`.

### Cómo
- Se definió `pyproject.toml` con Python `3.12`, dependencias compatibles con `main` + `celery[redis]`, `redis`, `PyJWT`, `pydantic`, `pydantic-settings`, `instaloader` y grupo `dev` (`pytest`, `pytest-cov`), generando `uv.lock` (116 paquetes resueltos).
- Se escribió `Dockerfile` multi-stage (`base`, `web`, `worker`) copiando `uv` desde `ghcr.io/astral-sh/uv:latest` e instalando el entorno virtual en `/opt/venv` (fuera de `/app` para no colisionar con el volumen bind-mount en desarrollo). El target `worker` preinstala Chromium vía `playwright install --with-deps chromium`.
- Se creó `worker/celery_app.py` con serialización estrictamente `json` (sin `pickle`), `FlaskContextTask` con carga diferida y tarea `ping` para verificar conectividad Redis ↔ Celery.
- Se creó `docker-compose.yml` con `postgres:16-alpine`, `redis:7-alpine` (puerto host `6380:6379` por defecto para evitar colisión con Redis local en `6379`), `web`, `celery_worker`, `celery_beat` y perfil `test`.
- **Verificación ejecutada en Docker:**
  - `docker compose config --quiet` → OK.
  - `docker compose build web` → OK (78 paquetes instalados con `uv` en 27.8 s).
  - Imports dentro del contenedor → `IMPORTS_OK` (`pydantic 2.14.4`, `PyJWT 2.15.1`, `celery 5.7.0`, `redis`, `psycopg`, `pytest`, `instaloader`, `worker.celery_app`).
  - Conectividad Redis → `REDIS_PING: True`.
  - Suite `pytest` en Docker contra PostgreSQL y Redis → **20 passed in 8.90s**.

### Dónde
Archivos creados:
- `pyproject.toml` — Definición del proyecto y dependencias para `uv`.
- `uv.lock` — Lockfile determinístico de dependencias.
- `Dockerfile` — Imagen multi-stage (`base`, `web`, `worker`) con `uv` y Python 3.12.
- `docker-compose.yml` — Stack local: `postgres`, `redis`, `web`, `celery_worker`, `celery_beat` y perfil `test`.
- `.dockerignore` — Exclusiones para mantener liviano y limpio el contexto de build.
- `.env.example` — Plantilla completa de variables de entorno (incluyendo PostgreSQL, Redis, Celery y JWT).
- `worker/__init__.py` — Inicialización de paquete para `worker`.
- `worker/celery_app.py` — Configuración de Celery + Redis con `FlaskContextTask` y tarea `ping`.
- `Docs/06_INFRAESTRUCTURA_DOCKER.md` — Guía técnica y comandos de uso diario de la infraestructura.

Archivos modificados:
- `Docs/README.md` — Agregado enlace a `06_INFRAESTRUCTURA_DOCKER.md` en el índice.

---

## Entrada #003 — Flask + SQLAlchemy 2.0 (22 modelos), Pydantic v2 y Convenciones Google Docstrings

- **Fecha:** 2026-12-08
- **Rama:** `dev-emi`
- **Commit:** `aceb7f1` (`aceb7f1b94a8b075a4245eeb50a126db586b110b`)

### Qué cambió
Se estableció la regla de documentación en estilo **Google Style Docstrings + docstring de script/módulo** (`Docs/CONVENCIONES.md`), se mantuvo **Flask** como framework principal (respetando la base del repositorio original), se modernizó el núcleo de configuración y extensiones con **Pydantic Settings** (`app/config.py`) y **SQLAlchemy 2.0 síncrono** (`app/extensions.py`, `app/__init__.py`), se migraron y documentaron las **22 tablas** de `app/models.py` al estándar SQLAlchemy 2.0 con `Attributes:` alineados y `mapped_column(...)` multilínea comentado, y se creó la capa inicial de esquemas **Pydantic v2** en `app/schemas/`.

### Por qué
- Alinear el repositorio con SQLAlchemy 2.0 idiomático (el proyecto ya instalaba SQLAlchemy 2.x vía `Flask-SQLAlchemy`, pero el código seguía en sintaxis legacy 1.x generando `LegacyAPIWarning` y careciendo de tipado, `back_populates`, cascadas e índices en FKs).
- Centralizar y validar la configuración con `pydantic-settings` (Flask, PostgreSQL/SQLite, Redis, Celery, PyJWT) en lugar de leer `os.environ` de forma dispersa.
- Preparar contratos tipados con Pydantic v2 (`app/schemas/`) para autenticación/JWT, análisis semántico y monitoreo de marcas.
- Dejar documentado cada archivo y cada columna ORM con un formato legible, consistente y autodocumentado para el equipo.

### Cómo
- Se creó `Docs/CONVENCIONES.md` detallando Google Style Docstrings, docstring de módulo y el estándar exacto para tablas SQLAlchemy 2.0.
- Se creó `app/config.py` con `Settings(BaseSettings)` y `normalize_database_url()` para PostgreSQL (`psycopg` v3) y SQLite.
- Se creó `app/extensions.py` con `Base(DeclarativeBase)` y `db = SQLAlchemy(model_class=Base)`, desacoplando extensiones de `app/__init__.py`.
- Se actualizó `app/__init__.py` para usar `Settings`, `db.session.get(...)` y `db.session.scalars(select(...))`, manteniendo `app = create_app()` y `init_db(app)` por compatibilidad con `Procfile` y workers.
- Se migraron los 22 modelos de `app/models.py` a `Mapped` / `DynamicMapped` (preservando `lazy="dynamic"` en `roles`, `snapshots`, `estados`, etc. para compatibilidad 100% con templates Jinja2 y rutas existentes), `mapped_column(...)` multilínea comentado, `back_populates`, `cascade="all, delete-orphan"`, índices y consultas internas con `select()`/`func.count()`.
- Se crearon los esquemas Pydantic v2 en `app/schemas/` (`auth.py`, `analysis.py`, `monitor.py`) con `from_attributes=True`, validadores y soporte para `JWTPayloadSchema` con `PyJWT`.
- **Verificación ejecutada en Docker:**
  - `pytest` en contenedor contra PostgreSQL 16 y Redis 7 (`app/tests/test_sqlalchemy2_pydantic.py` + 20 tests de regresión existentes) → **24 passed in 8.62s**.

### Dónde
Archivos creados:
- `Docs/CONVENCIONES.md` — Reglas de Google Style Docstrings, docstrings de scripts, SQLAlchemy 2.0 y Pydantic v2.
- `app/config.py` — Configuración validada con `pydantic-settings`.
- `app/extensions.py` — `Base(DeclarativeBase)` y extensiones compartidas de Flask.
- `app/schemas/__init__.py` — Exportación central de esquemas Pydantic v2.
- `app/schemas/auth.py` — `UserRegisterSchema`, `UserLoginSchema`, `UserReadSchema` y `JWTPayloadSchema`.
- `app/schemas/analysis.py` — `AnalysisRequestSchema`, `SemanticItemSchema` y `SemanticBatchSchema`.
- `app/schemas/monitor.py` — `MarcaCreateSchema` y `MarcaSnapshotSchema`.
- `app/tests/test_sqlalchemy2_pydantic.py` — Suite unitaria de configuración, modelos SQLAlchemy 2.0 (relaciones dinámicas y cascada), esquemas Pydantic v2 y roundtrip PyJWT.

Archivos modificados:
- `app/__init__.py` — Integración con `app.config.Settings`, `app.extensions` y consultas SQLAlchemy 2.0.
- `app/models.py` — Migración completa de los 22 modelos a SQLAlchemy 2.0 con docstrings Google Style (`Attributes:` alineados) y `mapped_column` multilínea comentado.
- `Docs/README.md` — Agregado enlace a `CONVENCIONES.md`.

---

## Plantilla para Futuras Entradas

```markdown
## Entrada #XXX — [Título breve]

- **Fecha:** YYYY-MM-DD
- **Rama:** `dev-emi`
- **Commit:** `<hash-corto>` (`<hash-completo>`)

### Qué cambió
...

### Por qué
...

### Cómo
...

### Dónde
- `ruta/del/archivo.py` — descripción breve del cambio.
```
