# Fase 11 — Chat Estable, Render Seguro y CI

## [ ] Fase 11 — Chat Estable, Render Seguro y CI

<!-- indice-fase:inicio -->

> **Índice de la Fase:**
- [ ] SF11.1 — Backend del chat, consultas de solo lectura y CI
  - [ ] T11.1.1 — Contrato de `ChatRequest`
  - [ ] T11.1.2 — Modelo vigente y errores controlados de Groq
  - [ ] T11.1.3 — Explorador SQL de solo lectura real
  - [ ] T11.1.4 — Imagen `Dockerfile.backend`, DSN sin fugas, tests en Windows y CI
- [ ] SF11.2 — Render seguro en la UI
  - [ ] T11.2.1 — Escape de todo dato dinámico
  - [ ] T11.2.2 — CDN con versión fija e integridad (SRI)

<!-- indice-fase:fin -->

- **Objetivo:** Que `POST /api/chat` vuelva a funcionar, que ningún dato externo se ejecute como HTML y que CI detecte estas regresiones.
- **Contexto verificado (2026-12-22):** `ChatRequest` solo declara `field_id` (HTTP 500 siempre); Groq responde 404 a `llama-3.3-70b-versatile`; `openai/gpt-oss-120b` responde 200 con tool calling.
- **AC global:** ambos ACs de Sub fase en verde, y `pytest tests/unit`, `ruff check .`, `pnpm run check`, `pnpm test` y el build pasan en local y en CI.

---

### [ ] SF11.1 — Backend del chat, consultas de solo lectura y CI

> **🧠 Explicación:** El 500 existió porque ningún test llamaba al endpoint por HTTP. La denegación por palabras clave del explorador SQL no es una barrera: la garantía debe darla PostgreSQL con una transacción `READ ONLY`.

#### [ ] T11.1.1 — Contrato de `ChatRequest`
- **AC:**
  - [ ] `session_id` (1–128) y `message` (1–4000, no solo espacios) obligatorios; `field_id` opcional. Inválidos → 422.
  - [ ] Test HTTP con `TestClient` que cubre éxito, 422 y falta de llave (400).

#### [ ] T11.1.2 — Modelo vigente y errores controlados de Groq
- **AC:**
  - [ ] Modelo en `Settings.groq_model` (`GROQ_MODEL`, por defecto `openai/gpt-oss-120b`), documentado en `.env.example`.
  - [ ] Errores de Groq con mensaje en español y sin filtrar la llave: 401 → 401, 429 → 429 (con `Retry-After` si llega), resto y red → 502.
  - [ ] Argumentos inválidos de una herramienta se devuelven al modelo como texto de error, sin 500.
  - [ ] Al modelo se le envían como máximo los últimos 20 mensajes; el mensaje del asistente se reenvía solo con `role`, `content` y `tool_calls`.

#### [ ] T11.1.3 — Explorador SQL de solo lectura real
- **AC:**
  - [ ] `/api/data/query` corre en transacción `READ ONLY` con `statement_timeout` de 10 s.
  - [ ] Tope de 1000 filas aunque el usuario escriba su propio `LIMIT`.
  - [ ] Se conserva el rechazo previo de sentencias que no sean `SELECT`.

#### [ ] T11.1.4 — Imagen `Dockerfile.backend`, DSN sin fugas, tests en Windows y CI
- **AC:**
  - [ ] `Dockerfile.backend` copia `supabase/migrations/`; un test lo verifica.
  - [ ] El `ValueError` de `_async_url` no incluye el DSN.
  - [ ] `test_deploy_script.py` pasa en Windows con Git Bash (no el `bash` de WSL).
  - [ ] `.github/workflows/ci.yml` corre en push a `main` y en PR: ruff, tests unitarios, `pnpm run check`, `pnpm test`, build y smoke. Permisos `contents: read`, sin secretos.

### [ ] SF11.2 — Render seguro en la UI

> **🧠 Explicación:** Las llaves BYOK (incluida `DATABASE_URL`) viven en memoria de la página. Un `<img onerror>` dentro de una respuesta del modelo o del nombre de una parcela bastaría para robarlas.

#### [ ] T11.2.1 — Escape de todo dato dinámico
- **AC:**
  - [ ] Helper único `esc()` en `frontend/src/scripts/escape.js`, probado con `node --test` vía `pnpm test`.
  - [ ] Todo dato no literal insertado con `innerHTML`, `bindPopup`, `bindTooltip` o similar en `app.js` pasa por `esc()` o usa `textContent`: chat, parcelas, telemetría, tablas (cabeceras y celdas), errores, perfil.
  - [ ] Prueba en navegador: un nombre de parcela y un mensaje con `<img src=x onerror=...>` se ven como texto y no ejecutan nada.

#### [ ] T11.2.2 — CDN con versión fija e integridad (SRI)
- **AC:**
  - [ ] Chart.js, Leaflet, Leaflet.draw, Mermaid y Font Awesome con versión exacta, `integrity` y `crossorigin`.
  - [ ] Mapa, gráficas y diagrama ER siguen cargando sin errores de consola.
  - [ ] La etiqueta del asistente deja de decir "Llama-3".
