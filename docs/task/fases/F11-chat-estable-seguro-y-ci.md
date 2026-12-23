# Fase 11 — Chat Estable, Render Seguro y CI

## [/] Fase 11 — Chat Estable, Render Seguro y CI

<!-- indice-fase:inicio -->

> **Índice de la Fase:**
- [X] SF11.1 — Backend del chat, consultas de solo lectura y CI
  - [X] T11.1.1 — Contrato de `ChatRequest`
  - [X] T11.1.2 — Modelo vigente y errores controlados de Groq
  - [X] T11.1.3 — Explorador SQL de solo lectura real
  - [X] T11.1.4 — Imagen `Dockerfile.backend`, DSN sin fugas, tests en Windows y CI
- [X] SF11.2 — Render seguro en la UI
  - [X] T11.2.1 — Escape de todo dato dinámico
  - [X] T11.2.2 — CDN con versión fija e integridad (SRI)

<!-- indice-fase:fin -->

- **Objetivo:** Que `POST /api/chat` vuelva a funcionar, que ningún dato externo se ejecute como HTML y que CI detecte estas regresiones.
- **Contexto verificado (2026-12-22):** `ChatRequest` solo declara `field_id` (HTTP 500 siempre); Groq responde 404 a `llama-3.3-70b-versatile`; `openai/gpt-oss-120b` responde 200 con tool calling.
- **AC global:** ambos ACs de Sub fase en verde, y `pytest tests/unit`, `ruff check .`, `pnpm run check`, `pnpm test` y el build pasan en local y en CI.

---

### [X] SF11.1 — Backend del chat, consultas de solo lectura y CI

> **🧠 Explicación:** El 500 existió porque ningún test llamaba al endpoint por HTTP. La denegación por palabras clave del explorador SQL no es una barrera: la garantía debe darla PostgreSQL con una transacción `READ ONLY`.

#### [X] T11.1.1 — Contrato de `ChatRequest`
- **AC:**
  - [X] `session_id` (1–128) y `message` (1–4000, no solo espacios) obligatorios; `field_id` opcional. Inválidos → 422.
  - [X] Test HTTP con `TestClient` que cubre éxito, 422 y falta de llave (400).

#### [X] T11.1.2 — Modelo vigente y errores controlados de Groq
- **AC:**
  - [X] Modelo en `Settings.groq_model` (`GROQ_MODEL`, por defecto `openai/gpt-oss-120b`), documentado en `.env.example`.
  - [X] Errores de Groq con mensaje en español y sin filtrar la llave: 401 → 401, 429 → 429 (con `Retry-After` si llega), resto y red → 502.
  - [X] Argumentos inválidos de una herramienta se devuelven al modelo como texto de error, sin 500.
  - [X] Al modelo se le envían como máximo los últimos 20 mensajes; el mensaje del asistente se reenvía solo con `role`, `content` y `tool_calls`.

#### [X] T11.1.3 — Explorador SQL de solo lectura real
- **AC:**
  - [X] `/api/data/query` corre en transacción `READ ONLY` con `statement_timeout` de 10 s.
  - [X] Tope de 1000 filas aunque el usuario escriba su propio `LIMIT`.
  - [X] Se conserva el rechazo previo de sentencias que no sean `SELECT`.

#### [X] T11.1.4 — Imagen `Dockerfile.backend`, DSN sin fugas, tests en Windows y CI
- **AC:**
  - [X] `Dockerfile.backend` copia `supabase/migrations/`; un test lo verifica.
  - [X] El `ValueError` de `_async_url` no incluye el DSN.
  - [X] `test_deploy_script.py` pasa en Windows con Git Bash (no el `bash` de WSL).
  - [X] `.github/workflows/ci.yml` corre en push a `main` y en PR: ruff, tests unitarios, `pnpm run check`, `pnpm test`, build y smoke. Permisos `contents: read`, sin secretos.

### [X] SF11.2 — Render seguro en la UI

> **🧠 Explicación:** Las llaves BYOK (incluida `DATABASE_URL`) viven en memoria de la página. Un `<img onerror>` dentro de una respuesta del modelo o del nombre de una parcela bastaría para robarlas.

#### [X] T11.2.1 — Escape de todo dato dinámico
- **AC:**
  - [X] Helper único `esc()` en `frontend/src/scripts/escape.js`, probado con `node --test` vía `pnpm test`.
  - [X] Todo dato no literal insertado con `innerHTML`, `bindPopup`, `bindTooltip` o similar en `app.js` pasa por `esc()` o usa `textContent`: chat, parcelas, telemetría, tablas (cabeceras y celdas), errores, perfil.
  - [X] Prueba en navegador: un nombre de parcela y un mensaje con `<img src=x onerror=...>` se ven como texto y no ejecutan nada.

#### [X] T11.2.2 — CDN con versión fija e integridad (SRI)
- **AC:**
  - [X] Chart.js, Leaflet, Leaflet.draw, Mermaid y Font Awesome con versión exacta, `integrity` y `crossorigin`.
  - [X] Mapa, gráficas y diagrama ER siguen cargando sin errores de consola.
  - [X] La etiqueta del asistente deja de decir "Llama-3".

---

> **Verificación del coordinador (2026-12-22):** 212 tests en verde; chat y clima con Groq real sobre PostGIS desechable; `READ ONLY`, tope de 1000 filas y timeout comprobados en PostgreSQL; navegador real sin ejecución de HTML externo; 7 hashes SRI recalculados.
> **Pendiente para cerrar la Fase:** primera ejecución de CI en GitHub (requiere push autorizado por el usuario).
