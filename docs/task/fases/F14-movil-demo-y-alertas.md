# Fase 14 — Diseño Móvil, Modo Demo y Alertas

## [X] Fase 14 — Diseño Móvil, Modo Demo y Alertas

- **Objetivo:** Que cualquiera pruebe la app desde el teléfono sin llaves y que la app avise de problemas.

### [X] SF14.1 — Diseño móvil y accesibilidad
- [X] T14.1.1 — Navegación, mapa y chat usables a 360 px sin scroll horizontal.
- [X] T14.1.2 — Foco visible, etiquetas y contraste AA.

### [X] SF14.2 — Modo demo sin llaves
- [X] T14.2.1 — Parcelas, índices y clima de ejemplo, marcados siempre como datos de demostración.
- **Decisión:** la demo vive entera en el navegador (datos fijos, sin backend). El chat responde ejemplos marcados como tales, sin IA.
- [X] T14.2.2 — El modo demo no escribe en ninguna base de datos ni llama a Groq o Copernicus.

### [X] SF14.3 — Alertas agronómicas
- [X] T14.3.1 — Caída de índice y riesgo de helada, calculadas en backend con umbrales configurables.
- **Decisión:** la helada usa el pronóstico de Open-Meteo a 7 días; lo que no se pudo evaluar se declara, nunca se muestra como "sin alertas".
- [X] T14.3.2 — Panel de alertas y herramienta `ver_alertas` en el chat.
- **AC:** [X] cada alerta muestra dato, umbral y fecha · [X] sin datos suficientes no se emite alerta.

> Envío por correo o WhatsApp: fuera de alcance.

> **Verificación del coordinador (2026-12-22):** 381 tests de Python y 64 de JS. En navegador con PostGIS desechable: sin recortes a 360, 390 y 768 px; axe-core (WCAG 2 A/AA) sin violaciones en demo y con datos reales, a 1440 y 360 px (mapa Leaflet excluido); la demo no hace peticiones a `/api` y al salir deja el `localStorage` igual; alertas del chat correctas con Groq, Google y OpenRouter; clima con Open-Meteo real en hora de Lima.
> **Sin verificar:** teléfono físico, lector de pantalla y Supabase real.
> **Límites:** Open-Meteo gratuito es solo para uso no comercial; el clima de hoy puede llevar hasta 24 h de atraso.
