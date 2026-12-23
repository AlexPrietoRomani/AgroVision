"""Pruebas de `POST /api/data/query`: transacción de solo lectura, timeout y tope de filas."""

from __future__ import annotations

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.exc import DBAPIError, StatementError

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


def _db_error(sqlstate: str | None, message: str) -> DBAPIError:
    """Error como lo entrega el dialecto asyncpg: `orig.sqlstate` y la causa con `message`."""
    cause = Exception(message)
    cause.message = message
    orig = Exception(f"<class 'asyncpg.exceptions.X'>: {message}")
    orig.sqlstate = sqlstate
    orig.__cause__ = cause
    return DBAPIError("SELECT secreto_interno", {}, orig)


@pytest.mark.parametrize(
    ("error", "status", "expected"),
    [
        (_db_error("42601", 'syntax error at or near "FORM"'), 400, "FORM"),
        (_db_error("42703", 'column "x" does not exist'), 400, "does not exist"),
        (_db_error("25006", "cannot execute UPDATE in a read-only transaction"), 400, "lectura"),
        (_db_error("57014", "canceling statement due to statement timeout"), 400, "10 s"),
        (StatementError("falta", "SELECT :x", None, Exception("x")), 400, ":nombre"),
        (_db_error("08006", "connection to host db.interno failed"), 500, "No se pudo"),
        (RuntimeError("detalle interno"), 500, "No se pudo"),
    ],
)
def test_errores_legibles_sin_detalles_internos(
    error: Exception, status: int, expected: str
) -> None:
    class Broken(FakeSession):
        async def execute(self, statement: object) -> FakeResult:
            raise error

    app = create_app()
    app.dependency_overrides[get_db] = lambda: Broken()
    response = TestClient(app).post("/api/data/query", json={"sql": "SELECT 1"})

    assert response.status_code == status
    detail = response.json()["detail"]
    assert expected in detail
    for leak in ("sqlalche", "secreto_interno", "asyncpg", "db.interno", "detalle interno"):
        assert leak not in detail
