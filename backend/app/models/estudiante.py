"""Datos de cada estudiante: sus materias inscritas y sus entregas."""
from datetime import date

from sqlalchemy import Boolean, Date, Float, ForeignKey, String, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.database import Base
from app.models.catalogo import Asignatura, Periodo, Progreso


class Inscripcion(Base):
    """Una materia que el estudiante cursa en un período."""

    __tablename__ = "inscripciones"
    __table_args__ = (UniqueConstraint("usuario_id", "asignatura_id", "periodo_id"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    usuario_id: Mapped[int] = mapped_column(ForeignKey("usuarios.id"))
    asignatura_id: Mapped[int] = mapped_column(ForeignKey("asignaturas.id"))
    periodo_id: Mapped[int] = mapped_column(ForeignKey("periodos.id"))
    color: Mapped[str] = mapped_column(String(7), default="#1f6feb")
    nota_meta: Mapped[float | None] = mapped_column(Float, nullable=True)

    asignatura: Mapped[Asignatura] = relationship()
    periodo: Mapped[Periodo] = relationship()
    entregas: Mapped[list["Entrega"]] = relationship(
        back_populates="inscripcion", cascade="all, delete-orphan"
    )


class Entrega(Base):
    __tablename__ = "entregas"

    id: Mapped[int] = mapped_column(primary_key=True)
    inscripcion_id: Mapped[int] = mapped_column(ForeignKey("inscripciones.id", ondelete="CASCADE"))
    progreso_id: Mapped[int] = mapped_column(ForeignKey("progresos.id"))
    titulo: Mapped[str] = mapped_column(String(200))
    tipo: Mapped[str] = mapped_column(String(20))  # tarea | proyecto | examen
    peso: Mapped[float] = mapped_column(Float)  # % dentro del progreso
    horas_estimadas: Mapped[float] = mapped_column(Float)
    fecha_estimada: Mapped[date | None] = mapped_column(Date, nullable=True)  # según el sílabo
    estado: Mapped[str] = mapped_column(String(20), default="pendiente")  # pendiente | en_progreso | entregada

    # Fecha real: llega cuando el profesor activa la tarea (más adelante, desde Brightspace).
    # Si la entrega no está activada, el planificador usa la fecha_estimada.
    fecha_limite: Mapped[date | None] = mapped_column(Date, nullable=True)
    fecha_disponible: Mapped[date | None] = mapped_column(Date, nullable=True)
    activada: Mapped[bool] = mapped_column(Boolean, default=False)
    uid_brightspace: Mapped[str | None] = mapped_column(String(120), nullable=True)

    # Resultado: la calificación (en la escala de la asignatura) y las horas que de verdad tomó.
    nota: Mapped[float | None] = mapped_column(Float, nullable=True)
    horas_reales: Mapped[float | None] = mapped_column(Float, nullable=True)

    inscripcion: Mapped[Inscripcion] = relationship(back_populates="entregas")
    progreso: Mapped[Progreso] = relationship()
