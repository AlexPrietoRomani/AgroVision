# Fase 14 — Diseño Móvil, Modo Demo y Alertas

## [ ] Fase 14 — Diseño Móvil, Modo Demo y Alertas

- **Objetivo:** Que cualquiera pruebe la app desde el teléfono sin llaves y que la app avise de problemas.

### [ ] SF14.1 — Diseño móvil y accesibilidad
- [ ] T14.1.1 — Navegación, mapa y chat usables a 360 px sin scroll horizontal.
- [ ] T14.1.2 — Foco visible, etiquetas y contraste AA.

### [ ] SF14.2 — Modo demo sin llaves
- [ ] T14.2.1 — Parcelas, índices y clima de ejemplo, marcados siempre como datos de demostración.
- **Decisión:** la demo vive entera en el navegador (datos fijos, sin backend). El chat responde ejemplos marcados como tales, sin IA.
- [ ] T14.2.2 — El modo demo no escribe en ninguna base de datos ni llama a Groq o Copernicus.

### [ ] SF14.3 — Alertas agronómicas
- [ ] T14.3.1 — Caída de índice y riesgo de helada, calculadas en backend con umbrales configurables.
- **Decisión:** la helada usa el pronóstico de Open-Meteo a 7 días; lo que no se pudo evaluar se declara, nunca se muestra como "sin alertas".
- [ ] T14.3.2 — Panel de alertas y herramienta `ver_alertas` en el chat.
- **AC:** [ ] cada alerta muestra dato, umbral y fecha · [ ] sin datos suficientes no se emite alerta.

> Envío por correo o WhatsApp: fuera de alcance.
