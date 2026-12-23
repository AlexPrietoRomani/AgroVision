# Fase 13 — Despliegue Dual: Amplify (UI) y Hugging Face (API + UI)

## [/] Fase 13 — Despliegue Dual: Amplify (UI) y Hugging Face (API + UI)

- **Objetivo:** Servir la UI desde Amplify contra el backend del Space, sin romper el despliegue actual.
- **Decisión:** llamada directa con CORS, no proxy de Amplify (posible corte a 30 s; el reproceso tarda minutos).
- **Riesgos:** la cuenta gratuita de AWS se cierra a los 6 meses o al agotar créditos; crear un Space Docker nuevo exige PRO, así que **el Space existente no se borra ni se recrea**.

### [X] SF13.1 — URL de API configurable
- [X] T13.1.1 — Todas las llamadas de `app.js` usan un único `apiUrl()` con `PUBLIC_API_URL` (vacío = mismo origen).
- [X] T13.1.2 — `amplify.yml` para `frontend/` y cabeceras de seguridad.

### [X] SF13.2 — Backend multi-origen
- [X] T13.2.1 — `ALLOWED_ORIGINS` documentado y probado con preflight de cabeceras `X-User-*`.
- [X] T13.2.2 — `APP_ENV=production` explícito en las imágenes de despliegue.
- [X] T13.2.4 — Nginx del despliegue separado espera 130 s en `/api/` (el chat admite 120 s).
- [X] T13.2.3 — Guía paso a paso en `docs/ejecucion.md`.
- **AC:** [X] build con y sin `PUBLIC_API_URL` · [X] origen no permitido rechazado · [X] Space actual sin cambios de comportamiento.

> Crear la app en AWS, fijar variables en el Space y publicar requieren al usuario.

> **Verificación del coordinador (2026-12-22):** imagen Docker de producción construida y ejecutada; UI compilada con `PUBLIC_API_URL`, servida en otro origen y con la CSP de `customHttp.yml`: conecta la base BYOK, carga parcelas y dibuja una gráfica con Google real. Origen no listado rechazado; `*` ignorado; 429 con CORS; 308 tests de Python y 46 de JS.
> **Pendiente:** publicar en el Space y crear la app en AWS (requieren al usuario); ampliar el reintento de la UI ante un Space dormido (se entrega con F14).
> **Riesgo abierto:** el limitador confía en el primer valor de `X-Forwarded-For`, falseable. Falta conocer la cadena de proxies de Hugging Face.
