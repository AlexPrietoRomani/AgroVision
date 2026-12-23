/**
 * Deterministic client-side Demo dataset and API responder.
 * In demo mode NO request ever leaves the browser (not even telemetry).
 */

function addDays(isoDate, delta) {
  const [y, m, d] = isoDate.split("-").map(Number);
  const dt = new Date(Date.UTC(y, m - 1, d + delta));
  const yy = dt.getUTCFullYear();
  const mm = String(dt.getUTCMonth() + 1).padStart(2, "0");
  const dd = String(dt.getUTCDate()).padStart(2, "0");
  return `${yy}-${mm}-${dd}`;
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
      crop_variety: "Arándanos",
      field_type: "Riego tecnificado",
      soil_type: "Franco arenoso",
      irrigation_system: "Goteo",
      pests_diseases: "Ninguna activa",
      plantation_date: addDays(baseDate, -365),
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
      crop_variety: "Uva",
      field_type: "Espaldera",
      soil_type: "Franco",
      irrigation_system: "Goteo",
      pests_diseases: "Sin reporte",
      plantation_date: addDays(baseDate, -540),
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
      crop_variety: "Paltos",
      field_type: "Ladera",
      soil_type: "Franco limoso",
      irrigation_system: "Microaspersión",
      pests_diseases: "Sin reporte",
      plantation_date: addDays(baseDate, -90),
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
    for (const [name, base] of Object.entries(indexBases)) {
      const points = [];
      for (let step = 12; step >= 0; step--) {
        const dt = addDays(baseDate, -step * 14);
        let value = Number((base + 0.05 * Math.sin((step + fIdx) / 2)).toFixed(3));
        // Simula caída clara de NDVI en la parcela 1
        if (field.id === "demo-field-1" && name === "ndvi" && step === 0) {
          value = 0.51;
        }
        points.push({ date: dt, mean_value: value });
      }
      indices[field.id][name] = points;
    }
  }

  const weather = {};
  for (const [fIdx, field] of fields.entries()) {
    const records = [];
    for (let day = 35; day >= -2; day--) {
      const dt = addDays(baseDate, -day);
      const tempBase = 21.5 + 2.2 * Math.sin((day + fIdx) / 4);
      const isFrost = field.id === "demo-field-2" && day === -1;
      records.push({
        timestamp: `${dt}T12:00:00Z`,
        temp_c: Number((isFrost ? 0.8 : tempBase).toFixed(1)),
        relative_humidity_percentage: Math.round(62 + 12 * Math.cos(day / 3)),
        precip_mm: day % 5 === 0 ? Number((4 + (day % 7)).toFixed(1)) : 0,
        solar_radiation_w_m2: Math.round(420 + 80 * Math.sin(day / 2)),
        wind_speed_10m_km_h: Number((9 + (day % 4) * 1.4).toFixed(1)),
        soil_moisture_0_to_7cm_m3_m3: 0.28,
        et0_fao_evapotranspiration_mm: 3.4,
      });
    }
    weather[field.id] = records;
  }

  const alerts = {
    alerts: [
      {
        type: "caida_indice",
        severity: "alta",
        field_id: "demo-field-1",
        field_name: "DEMO · Finca Norte",
        date: baseDate,
        variable: "NDVI",
        value: 0.51,
        unit: "",
        threshold: 0.62,
        reference: 0.73,
        message: "Caída del 30% en NDVI respecto a la media previa (datos de demostración).",
      },
      {
        type: "helada",
        severity: "media",
        field_id: "demo-field-2",
        field_name: "DEMO · Lote Sur",
        date: addDays(baseDate, 1),
        variable: "Temperatura mínima",
        value: 0.8,
        unit: "°C",
        threshold: 2,
        reference: null,
        message: "Mínima prevista de 0.8 °C por debajo del umbral de 2 °C (datos de demostración).",
      },
    ],
    not_evaluated: [
      {
        type: "caida_indice",
        field_id: "demo-field-3",
        field_name: "DEMO · Parcela Este",
        reason: "Aún sin suficientes pasadas satelitales para calcular la media previa.",
      },
    ],
  };

  return { fields, indices, weather, alerts, baseDate };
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

    if (lower.includes("alerta") || lower.includes("helada") || lower.includes("caida") || lower.includes("caída")) {
      return {
        reply:
          "**Respuesta de ejemplo, sin IA.** Se detectaron 2 alertas de demostración: una caída de NDVI en **DEMO · Finca Norte** y riesgo de helada en **DEMO · Lote Sur**.",
        tool_logs: [{ tool: "ver_alertas" }],
        artifacts: [
          {
            type: "table",
            title: "DEMO · Alertas activas",
            columns: ["Severidad", "Parcela", "Variable", "Valor", "Umbral", "Fecha"],
            rows: ds.alerts.alerts.map((a) => [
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
    const cleanPath = path.split("?")[0];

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
      return makeResponse({ data: ds.weather[body.field_id] || ds.weather["demo-field-1"] });
    }
    if (cleanPath === "/alerts" && method === "GET") {
      return makeResponse(ds.alerts);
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
