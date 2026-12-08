# Convenciones de Código y Documentación — DatosConsultora (`dev-emi`)

Este documento define las reglas obligatorias de estilo, documentación y arquitectura para todo archivo Python creado o modificado en la rama `dev-emi`.

---

## 1. Regla de Documentación: Google Style Docstrings + Docstring de Script

Todo archivo `.py` nuevo o modificado debe cumplir **ambas** reglas:

### 1.1 Docstring de Script / Módulo (obligatorio al inicio del archivo)
Cada módulo Python debe abrir con un docstring de módulo que explique:
- **Propósito del script/módulo** (qué problema resuelve y cuál es su responsabilidad).
- **Contexto arquitectónico** (qué capa ocupa: configuración, modelos ORM, esquemas Pydantic, servicios, rutas o workers).
- **Uso o notas clave** (ej. variables de entorno requeridas o ejemplo de ejecución si es un script/CLI).

```python
"""Módulo de configuración tipada de la aplicación.

Centraliza la lectura y validación de variables de entorno usando
Pydantic Settings para Flask, SQLAlchemy 2.0, Redis, Celery y JWT.
"""
```

### 1.2 Google Style Docstrings (clases, funciones y métodos)
Todas las clases públicas, funciones y métodos deben documentarse siguiendo el estándar **Google Python Style Guide**:
- Primera línea breve en modo imperativo o descriptivo, terminada en punto.
- Secciones estándar cuando apliquen: `Args:`, `Attributes:`, `Returns:`, `Yields:`, `Raises:`, `Note:`, `Example:`.
- Tipos declarados con **type hints de Python 3.12** (`str | None`, `list[str]`, `dict[str, Any]`) en las firmas, evitando duplicarlos en la descripción salvo cuando aporten claridad.

```python
def calcular_cuota(consumo: int, limite: int) -> bool:
    """Verifica si el usuario dispone de cuota disponible en el período.

    Args:
        consumo: Cantidad de operaciones ya consumidas en el mes actual.
        limite: Tope mensual configurado en el plan del usuario.

    Returns:
        True si el usuario puede ejecutar una nueva operación; False en caso
        contrario.

    Raises:
        ValueError: Si ``consumo`` o ``limite`` son valores negativos.
    """
    if consumo < 0 or limite < 0:
        raise ValueError("El consumo y el límite deben ser no negativos.")
    return consumo < limite
```

---

## 2. Estándares Técnicos de `dev-emi`

### 2.1 SQLAlchemy 2.0 Síncrono (con Flask-SQLAlchemy)
- Declarar modelos heredando de `Base(DeclarativeBase)` vía `db = SQLAlchemy(model_class=Base)`.
- Usar **`Mapped[...]`** y **`mapped_column(...)`** en formato multilínea, comentando cada argumento (tipo SQL, `primary_key`, `ForeignKey`, `unique`, `nullable`, `index`, `default`).
- Incluir en el docstring de cada modelo una sección `Attributes:` con los nombres alineados describiendo cada columna de la tabla.
- Definir relaciones bidireccionales explícitas con **`relationship(..., back_populates=...)`** en lugar de `backref=...`.
- Realizar consultas nuevas con **`select(...)`**, **`db.session.scalars(...)`** y **`db.session.get(Modelo, pk)`** en lugar de `Modelo.query.get(...)` (evitando `LegacyAPIWarning`).
- Usar `utc_now` desde `app.utils.datetime_utils` para timestamps por defecto.

```python
class User(UserMixin, db.Model):
    """Cuenta de usuario registrada en la plataforma.

    Attributes:
        id     : Identificador único del usuario.
        nombre : Nombre completo visible.
    """

    __tablename__ = "user"

    id: Mapped[int] = mapped_column(
        Integer,              # Tipo de dato: INTEGER
        primary_key=True,     # Es primary key
    )
    nombre: Mapped[str] = mapped_column(
        String(100),          # Tipo de dato: VARCHAR(100)
        nullable=False,       # No puede ser nulo
    )
```

### 2.2 Pydantic v2 y Configuración
- Validar variables de entorno y configuración con `pydantic_settings.BaseSettings` (`app/config.py`).
- Validar payloads de entrada/salida (APIs, tareas Celery y respuestas estructuradas de LLMs) con `pydantic.BaseModel` (`app/schemas/`).

### 2.3 Trazabilidad en Bitácora
- Cada commit de código/infraestructura debe quedar registrado en [BITACORA.md](./BITACORA.md) con: **Qué cambió**, **Por qué**, **Cómo**, **Dónde** y el **hash exacto del commit**.
