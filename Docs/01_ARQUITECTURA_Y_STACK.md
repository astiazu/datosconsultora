# 01. Arquitectura y Stack Tecnológico

## 1. Stack Tecnológico Real

Relevamiento obtenido directamente desde `requirements.txt`, `Procfile`, `runtime.txt`, `.python-version` y las importaciones reales del código:

| Capa | Tecnología | Versión / Detalle | Observación |
|---|---|---|---|
| **Framework Web** | Flask | `3.0.0` | Server-side rendering con Jinja2 + endpoints JSON puntuales |
| **WSGI Producción** | Gunicorn | `21.2.0` | `web: gunicorn app:app --timeout 300` (`Procfile`) |
| **ORM / BD** | Flask-SQLAlchemy + `psycopg[binary]` | `3.1.1` / `>=3.1.0` | Dual: PostgreSQL en Render (`DATABASE_URL`), SQLite en local |
| **Autenticación** | Flask-Login + Authlib | `0.6.3` / `>=1.3.0` | Email/password + Google OAuth 2.0 (opcional/defensivo) |
| **Seguridad Forms** | Flask-WTF (`CSRFProtect`) | `1.2.2` | CSRF global excepto `webhook_bp` |
| **Email** | Flask-Mail | `0.10.0` | Gmail SMTP (TLS puerto 587) |
| **LLM & Audio IA** | `groq` SDK | `>=0.13.0` | Whisper `whisper-large-v3` + `openai/gpt-oss-20b` / `120b` |
| **Scraping / Browser** | Playwright + BeautifulSoup4 + lxml | `4.12.2` / `>=5.1` | Extracción web y agente judicial |
| **Scraping IG Async** | `instaloader` | **Falta en `requirements.txt`** | Usado por `app/services/scraper/proveedores/instagram_instaloader.py` |
| **Búsqueda Web** | `ddgs` (DuckDuckGo) | `>=7.0.0` | Paneo web del Agente de Monitoreo de Marca |
| **Pagos** | Mercado Pago SDK | `2.2.3` | Preferencias Checkout Pro + Webhook HMAC-SHA256 manual |
| **Frontend** | Bootstrap 5 + Bootstrap Icons + Chart.js | CDN | Templates Jinja2 en `app/templates/` |
| **Markdown** | `markdown` | `>=3.5` | Render de informes en `/dashboard/monitor/<id>/ver-informe` |
| **Audio Utils** | `pydub` (+ `openai-whisper`, `openai`) | Sin pinear | `pydub` requiere FFmpeg; `openai-whisper` y `openai` están casi sin uso |
| **Testing** | `pytest` + `pytest-cov` | `>=8.2.0` / `>=6.0.0` | Mezclados en el `requirements.txt` de producción |
| **Python Runtime** | **Inconsistente** | `.python-version`: `3.12.11` vs `runtime.txt`: `python-3.11.9` | Unificar versión objetivo |

### ¿Usa Pydantic?

- **No directamente.** Una búsqueda exhaustiva en todo el código (`*.py`) confirma cero importaciones de `pydantic` o `BaseModel`.
- El proyecto modela entidades y objetos de configuración con **`@dataclass`** estándar (`app/mic/domain/entities/`, `app/mic/models/`, `app/mic/providers/model_config.py`, `app/services/agentes/monitor/`).
- Es probable que Pydantic aparezca instalado en entornos virtuales únicamente porque `groq` y `openai` lo traen como dependencia transitiva.

---

## 2. Diagrama de Arquitectura General

```mermaid
flowchart TB
    User["Usuario / Navegador"] --> Flask["Flask App (Gunicorn)\n14 Blueprints"]
    MP["Mercado Pago"] -->|POST Webhook HMAC| Webhook["webhook_bp"]
    Google["Google OAuth 2.0"] <--> Auth["auth_bp"]

    subgraph WebApp ["Aplicación Web (app/)"]
        Flask --> Routes["Routes / Blueprints"]
        Webhook --> Services
        Auth --> Services
        Routes --> Services["Capa de Servicios (app/services/)"]
        Services --> MIC["Motor MIC (app/mic/)\nAdapters -> Pipeline -> Analyzers -> Providers"]
        Services --> Monitor["Agente Monitoreo Marca\n(MetaScraper + DDGS + InformeService)"]
        Services --> ScraperSync["ScraperService (Playwright)\n⚠️ Corre síncrono en request"]
    end

    subgraph Workers ["Procesos Background (worker/)"]
        SW["scraper_worker.py\n(Instaloader + Checkpoints)"]
        MW["monitor_worker.py\n(Playwright MEV-SCBA + Mail)"]
    end

    subgraph External ["Servicios Externos"]
        Groq["Groq API\n(Whisper + GPT-OSS 20B/120B)"]
        Social["Facebook / Instagram / X"]
        DDG["DuckDuckGo (ddgs)"]
        SMTP["Gmail SMTP"]
        MEV["MEV-SCBA (Judicial)"]
    end

    subgraph Storage ["Persistencia"]
        DB[("PostgreSQL (Render)\no SQLite (Local)")]
        FS["Filesystem local (instance/uploads, informes/)\n⚠️ Efímero en Render"]
    end

    MIC --> Groq
    Services --> Groq
    Monitor --> DDG
    ScraperSync --> Social
    SW --> Social
    MW --> MEV
    MW --> SMTP
    Services --> SMTP
    Services --> DB
    Services --> FS
    SW --> DB
    MW --> DB
```

---

## 3. Estructura de Directorios

```text
datosconsultora/
├── app/
│   ├── __init__.py          # Factory create_app(), Config, init_db(), migración donation
│   ├── models.py            # 21 modelos SQLAlchemy (todo en un único archivo de 440 líneas)
│   ├── routes/              # 14 Blueprints HTTP
│   ├── services/            # Lógica de negocio: análisis, transcripción, planes, pagos, scraping, agentes
│   │   ├── agentes/         # Agente judicial (proveedores/mev_scba) + monitor de marca (monitor/)
│   │   ├── analysis/        # GroqLLMClient, text_cleaner, TokenMonitor
│   │   ├── plata/           # ConversationRepository, SemanticService, serialization
│   │   ├── scraper/         # Proveedor instaloader para Instagram
│   │   └── transcription/   # Backends Groq, OpenAI, Local + audio_utils
│   ├── mic/                 # Motor de Interpretación Conversacional (desacoplado de Flask/DB)
│   │   ├── adapters/        # Facebook, Instagram, X + AdapterFactory
│   │   ├── analyzers/       # SemanticAnalyzer + GroqSemanticAnalyzer
│   │   ├── builders/        # ConversationBuilder + BuilderResult
│   │   ├── domain/          # Entidades, enums y value objects (dataclasses)
│   │   ├── interfaces/      # Contratos abstractos (analyzer, connector, memory)
│   │   ├── models/          # AnalysisResult, SemanticResult
│   │   ├── pipeline/        # Pipeline + steps (Clean, Validation, Semantic)
│   │   ├── prompts/         # 5 prompts en archivos .txt
│   │   └── providers/       # ProviderRegistry, GroqProvider, model_config
│   ├── templates/           # 29 templates HTML (+ subcarpeta plata/ con 9 templates)
│   ├── static/              # CSS, JS (monitor_informe.js) e imagen GIF
│   ├── utils/               # decorators, logs, verificacion, datetime_utils
│   └── tests/               # 15 archivos de test (no cubiertos por pytest.ini)
├── worker/
│   ├── monitor_worker.py    # Cron worker judicial (Playwright MEV-SCBA)
│   └── scraper_worker.py    # Worker de cola para ExtraccionJob (Instaloader)
├── informes/                # ⚠️ Informes reales generados en .md (versionados en git)
├── test_mios/               # Scripts manuales de diagnóstico y migración puntual
├── run.py                   # Entrypoint local
├── Procfile                 # Entrypoint Render: gunicorn app:app --timeout 300
└── [archivos residuales]    # app.zip, codigos_*.txt, sesion_instagram.b64.txt, handoff.txt
```

---

## 4. Mapa de los 14 Blueprints

| Blueprint | Prefijo | Archivo | Responsabilidad principal |
|---|---|---|---|
| `public_bp` | `/` | `app/routes/public.py` | Landing, `/servicios`, `/nosotros`, `/contacto`. |
| `auth_bp` | `/` | `app/routes/auth.py` | Registro, login, logout, reenvío de verificación, Google OAuth (`/auth/google`). |
| `verificacion_bp` | `/` | `app/routes/verificacion.py` | Verificación de email por token y verificación manual de WhatsApp. |
| `dashboard_bp` | `/dashboard` | `app/routes/dashboard.py` | Dashboard del cliente, edición de perfil y subida/visualización de avatar. |
| `servicios_bp` | `/` | `app/routes/servicios.py` | `/servicios/transcripcion` y `/servicios/analisis-sentimientos` (4 flujos: URL, Plan B HTML, Bronce manual, Motor Semántico Plata). |
| `historial_bp` | `/` | `app/routes/historial.py` | `/dashboard/historial` y vistas de detalle de transcripciones y análisis. |
| `planes_bp` | `/` | `app/routes/planes.py` | `/planes`, `/planes/mi-plan` y `/planes/elegir/<nombre>` (placeholder). |
| `cafecito_bp` | `/` | `app/routes/cafecito.py` | Donación única ARS \$5.000 vía Mercado Pago + badge de 30 días. |
| `webhook_bp` | `/` | `app/routes/webhook.py` | `POST /webhook/mercadopago` (exento de CSRF, valida firma HMAC-SHA256). |
| `admin_bp` | `/admin` | `app/routes/admin.py` | Panel admin: usuarios, roles, reset password, borrado, config global, logs y planes. |
| `api_bp` | `/api` | `app/routes/api.py` | `POST /api/analisis` y `GET /api/tokens/status` (solo admin). |
| `plata_bp` | `/plata` | `app/routes/plata.py` | Vistas Plan Plata + cola de extracción de Instagram (`/plata/extraccion*`). |
| `agentes_bp` | `/dashboard/agentes` | `app/routes/agentes.py` | Gestión de expedientes judiciales y subida de `session.json` (MEV-SCBA). |
| `monitor_bp` | `/dashboard/monitor` | `app/routes/monitor.py` | ABM de marcas monitoreadas, subida de HTML Plan B, corrida del monitor y generación/lectura de informes. |

---

## 5. Ciclo de Arranque y Despliegue

### Arranque en producción (Render)
1. Gunicorn importa `app:app` (`app/__init__.py`).
2. Al importarse el módulo `app/__init__.py` (líneas 251-255), se ejecuta automáticamente:
   - `app = create_app()` (exige `SECRET_KEY` en entorno; configura pool PostgreSQL con `pool_pre_ping=True` y `pool_recycle=280`).
   - `init_db(app)` (corre `db.create_all()`, `_migrar_donation()`, crea `ContactSettings`, roles `admin`/`usuario` y el admin inicial exigiendo `ADMIN_PASSWORD`).
3. **Problema de diseño detectado:** este efecto secundario en tiempo de importación hace que cualquier import de `app` (tests, scripts, workers o `run.py`) cree una instancia completa de la aplicación y se conecte a la base de datos. En `run.py`, además, vuelve a invocar `create_app()` e `init_db(app)` por segunda vez.

### Workers separados
- `worker/monitor_worker.py`: diseñado para correr como Cron Job (`python -m worker.monitor_worker`).
- `worker/scraper_worker.py`: diseñado para correr en una pasada o en bucle (`python -m worker.scraper_worker --loop`).
- **Nota:** en `Procfile` solo figura el proceso `web`. No existe definición de `worker` ni `render.yaml` en el repositorio que documente cómo se despliegan los workers en producción.

---

## 6. Variables de Entorno Detectadas

| Variable | Obligatoria | Uso |
|---|---|---|
| `SECRET_KEY` | Sí (runtime error si falta) | Sesiones Flask y tokens CSRF |
| `ADMIN_PASSWORD` | Sí (si no existe el admin) | Password inicial de `admin@datosconsultora.ar` |
| `DATABASE_URL` | En prod (fallback SQLite) | URL PostgreSQL (normaliza `postgres://` → `postgresql+psycopg://`) |
| `GROQ_API_KEY` | Sí (para IA) | Whisper, LLM análisis, traducción e informes |
| `GROQ_MODEL` | Opcional | Sobrescribe selección de modelo por plan en `ProviderRegistry` |
| `MAIL_SERVER`, `MAIL_PORT`, `MAIL_USERNAME`, `MAIL_PASSWORD`, `MAIL_DEFAULT_SENDER` | Para emails | Verificación de cuentas y alertas del agente judicial |
| `MP_ACCESS_TOKEN`, `MP_WEBHOOK_SECRET` | Para pagos | Checkout Pro y validación HMAC del webhook de Mercado Pago |
| `GOOGLE_CLIENT_ID`, `GOOGLE_CLIENT_SECRET` | Opcional | Habilita login con Google (`GOOGLE_ENABLED=True`) |
| `SESSION_COOKIE_SECURE` | Opcional (`true` por defecto) | Poner en `false` en HTTP local para que funcione el login |
| `UPLOAD_FOLDER` | Opcional (`uploads`) | Carpeta de archivos subidos (relativa a `instance_path`) |
| `SCRAPER_DELAY_MIN`, `SCRAPER_DELAY_MAX`, `SCRAPER_MAX_COMENTARIOS` | Opcional | Ritmo anti-bloqueo del worker de Instaloader |
| `PORT` | Opcional (`5000`) | Puerto en `run.py` |
