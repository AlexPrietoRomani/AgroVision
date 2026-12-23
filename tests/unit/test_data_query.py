"""Pruebas de `POST /api/data/query`: transacción de solo lectura, timeout y tope de filas."""

from __future__ import annotations

import pytest
from fastapi.testclient import TestClient

from backend.api.deps import get_db
from backend.main import create_app


class FakeResult:
    def __init__(self) -> None:
        self.size: int | None = None

    def fetchmany(self, size: int) -> list:
        self.size = size
        return []


class FakeSession:
    def __init__(self) -> None:
        self.statements: list[str] = []
        self.result = FakeResult()

    async def execute(self, statement: object) -> FakeResult:
        self.statements.append(str(statement))
        return self.result


def _post(sql: str) -> tuple[int, FakeSession]:
    session = FakeSession()
    app = create_app()
    app.dependency_overrides[get_db] = lambda: session
    response = TestClient(app).post("/api/data/query", json={"sql": sql})
    return response.status_code, session


@pytest.mark.parametrize(
    "sql",
    ["SELECT * FROM fields", "SELECT * FROM fields LIMIT 999999;", "SELECT 1 -- LIMIT"],
)
def test_solo_lectura_con_timeout_y_tope(sql: str) -> None:
    status, session = _post(sql)

    assert status == 200
    read_only, timeout, query = session.statements
    assert read_only == "SET TRANSACTION READ ONLY"
    assert timeout == "SET LOCAL statement_timeout = '10s'"
    assert query == f"SELECT * FROM (\n{sql.rstrip(';')}\n) AS consulta LIMIT 1000"
    assert session.result.size == 1000


@pytest.mark.parametrize("sql", ["DELETE FROM fields", "SELECT 1; DROP TABLE fields"])
def test_rechaza_lo_que_no_es_select(sql: str) -> None:
    status, session = _post(sql)

    assert status == 400
    assert session.statements == []
