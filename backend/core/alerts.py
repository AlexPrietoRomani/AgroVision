"""
Archivo: alerts.py
Autor: Equipo AgroVisión

Descripción:
Reglas de las alertas agronómicas como funciones puras (sin BD ni red). Cada evaluador
devuelve `(alerta | None, motivo | None)`: un motivo significa que algo no se pudo
evaluar, que no es lo mismo que "sin riesgo".

Ejemplo de Integración:
    from backend.core.alerts import evaluate_drop, evaluate_frost
"""

from __future__ import annotations

import datetime as dt
import math

# NDWI queda fuera: cruza el cero y una caída porcentual no tiene sentido.
DROP_INDICES = ("ndvi", "evi", "savi", "ndre")
FORECAST_DAYS = 7
_MAX_AGE_DAYS = 45
_BASELINE_DAYS = 120
_MIN_BASELINE = 3


def measure_drop(
    series: list[dict], drop_pct: float, today: dt.date
) -> tuple[dict | None, str | None]:
    """
    Compara la última observación de un índice con la media de los 120 días anteriores.

    Args:
        series (list[dict]): Puntos con 'date' y 'mean_value'.
        drop_pct (float): Caída porcentual que dispara la alerta.
        today (dt.date): Fecha de referencia para la antigüedad.

    Returns:
        tuple: (medida con date, value, reference, threshold y drop; motivo de no evaluación).
    """
    points = sorted(
        (dt.date.fromisoformat(str(p["date"])[:10]), float(p["mean_value"]))
        for p in series
        if p.get("mean_value") is not None and math.isfinite(p["mean_value"])
    )
    if not points:
        return None, "Sin observaciones."
    day, value = points[-1]
    if (today - day).days > _MAX_AGE_DAYS:
        return None, f"La última observación ({day}) tiene más de {_MAX_AGE_DAYS} días."
    start = day - dt.timedelta(days=_BASELINE_DAYS)
    previous = [v for d, v in points if start <= d < day]
    if len(previous) < _MIN_BASELINE:
        return None, (
            f"Se necesitan al menos {_MIN_BASELINE} observaciones en los "
            f"{_BASELINE_DAYS} días anteriores a la última."
        )
    reference = sum(previous) / len(previous)
    if reference <= 0:
        return None, "La media de referencia es cero o negativa."
    return {
        "date": day.isoformat(),
        "value": round(value, 4),
        "reference": round(reference, 4),
        "threshold": round(reference * (1 - drop_pct / 100), 4),
        # Redondeo: sin él, una caída justo en el umbral se pierde por la coma flotante.
        "drop": round((reference - value) / reference * 100, 6),
    }, None


def evaluate_drop(
    series: list[dict], drop_pct: float, today: dt.date, label: str = "NDVI"
) -> tuple[dict | None, str | None]:
    """
    Alerta si el índice cae `drop_pct` % o más (el doble es severidad alta).

    Returns:
        tuple: (alerta sin parcela ni tipo, motivo de no evaluación).
    """
    measure, reason = measure_drop(series, drop_pct, today)
    if measure is None or measure["drop"] < drop_pct:
        return None, reason
    drop, value, reference = measure["drop"], measure["value"], measure["reference"]
    day = measure["date"]
    return {
        "severity": "alta" if drop >= 2 * drop_pct else "media",
        "date": day,
        "value": value,
        "unit": "",
        "threshold": measure["threshold"],
        "reference": reference,
        "message": (
            f"{label} cayó {drop:.1f} % respecto a la media de los {_BASELINE_DAYS} días "
            f"previos ({value:.3f} frente a {reference:.3f}, {day}). Puede ser estacional o "
            "por cosecha: no es un diagnóstico, confírmalo en campo."
        ),
    }, None


def measure_frost(payload: object, frost_c: float) -> tuple[dict | None, str | None]:
    """
    Resume el pronóstico diario de Open-Meteo: mínima más baja y días bajo el umbral.

    Un día sin dato no oculta los demás: puede haber a la vez medida y motivo.

    Args:
        payload (object): Respuesta JSON de `/v1/forecast` (no se confía en su forma).
        frost_c (float): Mínima prevista (°C) a partir de la cual se alerta.

    Returns:
        tuple: (medida con date, value, threshold, days y days_below; motivo).
    """
    try:
        daily = payload["daily"]
        days = [
            (dt.date.fromisoformat(day), float(temp))
            for day, temp in zip(daily["time"], daily["temperature_2m_min"], strict=True)
            if isinstance(temp, int | float) and math.isfinite(temp)
        ]
    except (KeyError, TypeError, ValueError):
        return None, "Open-Meteo devolvió una respuesta inesperada."
    reason = None
    if len(days) < FORECAST_DAYS:
        reason = f"Pronóstico incompleto: {len(days)} de {FORECAST_DAYS} días con dato."
    if not days:
        return None, reason
    minimum, day = min((temp, day) for day, temp in days)
    return {
        "date": day.isoformat(),
        "value": minimum,
        "threshold": frost_c,
        "days": len(days),
        "days_below": sum(temp <= frost_c for _, temp in days),
    }, reason


def evaluate_frost(payload: object, frost_c: float) -> tuple[dict | None, str | None]:
    """
    Alerta de helada con el día más frío del pronóstico, si baja del umbral.

    Returns:
        tuple: (alerta sin parcela ni tipo, motivo de no evaluación).
    """
    measure, reason = measure_frost(payload, frost_c)
    if measure is None or not measure["days_below"]:
        return None, reason
    minimum, day = measure["value"], measure["date"]
    return {
        "severity": "alta" if minimum <= 0 else "media",
        "date": day,
        "value": minimum,
        "unit": "°C",
        "threshold": frost_c,
        "reference": None,
        "message": (
            f"Mínima prevista de {minimum:g} °C el {day}; {measure['days_below']} de "
            f"{measure['days']} días con mínima de {frost_c:g} °C o menos."
        ),
    }, reason
