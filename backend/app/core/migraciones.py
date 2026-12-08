"""Migración simple para bases de datos que ya existían antes de agregar columnas.

create_all() crea las tablas que faltan, pero NO agrega columnas nuevas a una
tabla que ya existe. Si tu planificador.db local se creó con la versión
anterior, aquí se agregan las columnas nuevas de `entregas` sin borrar datos.
"""
from sqlalchemy import inspect, text
from sqlalchemy.engine import Engine

# columna -> tipo en SQL (todas aceptan NULL o tienen valor por defecto)
COLUMNAS_NUEVAS = {
    "entregas": {
        "fecha_limite": "DATE",
        "fecha_disponible": "DATE",
        "activada": "BOOLEAN NOT NULL DEFAULT FALSE",  # FALSE sirve en SQLite y PostgreSQL
        "uid_brightspace": "VARCHAR(120)",
        "nota": "FLOAT",
        "horas_reales": "FLOAT",
    },
}


def agregar_columnas_faltantes(engine: Engine) -> list[str]:
    """Agrega las columnas que falten y devuelve cuáles agregó (para el log)."""
    inspector = inspect(engine)
    agregadas = []
    with engine.begin() as conexion:
        for tabla, columnas in COLUMNAS_NUEVAS.items():
            if not inspector.has_table(tabla):
                continue  # create_all() la crea completa
            existentes = {c["name"] for c in inspector.get_columns(tabla)}
            for nombre, tipo in columnas.items():
                if nombre not in existentes:
                    conexion.execute(text(f"ALTER TABLE {tabla} ADD COLUMN {nombre} {tipo}"))
                    agregadas.append(f"{tabla}.{nombre}")
    return agregadas
