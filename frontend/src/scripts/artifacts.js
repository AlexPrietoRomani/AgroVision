/**
 * Validation, normalization, and DOM rendering for chat artifacts (chart, table, map).
 * Keeps Chart.js lifecycle isolated from app.js and escapes every dynamic string with esc().
 */
import { esc } from "./escape.js";
import { chartToCsv, tableToCsv } from "./csv.js";

export const MAX_ARTIFACTS = 5;
export const MAX_POINTS = 400;
export const MAX_SERIES = 6;
export const MAX_ROWS = 100;

const SERIES_COLORS = [
  "#047857", // emerald-700
  "#b45309", // amber-700
  "#1d4ed8", // blue-700
  "#b91c1c", // red-700
  "#6d28d9", // violet-700
  "#0f766e", // teal-700
];

function isPlainObject(value) {
  return typeof value === "object" && value !== null && !Array.isArray(value);
}

function normalizeCellValue(value) {
  if (value === null || value === undefined) return null;
  if (typeof value === "number") return Number.isFinite(value) ? value : null;
  if (typeof value === "string") return value;
  if (typeof value === "boolean") return String(value);
  return JSON.stringify(value);
}

/**
 * Validates and caps an artifact payload according to the F12 contract.
 * @param {unknown} raw
 * @returns {{ ok: true, artifact: object } | { ok: false, reason: string }}
 */
export function normalizeArtifact(raw) {
  if (!isPlainObject(raw) || typeof raw.type !== "string") {
    return { ok: false, reason: "Formato de artefacto inválido." };
  }

  const title = typeof raw.title === "string" && raw.title.trim() ? raw.title.trim() : "Artefacto";

  if (raw.type === "chart") {
    if (!Array.isArray(raw.x) || !raw.x.length || !Array.isArray(raw.series) || !raw.series.length) {
      return { ok: false, reason: "La gráfica no contiene datos válidos." };
    }
    const rawLen = raw.x.length;
    const x = raw.x.slice(0, MAX_POINTS).map((item) => String(item ?? ""));
    const kind = raw.kind === "bar" ? "bar" : "line";
    const series = [];

    for (const s of raw.series.slice(0, MAX_SERIES)) {
      if (!isPlainObject(s) || !Array.isArray(s.data) || s.data.length !== rawLen) {
        return { ok: false, reason: "Las series de la gráfica no coinciden con el eje X." };
      }
      const data = s.data.slice(0, MAX_POINTS).map((v) => {
        if (v === null || v === undefined) return null;
        return typeof v === "number" && Number.isFinite(v) ? v : null;
      });
      series.push({
        label: typeof s.label === "string" && s.label.trim() ? s.label.trim() : "Serie",
        unit: typeof s.unit === "string" ? s.unit.trim() : "",
        kind: s.kind === "bar" || s.kind === "line" ? s.kind : kind,
        data,
      });
    }

    return { ok: true, artifact: { type: "chart", title, kind, x, series } };
  }

  if (raw.type === "table") {
    if (!Array.isArray(raw.columns) || !raw.columns.length || !Array.isArray(raw.rows)) {
      return { ok: false, reason: "La tabla no contiene columnas válidas." };
    }
    const columns = raw.columns.map((c) => String(c ?? ""));
    const rows = raw.rows.slice(0, MAX_ROWS).map((row) => {
      if (!Array.isArray(row)) return columns.map(() => null);
      return columns.map((_, idx) => normalizeCellValue(row[idx]));
    });
    return { ok: true, artifact: { type: "table", title, columns, rows } };
  }

  if (raw.type === "map") {
    if (!Array.isArray(raw.field_ids)) {
      return { ok: false, reason: "El mapa no contiene identificadores de parcela válidos." };
    }
    const fieldIds = raw.field_ids
      .filter((id) => typeof id === "string" && id.trim().length > 0)
      .map((id) => id.trim());
    if (!fieldIds.length) {
      return { ok: false, reason: "El mapa no contiene parcelas para mostrar." };
    }
    return { ok: true, artifact: { type: "map", title, field_ids: fieldIds } };
  }

  return { ok: false, reason: `Tipo de artefacto no soportado: ${raw.type}` };
}

/**
 * Groups chart series into panels so no panel ever has more than two Y axes.
 * @param {Array<{ label: string, unit?: string, data: Array<number|null> }>} series
 * @returns {Array<{ units: string[], series: Array<object> }>}
 */
export function groupSeriesByUnit(series) {
  const byUnit = new Map();
  for (const s of series) {
    const unit = (s.unit || "").trim();
    if (!byUnit.has(unit)) byUnit.set(unit, []);
    byUnit.get(unit).push(s);
  }
  const units = Array.from(byUnit.keys());
  if (units.length <= 2) {
    return [{ units, series }];
  }
  return units.map((unit) => ({ units: [unit], series: byUnit.get(unit) }));
}

/**
 * Generates a safe lowercase filename for CSV or PNG downloads.
 * @param {string} title
 * @param {string} ext
 * @returns {string}
 */
export function safeFilename(title, ext) {
  const slug = String(title || "")
    .normalize("NFD")
    .replace(/[\u0300-\u036f]/g, "")
    .toLowerCase()
    .replace(/[^a-z0-9]+/g, "-")
    .replace(/^-+|-+$/g, "")
    .slice(0, 60);
  return `${slug || "artefacto"}.${ext}`;
}

function downloadBlob(blob, filename) {
  const url = URL.createObjectURL(blob);
  const a = document.createElement("a");
  a.href = url;
  a.download = filename;
  document.body.appendChild(a);
  a.click();
  a.remove();
  setTimeout(() => URL.revokeObjectURL(url), 1000);
}

function downloadCsv(csvText, filename) {
  // Include UTF-8 BOM so spreadsheets preserve accented characters.
  downloadBlob(new Blob([`\uFEFF${csvText}`], { type: "text/csv;charset=utf-8;" }), filename);
}

function exportChartPng(canvases, filename) {
  if (!canvases.length) return;
  if (canvases.length === 1) {
    canvases[0].toBlob((blob) => {
      if (blob) downloadBlob(blob, filename);
    }, "image/png");
    return;
  }
  // Combine stacked panels vertically into a single PNG.
  const width = Math.max(...canvases.map((c) => c.width));
  const totalHeight = canvases.reduce((sum, c) => sum + c.height, 0) + (canvases.length - 1) * 12;
  const merged = document.createElement("canvas");
  merged.width = width;
  merged.height = totalHeight;
  const ctx = merged.getContext("2d");
  ctx.fillStyle = "#ffffff";
  ctx.fillRect(0, 0, width, totalHeight);
  let y = 0;
  for (const c of canvases) {
    ctx.drawImage(c, 0, y);
    y += c.height + 12;
  }
  merged.toBlob((blob) => {
    if (blob) downloadBlob(blob, filename);
  }, "image/png");
}

const ISO_DATE_RE = /^(\d{4})-(\d{2})-(\d{2})(?:[T\s].*)?$/;
const DAY_MS = 86400000;

/**
 * Parses an ISO date string into UTC milliseconds so timezone offsets never shift days.
 * @param {string} label
 * @returns {number | null}
 */
export function parseIsoDateMs(label) {
  if (typeof label !== "string") return null;
  const match = label.trim().match(ISO_DATE_RE);
  if (!match) return null;
  const year = Number(match[1]);
  const month = Number(match[2]);
  const day = Number(match[3]);
  const ms = Date.UTC(year, month - 1, day);
  return Number.isFinite(ms) ? ms : null;
}

/**
 * Returns true when all labels are valid ISO dates.
 * @param {unknown[]} labels
 * @returns {boolean}
 */
export function isIsoDateArray(labels) {
  return Array.isArray(labels) && labels.length > 0 && labels.every((l) => parseIsoDateMs(l) !== null);
}

/**
 * Formats a UTC millisecond timestamp as YYYY-MM-DD.
 * @param {number} ms
 * @returns {string}
 */
export function formatDateTick(ms) {
  if (!Number.isFinite(ms)) return "";
  const d = new Date(ms);
  const y = d.getUTCFullYear();
  const m = String(d.getUTCMonth() + 1).padStart(2, "0");
  const day = String(d.getUTCDate()).padStart(2, "0");
  return `${y}-${m}-${day}`;
}

/**
 * Computes bar thickness from available plot width and bar count, clamped to [4, 18] px.
 * @param {number} plotWidthPx
 * @param {number} barCount
 * @returns {number}
 */
export function computeBarThickness(plotWidthPx, barCount) {
  const safeCount = Math.max(1, Number(barCount) || 1);
  const safeWidth = Math.max(40, Number(plotWidthPx) || 260);
  const raw = Math.floor((safeWidth * 0.6) / safeCount);
  return Math.max(4, Math.min(18, raw));
}

/**
 * Computes shared linear date bounds with padding so edge markers and bars never clip.
 * @param {number[]} xMs
 * @param {boolean} [hasBars]
 * @returns {{ min: number, max: number }}
 */
export function computeLinearDateBounds(xMs, hasBars = false) {
  const minMs = Math.min(...xMs);
  const maxMs = Math.max(...xMs);
  const span = Math.max(DAY_MS, maxMs - minMs);
  const basePad = Math.max(DAY_MS, span * 0.04);
  if (!hasBars) {
    return { min: minMs - basePad, max: maxMs + basePad };
  }
  const barPad = Math.max(basePad, DAY_MS * 3);
  return { min: minMs - barPad, max: maxMs + barPad };
}

function computePointRadii(data) {
  const nonNullCount = data.filter((v) => v !== null).length;
  const r = nonNullCount <= 12 ? 3.5 : 3;
  return data.map((v) => (v === null ? 0 : r));
}

function axisTitle(unit, seriesList) {
  if (unit) return unit;
  const labels = [...new Set(seriesList.map((s) => s.label))];
  return labels.join(" / ");
}

function buildChartInstance(ChartCtor, canvas, xLabels, group, colorOffset, sharedBounds, plotWidthPx) {
  const useTwoAxes = group.units.length === 2;
  const useLinearDate = isIsoDateArray(xLabels);
  const xMs = useLinearDate ? xLabels.map(parseIsoDateMs) : [];

  let xScale;
  if (useLinearDate) {
    const bounds = sharedBounds || computeLinearDateBounds(xMs, group.series.some((s) => s.kind === "bar"));
    xScale = {
      type: "linear",
      min: bounds.min,
      max: bounds.max,
      ticks: {
        color: "#44403c",
        font: { size: 9 },
        maxRotation: 45,
        autoSkip: true,
        maxTicksLimit: 6,
        callback: (value) => formatDateTick(Number(value)),
      },
      grid: { color: "#e7e5e4" },
    };
  } else {
    xScale = {
      ticks: { color: "#44403c", font: { size: 9 }, maxRotation: 45, autoSkip: true, maxTicksLimit: 8 },
      grid: { color: "#e7e5e4" },
    };
  }

  const scales = {
    x: xScale,
    y: {
      type: "linear",
      display: true,
      position: "left",
      title: {
        display: true,
        text: axisTitle(group.units[0], group.series.filter((s) => (s.unit || "") === group.units[0])),
        color: "#1c1917",
        font: { size: 10, weight: "bold" },
      },
      ticks: { color: "#44403c", font: { size: 9 } },
      grid: { color: "#e7e5e4" },
    },
  };

  if (useTwoAxes) {
    scales.y1 = {
      type: "linear",
      display: true,
      position: "right",
      title: {
        display: true,
        text: axisTitle(group.units[1], group.series.filter((s) => (s.unit || "") === group.units[1])),
        color: "#1c1917",
        font: { size: 10, weight: "bold" },
      },
      ticks: { color: "#44403c", font: { size: 9 } },
      grid: { drawOnChartArea: false },
    };
  }

  const datasets = group.series.map((s, idx) => {
    const color = SERIES_COLORS[(colorOffset + idx) % SERIES_COLORS.length];
    const unit = (s.unit || "").trim();
    const yAxisID = useTwoAxes && unit === group.units[1] ? "y1" : "y";
    const isBar = s.kind === "bar";
    const data = useLinearDate ? s.data.map((y, i) => ({ x: xMs[i], y })) : s.data;
    const barCount = isBar ? s.data.filter((v) => v !== null).length : 0;
    const barThickness = isBar && useLinearDate ? computeBarThickness(plotWidthPx, barCount) : undefined;
    return {
      label: unit ? `${s.label} (${unit})` : s.label,
      data,
      type: isBar ? "bar" : "line",
      yAxisID,
      borderColor: color,
      backgroundColor: isBar ? `${color}cc` : color,
      borderWidth: 2,
      tension: 0.25,
      fill: false,
      spanGaps: true,
      pointRadius: isBar ? undefined : computePointRadii(s.data),
      pointHoverRadius: isBar ? undefined : 5,
      ...(barThickness ? { barThickness, maxBarThickness: 18 } : {}),
    };
  });

  return new ChartCtor(canvas, {
    type: "line",
    data: { labels: useLinearDate ? undefined : xLabels, datasets },
    options: {
      responsive: true,
      maintainAspectRatio: false,
      animation: false,
      layout: { padding: { left: 4, right: 8 } },
      interaction: { mode: "index", intersect: false },
      plugins: {
        legend: {
          display: true,
          position: "top",
          labels: { color: "#1c1917", boxWidth: 10, boxHeight: 10, font: { size: 10 }, padding: 8 },
        },
        tooltip: {
          enabled: true,
          ...(useLinearDate
            ? {
                callbacks: {
                  title: (items) =>
                    items.length ? formatDateTick(items[0].parsed.x) : "",
                },
              }
            : {}),
        },
      },
      scales,
    },
  });
}

function buildTableHtml(artifact, compact) {
  const caption = `<caption class="sr-only">${esc(artifact.title)}</caption>`;
  const thead = `<thead><tr>${artifact.columns
    .map(
      (c) =>
        `<th scope="col" class="border border-stone-300 bg-stone-100 px-2 py-1 text-left font-bold text-stone-800 whitespace-nowrap">${esc(c)}</th>`,
    )
    .join("")}</tr></thead>`;
  const tbody = `<tbody>${artifact.rows
    .map(
      (row) =>
        `<tr class="odd:bg-white even:bg-stone-50">${row
          .map((cell) => {
            if (cell === null || cell === undefined) {
              return '<td class="border border-stone-200 px-2 py-1 text-stone-500 text-right">—</td>';
            }
            const isNum = typeof cell === "number";
            return `<td class="border border-stone-200 px-2 py-1 text-stone-900 whitespace-nowrap ${isNum ? "text-right tabular-nums" : "text-left"}">${esc(cell)}</td>`;
          })
          .join("")}</tr>`,
    )
    .join("")}</tbody>`;
  const textClass = compact ? "text-[11px]" : "text-xs";
  return `<div class="overflow-x-auto max-w-full rounded border border-stone-200" tabindex="0" role="region" aria-label="${esc(artifact.title)}"><table class="w-full border-collapse ${textClass}">${caption}${thead}${tbody}</table></div>`;
}

/**
 * Creates a lifecycle-managed artifact renderer for the chat panel.
 * @param {{ getChartCtor: () => any, onShowMap: (fieldIds: string[]) => void, getParcelName: (id: string) => string }} deps
 */
export function createArtifactRenderer({ getChartCtor, onShowMap, getParcelName, getExportPrefix }) {
  const prefixFile = (title, ext) => {
    const p = typeof getExportPrefix === "function" ? getExportPrefix() : "";
    return safeFilename(p ? `${p} ${title}` : title, ext);
  };
  const activeCharts = new Set();
  const dialogCharts = new Set();

  function destroySet(set) {
    for (const chart of set) {
      try {
        chart.destroy();
      } catch {}
    }
    set.clear();
  }

  function destroyAll() {
    destroySet(activeCharts);
    destroySet(dialogCharts);
  }

  function openDialog(artifact) {
    const dialog = document.getElementById("artifact-dialog");
    const titleEl = document.getElementById("artifact-dialog-title");
    const bodyEl = document.getElementById("artifact-dialog-body");
    const actionsEl = document.getElementById("artifact-dialog-actions");
    if (!dialog || !titleEl || !bodyEl || !actionsEl) return;

    destroySet(dialogCharts);
    titleEl.textContent = artifact.title;
    bodyEl.innerHTML = "";
    actionsEl.innerHTML = "";

    const btnClass =
      "px-2.5 py-1 rounded border border-stone-300 bg-white hover:bg-stone-100 text-stone-800 text-xs font-semibold focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-emerald-600";

    if (artifact.type === "chart") {
      const ChartCtor = getChartCtor();
      const canvases = [];
      const groups = groupSeriesByUnit(artifact.series);
      const useLinearDate = isIsoDateArray(artifact.x);
      const sharedBounds = useLinearDate
        ? computeLinearDateBounds(
            artifact.x.map(parseIsoDateMs),
            artifact.series.some((s) => s.kind === "bar"),
          )
        : null;
      let colorOffset = 0;

      for (const group of groups) {
        const wrap = document.createElement("div");
        wrap.className = "w-full h-72 relative bg-white p-2 rounded border border-stone-200";
        const canvas = document.createElement("canvas");
        canvas.setAttribute("role", "img");
        canvas.setAttribute("aria-label", artifact.title);
        wrap.appendChild(canvas);
        bodyEl.appendChild(wrap);
        canvases.push(canvas);
        if (ChartCtor) {
          const plotWidth = Math.max(220, (wrap.clientWidth || 860) - 70);
          dialogCharts.add(
            buildChartInstance(ChartCtor, canvas, artifact.x, group, colorOffset, sharedBounds, plotWidth),
          );
        }
        colorOffset += group.series.length;
      }

      const csvBtn = document.createElement("button");
      csvBtn.type = "button";
      csvBtn.className = btnClass;
      csvBtn.textContent = "Exportar CSV";
      csvBtn.addEventListener("click", () => downloadCsv(chartToCsv(artifact), prefixFile(artifact.title, "csv")));

      const pngBtn = document.createElement("button");
      pngBtn.type = "button";
      pngBtn.className = btnClass;
      pngBtn.textContent = "Exportar PNG";
      pngBtn.addEventListener("click", () => exportChartPng(canvases, prefixFile(artifact.title, "png")));

      actionsEl.append(csvBtn, pngBtn);
    } else if (artifact.type === "table") {
      bodyEl.innerHTML = buildTableHtml(artifact, false);
      const csvBtn = document.createElement("button");
      csvBtn.type = "button";
      csvBtn.className = btnClass;
      csvBtn.textContent = "Exportar CSV";
      csvBtn.addEventListener("click", () => downloadCsv(tableToCsv(artifact), prefixFile(artifact.title, "csv")));
      actionsEl.append(csvBtn);
    }

    if (!dialog.dataset.boundClose) {
      dialog.dataset.boundClose = "1";
      dialog.addEventListener("close", () => destroySet(dialogCharts));
      dialog.addEventListener("click", (e) => {
        if (e.target === dialog) dialog.close();
      });
    }
    if (typeof dialog.showModal === "function") {
      dialog.showModal();
    } else {
      dialog.setAttribute("open", "");
    }
  }

  function renderNotice(container, message) {
    const notice = document.createElement("div");
    notice.className =
      "mt-2 px-2.5 py-2 rounded border border-amber-300 bg-amber-50 text-amber-900 text-[11px]";
    notice.setAttribute("role", "status");
    notice.textContent = message;
    container.appendChild(notice);
  }

  function actionButton(label, ariaLabel, onClick) {
    const btn = document.createElement("button");
    btn.type = "button";
    btn.className =
      "px-1.5 py-0.5 rounded border border-stone-300 bg-white hover:bg-stone-100 text-stone-800 text-[10px] font-semibold focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-emerald-600";
    btn.textContent = label;
    btn.setAttribute("aria-label", ariaLabel);
    btn.addEventListener("click", onClick);
    return btn;
  }

  function renderChartCard(artifact, container) {
    const card = document.createElement("div");
    card.className = "mt-2 rounded-lg border border-stone-300 bg-white text-stone-900 p-2 space-y-2";
    card.dataset.artifactType = "chart";

    const header = document.createElement("div");
    header.className = "flex items-start justify-between gap-2";
    const unitsLabel = [...new Set(artifact.series.map((s) => s.unit).filter(Boolean))].join(" · ");
    header.innerHTML = `<div class="min-w-0">
      <p class="text-[11px] font-bold text-stone-900 leading-tight break-words">${esc(artifact.title)}</p>
      ${unitsLabel ? `<p class="text-[10px] text-stone-600">${esc(unitsLabel)}</p>` : ""}
    </div>`;

    const actions = document.createElement("div");
    actions.className = "flex items-center gap-1 shrink-0";
    const canvases = [];
    actions.append(
      actionButton("CSV", `Exportar ${artifact.title} a CSV`, () =>
        downloadCsv(chartToCsv(artifact), prefixFile(artifact.title, "csv")),
      ),
      actionButton("PNG", `Exportar ${artifact.title} a PNG`, () =>
        exportChartPng(canvases, prefixFile(artifact.title, "png")),
      ),
      actionButton("Ampliar", `Ampliar gráfica ${artifact.title}`, () => openDialog(artifact)),
    );
    header.appendChild(actions);
    card.appendChild(header);

    const ChartCtor = getChartCtor();
    if (!ChartCtor) {
      renderNotice(card, "Chart.js no está disponible para dibujar la gráfica.");
      container.appendChild(card);
      return;
    }

    const groups = groupSeriesByUnit(artifact.series);
    const useLinearDate = isIsoDateArray(artifact.x);
    const sharedBounds = useLinearDate
      ? computeLinearDateBounds(
          artifact.x.map(parseIsoDateMs),
          artifact.series.some((s) => s.kind === "bar"),
        )
      : null;
    let colorOffset = 0;
    for (const group of groups) {
      const wrap = document.createElement("div");
      wrap.className = groups.length > 1 ? "relative w-full h-40" : "relative w-full h-48";
      const canvas = document.createElement("canvas");
      canvas.setAttribute("role", "img");
      canvas.setAttribute("aria-label", artifact.title);
      wrap.appendChild(canvas);
      card.appendChild(wrap);
      canvases.push(canvas);
      const plotWidth = Math.max(180, (wrap.clientWidth || 310) - 56);
      activeCharts.add(
        buildChartInstance(ChartCtor, canvas, artifact.x, group, colorOffset, sharedBounds, plotWidth),
      );
      colorOffset += group.series.length;
    }

    container.appendChild(card);
  }

  function renderTableCard(artifact, container) {
    const card = document.createElement("div");
    card.className = "mt-2 rounded-lg border border-stone-300 bg-white text-stone-900 p-2 space-y-2";
    card.dataset.artifactType = "table";

    const header = document.createElement("div");
    header.className = "flex items-start justify-between gap-2";
    header.innerHTML = `<p class="text-[11px] font-bold text-stone-900 leading-tight break-words min-w-0">${esc(artifact.title)}</p>`;

    const actions = document.createElement("div");
    actions.className = "flex items-center gap-1 shrink-0";
    actions.append(
      actionButton("CSV", `Exportar ${artifact.title} a CSV`, () =>
        downloadCsv(tableToCsv(artifact), prefixFile(artifact.title, "csv")),
      ),
      actionButton("Ampliar", `Ampliar tabla ${artifact.title}`, () => openDialog(artifact)),
    );
    header.appendChild(actions);
    card.appendChild(header);

    const tableWrap = document.createElement("div");
    tableWrap.innerHTML = buildTableHtml(artifact, true);
    card.appendChild(tableWrap);
    container.appendChild(card);
  }

  function renderMapCard(artifact, container) {
    const card = document.createElement("div");
    card.className = "mt-2 rounded-lg border border-stone-300 bg-white text-stone-900 p-2.5 space-y-2";
    card.dataset.artifactType = "map";

    const names = artifact.field_ids.map((id) => getParcelName(id) || id);
    card.innerHTML = `<p class="text-[11px] font-bold text-stone-900 leading-tight break-words">${esc(artifact.title)}</p>
      <p class="text-[10px] text-stone-700 break-words">${names.map(esc).join(", ")}</p>`;

    const btn = document.createElement("button");
    btn.type = "button";
    btn.className =
      "w-full py-1.5 px-2.5 rounded bg-emerald-700 hover:bg-emerald-800 text-white text-[11px] font-bold focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-emerald-600";
    btn.textContent = "Ver en el mapa";
    btn.addEventListener("click", () => onShowMap(artifact.field_ids));
    card.appendChild(btn);

    container.appendChild(card);
  }

  function renderArtifacts(artifacts, container) {
    if (!Array.isArray(artifacts) || !artifacts.length) return;
    for (const raw of artifacts.slice(0, MAX_ARTIFACTS)) {
      const normalized = normalizeArtifact(raw);
      if (!normalized.ok) {
        renderNotice(container, normalized.reason);
        continue;
      }
      const art = normalized.artifact;
      if (art.type === "chart") renderChartCard(art, container);
      else if (art.type === "table") renderTableCard(art, container);
      else if (art.type === "map") renderMapCard(art, container);
    }
  }

  return { renderArtifacts, destroyAll };
}
