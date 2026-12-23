"""Proveedor de LLM a elección (Groq, Google, OpenRouter), sin red ni BD."""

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

KEY = "llave-secreta-de-prueba"
BODY = {"session_id": "s1", "message": "hola"}
URLS = {
    "groq": "https://api.groq.com/openai/v1/chat/completions",
    "google": "https://generativelanguage.googleapis.com/v1beta/openai/chat/completions",
    "openrouter": "https://openrouter.ai/api/v1/chat/completions",
}
MODELS = {
    "groq": "openai/gpt-oss-120b",
    "google": "gemini-3.5-flash-lite",
    "openrouter": "nvidia/nemotron-3.5-lightning:free",
}
ENV = (
    "APP_ENV",
    "LLM_PROVIDER",
    "LLM_API_KEY",
    "LLM_MODEL",
    "LLM_BASE_URL",
    "GROQ_MODEL",
    "DEV_GROQ_API_KEY",
)


def _headers(provider: str | None = None, key: str | None = KEY, model: str | None = None) -> dict:
    values = {"Provider": provider, "Key": key, "Model": model}
    return {f"X-User-LLM-{name}": value for name, value in values.items() if value is not None}


def _completion(**message: object) -> httpx.Response:
    return httpx.Response(200, json={"choices": [{"message": {"role": "assistant", **message}}]})


@pytest.fixture
def llm(monkeypatch: pytest.MonkeyPatch) -> SimpleNamespace:
    """Sustituye el proveedor y el repositorio; `post(cabeceras)` llama a `/api/chat`."""
    for name in ENV:
        monkeypatch.delenv(name, raising=False)
    get_settings.cache_clear()
    state = SimpleNamespace(responses=[], requests=[], env=monkeypatch.setenv)

    def handler(request: httpx.Request) -> httpx.Response:
        state.requests.append(request)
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

    for name in ("list_fields", "save_chat_message", "get_chat_history"):
        monkeypatch.setattr(agent.repo, name, empty)

    def post(headers: dict) -> httpx.Response:
        get_settings.cache_clear()
        app = create_app()
        app.dependency_overrides[get_db] = lambda: object()
        return TestClient(app).post("/api/chat", json=BODY, headers=headers)

    def sent() -> tuple[str, str, str]:
        request = state.requests[-1]
        body = json.loads(request.content)
        return str(request.url), request.headers["Authorization"], body["model"]

    state.post, state.sent = post, sent
    yield state
    get_settings.cache_clear()


@pytest.mark.parametrize("provider", list(URLS))
def test_url_llave_y_modelo_por_proveedor(llm: SimpleNamespace, provider: str) -> None:
    assert llm.post(_headers(provider)).status_code == 200
    assert llm.sent() == (URLS[provider], f"Bearer {KEY}", MODELS[provider])


def test_modelo_del_usuario_y_cabeceras_nuevas_mandan(llm: SimpleNamespace) -> None:
    headers = {**_headers("google", model="gemini-otro"), "X-User-Groq-Key": "gsk_vieja"}
    llm.post(headers)
    assert llm.sent() == (URLS["google"], f"Bearer {KEY}", "gemini-otro")


def test_cabecera_groq_antigua_y_groq_model(llm: SimpleNamespace) -> None:
    llm.env("GROQ_MODEL", "modelo/de-env")
    llm.post({"X-User-Groq-Key": KEY})
    assert llm.sent() == (URLS["groq"], f"Bearer {KEY}", "modelo/de-env")
    llm.post(_headers("openrouter"))
    assert llm.sent()[2] == MODELS["openrouter"]


@pytest.mark.parametrize(
    "headers",
    [
        _headers(provider=None),
        _headers("anthropic"),
        _headers("groq", model="modelo con espacios"),
        _headers("groq", model="x" * 129),
        {**_headers(provider=None), "X-User-Groq-Key": "gsk_vieja"},
    ],
)
def test_cabeceras_invalidas_422(llm: SimpleNamespace, headers: dict) -> None:
    response = llm.post(headers)
    assert response.status_code == 422
    assert KEY not in response.text
    assert llm.requests == []


def test_url_enviada_por_el_usuario_se_ignora(llm: SimpleNamespace) -> None:
    llm.post({**_headers("groq"), "X-User-LLM-Base-Url": "http://169.254.169.254"})
    assert llm.sent()[0] == URLS["groq"]


@pytest.mark.parametrize(
    ("headers", "name"),
    [({}, "Groq"), (_headers("google", key=None), "Google")],
)
def test_sin_llave_400(llm: SimpleNamespace, headers: dict, name: str) -> None:
    response = llm.post(headers)
    assert response.status_code == 400
    assert response.json()["detail"] == f"Falta la llave de {name} (pestaña Credenciales)."


def test_fallback_de_desarrollo(llm: SimpleNamespace) -> None:
    llm.env("DEV_GROQ_API_KEY", "gsk_dev")
    llm.post({})
    assert llm.sent() == (URLS["groq"], "Bearer gsk_dev", MODELS["groq"])

    llm.env("LLM_PROVIDER", "openrouter")
    llm.env("LLM_API_KEY", "or_dev")
    llm.env("LLM_MODEL", "modelo/dev")
    llm.post({})
    assert llm.sent() == (URLS["openrouter"], "Bearer or_dev", "modelo/dev")

    # La llave de un proveedor nunca se envía a otro.
    assert llm.post(_headers("google", key=None)).status_code == 400
    llm.post(_headers("groq", key=None))
    assert llm.sent()[:2] == (URLS["groq"], "Bearer gsk_dev")


def test_en_produccion_no_hay_fallback_de_llaves(llm: SimpleNamespace) -> None:
    llm.env("APP_ENV", "production")
    llm.env("LLM_PROVIDER", "groq")
    llm.env("LLM_API_KEY", "del-servidor")
    llm.env("DEV_GROQ_API_KEY", "gsk_dev")
    assert llm.post({}).status_code == 400
    assert llm.requests == []


def test_endpoint_propio_solo_desde_el_servidor(llm: SimpleNamespace) -> None:
    llm.env("APP_ENV", "production")
    llm.env("LLM_BASE_URL", "http://llm.local:8000/v1/")
    llm.env("LLM_MODEL", "modelo-local")

    llm.post({"X-User-Groq-Key": KEY})

    assert llm.sent() == (
        "http://llm.local:8000/v1/chat/completions",
        f"Bearer {KEY}",
        "modelo-local",
    )


def test_tool_calls_se_reenvian_intactos(
    llm: SimpleNamespace, monkeypatch: pytest.MonkeyPatch
) -> None:
    async def tool(session: object, field_name: str) -> str:
        return "ok"

    monkeypatch.setitem(tools.TOOL_DISPATCH, "get_field_planting_density", tool)
    call = {
        "id": "c1",
        "type": "function",
        "function": {"name": "get_field_planting_density", "arguments": '{"field_name":"A"}'},
        "extra_content": {"google": {"thought_signature": "firma==", "otro": [1, {"a": None}]}},
    }
    llm.responses = [_completion(content=None, tool_calls=[call])]

    assert llm.post(_headers("google")).status_code == 200
    assert json.loads(llm.requests[1].content)["messages"][-2]["tool_calls"] == [call]


@pytest.mark.parametrize(
    ("provider", "upstream", "status", "expected"),
    [
        ("google", httpx.Response(401, json={"error": KEY}), 401, "Google rechazó la llave"),
        ("google", httpx.Response(403), 401, "Google rechazó la llave"),
        (
            "google",
            httpx.Response(400, json=[{"error": {"message": "API key not valid."}}]),
            401,
            "Google rechazó la llave",
        ),
        ("openrouter", httpx.Response(402, json={"error": KEY}), 402, "OpenRouter: saldo"),
        ("openrouter", httpx.Response(429), 429, "límite de uso de OpenRouter"),
        ("openrouter", httpx.Response(404), 502, "OpenRouter no encontró el modelo"),
        (
            "openrouter",
            httpx.Response(200, json={"error": {"code": 402, "message": KEY}}),
            402,
            "OpenRouter: saldo",
        ),
        (
            "openrouter",
            httpx.Response(200, json={"choices": [{"error": {"code": 429}, "message": {}}]}),
            429,
            "límite de uso de OpenRouter",
        ),
        (
            "openrouter",
            httpx.Response(200, json={"error": KEY}),
            502,
            "OpenRouter respondió con un error",
        ),
        ("google", httpx.Response(500), 502, "Google respondió con un error (500)"),
    ],
)
def test_errores_con_el_nombre_del_proveedor(
    llm: SimpleNamespace, provider: str, upstream: httpx.Response, status: int, expected: str
) -> None:
    llm.responses = [upstream]
    response = llm.post(_headers(provider))
    assert response.status_code == status
    assert expected in response.json()["detail"]
    assert KEY not in response.text


@pytest.mark.parametrize(
    ("headers", "expected"),
    [
        (_headers("google"), {"llm": True, "llm_provider": "google", "groq": False}),
        ({"X-User-Groq-Key": KEY}, {"llm": True, "llm_provider": "groq", "groq": True}),
        ({}, {"llm": False, "llm_provider": None, "groq": False}),
        (_headers("nadie"), {"llm": False, "llm_provider": None, "groq": False}),
    ],
)
def test_estado_de_credenciales(llm: SimpleNamespace, headers: dict, expected: dict) -> None:
    body = TestClient(create_app()).get("/api/credentials/status", headers=headers).json()
    assert {key: body[key] for key in expected} == expected


def test_preflight_admite_las_cabeceras_nuevas(llm: SimpleNamespace) -> None:
    names = "x-user-llm-provider,x-user-llm-key,x-user-llm-model"
    response = TestClient(create_app()).options(
        "/api/chat",
        headers={
            "Origin": "http://localhost:8001",
            "Access-Control-Request-Method": "POST",
            "Access-Control-Request-Headers": names,
        },
    )
    assert response.status_code == 200
    assert response.headers["access-control-allow-headers"] == names


def test_llave_invalida_de_google_con_su_cuerpo_real(llm: SimpleNamespace) -> None:
    body = [
        {
            "error": {
                "code": 400,
                "message": "Please pass a valid API key",
                "status": "INVALID_ARGUMENT",
            }
        }
    ]
    llm.responses = [httpx.Response(400, json=body)]
    response = llm.post(_headers("google"))
    assert response.status_code == 401
    assert "Google rechazó la llave" in response.json()["detail"]


def test_timeout_de_120_s_con_mensaje_propio(llm: SimpleNamespace) -> None:
    llm.responses = [httpx.ReadTimeout("lento")]
    response = llm.post(_headers("google"))
    assert llm.requests[0].extensions["timeout"]["read"] == 120
    assert response.status_code == 504
    detail = response.json()["detail"]
    assert "Google" in detail and "modelo más rápido" in detail


@pytest.mark.parametrize(
    "upstream",
    [
        httpx.Response(503, json=[{"error": {"message": "experiencing high demand " + KEY}}]),
        httpx.Response(200, json={"error": {"code": 503, "message": KEY}}),
    ],
)
def test_modelo_saturado_503(llm: SimpleNamespace, upstream: httpx.Response) -> None:
    llm.responses = [upstream]
    response = llm.post(_headers("google", model="gemini-3.8-flash"))
    assert response.status_code == 503
    assert response.json()["detail"] == (
        "gemini-3.8-flash está saturado; reintenta o elige otro modelo."
    )


_UPSTREAM_429 = {
    "error": {
        "code": 429,
        "message": "Provider returned error",
        "metadata": {"raw": f"modelo:free is temporarily rate-limited upstream. {KEY}"},
    }
}


@pytest.mark.parametrize("status", [429, 200])
def test_429_de_modelo_gratuito_saturado_no_es_tu_cuota(llm: SimpleNamespace, status: int) -> None:
    llm.responses = [httpx.Response(status, json=_UPSTREAM_429)]
    response = llm.post(_headers("openrouter"))
    detail = response.json()["detail"]
    assert response.status_code == 429
    assert "no es tu cuota" in detail and "otro modelo" in detail
    assert KEY not in response.text and "upstream" not in response.text


def test_la_llave_pegada_como_modelo_no_se_repite(llm: SimpleNamespace) -> None:
    llm.responses = [httpx.Response(503)]
    response = llm.post(_headers("google", model=KEY))
    assert response.status_code == 503 and KEY not in response.text
