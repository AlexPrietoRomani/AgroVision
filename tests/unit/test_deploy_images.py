"""Ajustes de despliegue en las imágenes y en el nginx del despliegue separado."""

from __future__ import annotations

from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]


@pytest.mark.parametrize("name", ["Dockerfile", "Dockerfile.backend"])
def test_imagenes_de_despliegue_en_produccion(name: str) -> None:
    assert "APP_ENV=production" in (ROOT / name).read_text(encoding="utf-8")


@pytest.mark.parametrize(
    "directive",
    [
        "proxy_read_timeout 130s;",
        "proxy_set_header Host $proxy_host;",
        "proxy_ssl_server_name on;",
    ],
)
def test_nginx_hacia_backends_externos(directive: str) -> None:
    conf = (ROOT / "docker" / "nginx.conf.template").read_text(encoding="utf-8")
    assert directive in conf
