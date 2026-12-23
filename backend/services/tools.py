"""
Archivo: tools.py
Fecha de modificación: 03/06/2026
Autor: Equipo AgroVisión

Descripción:
Herramientas tipadas del agente RAG (function calling). El LLM no inventa datos: decide
qué función llamar y nuestro código la ejecuta contra la BD / clima real y devuelve el
resultado para que redacte. Herramientas de consulta (tendencia de índices, clima y
densidad, esta última en desarrollo) y de visualización (gráfica, tabla, comparación,
mapa, resumen y alertas), que además devuelven un artefacto para la UI. El modelo solo elige
parcelas, variables y fechas: los valores salen siempre de la BD o de Open-Meteo.

Alineación de series: los índices tienen un punto por pasada del satélite y el clima es
mensual (fechado el día 1). El eje `x` es la unión ordenada de las fechas y cada serie
vale `null` donde no tiene dato propio; no se interpola ni se repite el valor mensual.
Cuando hay clima, el rango se amplía a meses completos; si incluye el mes en curso, se
declara que ese mes está incompleto.

Acciones Principales:
    - Define `TOOLS_SCHEMA` (JSON-Schema) y `TOOL_DISPATCH` (name -> coroutine).

Estructura Interna:
    - `_describe_trend`: formateo puro de la tendencia NDVI (testeable sin BD).
    - `get_vegetation_index_trend` / `get_weather_context` / `get_field_planting_density`.
    - `mostrar_grafica` / `mostrar_tabla` / `comparar_parcelas` / `mostrar_mapa` /
      `resumen_parcela` / `ver_alertas`: devuelven (texto para el modelo, artefacto).

Entradas / Dependencias:
    - `backend.db.repositories`, `backend.services.weather`.

Salidas / Efectos:
    - Lecturas a la BD del usuario y a Open-Meteo.

Ejemplo de Integración:
    from backend.services.tools import TOOLS_SCHEMA, TOOL_DISPATCH
"""

from __future__ import annotations

import datetime as dt

from dateutil.relativedelta import relativedelta
from sqlalchemy.ext.asyncio import AsyncSession

from backend.core.schemas import VALID_SATELLITE_INDICES
from backend.db import repositories as repo
from backend.services import alerts, weather

_VARIABLES: dict[str, tuple[str, str]] = {
    **{index: (index.upper(), "") for index in VALID_SATELLITE_INDICES},
    "temp_mean_c": ("Temperatura media", "°C"),
    "precip_mm": ("Precipitación", "mm"),
}
_MAX_POINTS = 400
_MAX_ROWS = 100
_MAX_PARCELS = 6
_MAX_ALERT_LINES = 20
EMPTY_VALUES = ("", "none", "null")


def _in_range(date_value: object, start: str | None, end: str | None) -> bool:
    """Indica si una fecha (date o str) cae dentro de [start, end] (ISO) si se dan."""
    day = str(date_value)[:10]
    if start and day < start[:10]:
        return False
    return not (end and day > end[:10])


def _describe_trend(field_name: str, series: list[dict], index_label: str = "NDVI") -> str:
    """
    Redacta la tendencia de un índice espectral (función pura).

    Args:
        field_name (str): Nombre de la parcela.
        series (list[dict]): Puntos con 'date' y 'mean_value' ordenados por fecha.
        index_label (str): Nombre legible del índice (ej. "NDVI", "EVI").

    Returns:
        str: Texto con la tendencia (descenso/incremento/estable) y los extremos.
    """
    valid = [p for p in series if p.get("mean_value") is not None]
    if len(valid) < 2:
        return (
            f"Datos insuficientes de {index_label} para '{field_name}' "
            f"(se necesitan ≥2 observaciones)."
        )
    first, last = valid[0], valid[-1]
    delta = last["mean_value"] - first["mean_value"]
    trend = "estable" if abs(delta) < 0.02 else ("descenso" if delta < 0 else "incremento")
    return (
        f"{index_label} de '{field_name}': {trend} de {delta:+.2f} entre {str(first['date'])[:10]} "
        f"({first['mean_value']:.2f}) y {str(last['date'])[:10]} ({last['mean_value']:.2f}), "
        f"media {sum(p['mean_value'] for p in valid) / len(valid):.3f}. "
        f"Observaciones: {len(valid)}."
    )


async def get_vegetation_index_trend(
    session: AsyncSession,
    field_name: str,
    start_date: str | None = None,
    end_date: str | None = None,
    index: str = "ndvi",
) -> str:
    """Tendencia de un índice de una parcela entre dos fechas (usa vegetation_indices)."""
    field = await repo.get_field_by_name(session, field_name)
    if field is None:
        return f"No encontré la parcela '{field_name}'."
    series = await repo.get_index_series(session, field.id, index)
    in_range = [p for p in series if _in_range(p["date"], start_date, end_date)]
    return _describe_trend(field_name, in_range, index.upper())


async def get_weather_context(
    session: AsyncSession,
    field_name: str,
    start_date: str | None = None,
    end_date: str | None = None,
) -> str:
    """Resumen agroclimático de una parcela (clima de Open-Meteo en su centroide)."""
    field = await repo.get_field_by_name(session, field_name)
    if field is None:
        return f"No encontré la parcela '{field_name}'."
    start_date, end_date, partial = _full_months(*_window(start_date, end_date))
    series = await weather.weather_series(session, field.id, start_date, end_date)
    if not series:
        return f"Sin datos climáticos para '{field_name}' en el rango."
    total_precip = round(sum(p["precip_mm"] for p in series), 1)
    temps = [p["temp_mean_c"] for p in series if p["temp_mean_c"] is not None]
    avg_temp = round(sum(temps) / len(temps), 1) if temps else None
    return (
        f"Clima de '{field_name}' ({start_date} a {end_date}){partial}: precipitación acumulada "
        f"{total_precip} mm, temperatura media {avg_temp} °C sobre {len(series)} meses."
    )


async def get_field_planting_density(session: AsyncSession, field_name: str) -> str:
    """Densidad de siembra de una parcela (en desarrollo: depende del módulo de Conteo)."""
    field = await repo.get_field_by_name(session, field_name)
    if field is None:
        return f"No encontré la parcela '{field_name}'."
    area = f"{field.area_ha:.2f} ha" if field.area_ha else "área desconocida"
    return (
        f"La parcela '{field_name}' mide {area}. La densidad de plantas aún no está "
        "disponible: el módulo de conteo por dron está en desarrollo."
    )


def _window(start: str | None, end: str | None) -> tuple[str, str]:
    """Rango de las visualizaciones: por defecto 12 meses; nunca más allá de hoy."""
    today = dt.date.today()
    last = min(dt.date.fromisoformat(end), today) if end else today
    return start or (last - relativedelta(months=12)).isoformat(), last.isoformat()


def _full_months(start: str, end: str) -> tuple[str, str, str]:
    """Amplía el rango a meses completos (el clima es mensual) y declara el mes en curso."""
    today = dt.date.today()
    month_end = dt.date.fromisoformat(end) + relativedelta(day=31)
    last = min(month_end, today)
    partial = f" (clima de {last:%Y-%m} parcial, hasta {last})" if month_end >= today else ""
    return f"{start[:7]}-01", last.isoformat(), partial


def _range(start: str | None, end: str | None, variables: list[str]) -> tuple[str, str, str]:
    """(inicio, fin, rango para el título) según las variables pedidas."""
    first, last = _window(start, end)
    partial = ""
    if any(v not in VALID_SATELLITE_INDICES for v in variables):
        first, last, partial = _full_months(first, last)
    return first, last, f"{first} a {last}{partial}"


async def _find_fields(session: AsyncSession, names: list[str]) -> list | str:
    """Devuelve las parcelas pedidas, o el texto de error de la primera que no exista."""
    found = {}
    for name in names:
        field = await repo.get_field_by_name(session, name)
        if field is None:
            return f"No encontré la parcela '{name}'."
        found[field.id] = field
    return list(found.values())


async def _field_data(
    session: AsyncSession, field_id: object, variables: list[str], start: str, end: str
) -> dict[str, dict[str, float]]:
    """Lee {variable: {fecha: valor}} de la BD (índices) y de la serie mensual de clima."""
    monthly: list[dict] = []
    if any(v not in VALID_SATELLITE_INDICES for v in variables):
        monthly = await weather.weather_series(session, field_id, start, end)
    data = {}
    for variable in variables:
        if variable in VALID_SATELLITE_INDICES:
            rows = await repo.get_index_series(session, field_id, variable)
            data[variable] = {
                str(row["date"])[:10]: float(row["mean_value"])
                for row in rows
                if row["mean_value"] is not None and _in_range(row["date"], start, end)
            }
        else:
            data[variable] = {p["date"]: p[variable] for p in monthly if p[variable] is not None}
    return data


def _stats(label: str, points: list[tuple[str, float]]) -> str:
    """Resumen de una serie para el modelo (no recibe todos los puntos)."""
    if not points:
        return f"{label}: sin datos."
    values = [value for _, value in points]
    mean = sum(values) / len(values)
    return (
        f"{label}: {len(points)} datos, {points[0][1]:.2f} ({points[0][0]}) a "
        f"{points[-1][1]:.2f} ({points[-1][0]}), media {mean:.3f}, "
        f"mín {min(values):.2f}, máx {max(values):.2f}."
    )


def _chart(title: str, series: list[tuple[str, str, str, dict]]) -> str | tuple[str, dict]:
    """Arma la gráfica a partir de (etiqueta, unidad, tipo, {fecha: valor})."""
    x = sorted({day for *_, points in series for day in points})
    if not x:
        return f"Sin datos para {title}."
    if len(x) > _MAX_POINTS:
        title += f" (últimos {_MAX_POINTS} de {len(x)} puntos)"
        x = x[-_MAX_POINTS:]
    chart = {
        "type": "chart",
        "title": title,
        "kind": "bar" if all(kind == "bar" for _, _, kind, _ in series) else "line",
        "x": x,
        "series": [
            {"label": label, "unit": unit, "kind": kind, "data": [points.get(d) for d in x]}
            for label, unit, kind, points in series
        ],
    }
    stats = " ".join(
        _stats(label, [(d, points[d]) for d in x if d in points]) for label, _, _, points in series
    )
    return f"Gráfica mostrada al usuario: {title}. {stats}", chart


def _series_spec(label: str, variable: str, points: dict) -> tuple[str, str, str, dict]:
    return label, _VARIABLES[variable][1], "bar" if variable == "precip_mm" else "line", points


async def mostrar_grafica(
    session: AsyncSession,
    field_name: str,
    variables: list[str],
    start_date: str | None = None,
    end_date: str | None = None,
) -> str | tuple[str, dict]:
    """Gráfica de una o varias variables de una parcela."""
    fields = await _find_fields(session, [field_name])
    if isinstance(fields, str):
        return fields
    variables = list(dict.fromkeys(variables))
    start, end, period = _range(start_date, end_date, variables)
    data = await _field_data(session, fields[0].id, variables, start, end)
    labels = ", ".join(_VARIABLES[v][0] for v in variables)
    return _chart(
        f"{labels} de {fields[0].name}, {period}",
        [_series_spec(_VARIABLES[v][0], v, data[v]) for v in variables],
    )


async def comparar_parcelas(
    session: AsyncSession,
    field_names: list[str],
    variable: str,
    start_date: str | None = None,
    end_date: str | None = None,
) -> str | tuple[str, dict]:
    """Gráfica de una variable con una serie por parcela."""
    fields = await _find_fields(session, field_names)
    if isinstance(fields, str):
        return fields
    start, end, period = _range(start_date, end_date, [variable])
    series = []
    for field in fields:
        data = await _field_data(session, field.id, [variable], start, end)
        series.append(_series_spec(field.name, variable, data[variable]))
    return _chart(f"{_VARIABLES[variable][0]} por parcela, {period}", series)


async def mostrar_tabla(
    session: AsyncSession,
    field_names: list[str],
    variables: list[str],
    start_date: str | None = None,
    end_date: str | None = None,
) -> str | tuple[str, dict]:
    """Tabla parcela-fecha-variables."""
    fields = await _find_fields(session, field_names)
    if isinstance(fields, str):
        return fields
    variables = list(dict.fromkeys(variables))
    start, end, period = _range(start_date, end_date, variables)
    rows: list[list] = []
    for field in fields:
        data = await _field_data(session, field.id, variables, start, end)
        for day in sorted({day for points in data.values() for day in points}):
            rows.append([field.name, day, *(data[v].get(day) for v in variables)])
    if not rows:
        return "Sin datos para la tabla en ese rango."
    title = f"Datos de {', '.join(f.name for f in fields)}, {period}"
    if len(rows) > _MAX_ROWS:
        title += f" (últimas {_MAX_ROWS} de {len(rows)} filas)"
        rows = sorted(sorted(rows, key=lambda r: r[1])[-_MAX_ROWS:], key=lambda r: r[:2])
    stats = [
        _stats(
            f"{field.name} {_VARIABLES[v][0]}",
            [(r[1], r[i]) for r in rows if r[0] == field.name and r[i] is not None],
        )
        for field in fields
        for i, v in enumerate(variables, start=2)
    ]
    columns = ["Parcela", "Fecha"] + [
        f"{label} ({unit})" if unit else label for label, unit in map(_VARIABLES.get, variables)
    ]
    table = {"type": "table", "title": title, "columns": columns, "rows": rows}
    return f"Tabla mostrada al usuario: {title}. {' '.join(stats)}", table


async def mostrar_mapa(session: AsyncSession, field_names: list[str]) -> str | tuple[str, dict]:
    """Resalta parcelas en el mapa."""
    fields = await _find_fields(session, field_names)
    if isinstance(fields, str):
        return fields
    title = f"Mapa: {', '.join(f.name for f in fields)}"
    artifact = {"type": "map", "title": title, "field_ids": [str(f.id) for f in fields]}
    return f"Mapa mostrado al usuario: {title}.", artifact


async def resumen_parcela(session: AsyncSession, field_name: str) -> str | tuple[str, dict]:
    """Ficha de una parcela: atributos registrados y último valor de cada índice."""
    fields = await _find_fields(session, [field_name])
    if isinstance(fields, str):
        return fields
    field = await repo.get_field(session, fields[0].id)
    attributes = {
        "Área (ha)": round(float(field.area_ha), 2) if field.area_ha else None,
        "Cultivo": field.crop_variety,
        "Tipo de suelo": field.soil_type,
        "Riego": field.irrigation_system,
        "Fecha de plantación": str(field.plantation_date) if field.plantation_date else None,
        "Número de plantas": field.num_plants,
    }
    rows = [[key, value] for key, value in attributes.items() if value is not None]
    for index in VALID_SATELLITE_INDICES:
        series = await repo.get_index_series(session, fields[0].id, index)
        if series:
            last = series[-1]
            rows.append(
                [f"{index.upper()} ({str(last['date'])[:10]})", round(last["mean_value"], 3)]
            )
    title = f"Resumen de {fields[0].name}"
    text = "; ".join(f"{key}: {value}" for key, value in rows)
    table = {"type": "table", "title": title, "columns": ["Dato", "Valor"], "rows": rows}
    return f"Ficha mostrada al usuario: {title}. {text}", table


def _alert_lines(fields: list, result: dict) -> list[str]:
    """
    Una línea por parcela y tipo, diciendo si se evaluó y con qué resultado.

    Sin esto el modelo confunde "sin alerta" con "no evaluado", o el pronóstico con el pasado.
    Primero las alertas y luego lo no evaluado: el tope solo recorta lo que está bien.
    """
    ranked: list[tuple[int, str]] = []
    for field in fields:
        for kind in ("helada", "caida_indice"):
            measures, severity, missing = (
                [x for x in result[key] if x["field_id"] == str(field.id) and x["type"] == kind]
                for key in ("evaluated", "alerts", "not_evaluated")
            )
            level = {x["variable"]: f"ALERTA {x['severity']}" for x in severity}
            parts = []
            for m in measures:
                if kind == "helada":
                    parts.append(
                        f"mínima prevista {m['value']:g} °C el {m['date']} ({m['days']} días con "
                        f"dato, {m['days_below']} bajo el umbral), umbral {m['threshold']:g} °C: "
                        f"{level.get(m['variable'], 'sin riesgo')}"
                    )
                else:
                    parts.append(
                        f"{m['variable'].upper()} {m['value']:.3f} el {m['date']}, referencia "
                        f"{m['reference']:.3f}, umbral {m['threshold']:.3f}: "
                        f"{level.get(m['variable'], 'sin alerta')}"
                    )
            parts += [f"No evaluado: {x['reason']}" for x in missing]
            label = (
                "Helada (pronóstico, próximos 7 días)" if kind == "helada" else "Caída de índices"
            )
            rank = 0 if severity else 1 if missing else 2
            ranked.append((rank, f"{field.name} — {label}: {'; '.join(parts)}"))
    return [line for _, line in sorted(ranked, key=lambda item: item[0])]


async def ver_alertas(
    session: AsyncSession, field_name: str | None = None
) -> str | tuple[str, dict]:
    """Alertas de caída de índice y helada de una parcela o de todas."""
    fields = await _find_fields(session, [field_name]) if field_name else None
    # Hay modelos que escriben "None" como texto: es "sin parcela" salvo que una se llame así.
    if isinstance(fields, str) and field_name.lower() in EMPTY_VALUES:
        field_name = fields = None
    if isinstance(fields, str):
        return fields
    if fields is None:
        fields = await repo.list_fields(session)
    if not fields:
        return "No hay parcelas registradas: no se evaluó ninguna alerta."
    result = await alerts.build_alerts(session, fields)

    lines = _alert_lines(fields, result)
    hidden = len(lines) - _MAX_ALERT_LINES
    text = f"Alertas evaluadas el {dt.date.today()}: " + " | ".join(lines[:_MAX_ALERT_LINES])
    if hidden > 0:
        text += f" (y {hidden} más)"
    if any(a["type"] == "caida_indice" for a in result["alerts"]):
        text += " Las caídas pueden ser estacionales o por cosecha: no son un diagnóstico."
    if result["not_evaluated"]:
        text += " Lo no evaluado no significa que esté bien."
    found = result["alerts"]
    if not found:
        return text
    rows = [
        [
            a["field_name"],
            "Helada (°C)" if a["type"] == "helada" else f"Caída de {a['variable'].upper()}",
            a["severity"],
            a["date"],
            a["value"],
            a["threshold"],
        ]
        for a in found
    ]
    title = f"Alertas de {', '.join(f.name for f in fields)}" if field_name else "Alertas"
    if len(rows) > _MAX_ROWS:
        title += f" ({_MAX_ROWS} de {len(rows)})"
        rows = rows[:_MAX_ROWS]
    columns = ["Parcela", "Tipo", "Severidad", "Fecha", "Valor", "Umbral"]
    return text, {"type": "table", "title": title, "columns": columns, "rows": rows}


_NAME = {"type": "string", "description": "Nombre de la parcela"}
_START = {"type": "string", "description": "Inicio YYYY-MM-DD (opcional)"}
_END = {"type": "string", "description": "Fin YYYY-MM-DD (opcional)"}
_VARIABLE = {"type": "string", "enum": list(_VARIABLES)}


def _list(items: dict, maximum: int, minimum: int = 1) -> dict:
    return {"type": "array", "items": items, "minItems": minimum, "maxItems": maximum}


def _nullable(spec: dict) -> dict:
    """Los modelos mandan null en lo opcional; sin admitirlo, Groq rechaza la llamada."""
    enum = {"enum": [*spec["enum"], None]} if "enum" in spec else {}
    return {**spec, **enum, "type": [spec["type"], "null"]}


def _tool(name: str, description: str, required: list[str], **properties: dict) -> dict:
    properties = {k: v if k in required else _nullable(v) for k, v in properties.items()}
    parameters = {"type": "object", "properties": properties, "required": required}
    return {
        "type": "function",
        "function": {"name": name, "description": description, "parameters": parameters},
    }


_DATES = {"start_date": _START, "end_date": _END}

TOOLS_SCHEMA: list[dict] = [
    _tool(
        "get_vegetation_index_trend",
        "Tendencia de un índice de vegetación de una parcela (por defecto NDVI).",
        ["field_name"],
        field_name=_NAME,
        index={"type": "string", "enum": list(VALID_SATELLITE_INDICES)},
        **_DATES,
    ),
    _tool(
        "get_weather_context",
        "Resumen agroclimático (precipitación y temperatura) de una parcela.",
        ["field_name"],
        field_name=_NAME,
        **_DATES,
    ),
    _tool(
        "get_field_planting_density",
        "Densidad de siembra (pl/Ha) de una parcela. En desarrollo.",
        ["field_name"],
        field_name=_NAME,
    ),
    _tool(
        "mostrar_grafica",
        "Muestra al usuario la evolución de variables de UNA parcela (12 meses por defecto).",
        ["field_name", "variables"],
        field_name=_NAME,
        variables=_list(_VARIABLE, _MAX_PARCELS),
        **_DATES,
    ),
    _tool(
        "comparar_parcelas",
        "Muestra al usuario una gráfica de UNA variable para varias parcelas.",
        ["field_names", "variable"],
        field_names=_list(_NAME, _MAX_PARCELS, minimum=2),
        variable=_VARIABLE,
        **_DATES,
    ),
    _tool(
        "mostrar_tabla",
        "Muestra al usuario una tabla de datos por parcela y fecha.",
        ["field_names", "variables"],
        field_names=_list(_NAME, _MAX_PARCELS),
        variables=_list(_VARIABLE, len(_VARIABLES)),
        **_DATES,
    ),
    _tool(
        "mostrar_mapa",
        "Muestra al usuario las parcelas en el mapa.",
        ["field_names"],
        field_names=_list(_NAME, 20),
    ),
    _tool(
        "resumen_parcela",
        "Muestra al usuario la ficha de una parcela y sus últimos índices.",
        ["field_name"],
        field_name=_NAME,
    ),
    _tool(
        "ver_alertas",
        "Alertas de caída de índices y riesgo de helada (7 días). Sin parcela: todas.",
        [],
        field_name=_NAME,
    ),
]

TOOL_DISPATCH = {
    tool.__name__: tool
    for tool in (
        get_vegetation_index_trend,
        get_weather_context,
        get_field_planting_density,
        mostrar_grafica,
        comparar_parcelas,
        mostrar_tabla,
        mostrar_mapa,
        resumen_parcela,
        ver_alertas,
    )
}
