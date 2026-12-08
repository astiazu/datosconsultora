"""Extensiones compartidas de Flask y base declarativa SQLAlchemy 2.0.

Este módulo desacopla la instanciación de extensiones (``db``,
``login_manager``, ``mail``, ``csrf``) de ``app/__init__.py`` para evitar
importaciones circulares y establecer ``Base(DeclarativeBase)`` como raíz
tipada de todos los modelos ORM en SQLAlchemy 2.0.
"""

from __future__ import annotations

from flask_login import LoginManager
from flask_mail import Mail
from flask_sqlalchemy import SQLAlchemy
from flask_wtf.csrf import CSRFProtect
from sqlalchemy.orm import DeclarativeBase


class Base(DeclarativeBase):
    """Clase base declarativa de SQLAlchemy 2.0 para los modelos del proyecto.

    Permite declarar columnas con ``Mapped`` y ``mapped_column`` manteniendo
    integración nativa con ``Flask-SQLAlchemy`` mediante ``model_class=Base``.
    """


db = SQLAlchemy(model_class=Base)
login_manager = LoginManager()
mail = Mail()
csrf = CSRFProtect()

login_manager.login_view = "auth.login"
login_manager.login_message = "Iniciá sesión para acceder a las herramientas."
