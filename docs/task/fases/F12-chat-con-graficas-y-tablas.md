# Fase 12 — Chat con Gráficas, Tablas y Mapa como Herramientas

## [ ] Fase 12 — Chat con Gráficas, Tablas y Mapa como Herramientas

- **Objetivo:** El modelo decide qué mostrar; el servidor obtiene los datos reales y la UI los dibuja.
- **Decisión:** el modelo nunca envía valores numéricos a graficar, solo parcela, variables y fechas. Recibe un resumen corto (límite observado: 8.000 tokens/min, 100 peticiones/día).

**Contrato** (`POST /api/chat` añade `artifacts`, lista posiblemente vacía):

```json
{"type": "chart", "title": "...", "kind": "line|bar", "x": ["2026-01-01"],
 "series": [{"label": "NDVI", "unit": "", "kind": "line", "data": [0.71, null]}]}
{"type": "table", "title": "...", "columns": ["Parcela"], "rows": [["Lote A"]]}
{"type": "map", "title": "...", "field_ids": ["uuid"]}
```

### [ ] SF12.1 — Herramientas y contrato en backend
- [ ] T12.1.1 — `mostrar_grafica`: cinco índices, temperatura y precipitación, con unidades.
- [ ] T12.1.2 — `mostrar_tabla`, `comparar_parcelas`, `mostrar_mapa` y `resumen_parcela`.
- [ ] T12.1.3 — `get_vegetation_index_trend` acepta los cinco índices.
- [ ] T12.1.4 — Persistir `artifacts` (migración `0003`, idempotente) y devolverlos en el historial.
- **AC:**
  - [ ] Variables fuera de catálogo o parcelas inexistentes devuelven error al modelo, no 500.
  - [ ] Tope de puntos y filas por artefacto; series alineadas por fecha con `null` en los huecos.
  - [ ] Tests con Groq simulado que comprueban que los valores del artefacto salen de la BD.

- [ ] T12.1.5 — El asistente no propone dosis, productos ni diagnósticos sin datos que los respalden; distingue dato de hipótesis.
- [ ] T12.1.6 — Errores de SQL del usuario responden 400 con mensaje legible, sin detalles internos de SQLAlchemy.

### [ ] SF12.2 — Render de artefactos en la UI
- [ ] T12.2.1 — Gráfica con Chart.js dentro del mensaje; unidades distintas nunca comparten eje sin rotular.
- [ ] T12.2.2 — Tabla accesible y centrado de parcelas en el mapa.
- [ ] T12.2.3 — Exportar CSV y PNG, ampliar, estado "escribiendo" y preguntas sugeridas.
- [ ] T12.2.4 — Markdown básico seguro (negrita, listas, tablas) y caja de texto siempre visible.
- **AC:** [ ] Historial recargado redibuja los artefactos · [ ] datos escapados con `esc()` · [ ] tipo desconocido no rompe el chat.

### [ ] SF12.3 — Proveedor de LLM a elección (tras SF12.1)

> **🧠 Explicación:** Groq, Google y OpenRouter exponen el mismo formato de chat de OpenAI. Basta una tabla de proveedores (URL, modelo por defecto) y un solo cliente; no hacen falta SDKs.

- [ ] T12.3.1 — Backend: proveedores `groq`, `google` y `openrouter`; cabeceras `X-User-LLM-Provider`, `X-User-LLM-Key` y `X-User-LLM-Model`, con `X-User-Groq-Key` aún válida.
- [ ] T12.3.2 — UI de credenciales: selector de proveedor, llave, modelo opcional y enlace para obtener la llave.
- [ ] T12.3.3 — Aviso de privacidad por proveedor antes de usarlo.
- **AC:**
  - [ ] Modelos por defecto con nivel gratuito y herramientas: `openai/gpt-oss-120b` (Groq), `gemini-3.5-flash-lite` (Google) y `nvidia/nemotron-3.5-lightning:free` (OpenRouter); `gemini-helium` y otros como sugerencias.
  - [ ] El usuario no puede enviar una URL arbitraria (evita SSRF). Un endpoint propio solo se configura en el servidor con `LLM_BASE_URL`.
  - [ ] `tool_calls` se reenvía intacto: Gemini 4 rechaza la petición (400) si falta la firma de razonamiento.
  - [ ] Llave sin proveedor o proveedor desconocido → 422; mensajes de error con el nombre del proveedor correcto y sin la llave.
  - [ ] Una gráfica pedida por chat funciona con cada proveedor (prueba real, requiere llaves del usuario).

> Streaming: fuera de alcance salvo que la espera medida lo justifique.

> ⟳ Ajustado en SF11.2 — la prueba en navegador mostró Markdown en crudo, la caja de texto fuera de pantalla y dosis de fertilizante inventadas (T12.1.5, T12.1.6, T12.2.4).

> ⟳ Prueba integrada del coordinador (Groq real, PostGIS desechable, navegador, 2026-12-22): 4 de 4 visualizaciones eligen la herramienta correcta y el asistente ya no inventa dosis. Devuelto a corrección: el historial se pierde al recargar (`sessionId` aleatorio por carga), líneas cortadas por la alineación con clima, eje de fechas no proporcional, primer mes de lluvia parcial sin avisar y promedio inventado por el modelo.

> ⟳ Prueba real de proveedores (2026-12-22), latencia por llamada con herramientas: `gemini-helium` 21–57 s, `gemini-3.5-flash-lite` 1,8 s, `nvidia/nemotron-3.5-lightning:free` ~2 s, `google/gemma-4-31b-it:free` 429 (saturado), `gemini-3.8-flash` 503 (saturado). Por eso cambian los modelos por defecto. Una sola tanda de medidas: puede variar con la demanda.
