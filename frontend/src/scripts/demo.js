/**
 * Deterministic client-side Demo dataset and API responder.
 * Alert rules mirror backend/core/alerts.py; in demo mode NO request ever leaves the browser.
 */

const _MAX_AGE_DAYS = 45;
const _BASELINE_DAYS = 120;
const _MIN_BASELINE = 3;
const _FORECAST_DAYS = 7;

function addDays(isoDate, delta) {
  const [y, m, d] = isoDate.split("-").map(Number);
  const dt = new Date(Date.UTC(y, m - 1, d + delta));
  const yy = dt.getUTCFullYear();
  const mm = String(dt.getUTCMonth() + 1).padStart(2, "0");
  const dd = String(dt.getUTCDate()).padStart(2, "0");
  return `${yy}-${mm}-${dd}`;
}

function diffDays(laterIso, earlierIso) {
  const [y1, m1, d1] = laterIso.split("-").map(Number);
  const [y2, m2, d2] = earlierIso.split("-").map(Number);
  return Math.round((Date.UTC(y1, m1 - 1, d1) - Date.UTC(y2, m2 - 1, d2)) / 86400000);
}

function makeResponse(body, status = 200) {
  return {
    ok: status >= 200 && status < 300,
    status,
    json: async () => body,
    text: async () => JSON.stringify(body),
    blob: async () => new Blob([], { type: "image/png" }),
  };
}

function evaluateDropDemo(series, dropPct, todayIso, label = "NDVI") {
  const points = (series || [])
    .filter((p) => p && typeof p.mean_value === "number" && Number.isFinite(p.mean_value))
    .map((p) => ({ date: String(p.date).slice(0, 10), value: p.mean_value }))
    .sort((a, b) => a.date.localeCompare(b.date));

  if (!points.length) return [null, "Sin observaciones."];
  const last = points[points.length - 1];
  if (diffDays(todayIso, last.date) > _MAX_AGE_DAYS) {
    return [null, `La última observación (${last.date}) tiene más de ${_MAX_AGE_DAYS} días.`];
  }
  const start = addDays(last.date, -_BASELINE_DAYS);
  const previous = points.filter((p) => p.date >= start && p.date < last.date).map((p) => p.value);
  if (previous.length < _MIN_BASELINE) {
    return [
      null,
      `Se necesitan al menos ${_MIN_BASELINE} observaciones en los ${_BASELINE_DAYS} días anteriores a la última.`,
    ];
  }
  const reference = previous.reduce((a, b) => a + b, 0) / previous.length;
  if (reference <= 0) return [null, "La media de referencia es cero o negativa."];
  const drop = Math.round(((reference - last.value) / reference) * 100 * 1e6) / 1e6;
  if (drop < dropPct) return [null, null];
  return [
    {
      severity: drop >= 2 * dropPct ? "alta" : "media",
      date: last.date,
      value: Number(last.value.toFixed(4)),
      unit: "",
      threshold: Number((reference * (1 - dropPct / 100)).toFixed(4)),
      reference: Number(reference.toFixed(4)),
      message: `${label} cayó ${drop.toFixed(1)} % respecto a la media de los ${_BASELINE_DAYS} días previos (${last.value.toFixed(3)} frente a ${reference.toFixed(3)}, ${last.date}). Puede ser estacional o por cosecha: no es un diagnóstico, confírmalo en campo.`,
    },
    null,
  ];
}

function evaluateFrostDemo(dailyForecast, frostC) {
  const days = (dailyForecast || []).filter((d) => typeof d.temp_min_c === "number" && Number.isFinite(d.temp_min_c));
  const reason = days.length < _FORECAST_DAYS ? `Pronóstico incompleto: ${days.length} de ${_FORECAST_DAYS} días con dato.` : null;
  const cold = days.filter((d) => d.temp_min_c <= frostC);
  if (!cold.length) return [null, reason];
  const worst = cold.reduce((a, b) => (b.temp_min_c < a.temp_min_c ? b : a));
  return [
    {
      severity: worst.temp_min_c <= 0 ? "alta" : "media",
      date: worst.date,
      value: worst.temp_min_c,
      unit: "°C",
      threshold: frostC,
      reference: null,
      message: `Mínima prevista de ${worst.temp_min_c} °C el ${worst.date}; ${cold.length} de ${days.length} días con mínima de ${frostC} °C o menos.`,
    },
    reason,
  ];
}

export function computeDemoAlerts(dataset, dropPct = 15, frostC = 2) {
  const safeDrop = Math.max(5, Math.min(80, Number.isFinite(Number(dropPct)) ? Number(dropPct) : 15));
  const safeFrost = Math.max(-10, Math.min(10, Number.isFinite(Number(frostC)) ? Number(frostC) : 2));
  const alerts = [];
  const notEvaluated = [];

  for (const field of dataset.fields) {
    const ndviSeries = dataset.indices[field.id]?.ndvi || [];
    const [dropAlert, dropReason] = evaluateDropDemo(ndviSeries, safeDrop, dataset.baseDate, "NDVI");
    if (dropAlert) {
      alerts.push({
        type: "caida_indice",
        field_id: field.id,
        field_name: field.name,
        variable: "NDVI",
        ...dropAlert,
      });
    } else if (dropReason) {
      notEvaluated.push({
        type: "caida_indice",
        field_id: field.id,
        field_name: field.name,
        reason: dropReason,
      });
    }

    const forecast = dataset.forecasts[field.id] || [];
    const [frostAlert, frostReason] = evaluateFrostDemo(forecast, safeFrost);
    if (frostAlert) {
      alerts.push({
        type: "helada",
        field_id: field.id,
        field_name: field.name,
        variable: "Temperatura mínima",
        ...frostAlert,
      });
    }
    if (frostReason) {
      notEvaluated.push({
        type: "helada",
        field_id: field.id,
        field_name: field.name,
        reason: frostReason,
      });
    }
  }

  alerts.sort((a, b) => {
    const sev = (x) => (x === "alta" ? 0 : 1);
    if (sev(a.severity) !== sev(b.severity)) return sev(a.severity) - sev(b.severity);
    return a.date.localeCompare(b.date);
  });

  return { alerts, not_evaluated: notEvaluated };
}

/**
 * Generates deterministic agronomic demo data relative to todayIso (YYYY-MM-DD).
 * @param {string} [todayIso]
 */
export function createDemoDataset(todayIso) {
  const baseDate = todayIso || new Date().toISOString().slice(0, 10);
  const fields = [
    {
      id: "demo-field-1",
      name: "DEMO · Finca Norte",
      area_ha: 12.5,
      lat: -11.372,
      lon: -77.375,
      crop_variety: "Arándanos",
      field_type: "Riego tecnificado",
      soil_type: "Franco arenoso",
      irrigation_system: "Goteo",
      pests_diseases: "Ninguna activa",
      plantation_date: addDays(baseDate, -180),
      num_plants: 42000,
      historical_yield: "14 t/ha",
      target_market: "Exportación",
      document_metadata: "Datos de demostración",
      selected_indices: ["ndvi", "evi", "savi", "ndwi", "ndre"],
      geojson: {
        type: "Polygon",
        coordinates: [[[-77.382, -11.378], [-77.368, -11.378], [-77.368, -11.366], [-77.382, -11.366], [-77.382, -11.378]]],
      },
    },
    {
      id: "demo-field-2",
      name: "DEMO · Lote Sur",
      area_ha: 8.2,
      lat: -11.379,
      lon: -77.356,
      crop_variety: "Uva",
      field_type: "Espaldera",
      soil_type: "Franco",
      irrigation_system: "Goteo",
      pests_diseases: "Sin reporte",
      plantation_date: addDays(baseDate, -180),
      num_plants: 18500,
      historical_yield: "22 t/ha",
      target_market: "Exportación",
      document_metadata: "Datos de demostración",
      selected_indices: ["ndvi", "evi", "savi", "ndwi", "ndre"],
      geojson: {
        type: "Polygon",
        coordinates: [[[-77.362, -11.384], [-77.350, -11.384], [-77.350, -11.374], [-77.362, -11.374], [-77.362, -11.384]]],
      },
    },
    {
      id: "demo-field-3",
      name: "DEMO · Parcela Este",
      area_ha: 6.4,
      lat: -11.367,
      lon: -77.341,
      crop_variety: "Paltos",
      field_type: "Ladera",
      soil_type: "Franco limoso",
      irrigation_system: "Microaspersión",
      pests_diseases: "Sin reporte",
      plantation_date: addDays(baseDate, -25),
      num_plants: 2100,
      historical_yield: "11 t/ha",
      target_market: "Local",
      document_metadata: "Datos de demostración",
      selected_indices: ["ndvi", "evi", "savi", "ndwi", "ndre"],
      geojson: {
        type: "Polygon",
        coordinates: [[[-77.346, -11.372], [-77.336, -11.372], [-77.336, -11.362], [-77.346, -11.362], [-77.346, -11.372]]],
      },
    },
  ];

  const indexBases = { ndvi: 0.72, evi: 0.54, savi: 0.49, ndwi: 0.18, ndre: 0.34 };
  const indices = {};
  for (const [fIdx, field] of fields.entries()) {
    indices[field.id] = {};
    // Parcela Este tiene solo 2 pasadas satelitales -> genuinamente no evaluable (_MIN_BASELINE = 3).
    const steps = field.id === "demo-field-3" ? 1 : 12;
    for (const [name, base] of Object.entries(indexBases)) {
      const points = [];
      for (let step = steps; step >= 0; step--) {
        const dt = addDays(baseDate, -step * 14);
        let value = Number((base + 0.04 * Math.sin((step + fIdx) / 2)).toFixed(3));
        // Caída real de ~31% en NDVI en Finca Norte para disparar alerta alta (umbral 15%).
        if (field.id === "demo-field-1" && name === "ndvi" && step === 0) {
          value = 0.49;
        }
        points.push({ date: dt, mean_value: value });
      }
      indices[field.id][name] = points;
    }
  }

  const weatherRaw = {};
  const weatherSummary = {};
  const forecasts = {};
  for (const [fIdx, field] of fields.entries()) {
    const rawList = [];
    const sumList = [];
    for (let day = 168; day >= 0; day--) {
      const dt = addDays(baseDate, -day);
      const meanT = Number((20.8 + 2.4 * Math.sin((day + fIdx) / 14)).toFixed(1));
      const precip = day % 6 === 0 ? Number((3.2 + (day % 5)).toFixed(1)) : 0;
      sumList.push({ date: dt, temp_mean_c: meanT, precip_mm: precip });

      if (day <= 30) {
        const nowMs = Date.now();
        for (let h = 0; h < 24; h += 1) {
          const hh = String(h).padStart(2, "0");
          const ts = `${dt}T${hh}:00:00Z`;
          if (Date.parse(ts) > nowMs) continue;
          const tempH = Number((meanT + 3.5 * Math.sin(((h - 6) / 24) * Math.PI * 2)).toFixed(1));
          const rh = Math.round(62 - 14 * Math.sin(((h - 6) / 24) * Math.PI * 2));
          rawList.push({
            timestamp: ts,
            temperature_2m: tempH,
            relative_humidity_2m: rh,
            soil_temperature_0_to_7cm: Number((meanT - 1.2).toFixed(1)),
            soil_moisture_0_to_7cm: 0.28,
            precipitation: h === 12 ? precip : 0,
            shortwave_radiation: h >= 6 && h <= 18 ? Math.round(520 * Math.sin(((h - 6) / 12) * Math.PI)) : 0,
            wind_speed_10m: Number((8.5 + (h % 5) * 1.1).toFixed(1)),
            et0_fao_evapotranspiration: h >= 6 && h <= 18 ? 0.22 : 0.02,
            vapour_pressure_deficit: Number(Math.max(0.2, 1.1 + 0.5 * Math.sin(((h - 6) / 24) * Math.PI * 2)).toFixed(2)),
          });
        }
      }
    }
    weatherRaw[field.id] = rawList;
    weatherSummary[field.id] = sumList;

    // Pronóstico de 7 días para evaluar heladas
    forecasts[field.id] = Array.from({ length: _FORECAST_DAYS }, (_, i) => {
      const dt = addDays(baseDate, i + 1);
      const isFrost = field.id === "demo-field-2" && i === 1;
      return { date: dt, temp_min_c: isFrost ? 0.8 : 9.5 + i * 0.3 };
    });
  }

  const dataset = { fields, indices, weatherRaw, weatherSummary, forecasts, baseDate };
  dataset.alerts = computeDemoAlerts(dataset, 15, 2);
  return dataset;
}

/**
 * Creates an in-memory responder mirroring the AgroVisión API contract.
 * @param {string} [todayIso]
 */
export function createDemoResponder(todayIso) {
  const ds = createDemoDataset(todayIso);
  const chatHistory = [];

  function buildDemoChatReply(message, fieldId) {
    const lower = String(message || "").toLowerCase();
    const targetField = ds.fields.find((f) => f.id === fieldId) || ds.fields[0];

    // Tabla / comparar ANTES que ndvi / gráfica.
    if (lower.includes("tabla") || lower.includes("compar")) {
      return {
        reply: "**Respuesta de ejemplo, sin IA.** Tabla comparativa construida con las 3 parcelas de demostración.",
        tool_logs: [{ tool: "comparar_parcelas" }],
        artifacts: [
          {
            type: "table",
            title: "DEMO · Comparativa de parcelas",
            columns: ["Parcela", "Cultivo", "Área (ha)", "Último NDVI"],
            rows: ds.fields.map((f) => {
              const ndviSeries = ds.indices[f.id].ndvi;
              return [f.name, f.crop_variety, f.area_ha, ndviSeries[ndviSeries.length - 1].mean_value];
            }),
          },
        ],
      };
    }

    if (lower.includes("alerta") || lower.includes("helada") || lower.includes("caida") || lower.includes("caída")) {
      const computed = computeDemoAlerts(ds, 15, 2);
      return {
        reply:
          `**Respuesta de ejemplo, sin IA.** Se detectaron ${computed.alerts.length} alerta(s) y ${computed.not_evaluated.length} evaluación(es) pendiente(s) en los datos de demostración.`,
        tool_logs: [{ tool: "ver_alertas" }],
        artifacts: [
          {
            type: "table",
            title: "DEMO · Alertas activas",
            columns: ["Severidad", "Parcela", "Variable", "Valor", "Umbral", "Fecha"],
            rows: computed.alerts.map((a) => [
              a.severity,
              a.field_name,
              a.variable,
              `${a.value}${a.unit ? " " + a.unit : ""}`,
              `${a.threshold}${a.unit ? " " + a.unit : ""}`,
              a.date,
            ]),
          },
        ],
      };
    }

    if (lower.includes("mapa")) {
      return {
        reply: "**Respuesta de ejemplo, sin IA.** Pulsa **Ver en el mapa** para centrar las parcelas de demostración.",
        tool_logs: [{ tool: "mostrar_mapa" }],
        artifacts: [
          {
            type: "map",
            title: "DEMO · Parcelas de ejemplo",
            field_ids: ds.fields.map((f) => f.id),
          },
        ],
      };
    }

    if (lower.includes("gráfica") || lower.includes("grafica") || lower.includes("ndvi")) {
      const series = ds.indices[targetField.id].ndvi;
      return {
        reply: `**Respuesta de ejemplo, sin IA.** Mostrando la evolución de NDVI de **${targetField.name}** con datos de demostración.`,
        tool_logs: [{ tool: "mostrar_grafica" }],
        artifacts: [
          {
            type: "chart",
            title: `DEMO · NDVI de ${targetField.name}`,
            kind: "line",
            x: series.map((p) => p.date),
            series: [{ label: "NDVI", unit: "", kind: "line", data: series.map((p) => p.mean_value) }],
          },
        ],
      };
    }

    if (lower.includes("resumen")) {
      const s = ds.indices[targetField.id].ndvi;
      const last = s[s.length - 1].mean_value;
      return {
        reply: `**Respuesta de ejemplo, sin IA.**\n- Parcela: **${targetField.name}** (${targetField.area_ha} ha)\n- Cultivo: ${targetField.crop_variety}\n- Último NDVI: \`${last}\``,
        tool_logs: [{ tool: "resumen_parcela" }],
        artifacts: [],
      };
    }

    return {
      reply:
        "**Respuesta de ejemplo, sin IA.** Esta pregunta libre requiere un proveedor de IA. Abre **Credenciales** para conectar tu llave de Groq, Google Gemini u OpenRouter, o usa una de las preguntas sugeridas.",
      tool_logs: [],
      artifacts: [],
    };
  }

  return async function demoRespond(rawPath, opts = {}) {
    const method = (opts.method || "GET").toUpperCase();
    const path = String(rawPath || "").replace(/^\.?\/api/, "");
    const [cleanPath, queryString = ""] = path.split("?");

    if (cleanPath === "/status" && method === "GET") {
      return makeResponse({ ok: true, demo: true });
    }
    if (cleanPath === "/credentials/status" && method === "GET") {
      return makeResponse({ env: "demo", llm: true, llm_provider: "groq", groq: true, copernicus: true, supabase: true });
    }
    if (cleanPath === "/events") {
      return makeResponse({ ok: true });
    }
    if (cleanPath === "/fields" && method === "GET") {
      return makeResponse(ds.fields);
    }
    if (cleanPath.startsWith("/fields/") && method === "GET") {
      const id = cleanPath.slice("/fields/".length);
      const found = ds.fields.find((f) => f.id === id);
      return found ? makeResponse(found) : makeResponse({ detail: "Parcela demo no encontrada" }, 404);
    }
    if (cleanPath.startsWith("/vegetation/") && method === "POST") {
      if (cleanPath.endsWith("/raster")) {
        return makeResponse({ detail: "No disponible en la demo" }, 403);
      }
      const idx = cleanPath.split("/")[2];
      const body = opts.body ? JSON.parse(opts.body) : {};
      const fSeries = ds.indices[body.field_id] || ds.indices["demo-field-1"];
      return makeResponse({ series: fSeries[idx] || fSeries.ndvi });
    }
    if (cleanPath === "/weather" && method === "POST") {
      const body = opts.body ? JSON.parse(opts.body) : {};
      const fid = body.field_id || "demo-field-1";
      if (body.raw) {
        return makeResponse({ series: ds.weatherRaw[fid] || ds.weatherRaw["demo-field-1"] });
      }
      return makeResponse({ series: ds.weatherSummary[fid] || ds.weatherSummary["demo-field-1"] });
    }
    if (cleanPath === "/alerts" && method === "GET") {
      const params = new URLSearchParams(queryString);
      const dropPct = params.has("drop_pct") ? Number(params.get("drop_pct")) : 15;
      const frostC = params.has("frost_c") ? Number(params.get("frost_c")) : 2;
      return makeResponse(computeDemoAlerts(ds, dropPct, frostC));
    }
    if (cleanPath.startsWith("/chat/history/") && method === "GET") {
      return makeResponse(chatHistory);
    }
    if (cleanPath === "/chat" && method === "POST") {
      const body = opts.body ? JSON.parse(opts.body) : {};
      chatHistory.push({ role: "user", content: body.message || "", artifacts: [] });
      const res = buildDemoChatReply(body.message, body.field_id);
      chatHistory.push({ role: "assistant", content: res.reply, artifacts: res.artifacts });
      return makeResponse({ ...res, session_id: body.session_id || "demo-session" });
    }
    if (cleanPath === "/data/schema" && method === "GET") {
      return makeResponse({
        tables: {
          fields: [{ name: "id", type: "uuid" }, { name: "name", type: "text" }, { name: "area_ha", type: "float" }],
          vegetation_indices: [{ name: "field_id", type: "uuid" }, { name: "date", type: "date" }, { name: "mean_value", type: "float" }],
        },
      });
    }
    if (cleanPath === "/data/fields" && method === "GET") {
      return makeResponse({ rows: ds.fields.map((f) => ({ id: f.id, name: f.name, crop_variety: f.crop_variety, area_ha: f.area_ha })) });
    }

    return makeResponse({ detail: "No disponible en la demo" }, 403);
  };
}
