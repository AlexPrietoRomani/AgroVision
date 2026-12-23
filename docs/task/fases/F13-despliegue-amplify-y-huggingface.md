# Fase 13 — Despliegue Dual: Amplify (UI) y Hugging Face (API + UI)

## [ ] Fase 13 — Despliegue Dual: Amplify (UI) y Hugging Face (API + UI)

- **Objetivo:** Servir la UI desde Amplify contra el backend del Space, sin romper el despliegue actual.
- **Decisión:** llamada directa con CORS, no proxy de Amplify (posible corte a 30 s; el reproceso tarda minutos).
- **Riesgos:** la cuenta gratuita de AWS se cierra a los 6 meses o al agotar créditos; crear un Space Docker nuevo exige PRO, así que **el Space existente no se borra ni se recrea**.

### [ ] SF13.1 — URL de API configurable
- [ ] T13.1.1 — Todas las llamadas de `app.js` usan un único `apiUrl()` con `PUBLIC_API_URL` (vacío = mismo origen).
- [ ] T13.1.2 — `amplify.yml` para `frontend/` y cabeceras de seguridad.

### [ ] SF13.2 — Backend multi-origen
- [ ] T13.2.1 — `ALLOWED_ORIGINS` documentado y probado con preflight de cabeceras `X-User-*`.
- [ ] T13.2.2 — `APP_ENV=production` explícito en las imágenes de despliegue.
- [ ] T13.2.4 — Nginx del despliegue separado espera 130 s en `/api/` (el chat admite 120 s).
- [ ] T13.2.3 — Guía paso a paso en `docs/ejecucion.md`.
- **AC:** [ ] build con y sin `PUBLIC_API_URL` · [ ] origen no permitido rechazado · [ ] Space actual sin cambios de comportamiento.

> Crear la app en AWS, fijar variables en el Space y publicar requieren al usuario.
