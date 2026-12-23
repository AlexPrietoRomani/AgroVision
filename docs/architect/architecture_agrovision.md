# Arquitectura — AgroVisión (Plataforma Completa)

> **Audiencia:** Arquitectos de solución, líderes técnicos, desarrolladores.
> **Alcance:** Estructura fundamental del sistema, interacciones de alto nivel (C4), esquema de datos y modelo de despliegue de la **plataforma completa** (**8 módulos UI**). Para especificaciones funcionales, ver [`description_proyecto_agrovision.md`](../reference/description_proyecto_agrovision.md).
>
> **Estilo arquitectónico:** **monolito modular** (un solo backend FastAPI con límites por dominio bien aislados — `api/` HTTP + `services/` negocio), **microservices-ready**: cada dominio puede extraerse a un servicio propio sin reescribir la UI. Elegido sobre microservicios reales por la realidad de la **capa gratuita** (cada servicio extra duplica cold-starts y complica CORS/operación). Ver ADR en §7.
>
> **Módulos de UI (8):** Resumen de Campo · Creación de Parcelas · Teledetección (GIS) · Conteo por Dron (**standby**) · Asistente Agéntico · Credenciales · Explorador de Datos · Visor de Telemetría.
>
> **Frontend (Astro — Fase 8, consolidado en Fase 10):** la UI es **Astro + Tailwind** (SPA estática, hash-routing, responsive, sidebar/footer plegables) que replica el [mockup](../investigation/agrovisi_n_spa_prototype.html) y consume `/api/*` directo (Leaflet-draw para el mapa, Chart.js para NDVI/clima). El gateway **FastAPI sirve el build estático en `/`** y mantiene `/api`. **Shiny fue eliminado por completo en la Fase 10**. Sigue la "Regla de Oro" de [`plan_replication.md`](../doc_guia/plan_replication.md) (una página, hash, rutas relativas, CSS inline).
>
> **Despliegue (Fase 10):** un **único contenedor Docker en Hugging Face Spaces** (SDK Docker) construido desde el `Dockerfile` de la raíz; el gateway sirve UI + API en el mismo origen. Alternativa: Render (Docker).
>
> **Actualizaciones:** Este documento se actualiza tras **cada cambio sustancial** en el proyecto (nuevos módulos, tablas, endpoints, servicios externos, cambios de despliegue). Ver [`AGENTS.md`](../../AGENTS.md) §Conventions.

---

## 1. Visión General del Sistema (C4 — Nivel Contexto)

```mermaid
flowchart TB
    subgraph Actores["Actores Principales"]
        U1["👤 Agrónomo / Productor<br/>(usuario final)"]
        U2["🛠️ Operador / Desplegador<br/>(configura BYOK e infra)"]
    end

    subgraph Sistema["Sistema Central"]
        direction TB
        APP["AgroVisión<br/>─────────────────<br/>Monitoreo agronómico: 8 módulos<br/>· Parcelas · Teledetección (5 índices)<br/>· Agente RAG · Clima · Datos<br/>· Telemetría · Conteo EN DESARROLLO"]
    end

    subgraph Externos["Dependencias Externas (BYOK)"]
        SB[("Supabase<br/>─────────────<br/>PostgreSQL+PostGIS<br/>Storage · PGMQ (standby)")]
        COP["Copernicus CDSE<br/>─────────────<br/>Sentinel-2 L2A<br/>(Statistical + Process API)"]
        NASA["Open-Meteo<br/>─────────────<br/>Agroclima histórico<br/>(sin llave)"]
        GROQ["Proveedor de LLM<br/>─────────────<br/>Groq · Google · OpenRouter<br/>(LLM, function calling)"]
    end

    U1 -->|"Analiza lotes, consulta, explora"| APP
    U2 -->|"Configura credenciales y despliegue"| APP
    APP <-->|"Lee/Escribe (datos del usuario)"| SB
    APP <-->|"Descarga reflectancias Sentinel-2"| COP
    APP <-->|"Consume clima histórico"| NASA
    APP <-->|"Inferencia conversacional"| GROQ
```

**Decisiones arquitectónicas clave (Nivel Macro):**
- **Open-source, costo cero:** todo el stack vive en capa gratuita (Hugging Face Spaces + Supabase + Groq/Google/OpenRouter + Copernicus + Open-Meteo).
- **BYOK con cero persistencia:** las llaves del usuario se inyectan por sesión y se descartan; nunca se almacenan.
- **Servicio único (gateway):** un solo FastAPI sirve la UI Astro estática en `/` y la API en `/api` (mismo origen).
- **Procesamiento asíncrono nativo de Postgres:** colas PGMQ embebidas en Supabase (standby, con el Conteo).

---

## 2. Componentes Internos (C4 — Nivel Contenedor)

### 2.1 Vista General

```mermaid
flowchart LR
    subgraph Cliente["Capa de Presentación"]
        UI["UI — Astro + Tailwind (SPA estática)<br/>──────────<br/>8 vistas · Leaflet-draw · Chart.js<br/>Estado efímero en memoria del navegador<br/>Servida por FastAPI en /"]
    end

    subgraph Backend["Capa de Aplicación — Monolito Modular (FastAPI)"]
        direction TB
        API["API (routers)<br/>──────────<br/>CORS · proxy efímero BYOK<br/>/fields /ndvi /vegetation /weather<br/>/chat /count (standby)<br/>/events /data /credentials"]
        LOGIC["Services (negocio)<br/>──────────<br/>parcels · remote_sensing<br/>weather · agent · tools"]
        CORE["Core (lógica pura)<br/>──────────<br/>schemas · indices.py<br/>ndvi · geometry"]
        subgraph Standby["Infraestructura Diferida (COUNTING_ENABLED=false)"]
            QUEUE["Cola PGMQ · count_tasks"]
            WORKER["Worker asíncrono (CPU)"]
            MODEL["Modelo ONNX (HF Hub)"]
        end
    end

    subgraph Datos["Capa de Datos (Supabase)"]
        DB[("PostgreSQL + PostGIS<br/>6 tablas + vistas")]
    end

    UI -->|"fetch /api + X-User-*-Key (mismo origen)"| API
    API --> LOGIC
    LOGIC --> CORE
    LOGIC -->|"encola (standby)"| QUEUE
    QUEUE --> WORKER --> MODEL
    LOGIC <-->|"asyncpg / SQL"| DB
```

### 2.2 Por Módulo (UI)

#### 2.2.1 Resumen de Campo
- **Rol:** KPIs rápidos de la parcela seleccionada (NDVI último, tendencia, área)
- **Endpoint:** `POST /api/ndvi` (serie completa, toma último valor)
- **UI:** Chart.js línea simple + cards informativas
- **Datos:** `vegetation_indices` (índices espectrales) + `fields`

#### 2.2.2 Creación de Parcelas
- **Rol:** Dibujar polígono en Leaflet-draw, nombrarlo, elegir las variables satelitales iniciales y persistirlo. Dispara el backfill selectivo de los índices elegidos.
- **Endpoints:** `GET /api/fields` · `POST /api/fields` · `GET /api/fields/{id}` · `PATCH /api/fields/{id}` · `DELETE /api/fields/{id}`
- **UI:** Leaflet con DrawControl, formulario de nombre/variedad, selector de variables satelitales, lista de parcelas
- **Backend:** `services/parcels.py` — valida geometría, persiste `crop_variety`/`selected_indices` y lanza `run_indices_backfill` en background
- **Datos:** Escribe en `fields`; dispara backfill selectivo → `vegetation_indices`. El detalle expone `calculated_indices` (índices con serie ya persistida).

#### 2.2.3 Teledetección (GIS)
- **Rol:** Visualización de los 5 índices espectrales (NDVI/EVI/SAVI/NDWI/NDRE) vs clima. Heatmap y reproceso selectivo generables.
- **Endpoints:** `POST /api/vegetation/{index}` · `POST /api/vegetation/{index}/raster` · `POST /api/vegetation/reprocess` (SF13.5, admite `indices`) · `POST /api/weather`
- **UI:** Selector de índice, Chart.js doble eje (índice + clima), botón heatmap, botón reprocesar
- **Backend:** `services/remote_sensing.py` (Copernicus CDSE, Sentinel Hub Statistical + Process API)
- **Datos:** Lee `vegetation_indices`; escribe mediante reprocess selectivo o backfill

#### 2.2.4 Conteo por Dron (en desarrollo / standby)
- **Rol:** Subir ortomosaico → worker asíncrono infiere conteo vía modelo ONNX → Signed URL del overlay
- **Estado:** `COUNTING_ENABLED=false` — toda la infraestructura (tabla, cola, worker) existe pero inactiva
- **Endpoints:** `POST /api/count` · `GET /api/count/{id}` (responden 503 en standby)

#### 2.2.5 Asistente Agéntico (RAG)
- **Rol:** Chat conversacional con un proveedor de LLM a elección (§3.5) y 9 herramientas tipadas de consulta y visualización (§3.5)
- **Endpoints:** `POST /api/chat` · `GET /api/chat/history/{session_id}`
- **UI:** Historial de chat con tool_logs y artefactos (gráfica, tabla, mapa), input + botón enviar
- **Backend:** `services/agent.py` (orquestación tool-calling) + `services/tools.py` (herramientas)
- **Datos:** `chat_messages` (memoria conversacional y artefactos)

#### 2.2.6 Credenciales
- **Rol:** Capturar llaves BYOK del usuario (proveedor de LLM, Copernicus, Supabase) y nunca persistirlas
- **Endpoints:** `GET /api/credentials/status`
- **UI:** Formularios `input[type=password]`, botón "Usar en esta sesión"
- **Backend:** `api/deps.py` — extrae cabeceras `X-User-*` por request; en desarrollo fallback a `DEV_*` env vars

#### 2.2.7 Explorador de Datos (Fase 11)
- **Rol:** Consultar tablas de Supabase directamente y ejecutar SQL personalizado (SELECT only). Incluye diagrama ER interactivo.
- **Endpoints:** `GET /api/data/{table}` · `POST /api/data/query` · `GET /api/data/schema` (esquema para ER)
- **UI:** Selector de tabla + vista de registros + textarea SQL + diagrama ER (Mermaid JS desde data/schema)

#### 2.2.8 Visor de Telemetría (Fase 12)
- **Rol:** Botón + modal que muestra todos los eventos de UI y backend (acción, timestamp, meta)
- **Endpoints:** `GET /api/events/recent` (buffer) · `GET /api/events/all` (BD, opcional)
- **UI:** Modal con lista de eventos, status dinámico (verde/ámbar/rojo)
- **Backend:** `api/events.py` — ingest, buffer, `emit()` para eventos backend

---

## 3. Lógica Core / Procesos Críticos

### 3.1 Vista General

AgroVisión tiene 5 procesos core (el de visión diferido):

| Proceso | Módulo | Trigger | Persistencia |
|---------|--------|---------|--------------|
| Backfill selectivo de índices al crear parcela | Parcelas | `POST /api/fields` | `vegetation_indices` |
| Expansión incremental de índices | Parcelas | `PATCH /api/fields/{id}` | `vegetation_indices` (solo índices nuevos) |
| Serie mensual de índice espectral | Teledetección | `POST /api/vegetation/{index}` | `vegetation_indices` (cache) |
| Heatmap de índice | Teledetección | `POST /api/vegetation/{index}/raster` | No persiste (PNG en memoria) |
| Serie climática horaria y mensual | Clima | Selección de parcela / `POST /api/weather` | `weather_data` (clima horario) |
| Reprocesar índices selectivos + clima | Teledetección | `POST /api/vegetation/reprocess` | `vegetation_indices` y `weather_data` (sobrescribe) |
| Agente conversacional acotado | Chat | `POST /api/chat` | `chat_messages` (memoria por parcela) |
| Conectar / guardar perfil | Ajustes | `POST /api/profiles/connect` | `user_profiles` (preferencias/sesión) |
| Conteo por dron (standby) | Conteo | Subir ortomosaico | `plant_counts` + Storage |

### 3.2 Pipeline de Teledetección (Índices Espectrales)

```mermaid
flowchart TB
    G(["GeoJSON del polígono + rango (default: -5 años)"])
    S1["Sentinel Hub Statistical API<br/>Buscar escenas S2-L2A · filtrar nubes"]
    S2["EvalScript por índice:<br/>NDVI=(B08-B04)/(B08+B04)<br/>EVI=2.5*(B08-B04)/(B08+6*B04-7.5*B02+1)<br/>SAVI=(B08-B04)*(1+0.5)/(B08+B04+0.5)<br/>NDWI=(B03-B08)/(B03+B08)<br/>NDRE=(B08-B05)/(B08+B05)"]
    S3["Agregación mensual<br/>(1 punto/mes, menor % nubes)"]
    P["vegetation_indices<br/>(persistido, UNIQUE field+type+date)"]
    R["Heatmap PNG ~10 m/px<br/>(Process API → colormap, no persiste)"]

    G --> S1 --> S2 --> S3 --> P
    S2 --> R
```

**Detalles clave:**
- **5 índices:** NDVI (salud general), EVI (corrige aerosoles), SAVI (suelo desnudo), NDWI (agua), NDRE (clorofila)
- **Backend:** `backend/core/indices.py` (fórmulas vectorizadas seguras ante /0) + `backend/services/remote_sensing.py` (evalscripts genéricos via `_INDEX_CONFIG`)
- **API externa:** Copernicus CDSE (Sentinel Hub, Statistical API para series, Process API para heatmaps)
- **Reproceso:** `POST /api/vegetation/reprocess` recalcula los 5 índices y sobrescribe en `vegetation_indices`

### 3.3 Pipeline de Clima (Open-Meteo Horario y Persistencia)

```mermaid
flowchart LR
    C(["field_id + Coordenadas de BD"])
    OM["Open-Meteo Archive API<br/>──────────<br/>13 variables horarias"]
    DB[("weather_data<br/>(persistido, UNIQUE field+time)")]
    A["Agregación mensual en memoria<br/>(5 variables para UI)"]
    R["Serie mensual → Chart.js"]

    C --> OM --> DB --> A --> R
```

**Variables persistidas (13):** temperatura a 2m, humedad relativa, punto de rocío, cobertura de nubes, presión MSL, velocidad y dirección del viento, precipitaciones, radiación de onda corta, evapotranspiración FAO, déficit de presión de vapor, temperatura y humedad del suelo.
**Detalles clave:**
- La UI envía `field_id` al endpoint `/api/weather`, pudiendo solicitar la serie horaria completa (`raw: true`).
- El servicio obtiene las coordenadas de la parcela desde la base de datos, consulta Open-Meteo para las variables horarias, formatea e inserta de forma idempotente en `weather_data`. Devuelve la agregación mensual histórica por defecto, o la serie horaria cruda si se solicita para que la UI realice sus propios cálculos agronómicos y acumulados client-side.
- **Solo horas observadas:** el archivo de Open-Meteo devuelve también horas futuras; no se guardan ni se devuelven (tampoco las ya guardadas). Si el rango llega a hoy y el último dato con temperatura tiene más de 24 h, se pide solo la cola (desde ese día) y se une sin duplicar; si falla, se devuelve lo guardado y se registra un aviso. La descarga completa por huecos o extremos se mantiene.


### 3.4 Backfill Selectivo e Incremental de Índices

```
POST /api/fields {selected_indices: ["ndvi","ndwi"]}
        → create_parcel() → run_indices_backfill(indices=["ndvi","ndwi"]) (BackgroundTask)
                                        ↓
                    por cada índice: index_series_monthly(geojson, index)
                                        ↓
                          Sentinel Hub Statistical API (5 años)
                                        ↓
                          upsert_index_points → vegetation_indices

PATCH /api/fields/{id} {selected_indices: ["ndvi","ndwi","ndre"]}
        → compara con calculated_indices (o con la selección previa)
        → run_indices_backfill(indices=["ndre"]) (solo el diferencial)
```

- **Alta selectiva:** solo se consulta Sentinel-2 para las variables elegidas por el usuario; `run_ndvi_backfill` se conserva como wrapper retrocompatible de un único índice.
- **Expansión incremental:** `PATCH /api/fields/{id}` detecta los índices nuevos respecto a los ya calculados (o a la selección anterior si no se pueden consultar) y agenda en `BackgroundTasks` únicamente esos índices. La respuesta incluye `selected_indices`.
- **Lectura:** `GET /api/fields` y `GET /api/fields/{id}` devuelven `selected_indices`; el detalle añade `calculated_indices` (series presentes en `vegetation_indices`).
- Idempotente: `UNIQUE(field_id, index_type, date)` evita duplicados
- Si faltan credenciales Copernicus, se emite `backfill_skip` y no se consulta la API externa. Los eventos `backfill_start`/`backfill_done`/`backfill_error` incluyen la lista de índices procesados.

### 3.5 Agente RAG Acotado a Parcela (Function Calling)

```
POST /api/chat → history + message + field_id/field_name + TOOLS_SCHEMA → proveedor de LLM
                                                                            ↓
                                                                   ¿tool_calls? ─sí→ ejecutar herramienta → resultado → proveedor
                                                                            | no
                                                                            ↓
                                                                   reply + tool_logs + artifacts → chat_messages
```

**Herramientas** (el modelo solo elige parcelas, variables y fechas; nunca aporta valores):

| Herramienta | Argumentos (opcionales entre corchetes) | Artefacto |
| :--- | :--- | :--- |
| `get_vegetation_index_trend` | `field_name`, [`index`, `start_date`, `end_date`] | — |
| `get_weather_context` | `field_name`, [`start_date`, `end_date`] | — |
| `get_field_planting_density` | `field_name` (en desarrollo, depende del Conteo) | — |
| `mostrar_grafica` | `field_name`, `variables[]`, [fechas] | `chart` |
| `comparar_parcelas` | `field_names[]` (2–6), `variable`, [fechas] | `chart` (una serie por parcela) |
| `mostrar_tabla` | `field_names[]`, `variables[]`, [fechas] | `table` |
| `mostrar_mapa` | `field_names[]` | `map` |
| `resumen_parcela` | `field_name` | `table` |
| `ver_alertas` | [`field_name`] | `table` (solo si hay alertas) |

Variables: `ndvi`, `evi`, `savi`, `ndwi`, `ndre`, `temp_mean_c`, `precip_mm`. Los argumentos se validan contra el esquema; uno inválido vuelve al modelo como texto, sin 500. Los opcionales admiten `null` en el esquema (los modelos lo envían) y `""`/`"none"`/`"null"` cuentan como ausentes.

**Alertas agronómicas (`GET /api/alerts`, Fase 14).** Reglas puras en `core/alerts.py`, datos en `services/alerts.py`. Parámetros: `field_id` (opcional; inexistente → 404), `drop_pct` 5–80 (15) y `frost_c` −10 a 10 (2). Respuesta: `alerts[]` (alta primero, luego fecha) y `not_evaluated[]`; lo no evaluado nunca se muestra como "sin riesgo". La clave adicional `evaluated[]` lleva la medida de todo lo evaluado (valor, fecha, umbral y, según el tipo, `reference` o `days`/`days_below`); con ella `ver_alertas` dice por parcela qué se evaluó y con qué resultado.

- **Caída de índice** (los que sigue la parcela entre NDVI, EVI, SAVI y NDRE; NDWI no, cruza el cero; sin selección, NDVI): última observación (≤45 días) frente a la media de los 120 días anteriores (≥3 observaciones, media > 0). Media si cae `drop_pct` %, alta si el doble. No es un diagnóstico: puede ser estacional o cosecha.
- **Helada:** `temperature_2m_min`, 7 días, `timezone=auto`, en el centroide ([Open-Meteo Forecast API](https://open-meteo.com/en/docs)). Media si mínima ≤ `frost_c`, alta si ≤ 0 °C. Máximo 5 peticiones simultáneas, 8 s de espera y caché de 1 h por coordenada a 2 decimales (por proceso).
- **Condiciones de Open-Meteo** ([términos](https://open-meteo.com/en/terms), consultados el 2026-12-22): la API gratuita es solo para **uso no comercial**, con menos de 600 llamadas/min, 5 000/h y 10 000/día; datos CC BY 4.0 (exige atribución). Un uso comercial requiere plan de pago.

**Modo demo (`/#demo`, Fase 14).** `frontend/src/scripts/demo.js` responde en el navegador con datos ficticios marcados «DEMO»: `apiFetch()` no llega a hacer ninguna petición a `/api`, no hay IA ni escritura en base de datos, y al salir se restaura el `localStorage` previo.

**Contrato de artefactos** (`artifacts`, lista posiblemente vacía en `POST /api/chat` y en cada mensaje del historial):

```json
{"type": "chart", "title": "...", "kind": "line|bar", "x": ["2026-01-01"],
 "series": [{"label": "NDVI", "unit": "", "kind": "line", "data": [0.71]}]}
{"type": "table", "title": "...", "columns": ["Parcela"], "rows": [["Lote A"]]}
{"type": "map", "title": "...", "field_ids": ["uuid"]}
```

- **Alineación:** los índices tienen un punto por pasada y el clima es mensual (fechado el día 1). `x` es la unión ordenada de fechas y cada serie vale `null` donde no tiene dato; no se interpola. La UI debe unir los huecos (`spanGaps`).
- **Rango:** 12 meses por defecto; el fin nunca pasa de hoy. Con variables de clima (y en `get_weather_context`) se amplía a meses completos y el mes en curso se declara parcial en el título o resumen. La caché horaria se vuelve a descargar si le falta el principio o el final del rango.
- **Estadísticos:** los resúmenes incluyen la media; el prompt prohíbe dar estadísticos que la herramienta no devolvió. Un `tool_use_failed` del proveedor se reintenta una vez.
- **Topes:** 5 artefactos por respuesta, 400 puntos por serie, 6 series por gráfica, 100 filas por tabla. Los recortes conservan lo más reciente y se declaran en el título.
- **Cuota:** al modelo le llega un resumen corto; los artefactos del historial no se le reenvían.
- **Prudencia:** el prompt incluye la fecha de hoy y prohíbe proponer dosis, productos o diagnósticos sin datos; las causas se presentan como hipótesis. Es una instrucción al modelo, no un filtro.

**Proveedores de LLM** (tabla `LLM_PROVIDERS` en `backend/config.py`; todos se llaman con un único cliente `httpx` a `<URL base>/chat/completions` con `Authorization: Bearer`):

| Proveedor | URL base | Modelo por defecto | Nivel gratuito |
| :--- | :--- | :--- | :--- |
| `groq` | `https://api.groq.com/openai/v1` | `openai/gpt-oss-120b` (o `GROQ_MODEL`) | Con límites por minuto y día |
| `google` | `https://generativelanguage.googleapis.com/v1beta/openai` | `gemini-3.5-flash-lite` | Usa el contenido para mejorar sus productos |
| `openrouter` | `https://openrouter.ai/api/v1` | `nvidia/nemotron-3.5-lightning:free` | `:free`: 20 peticiones/min y 50/día (1000/día con 10 créditos comprados) |

- **Cabeceras:** `X-User-LLM-Provider`, `X-User-LLM-Key`, `X-User-LLM-Model` (opcional). `X-User-Groq-Key` equivale a `provider=groq`; si llegan las nuevas, mandan. Llave sin proveedor, proveedor desconocido o modelo mal formado → 422; sin llave → 400.
- **Sin SSRF:** el usuario nunca envía una URL. Solo el operador puede fijar `LLM_BASE_URL` (endpoint compatible con OpenAI): entonces **todas** las peticiones van allí, con la llave que envíe el usuario (en desarrollo, la del entorno) y el modelo del usuario o `LLM_MODEL`.
- **Desarrollo:** sin llave en cabeceras se usa `LLM_PROVIDER` + `LLM_API_KEY` + `LLM_MODEL` y después `DEV_GROQ_API_KEY`, sin enviar la llave de un proveedor a otro. En producción no hay fallback de llaves.
- **`tool_calls`** se reenvía intacto (Gemini exige recibir su firma de razonamiento).
- **Errores:** llevan el nombre del proveedor y nunca la llave ni su mensaje original: 401, 402 (saldo), 429 (con `Retry-After`; distingue el modelo gratuito saturado de tu cuota), 503 (modelo saturado), 504 (sin respuesta en 120 s) y 502; un 200 con `error` en el cuerpo se trata como error.
- **Estado:** `GET /api/credentials/status` devuelve `llm`, `llm_provider` y, por compatibilidad, `groq`.

**Detalles de acotamiento:**
- Al interactuar con el chat, la UI incluye el `field_id` y `field_name` de la parcela seleccionada.
- El backend adapta el prompt del sistema del agente para advertir que el usuario está enfocado específicamente en la parcela activa, reduciendo alucinaciones y acotando los resultados de búsqueda. El historial del chat guardado se filtra también bajo el `field_id` (o `IS NULL` para el contexto general).

### 3.6 Perfiles de Usuario y Modos de Sesión

El servicio de perfiles `/api/profiles` gestiona y asocia los datos de usuario a través del hash SHA-256 del host Supabase.
*   **Modo Efímero:** Sin persistencia del perfil.
*   **Modo Guardado Temporal:** Al reconectar mediante fingerprint del host Supabase en `localStorage`, se recuperan de `user_profiles` el nombre de usuario, la parcela activa y las preferencias de personalización. Las llaves API no se guardan jamás.
*   **Modo Compartido (Read-Only):** Carga un perfil visor con `#profile=ID` bloqueando controles de edición, telemetría y chat.

### 3.7 Reprocesamiento de Datos (SF13.5)

```
POST /api/vegetation/reprocess {field_id, mode, indices?}
                    │
          ┌─────────┼─────────┐
          │         │         │
      "indices"  "weather"  "all"
          │         │         │
          ▼         ▼         ▼
  indices o      (sin       indices o
  selected_      cálculo    selected_
  indices:       de índice)  indices:
   Copernicus API            Copernicus API
   → upsert_index            → upsert_index
                      │
                      └─── weather: flag True
```

- **Modos:** `indices` (solo Sentinel-2), `weather` (recarga clima), `all` (ambos)
- **Selección:** si se envía `indices`, se valida cada uno, se recalcula solo ese subconjunto y se anexa a `selected_indices` de la parcela vía `update_field_attributes`. Si se omite, se usan los `selected_indices` de la parcela o, en su defecto, los cinco índices.
- **Uso típico:** parcelas legacy (ej. Camposol) creadas antes de Fase 13 que solo tienen NDVI, o incorporación de una variable satelital nueva sin recalcular las existentes.
- **Eventos:** emite `reprocess_done` con resumen de puntos por índice y la selección resultante.

---

## 4. Flujo de Secuencia

### 4.1 Crear Parcela + Backfill

```mermaid
sequenceDiagram
    actor U as Agrónomo
    participant C as UI (Astro)
    participant G as Gateway (FastAPI)
    participant S as Services
    participant COP as Copernicus CDSE
    participant DB as Supabase

    U->>C: Dibuja polígono + nombre + variables satelitales
    C->>G: POST /api/fields {name, geojson, crop_variety, selected_indices} + X-User-*-Key
    G->>S: create_parcel(geojson, name, crop_variety, selected_indices)
    S->>DB: INSERT fields (ST_GeomFromGeoJSON)
    DB-->>S: field_id
    S-->>G: {id, name, area_ha, crop_variety, selected_indices}
    G-->>C: {id, name, area_ha, selected_indices}
    Note over C: Parcela creada
    par Backfill selectivo asíncrono (BackgroundTask)
        loop por cada índice elegido
            S->>COP: index_series_monthly(index, 5 años)
            COP-->>S: Serie mensual del índice
            S->>DB: upsert_index_points → vegetation_indices
        end
        Note over S: ~32-33 puntos por índice (1/mes × 5 años)
    end
```

### 4.2 Consultar Teledetección + Clima

```mermaid
sequenceDiagram
    actor U as Agrónomo
    participant C as UI (Astro)
    participant G as Gateway
    participant DB as Supabase

    U->>C: Selecciona parcela + índice
    C->>G: POST /api/vegetation/{index} {field_id}
    G->>DB: SELECT FROM vegetation_indices
    DB-->>G: Serie mensual
    G-->>C: {index, series}
    C->>G: POST /api/weather {field_id}
    G->>DB: SELECT FROM weather_data
    DB-->>G: Serie horaria persistida
    alt Caché insuficiente (<90% de horas)
        G->>G: Open-Meteo Archive (on-demand)
        G->>DB: UPSERT weather_data
        DB-->>G: Serie horaria actualizada
    end
    G->>G: Agregación mensual
    G-->>C: Serie climática mensual
    C->>C: Chart.js: línea + barras
    U->>C: Clic "Generar" heatmap
    C->>G: POST /api/vegetation/{index}/raster
    G->>COP: Process API → PNG colormap
    COP-->>G: bytes PNG
    G-->>C: image/png
    C->>C: Muestra en heatmap-box
```

### 4.3 Reprocesar Datos (SF13.5)

```mermaid
sequenceDiagram
    actor U as Agrónomo
    participant C as UI (Astro)
    participant G as Gateway
    participant COP as Copernicus CDSE
    participant DB as Supabase

    U->>C: Clic "Reprocesar" → modal
    U->>C: Selecciona modo y variables + "Ejecutar"
    C->>G: POST /api/vegetation/reprocess {field_id, mode, indices?}
    alt mode = "indices" o "all"
        loop for each index en indices o selected_indices
            G->>COP: index_series_monthly(index)
            COP-->>G: Serie mensual
            G->>DB: upsert_index_points (sobrescribe)
        end
        G->>DB: update selected_indices (une los índices reprocesados)
    end
    alt mode = "weather" o "all"
        Note over G: Weather flag True (on-demand)
    end
    G-->>C: {indices: [{index, points}...], weather}
    C->>C: Refresca gráfico
```

### 4.4 Chat con Agente RAG

```mermaid
sequenceDiagram
    actor U as Agrónomo
    participant C as UI
    participant G as Gateway
    participant Groq as Proveedor LLM
    participant DB as Supabase

    U->>C: Escribe consulta
    C->>G: POST /api/chat {session_id, message}
    G->>Groq: messages + tools (TOOLS_SCHEMA)
    Groq-->>G: tool_calls o reply
    alt tool_calls
        G->>G: Ejecuta herramienta (consulta BD)
        G->>Groq: resultado de herramienta
        Groq-->>G: reply final
    end
    G->>DB: INSERT chat_messages
    G-->>C: {reply, tool_logs, artifacts}
    C->>C: Renderiza respuesta, tool logs y artefactos
```

### 4.5 Configurar Credenciales BYOK

```mermaid
sequenceDiagram
    actor U as Usuario
    participant C as UI
    participant G as Gateway

    U->>C: Ingresa Groq Key + Copernicus ID/Secret + Supabase URL/Key
    U->>C: Clic "Usar en esta sesión"
    C->>C: creds = {groq, copId, copSecret, sbUrl, sbKey} (solo memoria)
    C->>G: GET /api/credentials/status (sin X-User-*)
    G-->>C: {env, groq, copernicus, supabase} (estado DEV_*)
    C->>C: Actualiza status (verde/ámbar/rojo)
    Note over C: Al refrescar, creds se borra
    U->>C: Navega a Parcelas
    C->>G: POST /api/fields + X-User-Copernicus-Secret (desde memoria)
    G->>G: Extrae UserKeys → usa → descarta
```

### 4.6 Conteo por Dron (Diferido — Standby)

> `COUNTING_ENABLED=false` — infraestructura creada pero inactiva. Diagrama de referencia para cuando se active.

```mermaid
sequenceDiagram
    actor U as Agrónomo
    participant C as UI
    participant G as Gateway
    participant Q as PGMQ (standby)
    participant W as Worker (standby)
    participant DB as Supabase

    U->>C: Sube ortomosaico
    C->>G: POST /api/count (multipart)
    Note over G: Responde 503 si COUNTING_ENABLED=false
    G-->>C: {detail: "Conteo en desarrollo"}
```

---

## 5. Modelo de Datos (ER Diagram)

### 5.1 Diagrama Entidad-Relación

```mermaid
erDiagram
    FIELDS {
        uuid id PK
        uuid user_id "propietario (BYOK, nullable)"
        text name "nombre legible"
        geometry geom "Polygon 4326"
        text crop_variety
        text field_type
        text soil_type
        text irrigation_system
        text pests_diseases
        date plantation_date
        integer num_plants
        text historical_yield
        text target_market
        text document_metadata
        timestamp created_at
    }

    VEGETATION_INDICES {
        serial id PK
        uuid field_id FK
        text index_type "ndvi|evi|savi|ndwi|ndre"
        date date "primer día del mes"
        double mean_value "valor medio zonal"
        double min_value
        double max_value
        double cloud_cover
        text source "default: sentinel2"
    }

    USER_PROFILES {
        uuid id PK
        text display_name "nombre legible"
        text supabase_url_hash "SHA-256 hash"
        uuid active_field_id FK "active field, nullable"
        jsonb preferences "JSON configurations"
        text session_mode "ephemeral|saved|shared"
        timestamp created_at
        timestamp updated_at
    }

    WEATHER_DATA {
        uuid id PK
        uuid field_id FK
        timestamptz timestamp "UNIQUE(field_id, timestamp)"
        real temperature_2m
        real relative_humidity_2m
        real dewpoint_2m
        real cloud_cover
        real pressure_msl
        real wind_speed_10m
        real wind_direction_10m
        real precipitation
        real shortwave_radiation
        real et0_fao_evapotranspiration
        real vapour_pressure_deficit
        real soil_temperature_0_to_7cm
        real soil_moisture_0_to_7cm
        timestamptz created_at
    }

    PLANT_COUNTS {
        serial id PK
        uuid user_id
        uuid field_id FK "nullable"
        text image_url "bucket privado"
        integer count "CHECK >= 0"
        jsonb result_json "detecciones"
        timestamp processed_at
    }

    CHAT_MESSAGES {
        serial id PK
        uuid user_id
        text session_id "hilo conversacional"
        text role "user|assistant"
        text content
        jsonb artifacts "default []"
        timestamp created_at
        uuid field_id FK "nullable"
    }

    EVENTS {
        bigserial id PK
        text action "ej: nav|error|backfill_start"
        text session_id "correlación UI"
        jsonb meta "contexto redactado"
        timestamp created_at
    }

    FIELDS ||--o{ VEGETATION_INDICES : "tiene"
    FIELDS ||--o{ PLANT_COUNTS : "tiene (standby)"
    FIELDS ||--o{ WEATHER_DATA : "clima"
    FIELDS ||--o{ USER_PROFILES : "activo"
    FIELDS ||--o{ CHAT_MESSAGES : "contexto"
```

### 5.2 Descripción de Tablas

| Tabla | Propósito | Creada en | Registros típicos |
|-------|-----------|-----------|-------------------|
| `fields` | Parcelas agrícolas con geometría (Polygon 4326) | `0001_initial_schema.sql` | 1–50 por espacio |
| `vegetation_indices` | Serie mensual de los 5 índices espectrales (NDVI/EVI/SAVI/NDWI/NDRE) | `0001_initial_schema.sql` | ~33 pts/mes × 5 índices = ~165 por parcela |
| `weather_data` | Registro histórico horario de 13 variables de clima de Open-Meteo | `0001_initial_schema.sql` | 24 pts/día × variables por parcela |
| `user_profiles` | Perfiles de usuario y preferencias de sesión asociadas de forma segura | `0001_initial_schema.sql` | 1 por host Supabase |
| `plant_counts` | Resultados de conteo por dron (standby, sin escrituras) | `0001_initial_schema.sql` | 0 (inactiva) |
| `chat_messages` | Memoria conversacional del agente RAG | `0001_initial_schema.sql`, `0003_chat_message_artifacts.sql` | Variable por sesión |
| `events` | Telemetría de UI/backend (opcional, si `EVENTS_PERSIST=true`) | `0001_initial_schema.sql` | ~500 últimos en buffer |

### 5.3 Constraints y Relaciones Clave

- **`vegetation_indices`**: `UNIQUE(field_id, index_type, date)` — un valor por parcela/índice/mes
- **`fields.geom`**: índice GIST (`fields_geom_gist_idx`) para acelerar búsquedas espaciales
- **`chat_messages`**: índice compuesto `(session_id, created_at)` para historial rápido
- **`events`**: índice compuesto `(session_id, created_at)` para trazabilidad de sesión

### 5.4 Estrategia de Persistencia

| Dato | Persistencia | Estrategia |
|------|-------------|------------|
| Parcelas | `fields` | INSERT/UPDATE/DELETE vía repositorios |
| Índices espectrales | `vegetation_indices` | Upsert idempotente (ON CONFLICT DO UPDATE) |
| Clima | `weather_data` | Upsert idempotente por `(field_id, timestamp)`; agregación mensual en el backend |
| Chat | `chat_messages` | INSERT al finalizar turno |
| Telemetría | Buffer (`deque`) + opcional `events` | Buffer en memoria (500 máx); persistencia best-effort si `EVENTS_PERSIST=true` |
| Conteo | `plant_counts` + Storage | Standby sin escrituras |

---

## 6. Arquitectura de Despliegue (Infraestructura)

```mermaid
flowchart LR
    subgraph Local["Entorno de Desarrollo"]
        direction TB
        DEV["docker-compose<br/>ui · api · worker"]
        DEV_DB[("postgis/postgis + MinIO")]
        DEV --- DEV_DB
    end

    subgraph Pipeline["CI/CD"]
        direction TB
        LINT["Ruff + pytest + Playwright"]
        BUILD["Build Docker images<br/>(modelo empaquetado)"]
        LINT --> BUILD
    end

    subgraph Prod["Producción (Capa Gratuita)"]
        direction TB
        HF["Hugging Face Spaces<br/>(1 contenedor Docker)<br/>gateway FastAPI: UI / + API /api"]
        SUPA[("Supabase<br/>PostGIS · Storage · PGMQ")]
        HF <-->|"asyncpg / HTTPS (BYOK)"| SUPA
    end

    Local -->|"git push al Space"| Pipeline
    Pipeline -->|"HF construye el Dockerfile"| Prod
```

**Notas de despliegue:**
- **Un solo servicio**: el `Dockerfile` de la raíz compila Astro (Node) y corre el gateway FastAPI que sirve UI + API en el mismo origen. Se publica con `git push` al repo del Space (`scripts/deploy_hf.ps1`); HF construye la imagen. Corre como **usuario no-root (1000)**.
- HF Spaces CPU básica da **16 GB RAM** (holgado para las deps); el Space **se duerme a las 48 h** sin uso (cold start 30–60 s). El **módulo de conteo arranca en standby** (`COUNTING_ENABLED=false`).
- **Alternativa: Render** (Docker, el mismo `Dockerfile` raíz + `render.yaml`); duerme a 15 min, 512 MB.
- Supabase Free **se pausa a los 7 días** sin actividad → keep-alive con cron ligero.

---

## 7. Decisiones Arquitectónicas Relevantes (ADRs Resumidos)

| Decisión Tomada | Alternativa Descartada | Razón Principal |
| :--- | :--- | :--- |
| **UI en Astro + Tailwind (SPA estática)** | Shiny for Python / Streamlit | Replicar mockup con control total del look; deploy como estático servido por FastAPI. Shiny eliminado en Fase 10. |
| **Monolito modular (un FastAPI, api/ + services/), microservices-ready** | Microservicios reales | En capa gratuita cada servicio extra duerme/cold-start; un solo proceso con límites por dominio es más simple. |
| **Colas PGMQ en Supabase** | Redis / RabbitMQ | Mensajería transaccional ACID embebida en Postgres; **cero costo** y sin infraestructura extra. |
| **Credenciales efímeras (BYOK, solo memoria)** | Persistencia en localStorage o servidor | Elimina todo vector de fuga de secretos; refrescar borra todo. |
| **5 índices espectrales en tabla genérica (vegetation_indices)** | Tabla separada por índice | Una sola tabla con `index_type` discrimina; misma estructura, un solo upsert genérico. |
| **Reproceso vía endpoint dedicado (SF13.5)** | Solo backfill al crear parcela | Parcelas legacy necesitan recalcular índices nuevos; endpoint permite reproceso manual o por script. |
| **Selección y expansión incremental de índices (Fase 5)** | Calcular siempre los 5 índices al crear/editar | Solo se consulta Sentinel-2 para las variables elegidas; el PATCH calcula el diferencial y evita reprocesos innecesarios. |
| **Telemetría en buffer + tabla opcional** | Solo persistencia | Buffer en memoria es instantáneo y suficiente para depuración; BD opcional para trazabilidad larga. |

---

## 8. Seguridad — Modelo de Amenazas y Mitigaciones (Fase 10)

La nueva arquitectura es **un servicio público de un solo origen** (gateway en HF Spaces) bajo **BYOK**. Eso simplifica el modelo: **el servidor no guarda secretos de datos** (los pone cada usuario por sesión), así que un atacante no obtiene credenciales aunque comprometa la instancia.

### 8.1 Superficie de ataque y mitigaciones

| Amenaza | Riesgo | Mitigación (estado) |
| :--- | :--- | :--- |
| **DDoS / flood de la API** | Saturar la única instancia o agotar cuotas de APIs externas (BYOK) | **Rate limiting** en `/api` por IP (ventana deslizante en memoria, `RATE_LIMIT_PER_MIN`, 429 + `Retry-After`) ✅. Borde del host (HF) aporta protección de red volumétrica. ⚠️ Pendiente: la IP sale del **primer** valor de `X-Forwarded-For`, que el cliente puede falsear. |
| **Abuso del ingest de telemetría** (`POST /api/events`) | Spam de eventos | Buffer **acotado** (`deque(maxlen=500)`) ✅; persistencia **off por defecto** (`EVENTS_PERSIST=false`) ✅; cubierto por rate limiting ✅. |
| **Fuga de secretos** | Exponer llaves BYOK | Nunca se persisten; viajan en cabeceras `X-User-*` y se descartan ✅. La telemetría **redacta** claves sensibles ✅. No se loguean cabeceras ✅. `.env` fuera del bundle (`.gitignore`) ✅. |
| **SSRF** (URLs de datos controladas por el usuario) | Forzar al server a conectar a hosts internos | El usuario solo apunta a **su propia** BD; conviene validar esquema/host de Supabase URL (📋 pendiente: allowlist de hosts). |
| **Inyección de prompt** (agente RAG) | Manipular al LLM | El agente solo expone **9 herramientas tipadas que no modifican datos del usuario** (el clima se cachea en BD); no ejecuta acciones destructivas ✅. |
| **Agotamiento de recursos** (polígonos enormes, heatmap) | OOM/CPU | `resx/resy` fijos y rango acotado en NDVI ✅; `MAX_UPLOAD_MB` en subidas ✅. |
| **Clickjacking / MIME sniffing / XSS heredado** | Embeber la app, sniffing | Cabeceras `X-Frame-Options: SAMEORIGIN`, `X-Content-Type-Options: nosniff`, `Referrer-Policy` ✅. |
| **CORS demasiado abierto** | Peticiones cross-site con credenciales | En HF la UI y la API son **mismo origen**. La UI de Amplify (`PUBLIC_API_URL` = origen del Space) llama por CORS: solo los orígenes de `ALLOWED_ORIGINS`; `*` se ignora en producción. CORS envuelve al limitador, así que 429 y 500 llegan legibles al navegador y los preflight no consumen cupo ✅. Guía: `docs/ejecucion.md` §5.7. |
| **Contenedor con privilegios** | Escalada si hay RCE | La imagen corre como **usuario no-root (1000)** ✅. |

### 8.2 Defensa en profundidad (capas)

1. **Borde del host (HF Spaces):** TLS y protección de red base.
2. **Gateway:** rate limiting + cabeceras de hardening + tamaños de subida acotados.
3. **Datos (Supabase):** RLS por usuario (efectiva si se adopta Auth multiusuario), Storage privado + Signed URLs.
4. **BYOK:** sin secretos en el server → el impacto de un compromiso es mínimo.
