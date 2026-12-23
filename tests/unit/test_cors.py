"""CORS del gateway para la UI servida desde otro origen (Amplify)."""

from __future__ import annotations

from collections.abc import Callable, Iterator

import pytest
from fastapi.testclient import TestClient

from backend import config
from backend.main import create_app

UI = "https://main.d123.amplifyapp.com"
OTHER = "https://otro.example.com"
BYOK = (
    "content-type,x-user-groq-key,x-user-copernicus-id,x-user-copernicus-secret,"
    "x-user-supabase-url,x-user-supabase-key,x-user-database-url,"
    "x-user-llm-provider,x-user-llm-key,x-user-llm-model"
)


@pytest.fixture
def gateway(monkeypatch: pytest.MonkeyPatch) -> Iterator[Callable[..., TestClient]]:
    def build(**env: str) -> TestClient:
        defaults = {"ALLOWED_ORIGINS": UI, "APP_ENV": "production", "RATE_LIMIT_PER_MIN": "2"}
        for name, value in {**defaults, **env}.items():
            monkeypatch.setenv(name, value)
        config.get_settings.cache_clear()
        return TestClient(create_app())

    yield build
    config.get_settings.cache_clear()


def _preflight(client: TestClient, origin: str):
    return client.options(
        "/api/chat",
        headers={
            "Origin": origin,
            "Access-Control-Request-Method": "POST",
            "Access-Control-Request-Headers": BYOK,
        },
    )


def test_preflight_con_todas_las_cabeceras_byok(gateway) -> None:
    response = _preflight(gateway(), UI)
    assert response.status_code == 200
    assert response.headers["access-control-allow-origin"] == UI
    allowed = response.headers["access-control-allow-headers"].lower()
    assert all(header in allowed for header in BYOK.split(","))


def test_origen_no_listado_rechazado(gateway) -> None:
    client = gateway()
    assert _preflight(client, OTHER).status_code == 400
    response = client.get("/api/status", headers={"Origin": OTHER})
    assert "access-control-allow-origin" not in response.headers


def test_espacios_y_barra_final(gateway) -> None:
    client = gateway(ALLOWED_ORIGINS=f"  {UI}/ , {OTHER}  ,")
    assert _preflight(client, UI).status_code == 200
    assert _preflight(client, OTHER).status_code == 200


def test_comodin_ignorado_en_produccion_con_aviso(gateway, monkeypatch) -> None:
    avisos: list[str] = []
    monkeypatch.setattr(
        config,
        "_logger",
        type("L", (), {"warning": lambda _, m: avisos.append(m)})(),
        raising=False,
    )
    client = gateway(ALLOWED_ORIGINS=f"*,{UI}")
    assert _preflight(client, OTHER).status_code == 400
    assert _preflight(client, UI).status_code == 200
    assert avisos and "ALLOWED_ORIGINS" in avisos[0]


def test_comodin_permitido_en_desarrollo(gateway) -> None:
    client = gateway(ALLOWED_ORIGINS="*", APP_ENV="development")
    assert _preflight(client, OTHER).status_code == 200


def test_429_lleva_cors(gateway) -> None:
    client = gateway()
    for _ in range(2):
        client.get("/api/status", headers={"Origin": UI})
    response = client.get("/api/status", headers={"Origin": UI})
    assert response.status_code == 429
    assert response.headers["access-control-allow-origin"] == UI


def test_preflight_no_consume_cupo(gateway) -> None:
    client = gateway()
    for _ in range(5):
        assert _preflight(client, UI).status_code == 200
    for _ in range(2):
        assert client.get("/api/status").status_code == 200


def test_500_no_controlado_lleva_cors_sin_filtrar_el_error(gateway) -> None:
    client = gateway()

    def boom() -> None:
        raise RuntimeError("detalle-interno")

    client.app.add_api_route("/api/boom", boom)
    client.app.router.routes.insert(0, client.app.router.routes.pop())
    response = client.get("/api/boom", headers={"Origin": UI})
    assert response.status_code == 500
    assert response.headers["access-control-allow-origin"] == UI
    assert response.headers["x-content-type-options"] == "nosniff"
    assert "detalle-interno" not in response.text
