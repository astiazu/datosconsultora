# Bitácora Técnica — DatosConsultora

Registro cronológico y trazable de cada cambio realizado sobre la rama `dev-emi`.

## Regla de Registro (Convención Obligatoria)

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
| 001 | 2026-12-08 | *(pendiente de hash)* | `docs` | Auditoría inicial completa y creación de `Docs/` desde base `51441ba`. |

---

## Entrada #001 — Auditoría Inicial Completa y Creación de `Docs/`

- **Fecha:** 2026-12-08
- **Rama:** `dev-emi` (creada desde `main` en commit base `51441ba`)
- **Commit:** *(se registrará el hash exacto al finalizar el commit inicial)*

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
