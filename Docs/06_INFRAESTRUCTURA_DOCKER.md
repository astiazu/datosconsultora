# 06. Infraestructura Docker, `uv`, PostgreSQL, Redis, Celery y `pytest`

Infraestructura base incorporada en la rama `dev-emi` sin alterar el código de aplicación de `main`.

---

## 1. Arquitectura de Contenedores (`docker-compose.yml`)

| Servicio | Imagen / Target | Puerto | Función |
|---|---|---|---|
| **`postgres`** | `postgres:16-alpine` | `5432` | Base de datos PostgreSQL persistente (`postgres_data`), con healthcheck `pg_isready`. |
| **`redis`** | `redis:7-alpine` | `6380` (host) → `6379` (red interna) | Broker (`db 0`) y result backend (`db 1`) para Celery + caché/locks futuros, con AOF (`redis_data`). Configurable vía `REDIS_PORT`. |
| **`web`** | `Dockerfile` (`target: web`) | `5000` | App Flask servida con Gunicorn (`--reload` en desarrollo) sobre entorno `uv` en `/opt/venv`. |
| **`celery_worker`** | `Dockerfile` (`target: worker`) | — | Worker de Celery (`worker.celery_app:celery_app`) con Playwright + Chromium + FFmpeg preinstalados. |
| **`celery_beat`** | `Dockerfile` (`target: web`) | — | Scheduler periódico de Celery para tareas cron (monitoreo, reseteo mensual, limpieza). |
| **`test`** *(perfil `test`)* | `Dockerfile` (`target: web`) | — | Contenedor efímero para correr `pytest` contra `app/tests` y `app/services/agentes/monitor/tests`. |

---

## 2. Gestión de Paquetes con `uv` (`pyproject.toml` + `uv.lock`)

- El entorno virtual del contenedor vive en **`/opt/venv`** (`UV_PROJECT_ENVIRONMENT=/opt/venv`), fuera de `/app`, para que el volumen de desarrollo `.:/app` no pise las dependencias Linux instaladas dentro del contenedor.
- `Dockerfile` copia `uv` desde `ghcr.io/astral-sh/uv:latest` e instala con `uv sync --frozen --no-install-project` aprovechando el cache de capas.
- **Nuevas dependencias agregadas en `dev-emi`:**
  - `celery[redis]>=5.4.0` y `redis>=5.0.0` (tareas asíncronas y broker)
  - `PyJWT>=2.9.0` (tokens JWT para futuras APIs/autenticación)
  - `pydantic>=2.9.0` y `pydantic-settings>=2.5.0` (validación tipada de contratos y configuración)
  - `instaloader>=4.12` (faltaba en `requirements.txt` y lo usa `worker/scraper_worker.py`)
- **Optimización de tamaño:** `openai-whisper` (que arrastra PyTorch > 2 GB) se movió al extra opcional `local-whisper` (`uv sync --extra local-whisper`), dejando el build principal rápido y liviano ya que producción usa Groq Whisper API.
- `requirements.txt` se mantiene intacto respecto a `main` para no romper el deploy actual en Render mientras evoluciona `dev-emi`.

---

## 3. Comandos de Uso Diario

### Preparar variables de entorno
```powershell
Copy-Item .env.example .env
# Editá .env con tus claves (GROQ_API_KEY, etc.) si vas a probar integraciones reales
```

### Levantar el stack completo (Web + PostgreSQL + Redis + Celery)
```powershell
docker compose up --build
```

### Levantar solo Web + PostgreSQL + Redis (sin compilar Chromium del worker)
```powershell
docker compose up --build web postgres redis
```

### Ejecutar tests con `pytest` dentro de Docker
```powershell
# Toda la suite unitaria (excluyendo tests de integración que consumen Groq)
docker compose --profile test run --rm test pytest app/tests app/services/agentes/monitor/tests -m "not integration" -v

# Un archivo puntual
docker compose --profile test run --rm test pytest app/tests/test_text_cleaner.py -v
```

### Verificar conectividad Celery ↔ Redis (`ping`)
```powershell
docker compose exec web python -c "from worker.celery_app import ping; print(ping.delay().get(timeout=10))"
```

### Actualizar dependencias con `uv`
```powershell
# Después de editar pyproject.toml:
uv lock
docker compose build web celery_worker
```

### Apagar contenedores (conservando datos de PostgreSQL y Redis)
```powershell
docker compose down
# Para borrar también los volúmenes locales:
docker compose down -v
```
