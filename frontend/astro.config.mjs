// @ts-check
import { defineConfig } from "astro/config";
import tailwindcss from "@tailwindcss/vite";
import { normalizeApiBase } from "./src/scripts/api.js";

// Falla el build temprano si PUBLIC_API_URL no es HTTPS (salvo localhost).
const rawApiUrl = /** @type {{ process?: { env?: Record<string, string | undefined> } }} */ (globalThis).process?.env?.PUBLIC_API_URL ?? "";
normalizeApiBase(rawApiUrl);

// Regla de Oro (plan_replication.md): SPA estática de una sola página, CSS inline
// (evita rutas /_astro/ rotas en ShinyApps.io). En dev, /api se proxea al gateway.
export default defineConfig({
  output: "static",
  build: { inlineStylesheets: "always" },
  vite: {
    plugins: [tailwindcss()],
    server: {
      proxy: {
        "/api": { target: "http://localhost:8000", changeOrigin: true },
        "/shiny": { target: "http://localhost:8000", changeOrigin: true, ws: true },
      },
    },
  },
});
