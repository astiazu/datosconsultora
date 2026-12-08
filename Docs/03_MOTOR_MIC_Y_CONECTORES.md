# 03. Motor MIC, Conectores de Redes Sociales y Agentes

Este documento detalla cómo está diseñada la parte más valiosa y diferenciadora del repositorio: el **Motor de Interpretación Conversacional (MIC)**, los **conectores/scrapers de redes sociales** y los **dos módulos de agentes** (Monitoreo de Marca y Agente Judicial).

---

## 1. Motor de Interpretación Conversacional (`app/mic/`)

El MIC es el componente mejor estructurado del proyecto. Sigue principios de arquitectura limpia / DDD ligero: **no conoce Flask, ni SQLAlchemy, ni planes comerciales**, y trabaja exclusivamente sobre entidades propias (`Conversation`, `Participant`, `Message`) y resultados tipados (`AnalysisResult`, `SemanticResult`).

### 1.1 Flujo del MIC

```mermaid
flowchart LR
    Raw["Datos crudos\n(dict / Scraper / HTML)"] --> Factory["AdapterFactory"]
    Factory --> Adapter["Facebook / Instagram / X\nAdapter"]
    Adapter --> Builder["ConversationBuilder"]
    Builder --> Conv["Conversation\n(dataclass)"]
    Conv --> Pipe["Pipeline"]
    subgraph Pipe ["MIC Pipeline"]
        S1["1. CleanStep\n(strip texto)"] --> S2["2. ValidationStep\n(integridad)"]
        S2 --> S3["3. SemanticStep\n(GroqSemanticAnalyzer)"]
    end
    S3 --> LLM["ProviderRegistry -> GroqProvider\n-> GroqLLMClient"]
    LLM --> Res["AnalysisResult\n(SemanticResult[])"]
```

### 1.2 Componentes Clave del MIC

- **Dominio (`app/mic/domain/`):**
  - Entidades con `@dataclass(slots=True)`: `Conversation`, `Message`, `Participant`, `Attachment`, `Insight`, `AnalysisContext`.
  - Enums (`app/mic/domain/enums/`): `SourceType` (`facebook`, `instagram`, `x`, `whatsapp`, `text`, etc.), `ParticipantRole` y enums semánticos.
  - **Observaciones:**
    - En `conversation.py` líneas 53-57, `get_participant(self, participant_id)` quedó **sin indentar** fuera de la clase `Conversation`.
    - `app/mic/domain/value_objects/analysis_context.py` está vacío (duplicado de `entities/analysis_context.py`).
    - `app/mic/builders/init.py` tiene un typo de nombre (debería ser `__init__.py`).

- **Adaptadores (`app/mic/adapters/`):**
  - `AdapterFactory` soporta `"facebook"`, `"instagram"` y `"x"` (WhatsApp y CSV están comentados como futuros).
  - `InstagramAdapter` y `XAdapter` heredan directamente de `FacebookAdapter` cambiando únicamente `source_type`.
  - **Contrato estricto:** `FacebookAdapter.convert(data)` exige las claves `data["post_id"]` y, en cada elemento de `data["comments"]`, `user_id`, `user_name`, `comment_id`, `text` y `date`. *Esto hoy rompe `POST /api/analisis` para usuarios Plata+.*

- **Pipeline (`app/mic/pipeline/`):**
  - Ejecuta `CleanStep` → `ValidationStep` → `SemanticStep` (si hay `semantic_analyzer`).
  - Se detiene ante el primer error acumulado en `PipelineContext`.

- **Proveedores LLM y Configuración (`app/mic/providers/`):**
  - `model_config.py` define los modelos vigentes tras la deprecación en Groq (agosto 2026):
    - `free` / `bronce` → `openai/gpt-oss-20b`
    - `plata` / `oro` / `lifetime` / `premium` → `openai/gpt-oss-120b`
    - Modelos preview/fallback: `qwen/qwen3.6-27b`, `qwen/qwen3.8-27b`.
  - `ProviderRegistry` resuelve el modelo con prioridad: `explicit_model` → env `GROQ_MODEL` → `user_plan` → `DEFAULT_MODEL`.
  - **Prompts externalizados** en `app/mic/prompts/`:
    - `sentimientos_prompt.txt` (análisis por lotes de 15, Plan Bronce)
    - `semantic_prompt.txt` (análisis lingüístico rioplatense en lotes de 5, Plan Plata+, orientado a reducir falsos positivos de ironía)
    - `resumen_ejecutivo_prompt.txt` y `resumen_consolidacion_prompt.txt` (meta-análisis jerárquico en tandas de 50)
    - `informe_inicial_prompt.txt` (informe de inteligencia para el Agente de Monitoreo)

### 1.3 Motores de Análisis y Orquestadores

Existen **dos puentes separados** hacia el análisis:
1. **`app/services/analysis_service.py` (`AnalysisService`):** usado por `POST /api/analisis` y por el flujo Bronce de `/servicios/analisis-sentimientos`.
   - Para `free`/`bronce`: llama a `provider.analyze_sentiment()` (lotes de 15).
   - Para `plata`+: invoca `MIC(semantic_analyzer=GroqSemanticAnalyzer).analizar(...)`.
2. **`app/services/plata/semantic_service.py` (`SemanticService`):** usado por la LÓGICA 4 de `/servicios/analisis-sentimientos` sobre una `Conversation` ya persistida en `ConversationRecord`.
   - Configura `pace_inicial = 0` para Oro/Lifetime y `8s` entre lotes para el resto.
   - Ejecuta `MIC.analyze(conversation)`, calcula `estadisticas_agregadas` en Python y genera `resumen_ejecutivo` con `resumir_conversacion()`.

> **Observación:** `app/services/plata/conversation_service.py` es un archivo vacío (3 líneas comentadas); el verdadero orquestador vive en `app/services/conversation_service.py`.

---

## 2. Conectores de Redes Sociales (4 Mecanismos Coexistentes)

El proyecto evolucionó orgánicamente ante los bloqueos anti-scraping de Meta (Facebook/Instagram) y X, terminando con **4 caminos distintos** para ingresar comentarios:

| # | Mecanismo | Archivos involucrados | Plataformas | Estado y fortalezas / debilidades |
|---|---|---|---|---|
| **1** | **Pegado manual (Copy-Paste)** | `app/services/analysis/text_cleaner.py` | Facebook, Instagram, X, WhatsApp, Transcripciones | Rápido, sin bloqueos, detecta automáticamente la red y limpia ruido de UI. Limitado a lo que el usuario copia a mano. |
| **2** | **Playwright Headless por URL** | `app/services/scraper_service.py` (`extraer_de_url`, `obtener_html`) | Facebook, Instagram, X | Abre Chromium headless, scrollea e intenta clickear "Ver más comentarios". **Muy vulnerable a login walls de Meta** y **bloquea el worker de Gunicorn** porque corre síncrono dentro del request HTTP. |
| **3** | **Plan B: HTML guardado (`Ctrl+S`)** | `ConversationService.from_saved_page()`, `MetaScraper._extraer_de_html_local()` | Facebook, Instagram, X | El usuario guarda el HTML desde su navegador logueado y lo sube. Parsea con BeautifulSoup + filtros de ruido calibrados. **Es el camino más confiable hoy para Meta**, pero los selectores (`dir="auto"`, clase `x6s0dn4`, textos en español) son frágiles ante cambios de DOM de Meta. |
| **4** | **Worker Asíncrono con Instaloader** | `app/routes/plata.py`, `worker/scraper_worker.py`, `app/services/scraper/proveedores/instagram_instaloader.py` | Solo Instagram (`/p/`, `/reel/`, `/tv/`) | Usa la API GraphQL privada de Instagram con ritmo humano (delays aleatorios, pausas medias/largas, checkpoints cada 50 comentarios, límite de 2 jobs/día). **Tiene una vulnerabilidad crítica de RCE por `pickle`** al cargar sesiones subidas por usuarios y falta `instaloader` en `requirements.txt`. |

### Detalles técnicos notables del Scraping
- `ScraperService` tiene reglas específicas de cliente hardcodeadas en `UI_SUBSTR` (ej. `"villa dolores"`, `"provincia de córdoba"` en línea 67) y regexes duplicadas en `UI_REGEX` (líneas 85-92).
- `ScraperService._extraer_comentarios()` tiene un bloque de fallback genérico (líneas 596-607) que filtra `<p>` y `<span>`, pero **nunca ejecuta `comentarios.append(...)`**, dejándolo inoperante.
- Cada extracción por URL o Plan B guarda copias del HTML completo en `instance/uploads/paginas_origen/` sin política de limpieza ni borrado.

---

## 3. Agente de Monitoreo de Marca (`app/services/agentes/monitor/`)

Módulo diseñado para monitorear marcas, candidatos o productos a lo largo del tiempo (requiere feature `motor_semantico` = Plan Plata+).

### 3.1 Flujo operativo
1. **Alta de marca (`MarcaMonitoreada`):** nombre, plataforma (`facebook | instagram | x`), URL y keywords.
2. **Corrida de monitoreo (`POST /dashboard/monitor/<id>/correr`):**
   - Usa `MonitorAgent` + `MetaScraper` (URL primero → fallback a HTML local Plan B).
   - Si se activa `con_ia=on`, pasa comentarios por `MicAdapter` en trozos de 15 con **`time.sleep(20)` entre trozos**.
   - Detecta riesgos por ratio de negativos (`>= 25%`) y clusters por keyword (`>= 3` negativos con la misma palabra).
   - Compara por huella SHA-256 (`autor::texto`) contra `estado_{slug}.json` vía `ComparadorEvolucion` para identificar nuevos comentarios, eliminados y variación de sentimiento.
   - Guarda un `MarcaSnapshot` en BD para graficar la evolución con Chart.js.
3. **Informe Inicial de Inteligencia (`POST /dashboard/monitor/<id>/generar-informe`):**
   - `web_search.py`: ejecuta hasta 10 búsquedas en DuckDuckGo (`ddgs`) en 3 capas (nombre + keywords, sufijos de escándalo/denuncia, y "mochila familiar" por apellido).
   - `InformeService`: procesa TODOS los comentarios en chunks de 40 con `gpt-oss-20b` (`time.sleep(6)` entre chunks) y luego redacta el informe final Markdown con `gpt-oss-120b` en 1 o 2 llamadas (con **`time.sleep(62)`** entre parte 1 y parte 2 para esperar el reset de TPM de Groq).
   - Guarda el `.md` en `informes/informe_inicial_{slug}_{fecha}.md` y lo renderiza en `ver_informe` con `markdown.markdown(...)`.

### 3.2 Debilidades detectadas en el Monitor
- **Bloqueo HTTP extremo:** tanto `correr_monitor` como `generar_informe` corren síncronamente dentro de Flask/Gunicorn pese a hacer scraping Playwright, 10 búsquedas web y múltiples `time.sleep` (20s / 62s). El propio código comenta `# jamás dentro del request de Flask`, pero la ruta web lo hace igual.
- **Prompts y búsquedas sesgados a un caso político:** `PROMPT_PARCIAL`, `informe_inicial_prompt.txt` y `web_search.py` están escritos específicamente para **campañas políticas argentinas** ("Analista político argentino", "mochila familiar", "coimas", "cámara oculta"), lo cual no aplica a marcas comerciales genéricas.
- **Colisión multiusuario en disco:** `InformeService` guarda en la carpeta compartida `informes/` (no por usuario), por lo que dos usuarios que monitoreen el mismo nombre el mismo día se sobrescriben mutuamente el archivo.

---

## 4. Agente Judicial (`app/routes/agentes.py`, `worker/monitor_worker.py`)

Disponible desde Plan Oro (`@feature_required("agentes")`).

- **Jurisdicciones registradas (`app/services/agentes/jurisdicciones.py`):**
  - `mev_scba` (Mesa de Entradas Virtual SCBA): `necesita_login=True`, `soporta_automatizacion=True`. El usuario sube su `session.json` de Playwright y el worker (`worker/monitor_worker.py`) navega con Chromium headless, extrae `table.pegada tr` (`app/services/agentes/proveedores/mev_scba.py`), compara contra `ExpedienteEstado` y envía alertas por email ante cambios.
  - `cordoba_sac` (Poder Judicial de Córdoba): `soporta_automatizacion=False` por captcha; solo almacena ficha y enlace directo.
- **Fortaleza:** este módulo sí separó correctamente el scraping Playwright en un proceso worker independiente (`worker/monitor_worker.py`).
- **Debilidad:** `worker/monitor_worker.py` lanza Playwright con `channel="chrome"` (requiere Google Chrome instalado, no solo Chromium de Playwright) y guarda `storage_state_json` sin cifrar en BD.
