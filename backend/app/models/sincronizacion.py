"""Tablas de la sincronización con Brightspace."""
from datetime import date, datetime

from sqlalchemy import Boolean, Date, DateTime, Float, ForeignKey, String, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from app.core.database import Base


class CalendarioConfig(Base):
    """Enlace del calendario de cada estudiante.

    calendario_url funciona como una contraseña: la API nunca lo devuelve
    completo (solo enmascarado) y no se escribe en los logs.
    """

    __tablename__ = "calendario_config"

    usuario_id: Mapped[int] = mapped_column(ForeignKey("usuarios.id", ondelete="CASCADE"), primary_key=True)
    calendario_url: Mapped[str | None] = mapped_column(String(500), nullable=True)
    inicio_semestre: Mapped[date | None] = mapped_column(Date, nullable=True)
    ultima_sincronizacion: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    ultimo_resumen: Mapped[str | None] = mapped_column(Text, nullable=True)  # JSON del último resumen


class CursoBrightspace(Base):
    """A qué materia inscrita corresponde un curso (ou) de Brightspace. Sin materia = ignorado."""

    __tablename__ = "cursos_brightspace"

    usuario_id: Mapped[int] = mapped_column(ForeignKey("usuarios.id", ondelete="CASCADE"), primary_key=True)
    ou: Mapped[str] = mapped_column(String(20), primary_key=True)
    inscripcion_id: Mapped[int | None] = mapped_column(
        ForeignKey("inscripciones.id", ondelete="CASCADE"), nullable=True
    )


class EventoSinVincular(Base):
    """Tarea que llegó de Brightspace y todavía no se emparejó con una entrega del sílabo."""

    __tablename__ = "eventos_sin_vincular"
    __table_args__ = (UniqueConstraint("usuario_id", "uid"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    usuario_id: Mapped[int] = mapped_column(ForeignKey("usuarios.id", ondelete="CASCADE"))
    uid: Mapped[str] = mapped_column(String(120))
    curso_ou: Mapped[str | None] = mapped_column(String(20), nullable=True)
    titulo: Mapped[str] = mapped_column(String(300))
    fecha_limite: Mapped[date | None] = mapped_column(Date, nullable=True)
    fecha_disponible: Mapped[date | None] = mapped_column(Date, nullable=True)
    descripcion: Mapped[str] = mapped_column(Text, default="")
    peso_sugerido: Mapped[float | None] = mapped_column(Float, nullable=True)
    ignorado: Mapped[bool] = mapped_column(Boolean, default=False)
