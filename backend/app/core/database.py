"""Conexión a la base de datos con SQLAlchemy.

- Sin DATABASE_URL (en local): SQLite en backend/planificador.db.
- Con DATABASE_URL (en Render): PostgreSQL, por ejemplo una base gratuita de Neon.
  Así los datos no se pierden cuando Render reinicia o apaga el servicio.
"""
from pathlib import Path

from sqlalchemy import create_engine, event
from sqlalchemy.orm import DeclarativeBase, sessionmaker

from app.core.config import DATABASE_URL

# El archivo planificador.db se crea solo dentro de la carpeta backend/.
DB_PATH = Path(__file__).resolve().parent.parent.parent / "planificador.db"


def normalizar_url(url: str) -> str:
    """Neon entrega 'postgresql://...' (o 'postgres://...'): se le indica a SQLAlchemy que use psycopg 3."""
    url = url.strip()
    for prefijo in ("postgres://", "postgresql://"):
        if url.startswith(prefijo):
            return "postgresql+psycopg://" + url[len(prefijo):]
    return url


URL = normalizar_url(DATABASE_URL) if DATABASE_URL else f"sqlite:///{DB_PATH}"
ES_SQLITE = URL.startswith("sqlite")

if ES_SQLITE:
    engine = create_engine(URL, connect_args={"check_same_thread": False})

    @event.listens_for(engine, "connect")
    def activar_claves_foraneas(conexion, _):
        """SQLite no revisa las claves foráneas si no se le pide explícitamente."""
        cursor = conexion.cursor()
        cursor.execute("PRAGMA foreign_keys=ON")
        cursor.close()
else:
    # pool_pre_ping: Neon "duerme" la base cuando no se usa; antes de usar una conexión
    # guardada se comprueba que siga viva (si no, se abre otra).
    engine = create_engine(URL, pool_pre_ping=True, pool_recycle=300)

SessionLocal = sessionmaker(bind=engine, autoflush=False)


class Base(DeclarativeBase):
    """Clase padre de todas las tablas."""


def get_db():
    """Dependencia de FastAPI: abre una sesión de BD por petición y la cierra al terminar."""
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()
