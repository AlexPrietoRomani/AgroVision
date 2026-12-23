"""Artefactos del chat (gráficas, tablas, mapa) con Groq y repositorio simulados."""

from __future__ import annotations

import datetime as dt
import json
from types import SimpleNamespace

import httpx
import pytest
from fastapi.testclient import TestClient

from backend.api.deps import get_db
from backend.config import get_settings
from backend.main import create_app
from backend.services import agent, tools

HEADERS = {"X-User-Groq-Key": "gsk_llave_de_prueba"}
RANGE = {"start_date": "2026-01-01", "end_date": "2026-03-31"}
FIELDS = {
    "lote a": SimpleNamespace(id="11111111-1111-1111-1111-111111111111", name="Lote A"),
    "lote b": SimpleNamespace(id="22222222-2222-2222-2222-222222222222", name="Lote B"),
}
NDVI = {
    FIELDS["lote a"].id: [("2026-01-05", 0.71), ("2026-02-10", 0.62)],
    FIELDS["lote b"].id: [("2026-02-10", 0.55), ("2026-03-01", 0.58)],
}


def _call(name: str, args: dict, call_id: str = "c1") -> dict:
    return {"id": call_id, "function": {"name": name, "arguments": json.dumps(args)}}


@pytest.fixture
def chat(monkeypatch: pytest.MonkeyPatch) -> SimpleNamespace:
    """`chat.run(*llamadas)` simula que el modelo pide esas herramientas y luego responde."""
    monkeypatch.delenv("DEV_GROQ_API_KEY", raising=False)
    get_settings.cache_clear()
    state = SimpleNamespace(calls=[], payloads=[], saved=[], history=[], ndvi=dict(NDVI))

    def handler(request: httpx.Request) -> httpx.Response:
        state.payloads.append(json.loads(request.content))
        message = {"content": "listo"}
        if len(state.payloads) == 1 and state.calls:
            message = {"content": None, "tool_calls": state.calls}
        return httpx.Response(200, json={"choices": [{"message": message}]})

    real_client = httpx.AsyncClient
    monkeypatch.setattr(
        agent.httpx,
        "AsyncClient",
        lambda: real_client(transport=httpx.MockTransport(handler)),
    )

    async def list_fields(*_a: object) -> list:
        return list(FIELDS.values())

    async def save(_session: object, **message: object) -> None:
        state.saved.append(message)

    async def history(*_a: object, **_k: object) -> list:
        return state.history

    async def by_name(_session: object, name: str) -> SimpleNamespace | None:
        return FIELDS.get(name.lower())

    async def get_field(_session: object, field_id: str) -> SimpleNamespace:
        return SimpleNamespace(
            area_ha=12.5,
            crop_variety="Biloxi",
            soil_type=None,
            irrigation_system="goteo",
            plantation_date=dt.date(2024, 5, 1),
            num_plants=None,
        )

    async def series(_session: object, field_id: str, index: str) -> list[dict]:
        if index != "ndvi":
            return []
        return [
            {"date": dt.date.fromisoformat(d), "mean_value": v} for d, v in state.ndvi[field_id]
        ]

    async def weather_series(*_a: object) -> list[dict]:
        return [
            {"date": "2026-01-01", "temp_mean_c": 21.5, "precip_mm": 3.0},
            {"date": "2026-02-01", "temp_mean_c": None, "precip_mm": 7.5},
        ]

    monkeypatch.setattr(agent.repo, "list_fields", list_fields)
    monkeypatch.setattr(agent.repo, "save_chat_message", save)
    monkeypatch.setattr(agent.repo, "get_chat_history", history)
    monkeypatch.setattr(agent.repo, "get_field_by_name", by_name)
    monkeypatch.setattr(agent.repo, "get_field", get_field)
    monkeypatch.setattr(agent.repo, "get_index_series", series)
    monkeypatch.setattr(tools.weather, "weather_series", weather_series)

    app = create_app()
    app.dependency_overrides[get_db] = lambda: object()
    state.client = TestClient(app)

    def run(*calls: dict) -> dict:
        state.calls = list(calls)
        response = state.client.post(
            "/api/chat", json={"session_id": "s1", "message": "muestra"}, headers=HEADERS
        )
        assert response.status_code == 200, response.text
        return response.json()

    def tool_text() -> str:
        return state.payloads[1]["messages"][-1]["content"]

    state.run, state.tool_text = run, tool_text
    yield state
    get_settings.cache_clear()


def test_grafica_con_valores_del_repositorio_alineados_por_fecha(chat: SimpleNamespace) -> None:
    body = chat.run(
        _call(
            "mostrar_grafica",
            {"field_name": "lote a", "variables": ["ndvi", "temp_mean_c", "precip_mm"], **RANGE},
        )
    )

    (chart,) = body["artifacts"]
    assert chart["type"] == "chart" and chart["kind"] == "line"
    assert chart["x"] == ["2026-01-01", "2026-01-05", "2026-02-01", "2026-02-10"]
    assert chart["series"] == [
        {"label": "NDVI", "unit": "", "kind": "line", "data": [None, 0.71, None, 0.62]},
        {
            "label": "Temperatura media",
            "unit": "°C",
            "kind": "line",
            "data": [21.5, None, None, None],
        },
        {"label": "Precipitación", "unit": "mm", "kind": "bar", "data": [3.0, None, 7.5, None]},
    ]
    assert "0.71" in chat.tool_text() and len(chat.tool_text()) < 600
    assert chat.saved[-1]["artifacts"] == body["artifacts"]


def test_comparar_parcelas_una_serie_por_parcela(chat: SimpleNamespace) -> None:
    body = chat.run(
        _call(
            "comparar_parcelas",
            {"field_names": ["Lote A", "Lote B"], "variable": "ndvi", **RANGE},
        )
    )
    (chart,) = body["artifacts"]
    assert chart["x"] == ["2026-01-05", "2026-02-10", "2026-03-01"]
    assert [(s["label"], s["data"]) for s in chart["series"]] == [
        ("Lote A", [0.71, 0.62, None]),
        ("Lote B", [None, 0.55, 0.58]),
    ]


def test_tabla_mapa_y_resumen(chat: SimpleNamespace) -> None:
    body = chat.run(
        _call("mostrar_tabla", {"field_names": ["Lote A"], "variables": ["ndvi"], **RANGE}, "1"),
        _call("mostrar_mapa", {"field_names": ["Lote A", "Lote B"]}, "2"),
        _call("resumen_parcela", {"field_name": "Lote A"}, "3"),
    )
    table, field_map, summary = body["artifacts"]
    assert table["columns"] == ["Parcela", "Fecha", "NDVI"]
    assert table["rows"] == [["Lote A", "2026-01-05", 0.71], ["Lote A", "2026-02-10", 0.62]]
    assert field_map["type"] == "map"
    assert field_map["field_ids"] == [f.id for f in FIELDS.values()]
    assert summary["columns"] == ["Dato", "Valor"]
    assert ["Área (ha)", 12.5] in summary["rows"]
    assert ["Fecha de plantación", "2024-05-01"] in summary["rows"]
    assert ["NDVI (2026-02-10)", 0.62] in summary["rows"]


@pytest.mark.parametrize(
    ("name", "args"),
    [
        ("mostrar_grafica", {"field_name": "Lote A", "variables": ["humedad"]}),
        ("mostrar_grafica", {"field_name": "Lote A", "variables": "ndvi"}),
        ("mostrar_grafica", {"field_name": "Lote A", "variables": []}),
        ("mostrar_grafica", {"field_name": "Lote A", "variables": ["ndvi"], "data": [1, 2]}),
        ("mostrar_grafica", {"field_name": "Fantasma", "variables": ["ndvi"]}),
        ("comparar_parcelas", {"field_names": ["Lote A"], "variable": "ndvi"}),
        ("comparar_parcelas", {"field_names": ["Lote A", "Fantasma"], "variable": "ndvi"}),
        ("comparar_parcelas", {"field_names": ["A"] * 7, "variable": "ndvi"}),
        ("mostrar_mapa", {"field_names": ["Fantasma"]}),
        ("resumen_parcela", {"field_name": "Fantasma"}),
        ("get_vegetation_index_trend", {"field_name": "Lote A", "index": "lai"}),
        (
            "mostrar_tabla",
            {
                "field_names": ["Lote A"],
                "variables": ["ndvi"],
                "start_date": "2026-03-01",
                "end_date": "2026-01-01",
            },
        ),
    ],
)
def test_entradas_invalidas_vuelven_como_texto(
    chat: SimpleNamespace, name: str, args: dict
) -> None:
    body = chat.run(_call(name, args))
    assert body["artifacts"] == []
    assert chat.tool_text().startswith(("Error:", "No encontré"))


def test_tope_de_puntos_declarado(chat: SimpleNamespace) -> None:
    start = dt.date(2025, 1, 1)
    chat.ndvi[FIELDS["lote a"].id] = [
        ((start + dt.timedelta(days=i)).isoformat(), i / 1000) for i in range(450)
    ]
    body = chat.run(
        _call(
            "mostrar_grafica",
            {
                "field_name": "Lote A",
                "variables": ["ndvi"],
                "start_date": "2025-01-01",
                "end_date": "2026-12-01",
            },
        )
    )
    (chart,) = body["artifacts"]
    assert len(chart["x"]) == len(chart["series"][0]["data"]) == 400
    assert chart["series"][0]["data"][-1] == 0.449
    assert "últimos 400 de 450" in chart["title"]
    assert "últimos 400 de 450" in chat.tool_text()


def test_tope_de_filas_declarado(chat: SimpleNamespace) -> None:
    start = dt.date(2026, 1, 1)
    chat.ndvi[FIELDS["lote a"].id] = [
        ((start + dt.timedelta(days=i)).isoformat(), 0.5) for i in range(120)
    ]
    body = chat.run(
        _call(
            "mostrar_tabla",
            {
                "field_names": ["Lote A"],
                "variables": ["ndvi"],
                "start_date": "2026-01-01",
                "end_date": "2026-12-01",
            },
        )
    )
    (table,) = body["artifacts"]
    assert len(table["rows"]) == 100
    assert table["rows"][0][1] == "2026-01-21"
    assert "últimas 100 de 120" in table["title"]


def test_tope_de_artefactos(chat: SimpleNamespace) -> None:
    calls = [_call("mostrar_mapa", {"field_names": ["Lote A"]}, str(i)) for i in range(6)]
    body = chat.run(*calls)
    assert len(body["artifacts"]) == 5
    assert "máximo" in chat.tool_text()


def test_tendencia_de_otro_indice(chat: SimpleNamespace) -> None:
    chat.run(_call("get_vegetation_index_trend", {"field_name": "Lote A", "index": "evi"}))
    assert "EVI" in chat.tool_text()


def test_historial_devuelve_artefactos_y_no_se_reenvian(chat: SimpleNamespace) -> None:
    artifact = {"type": "map", "title": "Mapa", "field_ids": []}
    chat.history = [
        SimpleNamespace(role="user", content="antiguo"),
        SimpleNamespace(role="assistant", content="sin", artifacts=None),
        SimpleNamespace(role="assistant", content="con", artifacts=[artifact]),
        SimpleNamespace(role="assistant", content="texto", artifacts=json.dumps([artifact])),
    ]
    history = chat.client.get("/api/chat/history/s1").json()
    assert [m["artifacts"] for m in history] == [[], [], [artifact], [artifact]]

    chat.run()
    assert all(set(m) == {"role", "content"} for m in chat.payloads[0]["messages"])


def test_prompt_con_fecha_y_reglas(chat: SimpleNamespace) -> None:
    chat.run()
    prompt = chat.payloads[0]["messages"][0]["content"]
    assert dt.date.today().isoformat() in prompt
    assert "mostrar_" in prompt and "dosis" in prompt and "hipótesis" in prompt
    assert "no se evaluó" in prompt


class _Today(dt.date):
    @classmethod
    def today(cls) -> dt.date:
        return cls(2026, 12, 22)


@pytest.fixture
def clima(chat: SimpleNamespace, monkeypatch: pytest.MonkeyPatch) -> list[tuple[str, str]]:
    """Fija hoy en 2026-12-22 y registra los rangos pedidos a la serie de clima."""
    asked: list[tuple[str, str]] = []

    async def weather_series(_s: object, _id: str, start: str, end: str) -> list[dict]:
        asked.append((start, end))
        return [{"date": "2025-12-01", "temp_mean_c": 20.0, "precip_mm": 4.0}]

    monkeypatch.setattr(tools.weather, "weather_series", weather_series)
    monkeypatch.setattr(tools.dt, "date", _Today)
    return asked


@pytest.mark.parametrize(
    ("name", "args"),
    [
        ("mostrar_grafica", {"field_name": "Lote A", "variables": ["precip_mm"]}),
        ("comparar_parcelas", {"field_names": ["Lote A", "Lote B"], "variable": "precip_mm"}),
        ("mostrar_tabla", {"field_names": ["Lote A"], "variables": ["precip_mm"]}),
        ("get_weather_context", {"field_name": "Lote A"}),
    ],
)
def test_clima_por_meses_completos_y_mes_en_curso_declarado(
    chat: SimpleNamespace, clima: list, name: str, args: dict
) -> None:
    body = chat.run(_call(name, args))

    assert set(clima) == {("2025-12-01", "2026-12-22")}
    declared = body["artifacts"][0]["title"] if body["artifacts"] else chat.tool_text()
    assert "2025-12-01 a 2026-12-22" in declared
    assert "clima de 2026-12 parcial" in declared


def test_clima_de_un_rango_pasado_no_se_declara_parcial(chat: SimpleNamespace, clima: list) -> None:
    args = {"field_name": "Lote A", "variables": ["precip_mm"]}
    body = chat.run(
        _call("mostrar_grafica", {**args, "start_date": "2026-01-15", "end_date": "2026-03-10"})
    )
    assert clima == [("2026-01-01", "2026-03-31")]
    assert "parcial" not in body["artifacts"][0]["title"]


def test_titulo_nombra_las_variables_y_el_resumen_trae_la_media(chat: SimpleNamespace) -> None:
    args = {"field_name": "Lote A", "variables": ["ndvi", "precip_mm"], **RANGE}
    body = chat.run(_call("mostrar_grafica", args))

    assert body["artifacts"][0]["title"].startswith("NDVI, Precipitación de Lote A, ")
    assert "media 0.665" in chat.tool_text()
    assert "media 5.250" in chat.tool_text()


@pytest.mark.parametrize(
    "call",
    [
        _call("mostrar_tabla", {"field_names": ["Lote A"], "variables": ["ndvi"], **RANGE}),
        _call("get_vegetation_index_trend", {"field_name": "Lote A"}),
    ],
)
def test_media_en_tabla_y_tendencia(chat: SimpleNamespace, call: dict) -> None:
    chat.run(call)
    assert "media 0.665" in chat.tool_text()


def test_prompt_prohibe_estadisticos_propios(chat: SimpleNamespace) -> None:
    chat.run()
    assert "estadísticos" in chat.payloads[0]["messages"][0]["content"]
