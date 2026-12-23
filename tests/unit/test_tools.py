"""
Archivo: test_tools.py
Fecha de modificación: 03/06/2026
Autor: Equipo AgroVisión

Descripción:
Pruebas unitarias de las herramientas del agente: el esquema de function calling y el
formateo puro de la tendencia NDVI.

Ejecución:
    uv run python -m pytest tests/unit/test_tools.py
"""

from __future__ import annotations

import json
from types import SimpleNamespace

import pytest

from backend.services import tools
from backend.services.agent import _parse_args
from backend.services.tools import TOOLS_SCHEMA, _describe_trend, _in_range


def test_esquema_y_despacho_coinciden() -> None:
    """Cada herramienta declarada tiene implementación y exige elegir parcela(s), salvo alertas."""
    names = {t["function"]["name"] for t in TOOLS_SCHEMA}
    assert names == set(tools.TOOL_DISPATCH) and len(names) == 9
    for tool in TOOLS_SCHEMA:
        if tool["function"]["name"] == "ver_alertas":
            assert not tool["function"]["parameters"]["required"]
            continue
        assert {"field_name", "field_names"} & set(tool["function"]["parameters"]["required"])


def test_describe_trend_descenso() -> None:
    """Una serie que baja se describe como 'descenso' con el delta correcto."""
    series = [
        {"date": "2026-01-01", "mean_value": 0.80},
        {"date": "2026-03-01", "mean_value": 0.70},
    ]
    out = _describe_trend("Lote A", series)
    assert "descenso" in out
    assert "Lote A" in out
    assert "-0.10" in out


def test_describe_trend_estable() -> None:
    """Un cambio menor a 0.02 se considera 'estable'."""
    series = [
        {"date": "2026-01-01", "mean_value": 0.70},
        {"date": "2026-03-01", "mean_value": 0.71},
    ]
    assert "estable" in _describe_trend("Lote A", series)


def test_describe_trend_insuficiente() -> None:
    """Con menos de 2 observaciones se reporta datos insuficientes."""
    assert "insuficientes" in _describe_trend("Lote A", [{"date": "2026-01-01", "mean_value": 0.7}])


def test_in_range() -> None:
    """El filtro de rango respeta los límites ISO."""
    assert _in_range("2026-03-01", "2026-01-01", "2026-12-31")
    assert not _in_range("2025-12-01", "2026-01-01", None)
    assert _in_range("2026-03-01", None, None)


@pytest.mark.asyncio
async def test_clima_consulta_la_serie_de_la_parcela(monkeypatch: pytest.MonkeyPatch) -> None:
    """La herramienta de clima usa la firma real de `weather_series` (sesión, id, rango)."""
    session = object()

    async def get_field_by_name(_session: object, _name: str) -> SimpleNamespace:
        return SimpleNamespace(id="f1")

    async def weather_series(s: object, field_id: str, start: str, end: str) -> list[dict]:
        assert (s, field_id, start, end) == (session, "f1", "2026-01-01", "2026-02-28")
        return [{"precip_mm": 3.0, "temp_mean_c": 20.0}]

    monkeypatch.setattr(tools.repo, "get_field_by_name", get_field_by_name)
    monkeypatch.setattr(tools.weather, "weather_series", weather_series)

    out = await tools.get_weather_context(session, "Lote A", "2026-01-01", "2026-02-28")

    assert "3.0 mm" in out


def test_todo_parametro_opcional_admite_null() -> None:
    """Los modelos mandan null en lo opcional: un esquema solo de texto hace fallar a Groq."""
    for tool in TOOLS_SCHEMA:
        parameters = tool["function"]["parameters"]
        for name, spec in parameters["properties"].items():
            where = f"{tool['function']['name']}.{name}"
            nullable = isinstance(spec["type"], list) and "null" in spec["type"]
            assert nullable == (name not in parameters["required"]), where
            if "enum" in spec:
                assert (None in spec["enum"]) == nullable, where


@pytest.mark.parametrize("empty", [None, "", "none", "NULL", "None"])
def test_opcionales_vacios_se_ignoran(empty: str | None) -> None:
    raw = json.dumps(
        {"field_name": "Lote A", "index": empty, "start_date": empty, "end_date": empty}
    )
    assert _parse_args("get_vegetation_index_trend", raw) == {"field_name": "Lote A"}


def test_obligatorios_no_se_descartan_y_el_enum_sigue_validando() -> None:
    assert _parse_args("resumen_parcela", '{"field_name": "None"}') == {"field_name": "None"}
    with pytest.raises(ValueError, match="solo admite: ndvi"):
        _parse_args("get_vegetation_index_trend", '{"field_name": "A", "index": "xyz"}')
    with pytest.raises(TypeError):
        _parse_args("resumen_parcela", '{"field_name": null}')
