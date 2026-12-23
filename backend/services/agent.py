"""
Archivo: agent.py
Fecha de modificación: 03/06/2026
Autor: Equipo AgroVisión

Descripción:
Orquestador del agente conversacional (RAG con function calling) sobre un proveedor de LLM
compatible con OpenAI (Groq, Google, OpenRouter o un endpoint propio).
Construye la conversación (sistema + memoria + turno), deja que el modelo decida qué
herramienta tipada invocar, ejecuta las herramientas reales (NDVI/clima/densidad) y
devuelve la respuesta final con la traza de herramientas usadas. Persiste los turnos
(user/assistant) en `chat_messages`. Usa su API vía httpx
(async) — sin SDK extra.

Acciones Principales:
    - `run_agent`: ciclo de tool-calling + memoria + respuesta final.

Estructura Interna:
    - `_system_prompt`: instrucciones + parcelas disponibles.
    - `_llm_chat`: llamada HTTP al proveedor (con/sin herramientas).
    - `run_agent`: bucle de orquestación.

Entradas / Dependencias:
    - `httpx`; `backend.services.tools`, `backend.db.repositories`.

Salidas / Efectos:
    - Lecturas/escrituras en `chat_messages`; llamadas al proveedor y a las herramientas.

Ejemplo de Integración:
    from backend.services.agent import run_agent
    out = await run_agent(session, "¿cómo va el NDVI de Lote A?", "sess-1", llm, ["Lote A"])
"""

from __future__ import annotations

import datetime as dt
import json

import httpx
from fastapi import HTTPException
from sqlalchemy.ext.asyncio import AsyncSession

from backend.config import LLMConfig
from backend.db import repositories as repo
from backend.services.tools import EMPTY_VALUES, TOOL_DISPATCH, TOOLS_SCHEMA

_MAX_TOOL_ROUNDS = 4
_MAX_HISTORY = 20
_MAX_ARTIFACTS = 5
_TIMEOUT_S = 120
_INVALID_KEY = ("API key not valid", "API_KEY_INVALID", "Please pass a valid API key")
_PARAMETERS = {t["function"]["name"]: t["function"]["parameters"] for t in TOOLS_SCHEMA}


def _system_prompt(field_names: list[str], current_field: str | None = None) -> str:
    """Construye el prompt de sistema con las parcelas disponibles y el contexto activo.

    Args:
        field_names (list[str]): Nombres de todas las parcelas del usuario.
        current_field (str, opcional): Nombre de la parcela en la que se acota el chat.

    Returns:
        str: Prompt de sistema resultante.
    """
    parcelas = ", ".join(field_names) if field_names else "(ninguna registrada todavía)"
    prompt = (
        "Eres el asistente agronómico de AgroVisión. Respondes en español, de forma "
        "concisa y técnica. Dispones de herramientas para consultar el NDVI, el clima y "
        "la densidad de las parcelas del usuario; úsalas en vez de inventar datos. Si una "
        "herramienta indica que algo está 'en desarrollo', acláralo. "
        f"Parcelas disponibles: {parcelas}. "
        f"Hoy es {dt.date.today().isoformat()}. "
        "Si piden ver, graficar, comparar o tabular, usa las herramientas mostrar_*, "
        "comparar_parcelas o resumen_parcela: el usuario ya ve el resultado, así que no "
        "repitas la tabla ni listes sus valores; coméntalo en pocas frases. "
        "No des promedios, totales ni otros estadísticos que la herramienta no haya "
        "devuelto: no los calcules ni los estimes. "
        "No inventes dosis, productos ni diagnósticos: sin datos que los respalden no los "
        "propongas. Distingue los datos de las causas posibles, que presentas solo como "
        "hipótesis a confirmar en campo. "
        "Para alertas, riesgos o heladas usa ver_alertas. Si una herramienta dice que algo "
        "no se evaluó, dilo y no concluyas que todo está bien."
    )
    if current_field:
        prompt += (
            f" IMPORTANTE: El usuario está consultando específicamente sobre: '{current_field}'. "
            "Enfoca tus respuestas e invocación de herramientas en esta parcela a menos "
            "que te pidan explícitamente analizar otra."
        )
    return prompt


def _tool_use_failed(response: httpx.Response) -> bool:
    """El proveedor descartó la respuesta del modelo por argumentos fuera del esquema."""
    return response.status_code == 400 and "tool_use_failed" in response.text


def _provider_error(
    llm: LLMConfig, status: object, body: str, retry: str | None = None
) -> HTTPException:
    """Traduce el fallo del proveedor a un error propio, sin repetir su mensaje."""
    name = llm.name
    # El modelo lo escribe el usuario: si pegó ahí la llave, no se repite.
    model = "El modelo" if llm.key in llm.model else llm.model
    headers = {"Retry-After": retry} if retry else None
    if status in (401, 403):
        return HTTPException(401, f"{name} rechazó la llave. Revísala en Credenciales.")
    if status == 402:
        return HTTPException(
            402,
            f"{name}: saldo o créditos insuficientes. Recarga créditos o elige otro modelo.",
        )
    if status == 503:
        return HTTPException(
            503, f"{model} está saturado; reintenta o elige otro modelo.", headers=headers
        )
    if status == 429 and "temporarily rate-limited upstream" in body:
        return HTTPException(
            429,
            f"{model} está saturado en {name} (no es tu cuota); reintenta o elige otro modelo.",
            headers=headers,
        )
    if status == 429:
        return HTTPException(
            429,
            f"Se alcanzó el límite de uso de {name}. Espera un momento y reintenta.",
            headers=headers,
        )
    if status == 404:
        return HTTPException(502, f"{name} no encontró el modelo. Revisa el modelo elegido.")
    detail = f" ({status})" if isinstance(status, int) else ""
    return HTTPException(502, f"{name} respondió con un error{detail}.")


async def _llm_chat(llm: LLMConfig, messages: list[dict], use_tools: bool) -> dict:
    """Llama al proveedor (con herramientas si `use_tools`) y devuelve el mensaje del asistente.

    Raises:
        HTTPException: 401, 402, 429 o 503 según el proveedor; 504 si no responde a tiempo;
            502 ante cualquier otro fallo.
    """
    payload: dict = {"model": llm.model, "messages": messages, "temperature": 0.2}
    if use_tools:
        payload["tools"] = TOOLS_SCHEMA
        payload["tool_choice"] = "auto"
    # `from None`: la causa original puede contener la llave.
    try:
        async with httpx.AsyncClient() as client:
            # El proveedor puede rechazar la llamada que generó el modelo: un solo reintento.
            for _ in range(2):
                response = await client.post(
                    f"{llm.base_url}/chat/completions",
                    headers={"Authorization": f"Bearer {llm.key}"},
                    json=payload,
                    timeout=_TIMEOUT_S,
                )
                if not _tool_use_failed(response):
                    break
        if _tool_use_failed(response):
            raise HTTPException(
                502,
                f"{llm.name} no logró generar una llamada válida a las herramientas. "
                "Reformula la pregunta.",
            )
        status = response.status_code
        # Google responde 400 (no 401) ante una llave inválida.
        if status == 400 and any(marker in response.text for marker in _INVALID_KEY):
            status = 401
        if not response.is_success:
            retry = response.headers.get("Retry-After")
            raise _provider_error(llm, status, response.text, retry)
        data = response.json()
        # Algunos proveedores responden 200 con el error dentro del cuerpo.
        error = data.get("error") or data["choices"][0].get("error")
        if error:
            code = error.get("code") if isinstance(error, dict) else None
            raise _provider_error(llm, code, response.text)
        return data["choices"][0]["message"]
    except httpx.TimeoutException:
        raise HTTPException(
            504,
            f"{llm.name} no respondió en {_TIMEOUT_S} s. Elige un modelo más rápido o reintenta.",
        ) from None
    except (httpx.HTTPError, ValueError, LookupError, TypeError, AttributeError):
        raise HTTPException(502, f"No se pudo obtener respuesta de {llm.name}.") from None


def _parse_args(name: str, raw: str) -> dict:
    """Valida los argumentos que propone el modelo contra el esquema de la herramienta.

    Raises:
        TypeError: Si faltan, sobran o tienen otro tipo.
        ValueError: Si el JSON, un valor del catálogo o una fecha no son válidos.
    """
    schema = _PARAMETERS[name]
    args = json.loads(raw or "{}")
    if not isinstance(args, dict):
        raise TypeError("se esperaba un objeto JSON")
    args = {
        key: value
        for key, value in args.items()
        if value is not None
        # field_name lo resuelve la herramienta: puede haber una parcela llamada "None".
        and not (
            key not in (*schema["required"], "field_name")
            and isinstance(value, str)
            and value.lower() in EMPTY_VALUES
        )
    }
    if unknown := set(args) - set(schema["properties"]):
        raise TypeError(f"argumentos desconocidos: {', '.join(sorted(unknown))}")
    if missing := set(schema["required"]) - set(args):
        raise TypeError(f"faltan argumentos: {', '.join(sorted(missing))}")

    for key, value in args.items():
        spec = schema["properties"][key]
        if "array" in spec["type"]:
            if not isinstance(value, list):
                raise TypeError(f"'{key}' debe ser una lista")
            if not spec["minItems"] <= len(value) <= spec["maxItems"]:
                raise ValueError(
                    f"'{key}' admite de {spec['minItems']} a {spec['maxItems']} elementos"
                )
            items, spec = value, spec["items"]
        else:
            items = [value]
        if not all(isinstance(item, str) for item in items):
            raise TypeError(f"'{key}' debe ser texto")
        if "enum" in spec and not set(items) <= set(spec["enum"]):
            raise ValueError(f"'{key}' solo admite: {', '.join(filter(None, spec['enum']))}")

    for key in ("start_date", "end_date"):
        if key in args:
            args[key] = dt.date.fromisoformat(args[key]).isoformat()
    today = dt.date.today().isoformat()
    start = args.get("start_date")
    if start and start > min(args.get("end_date", today), today):
        raise ValueError("el rango de fechas está vacío o empieza en el futuro")
    return args


async def _run_tool(session: AsyncSession, name: str, raw: str) -> tuple[dict, str, dict | None]:
    """Ejecuta una herramienta; los fallos vuelven al modelo como texto, no como 500.

    Returns:
        tuple: (argumentos, texto para el modelo, artefacto para la UI o None).
    """
    tool = TOOL_DISPATCH.get(name)
    if tool is None:
        return {}, f"Herramienta desconocida: {name}.", None
    try:
        args = _parse_args(name, raw)
    except (TypeError, ValueError) as error:
        return {}, f"Error: argumentos inválidos para {name}: {error}", None
    try:
        result = await tool(session, **args)
    except httpx.HTTPError:
        return args, f"Error: la fuente de datos de {name} no respondió.", None
    if isinstance(result, tuple):
        return args, *result
    return args, result, None


async def run_agent(
    session: AsyncSession,
    message: str,
    session_id: str,
    llm: LLMConfig,
    field_names: list[str],
    field_id: str | None = None,
    field_name: str | None = None,
) -> dict:
    """Ejecuta el agente: memoria, tool-calling y respuesta.

    Persiste los turnos asociados opcionalmente a una parcela.

    Args:
        session (AsyncSession): Sesión de BD.
        message (str): Mensaje del usuario.
        session_id (str): Hilo conversacional.
        llm (LLMConfig): Proveedor, llave (efímera) y modelo.
        field_names (list[str]): Parcelas disponibles (para el prompt de sistema).
        field_id (str, opcional): ID de la parcela para asociar los mensajes. Por defecto None.
        field_name (str, opcional): Nombre de la parcela para acotar el prompt. Por defecto None.

    Returns:
        dict: {reply, tool_logs, session_id, artifacts}.
    """
    await repo.save_chat_message(
        session, session_id=session_id, role="user", content=message, field_id=field_id
    )
    history = await repo.get_chat_history(session, session_id, field_id=field_id)
    messages: list[dict] = [{"role": "system", "content": _system_prompt(field_names, field_name)}]
    messages += [{"role": row.role, "content": row.content} for row in history[-_MAX_HISTORY:]]

    tool_logs: list[dict] = []
    artifacts: list[dict] = []
    for _ in range(_MAX_TOOL_ROUNDS):
        choice = await _llm_chat(llm, messages, use_tools=True)
        tool_calls = choice.get("tool_calls")
        if not tool_calls:
            reply = choice.get("content") or ""
            break

        # Solo lo que la API acepta de vuelta (sin `reasoning` ni otros extras).
        messages.append(
            {"role": "assistant", "content": choice.get("content"), "tool_calls": tool_calls}
        )
        for call in tool_calls:
            name = call["function"]["name"]
            args, result, artifact = await _run_tool(
                session, name, call["function"].get("arguments")
            )
            if artifact and len(artifacts) < _MAX_ARTIFACTS:
                artifacts.append(artifact)
            elif artifact:
                result = f"No se muestra: máximo {_MAX_ARTIFACTS} artefactos por respuesta."
            tool_logs.append({"tool": name, "args": args})
            messages.append({"role": "tool", "tool_call_id": call["id"], "content": result})

    else:
        # Si se agotaron las rondas de herramientas, pide una respuesta final sin tools.
        final = await _llm_chat(llm, messages, use_tools=False)
        reply = final.get("content") or "(sin respuesta)"

    await repo.save_chat_message(
        session,
        session_id=session_id,
        role="assistant",
        content=reply,
        field_id=field_id,
        artifacts=artifacts,
    )
    return {
        "reply": reply,
        "tool_logs": tool_logs,
        "session_id": session_id,
        "artifacts": artifacts,
    }
