"""
Archivo: alerts.py
Autor: Equipo AgroVisión

Descripción:
Acceso a datos de las alertas: series de índices desde la BD del usuario y pronóstico de
mínimas desde Open-Meteo. Las reglas viven en `backend.core.alerts`.

Open-Meteo (https://open-meteo.com/en/docs): la API gratuita es solo para uso no
comercial, con menos de 600 llamadas/min, 5 000/h y 10 000/día, y datos CC BY 4.0
(https://open-meteo.com/en/terms).

Ejemplo de Integración:
    from backend.services.alerts import build_alerts
"""

from __future__ import annotations

import asyncio
import datetime as dt
import logging
import time

import httpx
from sqlalchemy.ext.asyncio import AsyncSession

from backend.core.alerts import (
    DROP_INDICES,
    FORECAST_DAYS,
    evaluate_drop,
    evaluate_frost,
    measure_drop,
    measure_frost,
)
from backend.db import repositories as repo

_logger = logging.getLogger("agrovision.alerts")

DEFAULT_DROP_PCT = 15.0
DEFAULT_FROST_C = 2.0
_FORECAST_URL = "https://api.open-meteo.com/v1/forecast"
_TIMEOUT_S = 8
_CONCURRENCY = 5
_TTL_S = 3600
_MAX_CACHE = 1000
_clock = time.monotonic
# (lat, lon) redondeados a 2 decimales (~1 km) -> (caduca, respuesta). Por proceso.
_CACHE: dict[tuple[float, float], tuple[float, object]] = {}


async def _forecasts(coords: set[tuple[float, float]]) -> dict[tuple[float, float], object]:
    """Pronóstico por coordenada; `None` si no se pudo obtener (no se cachea)."""
    limit = asyncio.Semaphore(_CONCURRENCY)

    async def fetch(client: httpx.AsyncClient, point: tuple[float, float]) -> object:
        cached = _CACHE.get(point)
        if cached and cached[0] > _clock():
            return cached[1]
        params = {
            "latitude": point[0],
            "longitude": point[1],
            "daily": "temperature_2m_min",
            "forecast_days": FORECAST_DAYS,
            "timezone": "auto",
        }
        try:
            async with limit:
                response = await client.get(_FORECAST_URL, params=params)
            response.raise_for_status()
            payload = response.json()
        except (httpx.HTTPError, ValueError) as error:
            _logger.warning("Open-Meteo no respondió: %s", type(error).__name__)
            return None
        # Solo se guarda un pronóstico completo: un fallo debe poder reintentarse ya.
        if evaluate_frost(payload, 0)[1] is None:
            if len(_CACHE) >= _MAX_CACHE:
                _CACHE.clear()
            _CACHE[point] = (_clock() + _TTL_S, payload)
        return payload

    points = list(coords)
    async with httpx.AsyncClient(timeout=_TIMEOUT_S) as client:
        results = await asyncio.gather(*(fetch(client, point) for point in points))
    return dict(zip(points, results, strict=True))


def _point(field: object) -> tuple[float, float] | None:
    if field.lat is None or field.lon is None:
        return None
    return round(float(field.lat), 2), round(float(field.lon), 2)


async def build_alerts(
    session: AsyncSession,
    fields: list,
    drop_pct: float = DEFAULT_DROP_PCT,
    frost_c: float = DEFAULT_FROST_C,
) -> dict:
    """
    Evalúa caída de índices y heladas para las parcelas dadas.

    Args:
        session (AsyncSession): Sesión de la BD del usuario.
        fields (list): Filas de parcela con `id`, `name`, `lat` y `lon` del centroide.
        drop_pct (float): Caída porcentual que dispara la alerta.
        frost_c (float): Mínima prevista que dispara la alerta de helada.

    Returns:
        dict: `{"alerts": [...], "not_evaluated": [...], "evaluated": [...]}`; `evaluated`
        lleva la medida de todo lo evaluado, haya alerta o no.
    """
    alerts: list[dict] = []
    skipped: list[dict] = []
    evaluated: list[dict] = []

    def done(kind: str, field: object, variable: str, unit: str, measure: dict | None) -> None:
        if measure:
            head = {"type": kind, "field_id": str(field.id), "field_name": field.name}
            evaluated.append({**head, "variable": variable, "unit": unit, **measure})

    def add(kind: str, field: object, variable: str, alert: dict | None) -> None:
        if alert:
            head = {"type": kind, "field_id": str(field.id), "field_name": field.name}
            alerts.append({**head, "variable": variable, **alert})

    def skip(kind: str, field: object, reason: str) -> None:
        skipped.append(
            {"type": kind, "field_id": str(field.id), "field_name": field.name, "reason": reason}
        )

    today = dt.date.today()
    forecasts = await _forecasts({p for f in fields if (p := _point(f))})
    for field in fields:
        reasons: dict[str, list[str]] = {}
        # Sin selección se sigue NDVI, como informa la API de parcelas.
        followed = list(field.selected_indices or ["ndvi"])
        indices = [index for index in DROP_INDICES if index in followed]
        if not indices:
            skip(
                "caida_indice",
                field,
                f"Ningún índice que sigue la parcela ({', '.join(followed).upper()}) admite "
                f"alerta de caída (solo {', '.join(DROP_INDICES).upper()}).",
            )
        for index in indices:
            series = await repo.get_index_series(session, field.id, index)
            alert, reason = evaluate_drop(series, drop_pct, today, index.upper())
            add("caida_indice", field, index, alert)
            done("caida_indice", field, index, "", measure_drop(series, drop_pct, today)[0])
            if reason:
                reasons.setdefault(reason, []).append(index.upper())
        for reason, indices in reasons.items():
            skip("caida_indice", field, f"{', '.join(indices)}: {reason}")

        point = _point(field)
        if point is None:
            skip("helada", field, "La parcela no tiene centroide.")
        elif forecasts[point] is None:
            skip("helada", field, "No se pudo consultar el pronóstico de Open-Meteo.")
        else:
            alert, reason = evaluate_frost(forecasts[point], frost_c)
            add("helada", field, "temperature_2m_min", alert)
            measure = measure_frost(forecasts[point], frost_c)[0]
            done("helada", field, "temperature_2m_min", "°C", measure)
            if reason:
                skip("helada", field, reason)

    alerts.sort(key=lambda a: (a["severity"] != "alta", a["date"]))
    return {"alerts": alerts, "not_evaluated": skipped, "evaluated": evaluated}
