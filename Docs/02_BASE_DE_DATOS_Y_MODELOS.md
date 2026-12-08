# 02. Base de Datos y Modelos

La persistencia está implementada con **Flask-SQLAlchemy** en un único archivo ([app/models.py](../app/models.py), 440 líneas) que define **21 modelos**. El sistema opera en modo dual: **PostgreSQL** en producción (`postgresql+psycopg://`) y **SQLite** en desarrollo local (`instance/datosconsultora.db`).

---

## 1. Inventario Completo de Modelos (21 tablas)

### A. Identidad, Autenticación y Auditoría
1. **`User`**: usuarios del sistema (`nombre`, `email`, `telefono`, `password_hash`, `google_id`, `is_admin`, `is_active_account`, `email_verificado`, `telefono_verificado`, `creado`).
2. **`UserProfile`**: datos extendidos (`empresa`, `cargo`, `pais`, `avatar`), relación 1:1 con `User`.
3. **`Role`** y **`UserRole`**: sistema RBAC (`admin`, `usuario`). *Nota:* en la práctica, casi todas las autorizaciones chequean `user.is_admin` o `Plan`, subutilizando `Role`.
4. **`ActivityLog`**: auditoría de acciones (`accion`, `detalle`, `fecha`, `ip`).
5. **`EmailVerificationToken`**: tokens de verificación de correo (sin fecha de expiración explícita).
6. **`PasswordResetToken`**: tabla creada pero **sin funcionalidad implementada** (no existen rutas de recuperación de contraseña).
7. **`WhatsAppVerification`**: códigos de 6 dígitos para validación manual de teléfono.
8. **`ContactSettings`**: configuración global del sitio (marca, slogan, 3 emails, WhatsApp, teléfono fijo, texto home).

### B. SaaS: Planes, Consumo y Pagos
9. **`Plan`**: catálogo editable desde admin (`free`, `bronce`, `plata`, `oro`, `lifetime`), precios, límites mensuales y 4 flags de features (`incluye_historial`, `incluye_motor_semantico`, `incluye_agentes`, `incluye_actividad_completa`).
10. **`UserPlan`**: suscripción y consumo de cada usuario (1:1 con `User`), incluye `fecha_expiracion_cafecito`.
11. **`Donation`**: donaciones "Invitame un cafecito" con `mp_payment_id`, `mp_preference_id`, `external_reference` (único) y `estado`.

### C. Servicios Core (Transcripción y Sentimientos)
12. **`UserFile`**: metadata y `filepath` en disco de archivos subidos.
13. **`Transcription`**: texto transcripto asociado a `User` y `UserFile`.
14. **`AnalysisSession`**: historial de análisis de sentimientos del flujo Bronce (`resultado_json` en texto plano).
15. **`Assistant`**: placeholder de asistentes IA personalizados (**sin uso real en rutas**).

### D. Plan Plata (MIC y Extracción Asíncrona)
16. **`ConversationRecord`**: serialización JSON de la entidad `Conversation` del MIC (`conversation_json`), su resultado semántico (`resultado_json`), `contexto` (`VARCHAR(500)`) y `estado` (`pendiente` / `analizada`).
17. **`SesionPlataforma`**: sesión autenticada de redes sociales (ej. `instagram`) almacenada en `storage_state_json` (base64 de pickle de Instaloader). Constraint único `(user_id, plataforma)`.
18. **`ExtraccionJob`**: cola de trabajos de extracción en BD (`cola`, `progreso`, `pausa_rate_limit`, `captcha`, `completado`, `fallido`), con `checkpoint_json`, `proximo_intento` y FK a `conversation_record`.

### E. Agente Judicial y Agente de Monitoreo de Marca
19. **`ExpedienteMonitoreado`**: expediente a seguir (`jurisdiccion`, `nombre`, `parametros_json`, `activo`).
20. **`ExpedienteEstado`**: último snapshot conocido por expediente externo (`expediente_id_externo`, `caratula`, `estado`, `ultima_novedad`).
21. **`SesionJurisdiccion`**: `storage_state_json` de Playwright para jurisdicciones con login (MEV-SCBA). Constraint único `(user_id, jurisdiccion)`.
22. **`MarcaMonitoreada`**: marca/candidato seguido en `facebook | instagram | x`, `keywords_json`, rutas en disco a `ultimo_export` y `ultimo_informe`. *(Nota: sumando las 22 clases contando `Role` y `UserRole` por separado, son 22 modelos totales en `app/models.py`.)*
23. **`MarcaSnapshot`**: serie temporal por corrida (`total_comentarios`, `comentarios_nuevos`, `pct_positivo`, `pct_neutro`, `pct_negativo`, `riesgos_json`, `metodo`).

---

## 2. Diagrama Entidad-Relación

```mermaid
erDiagram
    User ||--o| UserProfile : "tiene"
    User ||--o| UserPlan : "suscripcion"
    Plan ||--o{ UserPlan : "define"
    User ||--o{ UserRole : "asigna"
    Role ||--o{ UserRole : "referencia"
    User ||--o{ ActivityLog : "genera"
    User ||--o{ EmailVerificationToken : "verifica"
    User ||--o{ PasswordResetToken : "resetea"
    User ||--o{ WhatsAppVerification : "valida"
    User ||--o{ Donation : "dona"
    User ||--o{ UserFile : "sube"
    UserFile ||--o{ Transcription : "produce"
    User ||--o{ Transcription : "posee"
    User ||--o{ AnalysisSession : "ejecuta"
    User ||--o{ Assistant : "crea (unused)"
    User ||--o{ ConversationRecord : "guarda"
    User ||--o{ SesionPlataforma : "conecta"
    User ||--o{ ExtraccionJob : "encola"
    ConversationRecord ||--o{ ExtraccionJob : "resultado"
    User ||--o{ ExpedienteMonitoreado : "sigue"
    ExpedienteMonitoreado ||--o{ ExpedienteEstado : "registra"
    User ||--o{ SesionJurisdiccion : "autentica"
    User ||--o{ MarcaMonitoreada : "monitorea"
    MarcaMonitoreada ||--o{ MarcaSnapshot : "evoluciona"
```

---

## 3. Problemas y Debilidades Detectadas en la Capa de Datos

### 3.1 Ausencia de Migraciones Formales (Sin Alembic / Flask-Migrate)
- El esquema se crea con `db.create_all()` al iniciar la app, y las alteraciones posteriores se resolvieron mediante:
  - Una función ad-hoc `_migrar_donation()` embebida en `app/__init__.py` con SQL raw.
  - Cinco scripts sueltos en `test_mios/` (`migrar_db.py`, `migrar_db_planes.py`, `migrar_nuevas_tablas.py`, `migrar_seguridad.py`, `migrar_analysis_session.py`).
- **Riesgo:** divergencia de esquemas entre local (SQLite) y producción (PostgreSQL), sin versionado ni rollback controlado.

### 3.2 Integridad Referencial Rota al Eliminar Usuarios
- Ninguna relación define `cascade="all, delete-orphan"` ni `ondelete="CASCADE"`.
- En `app/routes/admin.py` (`admin_usuario_delete`), el borrado manual elimina 15 tablas, pero **olvida borrar las 5 tablas agregadas posteriormente**:
  - `ConversationRecord`
  - `SesionPlataforma`
  - `ExtraccionJob`
  - `MarcaMonitoreada`
  - `MarcaSnapshot`
- En PostgreSQL (donde las FKs se cumplen estrictamente), intentar borrar un usuario que haya usado Plan Plata o Monitoreo de Marca arrojará `IntegrityError`.

### 3.3 Inconsistencias en Conteo de Consumo y Reseteo Mensual
- `UserPlan` mantiene columnas legacy duplicadas (`plan`, `limite_transcripciones`, `limite_analisis`) junto a la FK `plan_id -> Plan`.
- `UserPlan` define métodos `consumo_transcripciones_mes()` y `consumo_analisis_mes()` basados en queries por fecha, pero `plan_service.py` y `planes.py` usan contadores incrementales (`consumo_transcripciones`, `consumo_analisis`).
- **Problema:** no existe ningún job/cron automático que resetee esos contadores el día 1 de cada mes, ni tampoco reseteo perezoso (*lazy reset*) al detectar cambio de mes. Hoy solo se resetean manualmente desde `/admin`.
- Además, `init_db()` **no inicializa los planes por defecto** (`inicializar_planes_por_defecto()` solo se llama al abrir `/planes` o `/admin/planes`). Si un usuario nuevo se registra antes de que alguien visite esas rutas, `obtener_plan_usuario()` le crea un `UserPlan` con `plan_id=None`.

### 3.4 Uso de `db.Text` para JSON en vez de `JSONB` (y falta de índices)
- Múltiples campos almacenan JSON serializado manualmente como texto (`resultado_json`, `conversation_json`, `parametros_json`, `checkpoint_json`, `keywords_json`, `riesgos_json`).
- No hay índices explícitos en columnas muy consultadas como `ActivityLog.fecha`, `ExtraccionJob.estado`, `ExtraccionJob.proximo_intento`, `Transcription.user_id`, `AnalysisSession.user_id` o `MarcaSnapshot.marca_id`.

### 3.5 Persistencia en Filesystem Efímero (Render)
- Las tablas `UserProfile.avatar`, `UserFile.filepath`, `MarcaMonitoreada.ultimo_export` y `MarcaMonitoreada.ultimo_informe` guardan rutas locales del servidor.
- En Render, cada deploy o reinicio del contenedor borra el disco local: las referencias en PostgreSQL quedan apuntando a archivos inexistentes (404 / errores al ver informes o re-ejecutar Plan B).

### 3.6 Secretos de Sesión sin Cifrar en Base de Datos
- `SesionJurisdiccion.storage_state_json` y `SesionPlataforma.storage_state_json` almacenan cookies/sesiones activas de terceros en texto plano (o base64 sin cifrar) en PostgreSQL. Deberían cifrarse en reposo (por ejemplo con `cryptography.fernet`).
