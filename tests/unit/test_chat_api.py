"""Pruebas HTTP de `POST /api/chat` con Groq y repositorio simulados (sin red ni BD)."""

from __future__ import annotations

import json
from types import SimpleNamespace

import httpx
import pytest
from fastapi.testclient import TestClient

from backend.api.deps import get_db
from backend.config import get_settings
from backend.main import create_app
from backend.services import agent, tools

KEY = "gsk_llave_de_prueba"
HEADERS = {"X-User-Groq-Key": KEY}
BODY = {"session_id": "s1", "message": "hola"}


def _completion(**message: object) -> httpx.Response:
    return httpx.Response(200, json={"choices": [{"message": {"role": "assistant", **message}}]})


@pytest.fixture
def groq(monkeypatch: pytest.MonkeyPatch) -> SimpleNamespace:
    """Sustituye Groq y el repositorio; `responses` se consume en orden."""
    monkeypatch.delenv("DEV_GROQ_API_KEY", raising=False)
    monkeypatch.delenv("GROQ_MODEL", raising=False)
    get_settings.cache_clear()
    state = SimpleNamespace(responses=[], payloads=[], history=[])

    def handler(request: httpx.Request) -> httpx.Response:
        state.payloads.append(json.loads(request.content))
        response = state.responses.pop(0) if state.responses else _completion(content="listo")
        if isinstance(response, Exception):
            raise response
        return response

    real_client = httpx.AsyncClient
    monkeypatch.setattr(
        agent.httpx,
        "AsyncClient",
        lambda: real_client(transport=httpx.MockTransport(handler)),
    )

    async def empty(*_a: object, **_k: object) -> list:
        return []

    async def history(*_a: object, **_k: object) -> list:
        return state.history

    monkeypatch.setattr(agent.repo, "list_fields", empty)
    monkeypatch.setattr(agent.repo, "save_chat_message", empty)
    monkeypatch.setattr(agent.repo, "get_chat_history", history)
    yield state
    get_settings.cache_clear()


@pytest.fixture
def client() -> TestClient:
    app = create_app()
    app.dependency_overrides[get_db] = lambda: object()
    return TestClient(app)


def test_chat_responde(groq: SimpleNamespace, client: TestClient) -> None:
    r = client.post("/api/chat", json=BODY, headers=HEADERS)
    assert r.status_code == 200
    assert r.json() == {"reply": "listo", "tool_logs": [], "session_id": "s1", "artifacts": []}
    assert groq.payloads[0]["model"] == "openai/gpt-oss-120b"


def test_modelo_configurable(
    groq: SimpleNamespace, client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("GROQ_MODEL", "otro/modelo")
    get_settings.cache_clear()
    client.post("/api/chat", json=BODY, headers=HEADERS)
    assert groq.payloads[0]["model"] == "otro/modelo"


@pytest.mark.parametrize(
    "body",
    [
        {"message": "hola"},
        {"session_id": "s1"},
        {**BODY, "session_id": ""},
        {**BODY, "session_id": "x" * 129},
        {**BODY, "message": ""},
        {**BODY, "message": " \n\t "},
        {**BODY, "message": "x" * 4001},
    ],
)
def test_cuerpo_invalido_422(groq: SimpleNamespace, client: TestClient, body: dict) -> None:
    assert client.post("/api/chat", json=body, headers=HEADERS).status_code == 422
    assert groq.payloads == []


def test_sin_llave_400(groq: SimpleNamespace, client: TestClient) -> None:
    assert client.post("/api/chat", json=BODY).status_code == 400


@pytest.mark.parametrize(
    ("upstream", "status"),
    [
        (httpx.Response(401, json={"error": KEY}), 401),
        (httpx.Response(429, headers={"Retry-After": "7"}), 429),
        (httpx.Response(429), 429),
        (httpx.Response(404, json={"error": KEY}), 502),
        (httpx.Response(500), 502),
        (httpx.Response(200, text="<html>"), 502),
        (httpx.Response(200, json={}), 502),
        (httpx.ConnectError(KEY), 502),
    ],
)
def test_errores_de_groq(
    groq: SimpleNamespace, client: TestClient, upstream: object, status: int
) -> None:
    groq.responses = [upstream]
    r = client.post("/api/chat", json=BODY, headers=HEADERS)
    assert r.status_code == status
    assert "Groq" in r.json()["detail"]
    assert KEY not in r.text
    expected = upstream.headers.get("Retry-After") if status == 429 else None
    assert r.headers.get("Retry-After") == expected


@pytest.mark.parametrize(
    ("name", "arguments"),
    [
        ("get_weather_context", "{no es json"),
        ("get_weather_context", "[1]"),
        ("get_weather_context", "{}"),
        ("get_weather_context", '{"field_name": 5}'),
        ("get_weather_context", '{"field_name": "A", "extra": "x"}'),
        ("get_weather_context", '{"field_name": "A", "start_date": "ayer"}'),
    ],
)
def test_argumentos_invalidos_vuelven_al_modelo(
    groq: SimpleNamespace, client: TestClient, name: str, arguments: str
) -> None:
    call = {"id": "c1", "type": "function", "function": {"name": name, "arguments": arguments}}
    groq.responses = [_completion(content=None, reasoning="interno", tool_calls=[call])]

    r = client.post("/api/chat", json=BODY, headers=HEADERS)

    assert r.status_code == 200
    assistant, result = groq.payloads[1]["messages"][-2:]
    assert assistant == {"role": "assistant", "content": None, "tool_calls": [call]}
    assert result["role"] == "tool"
    assert result["content"].startswith("Error:")


def test_fallo_de_la_fuente_de_una_herramienta_no_es_500(
    groq: SimpleNamespace, client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    async def boom(session: object, field_name: str) -> str:
        raise httpx.ConnectError("sin red")

    monkeypatch.setitem(tools.TOOL_DISPATCH, "get_field_planting_density", boom)
    function = {"name": "get_field_planting_density", "arguments": '{"field_name": "A"}'}
    groq.responses = [_completion(tool_calls=[{"id": "c1", "function": function}])]

    r = client.post("/api/chat", json=BODY, headers=HEADERS)

    assert r.status_code == 200
    assert groq.payloads[1]["messages"][-1]["content"].startswith("Error:")


def test_solo_los_ultimos_20_mensajes(groq: SimpleNamespace, client: TestClient) -> None:
    groq.history = [SimpleNamespace(role="user", content=str(i)) for i in range(30)]
    client.post("/api/chat", json=BODY, headers=HEADERS)
    messages = groq.payloads[0]["messages"]
    assert messages[0]["role"] == "system"
    assert [m["content"] for m in messages[1:]] == [str(i) for i in range(10, 30)]


_TOOL_USE_FAILED = httpx.Response(400, json={"error": {"code": "tool_use_failed"}})


def test_tool_use_failed_se_reintenta_una_vez(groq: SimpleNamespace, client: TestClient) -> None:
    groq.responses = [_TOOL_USE_FAILED]
    r = client.post("/api/chat", json=BODY, headers=HEADERS)
    assert r.status_code == 200 and r.json()["reply"] == "listo"
    assert len(groq.payloads) == 2 and groq.payloads[0] == groq.payloads[1]


def test_tool_use_failed_persistente_da_error_claro(
    groq: SimpleNamespace, client: TestClient
) -> None:
    groq.responses = [_TOOL_USE_FAILED, _TOOL_USE_FAILED]
    r = client.post("/api/chat", json=BODY, headers=HEADERS)
    assert r.status_code == 502
    assert "herramienta" in r.json()["detail"] and "Reformula" in r.json()["detail"]
    assert len(groq.payloads) == 2
