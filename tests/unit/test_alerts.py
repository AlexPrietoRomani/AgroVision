"""Alertas agronómicas: reglas puras, pronóstico de Open-Meteo, endpoint y herramienta."""

from __future__ import annotations

import datetime as dt
from collections.abc import Iterator
from types import SimpleNamespace

import httpx
import pytest
from fastapi.testclient import TestClient

from backend.api.deps import get_db
from backend.core.alerts import evaluate_drop, evaluate_frost
from backend.main import create_app
from backend.services import alerts, tools

TODAY = dt.date.today()
FIELD_A = "11111111-1111-1111-1111-111111111111"
FIELD_B = "22222222-2222-2222-2222-222222222222"


def _series(current: float, previous: tuple[float, ...] = (0.8, 0.8, 0.8), age: int = 5):
    last = TODAY - dt.timedelta(days=age)
    points = [
        {"date": last - dt.timedelta(days=30 * (i + 1)), "mean_value": value}
        for i, value in enumerate(previous)
    ]
    return [*reversed(points), {"date": last, "mean_value": current}]


def _days(*temps: float | None) -> dict:
    times = [(TODAY + dt.timedelta(days=i)).isoformat() for i in range(len(temps))]
    return {"daily": {"time": times, "temperature_2m_min": list(temps)}}


@pytest.mark.parametrize(
    ("current", "severity"),
    [(0.681, None), (0.68, "media"), (0.561, "media"), (0.56, "alta"), (0.9, None)],
)
def test_caida_en_los_limites_exactos(current: float, severity: str | None) -> None:
    alert, reason = evaluate_drop(_series(current), 15, TODAY)
    assert reason is None
    assert (alert and alert["severity"]) == severity


def test_caida_informa_valor_referencia_y_umbral() -> None:
    alert, _ = evaluate_drop(_series(0.6), 15, TODAY)
    assert (alert["value"], alert["reference"], alert["threshold"]) == (0.6, 0.8, 0.68)
    assert alert["date"] == (TODAY - dt.timedelta(days=5)).isoformat()


@pytest.mark.parametrize(
    ("series", "fragment"),
    [
        ([], "Sin observaciones"),
        (_series(0.1, previous=(0.8, 0.8)), "al menos 3"),
        (_series(0.1, age=46), "más de 45 días"),
        (_series(0.1, previous=(0.0, 0.0, 0.0)), "cero o negativa"),
        (_series(0.1, previous=(-0.2, -0.1, -0.3)), "cero o negativa"),
    ],
)
def test_caida_no_evaluada(series: list[dict], fragment: str) -> None:
    alert, reason = evaluate_drop(series, 15, TODAY)
    assert alert is None and fragment in reason


def test_observacion_de_45_dias_todavia_vale() -> None:
    assert evaluate_drop(_series(0.1, age=45), 15, TODAY)[1] is None


def test_solo_cuentan_las_observaciones_de_los_120_dias_previos() -> None:
    series = _series(0.1, previous=(0.8, 0.8))
    old = {"date": series[-1]["date"] - dt.timedelta(days=121), "mean_value": 0.8}
    assert "al menos 3" in evaluate_drop([old, *series], 15, TODAY)[1]
    old["date"] += dt.timedelta(days=1)
    assert evaluate_drop([old, *series], 15, TODAY)[1] is None


@pytest.mark.parametrize(
    ("minimum", "severity"), [(2.1, None), (2.0, "media"), (0.1, "media"), (0.0, "alta")]
)
def test_helada_en_los_limites(minimum: float, severity: str | None) -> None:
    alert, reason = evaluate_frost(_days(9, 9, 9, minimum, 9, 9, 9), 2)
    assert reason is None
    assert (alert and alert["severity"]) == severity


def test_helada_una_alerta_con_el_dia_mas_frio_y_cuantos_cumplen() -> None:
    alert, _ = evaluate_frost(_days(9, 1.5, -1, 2, 9, 9, 9), 2)
    assert (alert["value"], alert["threshold"], alert["reference"]) == (-1, 2, None)
    assert alert["date"] == (TODAY + dt.timedelta(days=2)).isoformat()
    assert "3 de 7 días" in alert["message"]


@pytest.mark.parametrize(
    "payload",
    [
        {},
        [],
        {"daily": {"time": [], "temperature_2m_min": []}},
        {"daily": {"time": ["mal"], "temperature_2m_min": [1]}},
        _days(None, None, None, None, None, None, None),
        _days(9, 9, 9, "frío", 9, 9, 9),
        _days(9, 9, 9),
    ],
)
def test_pronostico_raro_no_es_sin_riesgo(payload: object) -> None:
    alert, reason = evaluate_frost(payload, 2)
    assert alert is None and reason


def test_un_dia_nulo_no_oculta_la_helada_de_los_demas() -> None:
    alert, reason = evaluate_frost(_days(9, -2, None, 9, 9, 9, 9), 2)
    assert alert["severity"] == "alta" and reason


def _field(
    field_id: str,
    name: str,
    lat: float = -8.11,
    lon: float = -79.03,
    selected: list[str] | None = None,
):
    selected = ["ndvi", "evi", "savi", "ndre", "ndwi"] if selected is None else selected
    return SimpleNamespace(id=field_id, name=name, lat=lat, lon=lon, selected_indices=selected)


@pytest.fixture
def world(monkeypatch: pytest.MonkeyPatch) -> Iterator[SimpleNamespace]:
    state = SimpleNamespace(
        fields=[_field(FIELD_A, "Lote A")],
        series={(FIELD_A, "ndvi"): _series(0.4)},
        requests=[],
        forecast=httpx.Response(200, json=_days(9, 9, 9, 1, 9, 9, 9)),
    )

    def handler(request: httpx.Request) -> httpx.Response:
        state.requests.append(request)
        if isinstance(state.forecast, Exception):
            raise state.forecast
        return state.forecast

    real_client = httpx.AsyncClient
    monkeypatch.setattr(
        alerts.httpx,
        "AsyncClient",
        lambda **kw: real_client(transport=httpx.MockTransport(handler), **kw),
    )

    async def list_fields(_session: object) -> list:
        return state.fields

    async def get_field_by_name(_session: object, name: str):
        return next((f for f in state.fields if f.name.lower() == name.lower()), None)

    async def get_index_series(_session: object, field_id: str, index: str) -> list[dict]:
        assert index != "ndwi"
        return state.series.get((str(field_id), index), [])

    for name, fake in (
        ("list_fields", list_fields),
        ("get_field_by_name", get_field_by_name),
        ("get_index_series", get_index_series),
    ):
        monkeypatch.setattr(alerts.repo, name, fake)
    alerts._CACHE.clear()
    app = create_app()
    app.dependency_overrides[get_db] = lambda: None
    state.client = TestClient(app)
    yield state
    alerts._CACHE.clear()


def test_endpoint_cumple_el_contrato_y_ordena(world: SimpleNamespace) -> None:
    response = world.client.get("/api/alerts")
    assert response.status_code == 200
    body = response.json()
    assert [(a["type"], a["severity"]) for a in body["alerts"]] == [
        ("caida_indice", "alta"),
        ("helada", "media"),
    ]
    assert set(body["alerts"][0]) == {
        "type",
        "severity",
        "field_id",
        "field_name",
        "date",
        "variable",
        "value",
        "unit",
        "threshold",
        "reference",
        "message",
    }
    assert "estacional" in body["alerts"][0]["message"]
    (missing,) = body["not_evaluated"]
    assert set(missing) == {"type", "field_id", "field_name", "reason"}
    assert missing["reason"].startswith("EVI, SAVI, NDRE:")


def test_parametros_de_open_meteo(world: SimpleNamespace) -> None:
    world.client.get("/api/alerts")
    (request,) = world.requests
    assert str(request.url).startswith("https://api.open-meteo.com/v1/forecast?")
    assert dict(request.url.params) == {
        "latitude": "-8.11",
        "longitude": "-79.03",
        "daily": "temperature_2m_min",
        "forecast_days": "7",
        "timezone": "auto",
    }
    assert request.extensions["timeout"]["read"] <= 10


def test_cache_por_coordenada_redondeada_durante_una_hora(
    world: SimpleNamespace, monkeypatch: pytest.MonkeyPatch
) -> None:
    now = [1000.0]
    monkeypatch.setattr(alerts, "_clock", lambda: now[0])
    world.fields.append(_field(FIELD_B, "Lote B", lat=-8.1101))
    world.client.get("/api/alerts")
    world.client.get("/api/alerts")
    assert len(world.requests) == 1
    now[0] += 3601
    world.client.get("/api/alerts")
    assert len(world.requests) == 2


@pytest.mark.parametrize(
    "failure",
    [
        httpx.ConnectError("sin red"),
        httpx.ReadTimeout("lento"),
        httpx.Response(429, json={"error": True}),
        httpx.Response(200, text="<html>"),
        httpx.Response(200, json=_days(None, None, None, None, None, None, None)),
    ],
)
def test_fallo_de_open_meteo_no_es_500_ni_se_cachea(world: SimpleNamespace, failure) -> None:
    world.forecast = failure
    response = world.client.get("/api/alerts")
    assert response.status_code == 200
    body = response.json()
    assert not [a for a in body["alerts"] if a["type"] == "helada"]
    assert [n for n in body["not_evaluated"] if n["type"] == "helada"]
    world.client.get("/api/alerts")
    assert len(world.requests) == 2


@pytest.mark.parametrize(
    "query",
    ["drop_pct=4.9", "drop_pct=81", "frost_c=-10.1", "frost_c=11", "frost_c=nan", "field_id=x"],
)
def test_parametros_fuera_de_rango_422(world: SimpleNamespace, query: str) -> None:
    assert world.client.get(f"/api/alerts?{query}").status_code == 422


def test_filtro_por_parcela_y_parcela_inexistente(world: SimpleNamespace) -> None:
    world.fields.append(_field(FIELD_B, "Lote B"))
    body = world.client.get(f"/api/alerts?field_id={FIELD_B}&drop_pct=80&frost_c=10").json()
    assert {x["field_name"] for x in body["alerts"] + body["not_evaluated"]} == {"Lote B"}
    missing = "33333333-3333-3333-3333-333333333333"
    assert world.client.get(f"/api/alerts?field_id={missing}").status_code == 404


@pytest.mark.asyncio
async def test_herramienta_devuelve_tabla_y_declara_lo_no_evaluado(world) -> None:
    text, table = await tools.ver_alertas(None)
    assert table["type"] == "table"
    assert table["columns"] == ["Parcela", "Tipo", "Severidad", "Fecha", "Valor", "Umbral"]
    assert [row[1] for row in table["rows"]] == ["Caída de NDVI", "Helada (°C)"]
    assert "No evaluado" in text and "EVI, SAVI, NDRE" in text


@pytest.mark.asyncio
async def test_herramienta_sin_alertas_no_dice_todo_bien(world) -> None:
    world.series = {}
    world.forecast = httpx.ConnectError("sin red")
    text = await tools.ver_alertas(None, "lote a")
    assert isinstance(text, str) and "No evaluado" in text and "no significa" in text


@pytest.mark.asyncio
async def test_herramienta_con_parcela_inexistente(world: SimpleNamespace) -> None:
    assert await tools.ver_alertas(None, "Fantasma") == "No encontré la parcela 'Fantasma'."
    assert not world.requests


def test_solo_se_evaluan_los_indices_que_la_parcela_sigue(world: SimpleNamespace) -> None:
    world.fields = [_field(FIELD_A, "Lote A", selected=["ndvi", "ndwi"])]
    body = world.client.get("/api/alerts").json()
    assert [a["variable"] for a in body["alerts"]] == ["ndvi", "temperature_2m_min"]
    assert body["not_evaluated"] == []


def test_sin_indices_admitidos_un_unico_no_evaluado(world: SimpleNamespace) -> None:
    world.fields = [_field(FIELD_A, "Lote A", selected=["ndwi"])]
    body = world.client.get("/api/alerts").json()
    (missing,) = body["not_evaluated"]
    assert missing["type"] == "caida_indice" and "NDWI" in missing["reason"]


@pytest.mark.parametrize("selected", [None, []])
def test_sin_seleccion_se_evalua_ndvi(world: SimpleNamespace, selected) -> None:
    world.fields[0].selected_indices = selected
    body = world.client.get("/api/alerts").json()
    assert [a["variable"] for a in body["alerts"]] == ["ndvi", "temperature_2m_min"]
    assert body["not_evaluated"] == []


@pytest.mark.asyncio
@pytest.mark.parametrize("empty", ["", "None", "null"])
async def test_herramienta_sin_parcela_como_texto(world: SimpleNamespace, empty: str) -> None:
    _, table = await tools.ver_alertas(None, empty)
    assert table["title"] == "Alertas"


@pytest.mark.asyncio
async def test_parcela_que_se_llama_none_se_respeta(world: SimpleNamespace) -> None:
    world.fields.append(_field(FIELD_B, "None"))
    _, table = await tools.ver_alertas(None, "none")
    assert {row[0] for row in table["rows"]} == {"None"}


def _part(text: str, start: str) -> str:
    (part,) = [p for p in text.split(" | ") if start in p]
    return part


@pytest.mark.asyncio
async def test_herramienta_dice_que_la_helada_se_evaluo_sin_riesgo(world) -> None:
    world.series = {}
    world.forecast = httpx.Response(200, json=_days(9, 8, 6, 9, 9, 9, 9))
    text = await tools.ver_alertas(None, "Lote A")
    frost, drop = _part(text, "Helada"), _part(text, "Caída")
    day = (TODAY + dt.timedelta(days=2)).isoformat()
    for fragment in ("próximos 7 días", "mínima prevista 6 °C", day, "umbral 2 °C", "sin riesgo"):
        assert fragment in frost
    assert "NDVI" not in frost and "No evaluado" not in frost
    assert "No evaluado" in drop and "Sin observaciones" in drop and "°C" not in drop


@pytest.mark.asyncio
async def test_herramienta_da_valor_y_referencia_de_la_caida_sin_alerta(world) -> None:
    world.series = {(FIELD_A, "ndvi"): _series(0.78)}
    world.fields[0].selected_indices = ["ndvi"]
    world.forecast = httpx.ConnectError("sin red")
    text = await tools.ver_alertas(None, "Lote A")
    drop = _part(text, "Caída")
    for fragment in ("NDVI 0.780", "referencia 0.800", "umbral 0.680", "sin alerta"):
        assert fragment in drop
    assert "No evaluado" in _part(text, "Helada")


@pytest.mark.asyncio
async def test_herramienta_respeta_el_tope_y_pone_primero_las_alertas(world) -> None:
    world.series = {(FIELD_B, "ndvi"): _series(0.4)}
    world.forecast = httpx.Response(200, json=_days(9, 9, 9, 9, 9, 9, 9))
    world.fields = [_field(f"id-{i}", f"P{i}") for i in range(15)] + [_field(FIELD_B, "Zeta")]
    text, _ = await tools.ver_alertas(None)
    assert "Zeta — Caída" in text.split(" | ")[0]
    assert len(text.split(" | ")) == tools._MAX_ALERT_LINES and "(y 12 más)" in text


def test_la_api_anade_lo_evaluado_sin_cambiar_el_contrato(world: SimpleNamespace) -> None:
    world.forecast = httpx.Response(200, json=_days(9, 9, 6, 9, 9, 9, 9))
    body = world.client.get("/api/alerts").json()
    assert set(body) == {"alerts", "not_evaluated", "evaluated"}
    frost = next(e for e in body["evaluated"] if e["type"] == "helada")
    assert (frost["value"], frost["threshold"], frost["days"]) == (6, 2, 7)
