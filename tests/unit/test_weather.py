"""
Archivo: test_weather.py
Fecha de modificación: 16/06/2026
Autor: Equipo AgroVisión

Descripción:
Pruebas unitarias de la agregación mensual del clima de Open-Meteo.

Ejecución:
    uv run python -m pytest tests/unit/test_weather.py
"""

from __future__ import annotations

import datetime as dt
from types import SimpleNamespace

import httpx
import pytest

from backend.services import weather
from backend.services.weather import aggregate_weather_monthly

_HOURLY_DATA = [
    {
        "timestamp": "2026-04-01T00:00Z",
        "precipitation": 5.0,
        "temperature_2m": 15.0,
        "shortwave_radiation": 50.0,
        "wind_speed_10m": 10.0,
        "relative_humidity_2m": 60.0,
    },
    {
        "timestamp": "2026-04-01T12:00Z",
        "precipitation": 5.0,
        "temperature_2m": 25.0,
        "shortwave_radiation": 150.0,
        "wind_speed_10m": 20.0,
        "relative_humidity_2m": 40.0,
    },
    {
        "timestamp": "2026-05-01T00:00Z",
        "precipitation": 20.0,
        "temperature_2m": 22.0,
        "shortwave_radiation": 120.0,
        "wind_speed_10m": 15.0,
        "relative_humidity_2m": 80.0,
    },
]


def test_aggregate_weather_monthly_suma_y_promedia() -> None:
    """Precipitacion y radiacion se suman; temperatura y humedad se promedian; viento es maximo."""
    series = aggregate_weather_monthly(_HOURLY_DATA)
    assert [p["date"] for p in series] == ["2026-04-01", "2026-05-01"]

    abril = series[0]
    assert abril["precip_mm"] == 10.0  # 5.0 + 5.0
    assert abril["temp_mean_c"] == 20.0  # (15.0 + 25.0) / 2
    assert abril["radiation"] == 200.0  # 50.0 + 150.0
    assert abril["humidity_mean"] == 50.0  # (60.0 + 40.0) / 2
    assert abril["wind_max"] == 20.0  # max(10.0, 20.0)

    mayo = series[1]
    assert mayo["precip_mm"] == 20.0
    assert mayo["temp_mean_c"] == 22.0
    assert mayo["radiation"] == 120.0
    assert mayo["humidity_mean"] == 80.0
    assert mayo["wind_max"] == 15.0


def test_aggregate_weather_monthly_sin_datos_algunos_campos() -> None:
    """Si faltan datos, los promedios/sumas devuelven None/0 de manera segura."""
    incomplete_data = [
        {
            "timestamp": "2026-04-01T00:00Z",
            "precipitation": 0.0,
            "temperature_2m": None,
            "shortwave_radiation": None,
            "wind_speed_10m": None,
            "relative_humidity_2m": None,
        }
    ]
    series = aggregate_weather_monthly(incomplete_data)
    assert len(series) == 1
    assert series[0]["precip_mm"] == 0.0
    assert series[0]["temp_mean_c"] is None
    assert series[0]["radiation"] == 0.0
    assert series[0]["humidity_mean"] is None
    assert series[0]["wind_max"] is None


def test_aggregate_weather_monthly_vacio() -> None:
    """Una lista vacia produce una serie vacia."""
    assert aggregate_weather_monthly([]) == []


def _hours(start: str, end: str, values_until: str | None = None) -> list[dict]:
    """Filas horarias como las entrega la BD; sin valor después de `values_until`."""
    day, last = dt.date.fromisoformat(start), dt.date.fromisoformat(end)
    rows = []
    while day <= last:
        value = 20.0 if values_until is None or day.isoformat() <= values_until else None
        rows += [
            {"timestamp": f"{day}T{hour:02d}:00:00+00:00", "temperature_2m": value}
            for hour in range(24)
        ]
        day += dt.timedelta(days=1)
    return rows


@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("cached", "downloads"),
    [
        (_hours("2025-01-01", "2025-12-31"), False),
        (_hours("2025-01-11", "2025-12-31"), True),  # falta el principio (97 % cubierto)
        (_hours("2025-01-01", "2025-12-20"), True),  # falta el final
        (_hours("2025-01-01", "2025-12-31", values_until="2025-12-15"), True),  # cola sin valores
    ],
)
async def test_la_cache_se_completa_si_faltan_los_extremos(
    monkeypatch: pytest.MonkeyPatch, cached: list[dict], downloads: bool
) -> None:
    calls = []

    async def get_field(*_a: object) -> SimpleNamespace:
        return SimpleNamespace(name="Lote", lat=0.0, lon=0.0)

    async def get_series(*_a: object) -> list[dict]:
        return cached

    async def fetch(*_a: object, **_k: object) -> list[dict]:
        calls.append(1)
        return cached

    monkeypatch.setattr(weather.repositories, "get_field", get_field)
    monkeypatch.setattr(weather.repositories, "get_weather_series", get_series)
    monkeypatch.setattr(weather, "fetch_and_persist_weather", fetch)

    await weather.weather_series(object(), "f1", "2025-01-01", "2025-12-31")

    assert bool(calls) is downloads


_NOW = dt.datetime(2026, 12, 23, 2, 0, tzinfo=dt.UTC)


def _stored(start: str, last: str, value: float = 20.0) -> list[dict]:
    """Filas de la BD, hora a hora, desde el día `start` hasta el instante `last`."""
    hour = dt.datetime.fromisoformat(f"{start}T00:00:00+00:00")
    rows = []
    while hour <= dt.datetime.fromisoformat(f"{last}+00:00"):
        rows.append({"timestamp": hour.isoformat(), "temperature_2m": value})
        hour += dt.timedelta(hours=1)
    return rows


@pytest.fixture
def archive(monkeypatch: pytest.MonkeyPatch) -> SimpleNamespace:
    """Reloj fijo, BD en memoria y un archivo de Open-Meteo que rellena también el futuro."""
    state = SimpleNamespace(db=[], saved=[], requests=[], failure=None)

    def handler(request: httpx.Request) -> httpx.Response:
        state.requests.append(dict(request.url.params))
        if isinstance(state.failure, Exception):
            raise state.failure
        if state.failure is not None:
            return state.failure
        start, end = (request.url.params[k] for k in ("start_date", "end_date"))
        times = [r["timestamp"][:16] for r in _stored(start, f"{end}T23:00:00", 5.0)]
        hourly = {"time": times, "temperature_2m": [5.0] * len(times)}
        return httpx.Response(200, json={"hourly": hourly})

    real_client = httpx.AsyncClient
    monkeypatch.setattr(
        weather.httpx,
        "AsyncClient",
        lambda: real_client(transport=httpx.MockTransport(handler)),
    )

    async def get_field(*_a: object) -> SimpleNamespace:
        return SimpleNamespace(name="Lote", lat=-8.1, lon=-79.0)

    async def get_series(*_a: object) -> list[dict]:
        return state.db

    async def upsert(_s: object, _id: str, rows: list[dict]) -> None:
        state.saved += rows

    monkeypatch.setattr(weather.repositories, "get_field", get_field)
    monkeypatch.setattr(weather.repositories, "get_weather_series", get_series)
    monkeypatch.setattr(weather.repositories, "upsert_weather_data", upsert)
    monkeypatch.setattr(weather, "_now", lambda: _NOW, raising=False)
    return state


async def _raw(start: str = "2026-01-01", end: str = "2026-12-23") -> list[dict]:
    return await weather.weather_series(object(), "f1", start, end, raw=True)


def _latest(rows: list[dict]) -> dt.datetime:
    return max(dt.datetime.fromisoformat(str(r["timestamp"])) for r in rows)


@pytest.mark.asyncio
async def test_las_horas_futuras_del_archivo_no_se_guardan_ni_se_devuelven(archive) -> None:
    rows = await _raw("2026-12-01")
    assert _latest(rows) == _NOW and _latest(archive.saved) == _NOW


@pytest.mark.asyncio
async def test_las_horas_futuras_ya_guardadas_no_se_devuelven(archive) -> None:
    archive.db = _stored("2026-01-01", "2026-12-23T23:00:00")
    assert _latest(await _raw()) == _NOW
    assert not archive.requests


@pytest.mark.asyncio
async def test_cache_reciente_sin_peticion_ni_por_el_resto_del_dia(archive) -> None:
    archive.db = _stored("2026-01-01", "2026-12-22T02:00:00")  # 24 h exactas: aún vale
    await _raw()
    assert not archive.requests


@pytest.mark.asyncio
async def test_las_horas_esperadas_se_cuentan_hasta_ahora(archive) -> None:
    archive.db = _stored("2026-12-23", "2026-12-23T02:00:00")  # 3 de 3, no 3 de 24
    await _raw("2026-12-23")
    assert not archive.requests


@pytest.mark.asyncio
async def test_se_pide_solo_la_cola_y_se_une_sin_duplicar(archive) -> None:
    archive.db = _stored("2026-01-01", "2026-12-20T12:00:00")
    rows = await _raw(end="2026-12-31")
    (request,) = archive.requests
    assert (request["start_date"], request["end_date"]) == ("2026-12-20", "2026-12-23")
    stamps = [str(r["timestamp"]) for r in rows]
    assert stamps == [r["timestamp"] for r in _stored("2026-01-01", "2026-12-23T02:00:00")]
    assert rows[-1]["temperature_2m"] == 5.0 and rows[0]["temperature_2m"] == 20.0
    assert _latest(archive.saved) == _NOW


@pytest.mark.asyncio
async def test_un_rango_pasado_no_pide_cola(archive) -> None:
    archive.db = _stored("2026-01-01", "2026-06-30T23:00:00")
    await _raw(end="2026-06-30")
    assert not archive.requests


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "failure",
    [httpx.ConnectError("sin red"), httpx.Response(500), httpx.Response(200, text="<html>")],
)
async def test_si_la_cola_falla_se_devuelve_lo_guardado(
    archive, caplog: pytest.LogCaptureFixture, monkeypatch: pytest.MonkeyPatch, failure
) -> None:
    warnings: list[str] = []
    monkeypatch.setattr(weather._logger, "warning", lambda message, *_: warnings.append(message))
    archive.db = _stored("2026-01-01", "2026-12-20T12:00:00")
    archive.failure = failure
    assert await _raw() == archive.db
    assert warnings and not archive.saved


@pytest.mark.asyncio
async def test_un_rango_entero_futuro_no_pide_nada(archive) -> None:
    assert await _raw("2026-12-24", "2026-12-31") == []
    assert not archive.requests
