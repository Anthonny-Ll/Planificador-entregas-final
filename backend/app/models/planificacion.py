"""Tablas que usa el planificador: dependencias entre entregas, horario de clases y disponibilidad."""
from sqlalchemy import ForeignKey, Integer, String
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.database import Base
from app.models.estudiante import Inscripcion


class Dependencia(Base):
    """"entrega_id requiere requiere_id": la segunda tiene que estar lista antes de empezar la primera."""

    __tablename__ = "dependencias"

    entrega_id: Mapped[int] = mapped_column(ForeignKey("entregas.id", ondelete="CASCADE"), primary_key=True)
    requiere_id: Mapped[int] = mapped_column(ForeignKey("entregas.id", ondelete="CASCADE"), primary_key=True)


class BloqueClase(Base):
    """Una clase del horario semanal (ese tiempo no se usa para estudiar)."""

    __tablename__ = "bloques_clase"

    id: Mapped[int] = mapped_column(primary_key=True)
    usuario_id: Mapped[int] = mapped_column(ForeignKey("usuarios.id", ondelete="CASCADE"))
    dia_semana: Mapped[int] = mapped_column(Integer)  # 0 = lunes … 6 = domingo
    hora_inicio: Mapped[str] = mapped_column(String(5))  # "HH:MM"
    hora_fin: Mapped[str] = mapped_column(String(5))
    inscripcion_id: Mapped[int | None] = mapped_column(
        ForeignKey("inscripciones.id", ondelete="SET NULL"), nullable=True
    )

    inscripcion: Mapped[Inscripcion | None] = relationship()


class Disponibilidad(Base):
    """Ventana en la que el estudiante puede estudiar un día de la semana."""

    __tablename__ = "disponibilidad"

    id: Mapped[int] = mapped_column(primary_key=True)
    usuario_id: Mapped[int] = mapped_column(ForeignKey("usuarios.id", ondelete="CASCADE"))
    dia_semana: Mapped[int] = mapped_column(Integer)
    hora_inicio: Mapped[str] = mapped_column(String(5))
    hora_fin: Mapped[str] = mapped_column(String(5))
