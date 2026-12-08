"""Reiniciar los datos de demostración (solo el administrador).

Con SQLite en Render la BD se vuelve a crear en cada reinicio y la demo siempre
tiene fechas actuales. Con PostgreSQL (Neon) los datos se guardan para siempre,
así que antes de presentar conviene reiniciar la demo para que sus fechas
empiecen desde hoy.
"""
from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.security import solo_admin
from app.seed import reiniciar_demo

router = APIRouter(prefix="/api/admin", tags=["Administrador"])


@router.post("/demo/reiniciar")
def reiniciar(db: Session = Depends(get_db), _=Depends(solo_admin)):
    """Borra lo del estudiante de prueba y vuelve a crear su demo con fechas desde hoy."""
    reiniciar_demo(db)
    return {"mensaje": "Datos de demostración reiniciados con fechas desde hoy."}
