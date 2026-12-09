"""Forma del JSON que entra y sale de la API (Pydantic).

Aquí solo se revisan los TIPOS (que un peso sea número, una fecha sea fecha...).
Las reglas de negocio están en services/validaciones.py.
"""
from datetime import date

from pydantic import BaseModel, ConfigDict


class Salida(BaseModel):
    model_config = ConfigDict(from_attributes=True)


# ---------- Autenticación ----------
class LoginIn(BaseModel):
    correo: str
    password: str


class RegistroIn(BaseModel):
    nombre: str
    correo: str
    password: str


class UsuarioOut(Salida):
    id: int
    nombre: str
    correo: str
    rol: str
    activo: bool


class TokenOut(BaseModel):
    token: str
    usuario: UsuarioOut


# ---------- Catálogo (admin) ----------
class CarreraIn(BaseModel):
    codigo: str
    nombre: str


class CarreraOut(Salida):
    id: int
    codigo: str
    nombre: str


class ProgresoOut(Salida):
    id: int
    numero: int
    peso: float


class AsignaturaIn(BaseModel):
    carrera_id: int
    codigo: str
    nombre: str
    creditos: int
    escala: float = 10
    pesos: list[float]  # [P1, P2, P3]


class AsignaturaOut(Salida):
    id: int
    carrera_id: int
    codigo: str
    nombre: str
    creditos: int
    escala: float
    carrera: CarreraOut
    progresos: list[ProgresoOut]


class PeriodoIn(BaseModel):
    nombre: str
    fecha_inicio: date
    fecha_fin: date
    activo: bool = False


class PeriodoOut(Salida):
    id: int
    nombre: str
    fecha_inicio: date
    fecha_fin: date
    activo: bool


class EstadoUsuarioIn(BaseModel):
    activo: bool


# ---------- Estudiante ----------
class InscripcionIn(BaseModel):
    periodo_id: int
    asignatura_id: int
    nota_meta: float | None = None
    color: str = "#1f6feb"


class AsignaturaCorta(Salida):
    id: int
    codigo: str
    nombre: str
    creditos: int
    escala: float


class InscripcionOut(Salida):
    id: int
    color: str
    nota_meta: float | None
    asignatura: AsignaturaCorta
    periodo: PeriodoOut


class ProgresoCargaOut(BaseModel):
    """Progreso con cuánto peso de entregas ya tiene cargado (ej. 60/100)."""

    id: int
    numero: int
    peso: float
    cargado: float


class EntregaIn(BaseModel):
    inscripcion_id: int
    progreso_id: int
    titulo: str
    tipo: str
    peso: float
    horas_estimadas: float
    fecha_estimada: date | None = None


class EntregaOut(Salida):
    id: int
    inscripcion_id: int
    progreso_id: int
    titulo: str
    tipo: str
    peso: float
    horas_estimadas: float
    fecha_estimada: date | None
    fecha_limite: date | None
    fecha_disponible: date | None = None
    activada: bool
    estado: str
    nota: float | None
    horas_reales: float | None
    progreso: ProgresoOut
    peso_final: float  # % de la nota final = peso × peso del progreso / 100
    # Para el planificador
    peso_efectivo: float = 0      # peso_final × créditos × factor meta
    requisitos: list[int] = []    # ids de las entregas que esta requiere
    bloqueada: bool = False       # tiene requisitos sin entregar
    critica: bool = False         # está en la ruta crítica
    de_brightspace: bool = False  # su fecha límite llegó desde Brightspace


class NotaIn(BaseModel):
    nota: float | None  # None = quitar la nota


class MetaIn(BaseModel):
    nota_meta: float | None  # None = sin meta


class EstadoEntregaIn(BaseModel):
    estado: str
    horas_reales: float | None = None


class ProgresoNotasOut(BaseModel):
    numero: int
    peso: float
    cargado: float
    calificado: float
    promedio: float | None


class NotasMateriaOut(BaseModel):
    """Resumen de notas de una materia (lo calcula services/notas.py)."""

    inscripcion_id: int
    materia: str
    codigo: str
    color: str
    escala: float
    meta: float | None
    estado: str  # sin_meta | asegurada | alcanzable | inalcanzable
    acumulada: float
    promedio_actual: float | None
    maxima_posible: float
    nota_necesaria: float | None
    peso_calificado: float
    peso_por_calificar: float
    peso_sin_cargar: float
    progresos: list[ProgresoNotasOut]


# ---------- Dependencias entre entregas ----------
class RequisitoIn(BaseModel):
    requiere_id: int  # "esta entrega requiere la entrega requiere_id"


class RequisitosOut(BaseModel):
    entrega_id: int
    requisitos: list[int]
    advertencia: str | None = None


# ---------- Horario y disponibilidad ----------
class BloqueClaseIn(BaseModel):
    dia_semana: int  # 0 = lunes … 6 = domingo
    hora_inicio: str  # "HH:MM"
    hora_fin: str
    inscripcion_id: int | None = None


class MateriaCorta(BaseModel):
    id: int
    nombre: str
    color: str


class BloqueClaseOut(BaseModel):
    id: int
    dia_semana: int
    hora_inicio: str
    hora_fin: str
    inscripcion_id: int | None
    materia: MateriaCorta | None


class VentanaIn(BaseModel):
    dia_semana: int
    hora_inicio: str
    hora_fin: str


class DiaLibreOut(BaseModel):
    dia_semana: int
    horas_libres: float
    huecos: list[list[str]]  # [["18:00", "18:50"], ["21:50", "23:00"]]


class DisponibilidadOut(BaseModel):
    ventanas: list[VentanaIn]
    libres: list[DiaLibreOut]
    horas_semana: float


# ---------- Planificador ----------
class BloquePlanOut(BaseModel):
    entrega_id: int
    inicio: str
    fin: str


class DiaPlanOut(BaseModel):
    fecha: date
    horas_libres: float
    horas_planificadas: float
    bloques: list[BloquePlanOut]


class EntregaPlanOut(BaseModel):
    id: int
    titulo: str
    tipo: str
    inscripcion_id: int
    materia: str
    color: str
    estado: str
    fecha: date | None
    provisional: bool
    horas: float
    horas_planificadas: float
    inicio: date | None
    termina: date | None
    en_riesgo: bool
    horas_faltantes: float
    motivo: str | None
    peso_final: float
    peso_efectivo: float
    critica: bool


class MetaPlanOut(BaseModel):
    inscripcion_id: int
    materia: str
    color: str
    meta: float | None
    estado: str
    maxima_posible: float
    maxima_si_se_pierde_lo_en_riesgo: float
    meta_en_peligro: bool
    entregas_en_riesgo: int


class RiesgoMateriaOut(BaseModel):
    inscripcion_id: int
    materia: str
    color: str
    creditos: int
    meta: float | None
    estado: str
    nota_necesaria: float | None
    minima_posible: float
    maxima_posible: float
    puntos_en_juego: float
    entregas_en_riesgo: int
    probabilidad: int
    probabilidad_texto: str
    impacto: int
    impacto_texto: str
    riesgo: int
    nivel: str


class PlanOut(BaseModel):
    hoy: date
    fin_horizonte: date
    horas_libres: float
    horas_necesarias: float
    avisos: list[str]
    dias: list[DiaPlanOut]
    entregas: list[EntregaPlanOut]
    metas: list[MetaPlanOut]
    matriz_riesgo: list[RiesgoMateriaOut]
    ruta_critica: list[int]


# ---------- Sincronización con Brightspace ----------
class CalendarioIn(BaseModel):
    calendario_url: str | None = None  # None = dejar el enlace que ya estaba
    inicio_semestre: date | None = None


class CalendarioOut(BaseModel):
    configurado: bool
    enlace: str  # SIEMPRE enmascarado: ...token=••••ab12
    inicio_semestre: date | None
    ultima_sincronizacion: str | None
    ultimo_resumen: dict | None


class ArchivoIcsIn(BaseModel):
    contenido: str  # texto del archivo .ics (para importar sin enlace)


class ResumenSincronizacionOut(BaseModel):
    eventos_leidos: int
    tareas_del_semestre: int
    nuevas: int
    fechas_cambiadas: int
    por_vincular: int
    cursos_nuevos: int
    mensaje: str


class CrearDesdeEventoIn(BaseModel):
    progreso_id: int
    tipo: str = "tarea"
    peso: float
    horas_estimadas: float


class VincularIn(BaseModel):
    uid: str
    entrega_id: int | None = None
    crear: CrearDesdeEventoIn | None = None
    ignorar: bool = False


class AsociarCursoIn(BaseModel):
    ou: str
    inscripcion_id: int | None = None  # None = ignorar ese curso
