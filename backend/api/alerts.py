"""
Archivo: alerts.py
Autor: Equipo AgroVisión

Descripción:
Router de alertas agronómicas (`GET /api/alerts`): caída de índices de vegetación y
riesgo de helada por parcela, con lo que no se pudo evaluar declarado aparte.

Ejemplo de Integración:
    from backend.api.alerts import router
"""

from __future__ import annotations

import uuid

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.ext.asyncio import AsyncSession

from backend.api.deps import get_db
from backend.db import repositories as repo
from backend.services import alerts

router = APIRouter(prefix="/api/alerts", tags=["alertas"])


@router.get("")
async def get_alerts(
    field_id: uuid.UUID | None = None,
    drop_pct: float = Query(alerts.DEFAULT_DROP_PCT, ge=5, le=80),
    frost_c: float = Query(alerts.DEFAULT_FROST_C, ge=-10, le=10),
    session: AsyncSession = Depends(get_db),
) -> dict:
    """Devuelve las alertas y lo no evaluado de una parcela o de todas."""
    fields = await repo.list_fields(session)
    if field_id is not None:
        fields = [f for f in fields if str(f.id) == str(field_id)]
        if not fields:
            # Una lista vacía se leería como "sin riesgo".
            raise HTTPException(404, "Parcela no encontrada.")
    return await alerts.build_alerts(session, fields, drop_pct, frost_c)
