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

### [ ] SF12.2 — Render de artefactos en la UI
- [ ] T12.2.1 — Gráfica con Chart.js dentro del mensaje; unidades distintas nunca comparten eje sin rotular.
- [ ] T12.2.2 — Tabla accesible y centrado de parcelas en el mapa.
- [ ] T12.2.3 — Exportar CSV y PNG, ampliar, estado "escribiendo" y preguntas sugeridas.
- **AC:** [ ] Historial recargado redibuja los artefactos · [ ] datos escapados con `esc()` · [ ] tipo desconocido no rompe el chat.

> Streaming: fuera de alcance salvo que la espera medida lo justifique.
