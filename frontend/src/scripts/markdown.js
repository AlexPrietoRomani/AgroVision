/**
 * Safe minimal Markdown renderer for assistant chat messages.
 * Always escapes raw input with esc() first; never emits links, images, or raw HTML.
 */
import { esc } from "./escape.js";

function formatInline(escapedText) {
  const codeSpans = [];
  let out = escapedText.replace(/`([^`]+)`/g, (_, code) => {
    const token = `\u0000CODE${codeSpans.length}\u0000`;
    codeSpans.push(
      `<code class="bg-stone-800 text-emerald-300 px-1 py-0.5 rounded font-mono text-[11px]">${code}</code>`,
    );
    return token;
  });

  out = out.replace(/\*\*([^*\n]+)\*\*/g, "<strong>$1</strong>");
  out = out.replace(/__([^_\n]+)__/g, "<strong>$1</strong>");
  out = out.replace(/(?<!\*)\*([^*\n]+)\*(?!\*)/g, "<em>$1</em>");
  out = out.replace(/(?<!\w)_([^_\n]+)_(?!\w)/g, "<em>$1</em>");

  return out.replace(/\u0000CODE(\d+)\u0000/g, (_, idx) => codeSpans[Number(idx)]);
}

function splitTableRow(line) {
  const trimmed = line.trim().replace(/^\|/, "").replace(/\|$/, "");
  return trimmed.split("|").map((cell) => cell.trim());
}

function isTableSeparator(line) {
  const trimmed = line.trim();
  if (!trimmed.includes("|") && !trimmed.includes("-")) return false;
  return /^\|?\s*:?-{3,}:?\s*(\|\s*:?-{3,}:?\s*)+\|?$/.test(trimmed);
}

/**
 * Converts basic Markdown into safe HTML (headings, bold, italic, lists, code, tables).
 * @param {unknown} input
 * @returns {string}
 */
export function renderMarkdown(input) {
  if (input === null || input === undefined) return "";
  const raw = String(input).replace(/\r\n?/g, "\n");
  if (!raw) return "";

  const lines = esc(raw).split("\n");
  const blocks = [];
  let i = 0;

  while (i < lines.length) {
    const line = lines[i];

    // Fenced code block
    if (/^```/.test(line.trim())) {
      const codeLines = [];
      i += 1;
      while (i < lines.length && !/^```/.test(lines[i].trim())) {
        codeLines.push(lines[i]);
        i += 1;
      }
      if (i < lines.length) i += 1;
      blocks.push(
        `<pre class="bg-stone-950 border border-stone-700 rounded p-2 overflow-x-auto text-[11px] leading-snug"><code class="font-mono text-stone-100">${codeLines.join("\n")}</code></pre>`,
      );
      continue;
    }

    // Blank line
    if (!line.trim()) {
      i += 1;
      continue;
    }

    // Heading (# .. ###)
    const heading = line.match(/^(#{1,3})\s+(.+)$/);
    if (heading) {
      const level = heading[1].length;
      const sizes = {
        1: "text-sm font-bold text-white mt-2 mb-1",
        2: "text-[13px] font-bold text-stone-100 mt-2 mb-1",
        3: "text-xs font-bold text-emerald-300 mt-1.5 mb-0.5",
      };
      blocks.push(`<h${level} class="${sizes[level]}">${formatInline(heading[2])}</h${level}>`);
      i += 1;
      continue;
    }

    // Table (header | separator | rows)
    if (line.includes("|") && i + 1 < lines.length && isTableSeparator(lines[i + 1])) {
      const headers = splitTableRow(line);
      i += 2;
      const rows = [];
      while (i < lines.length && lines[i].trim() && lines[i].includes("|")) {
        rows.push(splitTableRow(lines[i]));
        i += 1;
      }
      const thead = `<thead><tr>${headers
        .map(
          (h) =>
            `<th scope="col" class="border border-stone-700 bg-stone-800 px-2 py-1 text-left font-semibold text-stone-100 whitespace-nowrap">${formatInline(h)}</th>`,
        )
        .join("")}</tr></thead>`;
      const tbody = `<tbody>${rows
        .map(
          (r) =>
            `<tr>${headers
              .map(
                (_, idx) =>
                  `<td class="border border-stone-700 px-2 py-1 text-stone-200 whitespace-nowrap">${formatInline(r[idx] ?? "")}</td>`,
              )
              .join("")}</tr>`,
        )
        .join("")}</tbody>`;
      blocks.push(
        `<div class="overflow-x-auto my-1"><table class="w-full border-collapse text-[11px]">${thead}${tbody}</table></div>`,
      );
      continue;
    }

    // Unordered list
    if (/^\s*[-*]\s+/.test(line)) {
      const items = [];
      while (i < lines.length && /^\s*[-*]\s+/.test(lines[i])) {
        items.push(`<li>${formatInline(lines[i].replace(/^\s*[-*]\s+/, ""))}</li>`);
        i += 1;
      }
      blocks.push(`<ul class="list-disc list-inside space-y-0.5 my-1">${items.join("")}</ul>`);
      continue;
    }

    // Ordered list
    if (/^\s*\d+\.\s+/.test(line)) {
      const items = [];
      while (i < lines.length && /^\s*\d+\.\s+/.test(lines[i])) {
        items.push(`<li>${formatInline(lines[i].replace(/^\s*\d+\.\s+/, ""))}</li>`);
        i += 1;
      }
      blocks.push(`<ol class="list-decimal list-inside space-y-0.5 my-1">${items.join("")}</ol>`);
      continue;
    }

    // Paragraph (coalesce consecutive plain lines)
    const paraLines = [];
    while (
      i < lines.length &&
      lines[i].trim() &&
      !/^```/.test(lines[i].trim()) &&
      !/^#{1,3}\s+/.test(lines[i]) &&
      !/^\s*[-*]\s+/.test(lines[i]) &&
      !/^\s*\d+\.\s+/.test(lines[i]) &&
      !(lines[i].includes("|") && i + 1 < lines.length && isTableSeparator(lines[i + 1]))
    ) {
      paraLines.push(formatInline(lines[i]));
      i += 1;
    }
    blocks.push(`<p class="leading-relaxed">${paraLines.join("<br />")}</p>`);
  }

  return blocks.join("");
}
