# Guía de Ejecución y Despliegue: AgroVisión (Plataforma)

> **Proyecto:** AgroVisión — UI **Astro + Tailwind** (8 módulos) servida por el backend **FastAPI** (monolito modular).
> **Fecha de Actualización:** 2026-06-09
> **Objetivo:** Runbook para clonar, levantar el entorno local y desplegar la plataforma sin fricciones (el pipeline de despliegue ya está automatizado — ver §5).
>
> **Módulos de la UI (8):** Resumen de Campo · Creación de Parcelas · Teledetección (5 índices espectrales) · **Conteo por Dron (EN DESARROLLO)** · Asistente Agéntico · Credenciales · Explorador de Datos · Telemetría.
>
> **La app abre SIN credenciales** (verás los 8 módulos). Para *usar* cada módulo necesitas las llaves BYOK (todas de capa gratuita), que pones en `.env` (local) o en la pestaña **Credenciales** (sesión). Cada credencial se explica con su formato realista y ruta paso a paso a continuación.
>
> **BYOK vs local:** Las variables de Supabase, Copernicus y Groq son *Bring Your Own Key* — las introduces por sesión (cabeceras `X-User-*`) y no se persisten en la imagen. Solo `DATABASE_URL`, `SUPABASE_URL`, `SUPABASE_ANON_KEY` y `SUPABASE_SERVICE_ROLE_KEY` son necesarias para que la app se conecte a tu propia BD de parcela; el resto (`DEV_GROQ_API_KEY`, `DEV_COPERNICUS_CLIENT_ID/SECRET`) son opcionales para desarrollo local sin el flujo BYOK activo.
>
> - **Parcelas / Teledetección / Resumen** → Tu propia base de datos Supabase (`DATABASE_URL`, `SUPABASE_URL`, `SUPABASE_ANON_KEY`, `SUPABASE_SERVICE_ROLE_KEY`). Sin estas llaves, la app funciona en modo *standby* sin persistencia. Para índices espectrales, **Copernicus** (`DEV_COPERNICUS_CLIENT_ID/SECRET`) es opcional para datos de prueba.
> - **Asistente** → **Groq**, **Google** u **OpenRouter** (§1.2.2). En desarrollo, `DEV_GROQ_API_KEY` o `LLM_PROVIDER` + `LLM_API_KEY`; sin llave, `POST /api/chat` responde 400. En producción, el usuario inyecta la clave por sesión (BYOK).
> - **Clima** → Open-Meteo no necesita llave; los datos se obtienen por coordenadas. Copernicus es opcional para índices adicionales.
> - **Conteo** → **EN DESARROLLO** (standby): la pestaña muestra *"Módulo en preparación"*. Se habilita cuando el **repo del modelo** (proyecto separado) publique el artefacto. Para demostrar el flujo con datos de prueba (mock) — ver §3.5.

---

## 1. Requisitos Previos

### 1.1 Software y Herramientas

| Software | Versión Mínima | Comando de Verificación |
|----------|----------------|-------------------------|
| Python   | 3.11+ (probado 3.13) | `python --version` |
| uv       | 0.4+ (probado 0.9) | `uv --version` |
| Git      | 2.30+ | `git --version` |

> No se requiere Docker para el desarrollo local (se ejecuta con `uv`). Docker es opcional (ver §4).

### 1.2 Cuentas y Accesos (BYOK, capa gratuita)

Para **abrir** la app no necesitas nada. Para **usar** cada módulo en local, crea estas cuentas gratuitas y pon sus llaves en `.env`:

| Servicio | Habilita | Cómo obtenerlo | Variable(s) en `.env` |
|----------|----------|----------------|------------------------|
| **Supabase** (BD PostGIS) | Parcelas, Teledetección, Resumen | Ver guía paso a paso en **§1.2.1**: Crear proyecto en dashboard -> Project Settings -> Data API / API Keys -> Connect URI. | `DATABASE_URL`, `SUPABASE_URL`, `SUPABASE_ANON_KEY`, `SUPABASE_SERVICE_ROLE_KEY` |
| **Copernicus CDSE** | NDVI satelital + heatmap | Ver guía paso a paso en **§1.2.3**: Registrarse en dataspace.copernicus.eu -> My Access -> OAuth Clients. Capa gratuita 100 MB/día. | `DEV_COPERNICUS_CLIENT_ID`, `DEV_COPERNICUS_CLIENT_SECRET` |
| **Groq** | Asistente Agéntico (RAG) | Ver guía paso a paso en **§1.2.2**: Crear API key tipo `gsk_...` en console.groq.com/keys. Capa gratuita rápida. | `DEV_GROQ_API_KEY` |
| Open-Meteo | Clima | — (sin llave; datos por coordenadas públicas) | — |

**Migraciones de BD** (una vez, tras configurar `DATABASE_URL`): `uv run python -m backend.db.migrate` crea tablas, índices, RLS y la extensión PGMQ.

Para **desplegar** (ver §5 y **§1.2.4**): un único servicio (el **gateway FastAPI** que sirve UI + API) en **Hugging Face Spaces** (SDK Docker) vía `scripts/deploy_hf.sh` (Linux/macOS) o `scripts/deploy_hf.ps1` (Windows); la BD es **Supabase**; y Hugging Face Hub alojará el modelo de conteo cuando se publique. Alternativas: **Render** (Docker) o **Posit Connect** (de pago). Todas las variables están detalladas en `.env.example`.

#### 1.2.1 Guía Paso a Paso: Supabase (para quien nunca ha usado Supabase)

Supabase provee la base de datos PostgreSQL con PostGIS, la API REST/PostgREST y el almacenamiento de objetos. Sigue estos pasos clic por clic:

##### Paso 0 — Crear proyecto en Supabase (desde cero)
1. Entra a [https://supabase.com/dashboard](https://supabase.com/dashboard) e inicia sesión (o regístrate gratis con GitHub o email).
2. En el panel principal, haz clic en el botón verde **New project** (Nuevo proyecto).
3. Selecciona tu **Organization** (o crea una gratuita si es tu primera vez).
4. Asigna un **Name** al proyecto (ej. `agrovision-db`).
5. En **Database Password**, escribe una contraseña segura y **¡GUÁRDALA EN UN LUGAR SEGURO!** *(La necesitarás para armar `DATABASE_URL`)*.
6. Elige la **Region** más cercana a tu ubicación (ej. `East US (North Virginia) - us-east-1` o `South America (São Paulo) - sa-east-1`) y el plan **Free**.
7. Haz clic en **Create new project** y espera ~1 a 2 minutos mientras Supabase completa el aprovisionamiento.

##### Obtener `SUPABASE_URL` (Project URL)
1. En el panel de tu proyecto en Supabase, ve a la barra lateral izquierda abajo del todo y haz clic en **Project Settings** (ícono de engranaje ⚙️).
2. En el menú de navegación lateral (**Configuration**), haz clic en **Data API** (en proyectos creados con interfaces anteriores puede llamarse simplemente **API**).
3. En el bloque **Project URL**, haz clic en el botón **Copy** al lado de la URL.
- **Ejemplo de formato:** `https://xyzcompanyabcdefgh.supabase.co`
- **En `.env`:**
  ```bash
  SUPABASE_URL=https://xyzcompanyabcdefgh.supabase.co
  ```

##### Obtener `SUPABASE_ANON_KEY` (Clave pública del cliente)
1. En la barra lateral izquierda de tu proyecto en Supabase, ve a **Project Settings (⚙️)**.
2. En el menú **Configuration**, haz clic en **API Keys** (o en **Project Settings -> API -> Project API keys**; si aparece la vista moderna, abre la pestaña **Legacy API keys**).
3. Busca la fila con el nombre **`anon` (`public`)** y haz clic en el botón **Copy**.
- **Ejemplo de formato:** `eyJhbGciOiJIUzI1NiIsInR5cCI6IkpXVCJ9.eyJyb2xlIjoiYW5vbiJ9.placeholder_anon_key`
- **En `.env`:**
  ```bash
  SUPABASE_ANON_KEY=eyJhbGciOiJIUzI1NiIsInR5cCI6IkpXVCJ9.eyJyb2xlIjoiYW5vbiJ9.placeholder_anon_key
  ```

##### Obtener `SUPABASE_SERVICE_ROLE_KEY` (Clave secreta de administración backend)
1. En la misma pantalla **Project Settings (⚙️) -> API Keys** (o pestaña **Legacy API keys**).
2. Busca la fila con el nombre **`service_role` (`secret`)**.
3. Haz clic en el botón **Reveal** (mostrar) para desbloquear la clave y luego haz clic en **Copy**.
- > [!CAUTION]
  > La clave `service_role` tiene privilegios de superadministrador y salta todas las políticas de Row Level Security (RLS). Es exclusiva para procesos backend y **NUNCA** debe exponerse en el navegador, frontend o repositorios públicos.
- **Ejemplo de formato:** `eyJhbGciOiJIUzI1NiIsInR5cCI6IkpXVCJ9.eyJyb2xlIjoic2VydmljZV9yb2xlIn0.placeholder_service_role`
- **En `.env`:**
  ```bash
  SUPABASE_SERVICE_ROLE_KEY=eyJhbGciOiJIUzI1NiIsInR5cCI6IkpXVCJ9.eyJyb2xlIjoic2VydmljZV9yb2xlIn0.placeholder_service_role
  ```

##### Obtener y armar `DATABASE_URL` (Conexión PostgreSQL asyncpg)
1. En el panel superior de tu proyecto en Supabase, haz clic en el botón **Connect** (ubicado arriba a la derecha, al lado del nombre del proyecto).
2. En el diálogo emergente, selecciona la pestaña **Connection String** y luego la pestaña **URI**.
3. En el selector **Method** o **Mode**, elige:
   - **Session pooler (puerto 5432)**: recomendado para desarrollo local y ejecución de migraciones DDL (`uv run python -m backend.db.migrate`).
   - o **Transaction pooler (puerto 6543)**: recomendado para producción con alta concurrencia o despliegues serverless.
4. Haz clic en el botón de copiar para copiar la URI generada.
5. Reemplaza `[YOUR-PASSWORD]` por la contraseña de base de datos que definiste en el **Paso 0**.
   *(¿Olvidaste tu contraseña? Puedes resetearla en cualquier momento en **Project Settings ⚙️ -> Database -> Database password -> Reset database password** sin perder tus datos ni tus tablas)*.
6. Cambia el prefijo inicial `postgresql://` o `postgres://` por `postgresql+asyncpg://` para que SQLAlchemy y asyncpg se comuniquen asíncronamente.
- **Ejemplo con Session pooler (puerto 5432):**
  ```bash
  DATABASE_URL=postgresql+asyncpg://postgres.xyzcompanyabcdefgh:MiClaveSegura123@aws-0-us-east-1.pooler.supabase.com:5432/postgres
  ```
- **Ejemplo con Transaction pooler (puerto 6543):**
  ```bash
  DATABASE_URL=postgresql+asyncpg://postgres.xyzcompanyabcdefgh:MiClaveSegura123@aws-0-us-east-1.pooler.supabase.com:6543/postgres
  ```

##### Crear `SUPABASE_STORAGE_BUCKET` (Opcional, para imágenes de dron)
1. En la barra lateral izquierda de Supabase, haz clic en **Storage** (ícono de carpeta/caja).
2. Haz clic en el botón **New bucket** (o "Create bucket").
3. Escribe el nombre: `drone-images`.
4. Configura la privacidad y haz clic en **Save bucket**.
- **En `.env`:**
  ```bash
  SUPABASE_STORAGE_BUCKET=drone-images
  ```

---

#### 1.2.2 Guía Paso a Paso: Groq (Asistente Agéntico RAG)

1. Entra a [https://console.groq.com/](https://console.groq.com/) e inicia sesión (o crea cuenta gratis).
2. En la barra lateral izquierda, haz clic en **API Keys** (o ve directo a [https://console.groq.com/keys](https://console.groq.com/keys)).
3. Haz clic en el botón **Create API Key**.
4. Escribe un nombre descriptivo (ej. `AgroVision-Dev`) y haz clic en **Submit**.
5. Copia la clave generada (inicia con el prefijo `gsk_...`). Guárdala de inmediato, ya que no se volverá a mostrar en la interfaz.
- **Ejemplo de formato:** `gsk_abcdefghijklmnopqrstuvwxyz0123456789`
- **En `.env`:**
  ```bash
  DEV_GROQ_API_KEY=gsk_placeholder_groq_key
  GROQ_MODEL=openai/gpt-oss-120b   # opcional; debe soportar tool calling
  ```
- **Errores del asistente:** 401 (llave rechazada), 402 (sin saldo), 429 (límite de uso o modelo gratuito saturado; respeta `Retry-After`), 503 (modelo saturado), 504 (sin respuesta en 120 s: elige un modelo más rápido), 502 (el proveedor no respondió, p. ej. un modelo retirado). El mensaje nombra al proveedor.

**Otro proveedor (Google u OpenRouter).** En la app, cada usuario elige proveedor y pega su llave. En desarrollo local puedes usar el entorno (tiene prioridad sobre `DEV_GROQ_API_KEY`):

```bash
LLM_PROVIDER=google        # groq | google | openrouter
LLM_API_KEY=<tu-llave>
LLM_MODEL=                 # vacío = gemini-3.5-flash-lite / nvidia/nemotron-3.5-lightning:free
```

| Proveedor | Llave | A tener en cuenta (nivel gratuito) |
| :--- | :--- | :--- |
| Google | https://aistudio.google.com/apikey | Usa el contenido para mejorar sus productos: no envíes datos sensibles. |
| OpenRouter | https://openrouter.ai/keys | Modelos `:free`: 20 peticiones/min y 50/día (1000/día con 10 créditos comprados). |

**Endpoint propio (solo el operador):** `LLM_BASE_URL=http://host:puerto/v1` (compatible con OpenAI, sin `/chat/completions`). Todas las peticiones van a él con la llave que envíe el usuario (en desarrollo, `LLM_API_KEY` o `DEV_GROQ_API_KEY`) y el modelo del usuario o `LLM_MODEL`.

---

#### 1.2.3 Guía Paso a Paso: Copernicus CDSE (Sentinel-2 Satelital)

1. Regístrate gratis en el portal oficial Copernicus Data Space Ecosystem: [https://dataspace.copernicus.eu/](https://dataspace.copernicus.eu/).
2. Inicia sesión, haz clic sobre tu usuario (esquina superior derecha) y selecciona **My Access** (o ve directo a tu perfil de usuario).
3. En la sección **OAuth Clients** (o **Keycloak / API Access**), haz clic en el botón **Create OAuth Client** (o **Add Client**).
4. Asigna un nombre para tu aplicación cliente (ej. `agrovision-sentinel`) y confirma la creación.
5. Copia el **Client ID** y el **Client Secret** generados.
   *(La capa gratuita incluye 100 MB diarios para consultas y descargas de Sentinel-2 L2A)*.
- **En `.env`:**
  ```bash
  DEV_COPERNICUS_CLIENT_ID=placeholder_copernicus_id
  DEV_COPERNICUS_CLIENT_SECRET=placeholder_copernicus_secret
  ```

---

#### 1.2.4 Guía Paso a Paso: Hugging Face Spaces (Despliegue y Token de Escritura)

1. Para crear el Space del proyecto:
   - Ve a [https://huggingface.co/new-space](https://huggingface.co/new-space).
   - En **Owner**, selecciona tu usuario personal o de organización.
   - En **Space name**, escribe `agrovision`.
   - En **Space SDK**, selecciona **Docker** (plantilla *Blank*).
   - En **Visibility**, elige *Public*.
   - Haz clic en **Create Space**. Tu `HF_SPACE_ID` será `<tu_usuario>/agrovision` (ej. `alexp97/agrovision`).
2. Para generar el token con permisos de despliegue:
   - Ve a [https://huggingface.co/settings/tokens](https://huggingface.co/settings/tokens).
   - Haz clic en **Create new token** (o "New token").
   - Nombre: `agrovision-deploy`.
   - Tipo / Permisos: Selecciona **Write** (permite a `git push` actualizar el repositorio del Space).
   - Haz clic en **Create token** y copia el token generado.
- **En `.env`:**
  ```bash
  HF_SPACE_ID=alexp97/agrovision
  HF_TOKEN=hf_placeholder_write_token
  ```

---

## 2. Instalación Local

### 2.1 Preparar Entorno Base

> ⚠️ **Windows + OneDrive:** la carpeta del repo está sincronizada por la nube, lo que rompe los *hardlinks* y bloquea el `.venv`. Crea el entorno **fuera** de OneDrive antes de instalar:
> ```powershell
> $env:UV_PROJECT_ENVIRONMENT = "$env:LOCALAPPDATA\agrovision-venv"
> ```
> (El `link-mode = "copy"` ya está fijado en `pyproject.toml`. Los scripts de §3.1 lo configuran solos.)

```bash
# Instalar dependencias (crea el entorno y el lockfile)
uv sync
```

### 2.2 Dependencias del Frontend (Astro)

La UI es **Astro + Tailwind** (Node/pnpm). Compílala a estático con:
```powershell
.\scripts\build.ps1        # = pnpm build + inline_js.py + copia a backend/static
```
El gateway sirve ese build en `/`. Para hot-reload usa `pnpm dev` (ver §3.2). Detalle de cada script y sus equivalentes manuales en **§8 (Referencia de Scripts)**.

### 2.3 Configuración de Variables de Entorno

```bash
# Copiar la plantilla a .env (local, no se versiona)
cp .env.example .env
```

- Para correr el MVP en local **no necesitas ningún secreto**: los valores por defecto bastan para abrir la UI y explorar los módulos.
- `.env.example` está exhaustivamente documentado con guías clic por clic y ejemplos de formato para cada servicio (Supabase, Groq, Copernicus CDSE, Hugging Face). Consulta también las secciones **§1.2.1 a §1.2.4** para el paso a paso detallado de cada plataforma.
- `COUNTING_ENABLED=false` deja el conteo **en desarrollo** (standby).
- Los tokens de despliegue (Hugging Face/Render/Supabase) se completan solo cuando toque desplegar (§5).

---

## 3. Ejecución en Desarrollo

> **UI = Astro.** La UI es **Astro + Tailwind**, compilada a estático y **servida por el gateway FastAPI en `/`**. Para desarrollo de UI con hot-reload se usa el dev server de Astro (`:4321`) que proxea `/api` al gateway. *(Shiny se eliminó en la Fase 10.)*

### 3.1 Opción A: UI compilada servida por el gateway (lo más simple)

```powershell
# 1) Habilitar ejecución de scripts
Set-ExecutionPolicy -Scope CurrentUser -ExecutionPolicy RemoteSigned -Force; Get-ExecutionPolicy -List
Unblock-File -Path .\scripts\build.ps1
Unblock-File -Path .\scripts\run_backend.ps1
# 2) Compilar la UI Astro -> backend/static (una vez, o tras cambios de UI)
.\scripts\build.ps1
# 3) Levantar el gateway (sirve la UI en / y la API en /api)
.\scripts\run_backend.ps1
```
Abre **http://127.0.0.1:8000/** → la UI completa (6 módulos).

### 3.2 Opción B: Desarrollo de UI con hot-reload (Astro dev)

> Dos terminales: el gateway (API) y el dev server de Astro (UI con recarga en vivo).

**Terminal 1 — Backend / API (`:8000`):**
```powershell
$env:UV_PROJECT_ENVIRONMENT = "$env:LOCALAPPDATA\agrovision-venv"
$env:PYTHONUNBUFFERED = "1"
uv run python -u -m uvicorn backend.main:app --host 127.0.0.1 --port 8000 --reload --log-level info --reload-exclude ".venv" --reload-exclude "frontend" --reload-exclude "docs" --reload-exclude "tests" --reload-exclude "scripts" --reload-exclude "supabase" --reload-exclude "models" --reload-exclude "sample_data" --reload-exclude "scratch"
```

**Terminal 2 — UI Astro dev (`:4321`, proxea `/api` → `:8000`):**
```powershell
cd frontend
pnpm dev
```
Abre **http://localhost:4321/**.

### 3.3 Puertos y Accesos Locales

- **UI (Astro, vía gateway)**: `http://127.0.0.1:8000/`
- **UI (Astro dev, hot-reload)**: `http://localhost:4321/`
- **Backend / API**: `http://127.0.0.1:8000/api/...`
- **Healthcheck**: `http://127.0.0.1:8000/api/status`
- **Documentación API (Swagger)**: `http://127.0.0.1:8000/docs`

### 3.4 Checklist de Verificación Rápida (Sanity Check)

1. [ ] Abrir `http://127.0.0.1:8000/` y ver la UI Astro con sus **8 pestañas** (Resumen, Creación de Parcelas, Teledetección, Conteo, Asistente, Credenciales, Explorador de Datos, Telemetría).
2. [ ] `curl http://127.0.0.1:8000/api/status` responde `200` con `"counting_enabled": false`.
3. [ ] La pestaña **Conteo** muestra *"Módulo en desarrollo (standby)"*.
4. [ ] La pestaña **Credenciales** muestra el aviso de efimeralidad; al recargar (F5) los campos quedan vacíos.
5. [ ] (Con `DATABASE_URL` + Copernicus configurados) **Creación de Parcelas**: dibujar un polígono, nombrarlo y *Guardar* → aparece en la lista; tras unos segundos, en **Teledetección** se ve la serie NDVI de 5 años.
6. [ ] (Con Groq) **Asistente**: preguntar *"¿cómo evolucionó el NDVI de \<parcela\>?"* → responde citando la herramienta usada.

> **Artefactos del chat:** pedir *"grafica el NDVI y la precipitación de \<parcela\>"* devuelve una gráfica; requiere la migración `0003` (se aplica sola al conectar la BD).
>
> **Pruebas en vivo del backend** (sin la UI): `http://127.0.0.1:8000/docs` (Swagger) lista `/api/fields`, `/api/vegetation/*`, `/api/weather`, `/api/chat`, `/api/data` y `/api/events` (telemetría: `POST /api/events`, `GET /api/events/recent?session_id=`). Recuerda aplicar migraciones (`uv run python -m backend.db.migrate`) antes de usar parcelas.
>
> **Telemetría (Fase 9):** cada acción de la UI emite un evento (sin secretos) que se loguea en stdout y se guarda en un buffer en memoria, consultable en `GET /api/events/recent`. Para depurar una sesión: `GET /api/events/recent?session_id=<id>`. La persistencia en la tabla `events` es **opcional** (`EVENTS_PERSIST=true`).

### 3.5 (Opcional) Demostrar el Conteo con Datos Mock

Para ver el flujo completo (carga → conteo → overlay) **sin el modelo real**:

```bash
# 1) Generar un ortomosaico de arándano simulado
uv run python scripts/make_sample_orthomosaic.py     # -> sample_data/blueberry_demo.png

# 2) Activar el modo mock en .env
#    COUNTING_ENABLED=true
#    MODEL_BACKEND=mock
```
Reinicia el backend, ve a la pestaña **Conteo** (verás *"(datos de prueba / mock)"*), sube `sample_data/blueberry_demo.png` y obtendrás el overlay con cajas sobre los arbustos y el conteo. Vuelve a `COUNTING_ENABLED=false` para dejarlo en desarrollo.

---

## 4. Compilación y Build (Opcional)

El MVP no requiere transpilación. Como alternativa al arranque con `uv`, hay imágenes Docker:

```bash
docker compose up --build    # gateway en :8000 (sirve API + UI Astro compilada en 1 solo contenedor)
```

> Para activar el conteo real en la imagen, descomenta el bloque `hf_hub_download` en el `Dockerfile` (raíz) y pon `COUNTING_ENABLED=true`, `MODEL_BACKEND=onnx`.

### 4.1 Despliegue Desacoplado / Multi-Contenedor (Front y Back Separados)

Si deseas desacoplar la interfaz y el servidor (para correr todo en local por separado, o conectar un Frontend local con un Backend en la nube):

```bash
docker compose -f docker-compose.split.yml up --build -d
```

- **Frontend (Nginx + Astro estático)**: `http://localhost:3000/`
- **Backend (FastAPI)**: `http://localhost:8000/`

**Modo Mixto (Frontend local -> Backend en la nube):**
En `docker-compose.split.yml`, cambia la variable `BACKEND_URL` del servicio frontend por tu URL en la nube:
```yaml
services:
  frontend:
    environment:
      - BACKEND_URL=https://tu-backend.onrender.com
```
Nginx redirigirá internamente las llamadas `/api/*` hacia tu backend en la nube, evitando problemas de CORS en el navegador.

---

## 5. Despliegue en Producción / Cloud

> **Destino elegido: Hugging Face Spaces (SDK Docker).** Es gratis, soporta FastAPI nativo vía Docker, da **16 GB de RAM** en CPU básica y no requiere tarjeta. HF construye el [`Dockerfile`](../Dockerfile) de la raíz (gateway FastAPI: UI Astro en `/` + API en `/api`) y lo sirve en el puerto `app_port` (8000) declarado en el `README.md`. El deploy es un `git push` al repo del Space ([`scripts/deploy_hf.ps1`](../scripts/deploy_hf.ps1)).
>
> ⚠️ **shinyapps.io NO sirve** para esta app: solo hospeda apps **Shiny** (R/Python), no FastAPI/ASGI. `rsconnect deploy fastapi` solo aplica a **Posit Connect** (de pago) — ver alternativas en §5.5.
>
> El conteo permanece **en desarrollo (standby)** hasta publicar el modelo; la app se despliega igual.

### 5.1 Pre-vuelo

> [!IMPORTANT]
> - Verifica `uv run ruff check .` y `uv run python -m pytest` en verde antes de desplegar.
> - No se versionan secretos: el modelo es **BYOK** (cada usuario pone sus llaves de datos por sesión; no hay secretos en la imagen).

### 5.2 Modelo de despliegue (Agro-Stack en HF Spaces)

Un solo servicio: el **gateway FastAPI** (`backend.main:app`) sirve la **UI Astro compilada** en `/` y la **API** en `/api`. El Space es un **repo git** en `huggingface.co/spaces/<usuario>/<space>`; al hacer `git push`, HF:
1. construye el `Dockerfile` de la raíz (multi-stage: Node compila Astro → Python/uv corre el gateway, como usuario `1000`);
2. arranca el contenedor escuchando en el puerto `app_port: 8000` (definido en el frontmatter del `README.md`);
3. expone la app en `https://<usuario>-<space>.hf.space`.

Cada `git push` posterior **reconstruye el mismo Space** (no manejas ids de app: HF detecta que es el mismo repo).

> **¿Qué se sube y qué se construye? (equivalente de `.rscignore`)** HF no tiene un flag `--exclude` como `rsconnect`; el Space *es un repo git*, así que se suben los archivos **versionados** (lo pesado ya lo filtra `.gitignore`: `.env`, `.venv`, `node_modules`, `frontend/dist`, `backend/static`, modelos, imágenes…). Lo que mantiene el **build/imagen** mínimos es **[`.dockerignore`](../.dockerignore)**: excluye del *build context* todo lo que el `Dockerfile` no usa (docs, tests, scripts, supabase, caches, `.git`…), dejando solo `frontend/`, `backend/`, `pyproject.toml` y `uv.lock`. → builds más rápidos e imagen sin basura.
> *(Si además quieres un repo de Space mínimo —sin docs/tests visibles—, se puede empujar un subárbol curado; hoy se sube el repo completo por simplicidad.)*

### 5.3 Preparación (una sola vez)

1. **Crea el Space** en la web: [huggingface.co/new-space](https://huggingface.co/new-space) → **SDK: Docker** → *Blank* → nómbralo (p. ej. `agrovision`).
2. **Token de escritura** en [huggingface.co/settings/tokens](https://huggingface.co/settings/tokens) (tipo *Write*).
3. **Pon en tu `.env`** (no se versiona):
   ```bash
   HF_TOKEN=hf_xxxxxxxx                 # token write
   HF_SPACE_ID=<tu_usuario>/agrovision  # <usuario>/<space>
   ```

### 5.4 Ejecución del Despliegue (`deploy_hf.sh` / `deploy_hf.ps1`)

**Linux/macOS (POSIX, recomendado):**

```bash
# Validar entorno y argumentos sin compilar ni hacer push:
./scripts/deploy_hf.sh --dry-run

# Primer deploy (sobrescribe el commit inicial del Space):
./scripts/deploy_hf.sh --force

# Despliegues siguientes (cada push reconstruye el Space):
./scripts/deploy_hf.sh

# Space alternativo (prevalece sobre HF_SPACE_ID):
./scripts/deploy_hf.sh --space <usuario>/<space>
```

**Windows (PowerShell):**

```powershell
# Primer deploy (sobrescribe el commit inicial del Space):
.\scripts\deploy_hf.ps1 -Force
# Despliegues siguientes (cada push reconstruye el Space):
.\scripts\deploy_hf.ps1
```

Ambos scripts leen `HF_TOKEN`/`HF_SPACE_ID` del entorno o del `.env` (sin imprimir el token) y arman la URL autenticada del Space para hacer `git push HEAD:main`. Si `HF_SPACE_ID` está vacío o usa el valor heredado `alexprieto/agrovision`, se normaliza a `alexp97/agrovision`. El script Bash además **compila la UI con `./scripts/build.sh`** e inyecta temporalmente `.huggingface_frontmatter` en `README.md` (restaurado con `trap EXIT`); el de PowerShell solo hace el push. En ambos casos HF construye el `Dockerfile` en su lado. Detalle en **§8.5**.

> **BYOK / seguridad:** el `.env` está en `.gitignore`, así que **no se sube** al Space; las `HF_TOKEN`/`HF_SPACE_ID` solo se usan **en tu máquina** para autenticar el push. Las llaves de datos (Supabase/Copernicus/Groq) las pone cada usuario por sesión (cabeceras `X-User-*`).
> **Migraciones (BYOK):** el Space no tiene BD propia; para la demo, aplica las migraciones contra **tu** Supabase (`uv run python -m backend.db.migrate`) y pega tus llaves en la pestaña *Credenciales*.

### 5.5 Verificación Post-Despliegue

- [ ] El build del Space termina en verde (pestaña *Logs* del Space).
- [ ] La URL pública (`https://<usuario>-<space>.hf.space/`) carga la UI Astro.
- [ ] `https://<usuario>-<space>.hf.space/api/status` responde `200`.
- [ ] Recargar (F5) no rompe la app (hash-routing + rutas relativas).
- [ ] Las credenciales se ingresan en la pestaña *Credenciales* (BYOK; no hay secretos en la imagen).

### 5.6 Alternativas de despliegue

- **Render** (Docker, free tier): usa el mismo [`Dockerfile`](../Dockerfile) (raíz) + [`render.yaml`](../render.yaml). Conectas el repo de GitHub y cada push redespliega. Duerme a los 15 min (cold start ~30–60 s) y da 512 MB de RAM.
- **Posit Connect** (de pago/enterprise): soporta FastAPI vía `rsconnect deploy fastapi --server <url> --api-key <key>`. El script `deploy_prod.ps1` (flujo rsconnect) **se eliminó en la Fase 10** por ser específico de shinyapps; si algún día hay un Connect disponible, se re-añade apuntándolo a ese servidor.

### 5.7 UI en AWS Amplify contra el backend del Space

Despliegue **dual**: el Space sigue sirviendo UI + API como siempre y, además, AWS Amplify sirve una copia de la UI que llama **directo** (CORS) a `https://alexp97-agrovision.hf.space`. No hay proxy de Amplify.

> ⚠️ **No borres ni recrees el Space.** Crear un Space Docker nuevo exige un plan de pago ([Spaces Overview](https://huggingface.co/docs/hub/spaces-overview)).

**Condiciones vigentes (consultadas el 2026-12-22; vuelve a revisarlas antes de crear la cuenta):**

- **AWS, plan gratuito:** USD 100 de crédito al crear la cuenta y hasta USD 100 más completando actividades. El plan termina a los **6 meses o al agotar los créditos**, lo que ocurra primero; al terminar **la cuenta se cierra sola** y pierdes el acceso a recursos y datos. Mientras sigas en ese plan no hay cobros. Unirte a AWS Organizations (entre otras acciones) lo pasa a plan de pago. Fuente: [Choosing a plan](https://docs.aws.amazon.com/awsaccountbilling/latest/aboutv2/free-tier-plans.html).
- **Amplify:** AWS ofrece ahora un producto nuevo ("AWS Amplify", con `amplify.jsonc`) y recomienda usarlo en apps nuevas. Esta guía usa **Amplify Hosting** (el clásico, con `amplify.yml`), que sigue documentado en su [guía propia](https://docs.aws.amazon.com/amplify/hosting/userguide/welcome.html). La [página de precios](https://aws.amazon.com/amplify/pricing/) muestra hoy los planes del producto nuevo: **no pudimos confirmar allí las tarifas de Amplify Hosting**. El consumo se descuenta de los créditos.
- **Hugging Face, Space gratuito (`cpu-basic`):** **se duerme tras 48 horas sin uso** y despierta con la siguiente visita ([Spaces GPUs](https://huggingface.co/docs/hub/spaces-gpus#sleep-time)). La primera petición desde Amplify puede fallar o tardar mientras arranca: espera y recarga.

**Paso 1 — Publica el backend en el Space** (§5.4) con esta versión del código.

**Paso 2 — Crea la app en Amplify** (rama `main` ya subida a GitHub, con `amplify.yml` en la raíz):

1. Entra en la [consola de Amplify](https://console.aws.amazon.com/amplify/). Si te propone el producto nuevo, busca la opción de Amplify Hosting.
2. Elige **Deploy an app** → **GitHub** → **Next** y autoriza la *GitHub App* de Amplify solo para este repositorio.
3. Selecciona el repositorio y la rama `main`. Marca que la app está en un monorepo y escribe `frontend` como raíz (Amplify crea solo la variable `AMPLIFY_MONOREPO_APP_ROOT`; [monorepos](https://docs.aws.amazon.com/amplify/hosting/userguide/monorepo-configuration.html)).
4. Añade la variable de entorno `PUBLIC_API_URL` = `https://alexp97-agrovision.hf.space` (**sin barra final ni `/api`**). También puedes hacerlo después en **Hosting → Environment variables → Manage variables** ([variables](https://docs.aws.amazon.com/amplify/hosting/userguide/setting-env-vars.html)).
5. **Save and deploy**. Al terminar, copia la URL de la app (`https://main.xxxx.amplifyapp.com`).

`PUBLIC_API_URL` se incrusta al compilar: si la cambias, vuelve a lanzar el build.

**Paso 3 — Autoriza ese origen en el Space:** **Settings → Variables and secrets → New variable** ([cómo](https://huggingface.co/docs/hub/spaces-overview#managing-secrets)):

- `ALLOWED_ORIGINS` = `https://main.xxxx.amplifyapp.com` (varios: separados por coma). Se toleran espacios y barra final. `*` **se ignora** en producción y deja un aviso en el log.

Si el Space no se reinicia solo, reinícialo.

> La imagen fija `APP_ENV=production`: el backend ya **no** usa llaves `DEV_*` ni las de Groq/Copernicus puestas en el servidor; cada usuario pone las suyas. Si creaste una variable `APP_ENV` en el Space, bórrala.

**Paso 4 — Comprueba:**

```bash
# Debe responder 200 y devolver access-control-allow-origin con tu origen
curl -i -X OPTIONS https://alexp97-agrovision.hf.space/api/chat \
  -H "Origin: https://main.xxxx.amplifyapp.com" \
  -H "Access-Control-Request-Method: POST" \
  -H "Access-Control-Request-Headers: x-user-llm-key,content-type"
# Repite con -H "Origin: https://otro.example.com": no debe devolver access-control-allow-origin
```

Si el origen no listado **sí** lo recibe, lo está añadiendo el proxy de Hugging Face, no la app: anótalo. Después abre la app de Amplify, carga las parcelas y haz una pregunta al asistente.

**Vuelta atrás:** el Space funciona por sí solo, así que basta con usar su URL. Para retirar Amplify: borra `ALLOWED_ORIGINS` en el Space y, en Amplify, **App settings → General settings → Delete app**. Para volver a una versión anterior de la UI: `git revert` del cambio y `push` (Amplify recompila).

---

## 6. Troubleshooting (Solución de Problemas Frecuentes)

| Problema / Mensaje de Error | Causa Probable | Solución / Workaround |
|-----------------------------|----------------|-----------------------|
| `failed to hardlink ... os error 396` / lock al instalar | `.venv` dentro de carpeta OneDrive | Crear el venv fuera: `$env:UV_PROJECT_ENVIRONMENT="$env:LOCALAPPDATA\agrovision-venv"`; `link-mode=copy` ya está en `pyproject.toml`. |
| `Failed to spawn: uvicorn/pytest` (`os error 5`) | Los shims `.exe` se bloquean en OneDrive | Usar la forma de módulo: `uv run python -m uvicorn ...` / `uv run python -m pytest`. |
| UI muestra "backend no disponible" | El backend (:8000) no está arriba | Levantar primero el backend o usar `.\scripts\dev.ps1`. |
| `POST /api/count` devuelve `503` | Conteo en standby (esperado) | Es el comportamiento en desarrollo. Para probar: `COUNTING_ENABLED=true` + `MODEL_BACKEND=mock` (§3.5). |
| `[WinError 10013]` al arrancar (bind) | El puerto (8000/8001) **ya está ocupado** por otro proceso (típico: un `uvicorn` previo que quedó vivo). En Windows esto se reporta como **10013 (acceso denegado)**, no como 10048 (en uso). | Liberar el puerto (ver **§6.1**) o usar otro `--port`. |

### 6.1 Liberar un puerto ocupado (WinError 10013 en Windows)

`[WinError 10013] Intento de acceso a un socket no permitido por sus permisos de acceso` al arrancar **no es un problema de permisos ni de rangos reservados**: el puerto ya está tomado en exclusiva por otro proceso (casi siempre un `uvicorn` anterior con `--reload` que no se cerró). Para liberarlo:

```powershell
# 1) Ver qué ocupa el puerto (el PID es la última columna)
netstat -ano | findstr :8000        # o :4321 para el dev server de Astro

# 2) Identificar el proceso de ese PID
tasklist /FI "PID eq <PID>"

# 3) Matarlo (incluido su árbol de hijos)
taskkill /F /T /PID <PID>

# Atajo: matar TODOS los uvicorn del proyecto de una vez
Get-CimInstance Win32_Process -Filter "Name='python.exe'" Where-Object { $_.CommandLine -match 'uvicorn' } ForEach-Object { Stop-Process -Id $_.ProcessId -Force }
```

> **Evita huérfanos:** cierra el servidor con **Ctrl+C** (o cierra su ventana); no lo dejes corriendo entre reinicios. `--reload` deja un proceso supervisor + worker, así que pueden acumularse si solo cierras la terminal a la fuerza. Alternativa rápida: arrancar en otro puerto (`--port 8010`). Verifica que quedó libre repitiendo el paso 1.

---

## 7. Ejecución de Tests

```bash
# Suite completa (unitarias + integración)
uv run python -m pytest

# Solo unitarias (rápidas, sin red ni credenciales)
uv run python -m pytest tests/unit -q

# Calidad de código
uv run ruff check .
uv run ruff format --check backend frontend tests scripts

# Solo E2E (Playwright; omitidas por defecto hasta habilitar el conteo)
uv run python -m pytest tests/e2e -v
```

> **Integración:** los tests de `tests/integration/` golpean servicios reales y **se omiten (skip) si faltan sus credenciales** en `.env`:
> - `test_db.py` → requiere `DATABASE_URL` (Supabase).
> - `test_teledeteccion.py` → requiere `DATABASE_URL` + Copernicus.
> - `test_agent.py` → requiere `DATABASE_URL` + Groq.
>
> **CI:** `.github/workflows/ci.yml` corre en cada PR y en push a `main`: ruff, tests unitarios (más `test_security.py` y `test_api.py`), `pnpm run check`, `pnpm test`, build de la UI y smoke. No usa secretos. En Windows, `test_deploy_script.py` usa Git Bash (no el `bash` de WSL).
>
> Con todas las llaves puestas corren ~58 pruebas en verde. Se usa `python -m pytest` (no el shim `pytest.exe`) por el tema de OneDrive descrito en §6.

---

## 8. Referencia de Scripts (`scripts/`)

Todos los `.ps1` y `.sh` viven en `scripts/`, se ejecutan **desde la raíz del repo** (resuelven la raíz solos con `Split-Path -Parent $PSScriptRoot` o `dirname "${BASH_SOURCE[0]}"`, así que da igual desde dónde los llames). Los `.ps1` fijan `UV_PROJECT_ENVIRONMENT` al venv fuera de OneDrive; los `.sh` son los equivalentes POSIX para Linux/macOS. Cada uno tiene su **equivalente manual** por si prefieres la terminal.

| Script | Para qué sirve | Uso típico |
|--------|----------------|------------|
| `run_backend.ps1` | Gateway FastAPI (`:8000`) con `--reload` | `.\scripts\run_backend.ps1` |
| `dev.ps1` | Levanta **backend + Astro dev** en 2 ventanas | `.\scripts\dev.ps1` |
| `build.ps1` | Compila la UI Astro → `backend/static` | `.\scripts\build.ps1` |
| `deploy_hf.ps1` | **Despliega a Hugging Face Spaces** desde Windows (vía activa) | `.\scripts\deploy_hf.ps1 -Force` (primer deploy) |
| `deploy_hf.sh` | **Despliega a Hugging Face Spaces** desde Linux/macOS (build + push) | `./scripts/deploy_hf.sh --dry-run` |
| `inline_js.py` | Post-proceso del HTML (lo invoca `build.ps1`) | *(automático; ver abajo)* |
| `make_sample_orthomosaic.py` | Genera ortomosaico mock para el conteo | `uv run python scripts/make_sample_orthomosaic.py` |

> Si ves un error de *execution policy* al lanzar un `.ps1`, ábrelo así en esa sesión:
> `powershell -ExecutionPolicy Bypass -File .\scripts\build.ps1`

### 8.1 `build.ps1` — compilar la UI (Astro → `backend/static`)

Pipeline de 3 pasos que deja la UI lista para que el gateway la sirva en `/`:

1. **`pnpm install` + `pnpm build`** en `frontend/` (aborta si `pnpm build` falla).
2. **`inline_js.py`** → inyecta el JS inline y relativiza rutas de assets (Regla de Oro; salvaguarda para sub-paths). *(En HF Spaces/Render se sirve en la raíz, así que no es imprescindible.)*
3. **Copia** `frontend/dist/*` → `backend/static/` (limpia el destino pero **preserva `.gitkeep`**).

```powershell
.\scripts\build.ps1
```

**Requisitos:** Node + `pnpm` instalados; `uv` (para el paso 2). No necesita credenciales.
**Cuándo:** tras cualquier cambio en `frontend/` que quieras ver servido por el gateway (`:8000`). Para iterar UI con recarga en vivo, usa el modo dev (§3.2) en vez de recompilar.

<details><summary>Equivalente manual</summary>

```powershell
$env:UV_PROJECT_ENVIRONMENT = "$env:LOCALAPPDATA\agrovision-venv"
Set-Location frontend; pnpm install; pnpm build; Set-Location ..
uv run python scripts/inline_js.py
# copiar frontend\dist\* a backend\static\ (preservando .gitkeep)
Copy-Item -Path frontend\dist\* -Destination backend\static -Recurse -Force
```
</details>

### 8.2 `run_backend.ps1` — gateway FastAPI (`:8000`)

Hace `uv sync` y arranca `backend.main:app` con `--reload` y `--reload-exclude` por capa (no reinicia por cambios en `frontend/`, `docs/`, `tests/`, etc.). Sirve la **API** en `/api`, la **UI compilada** en `/` (si existe `backend/static/index.html`) y el **Swagger** en `/docs`.

```powershell
.\scripts\run_backend.ps1     # -> http://127.0.0.1:8000/
```

**Requisitos:** `uv`. Para *usar* los módulos, `.env` con las llaves BYOK (§1.2) y migraciones aplicadas (`uv run python -m backend.db.migrate`). Ciérralo con **Ctrl+C** para no dejar huérfanos (§6.1).

<details><summary>Equivalente manual</summary>

```powershell
$env:UV_PROJECT_ENVIRONMENT = "$env:LOCALAPPDATA\agrovision-venv"
$env:UV_LINK_MODE = "copy"; $env:PYTHONUNBUFFERED = "1"
uv sync
uv run python -u -m uvicorn backend.main:app --host 127.0.0.1 --port 8000 --reload --log-level info `
  --reload-exclude ".venv" --reload-exclude "frontend" --reload-exclude "docs" `
  --reload-exclude "tests" --reload-exclude "scripts" --reload-exclude "supabase" `
  --reload-exclude "models" --reload-exclude "sample_data" --reload-exclude "scratch"
```
</details>

### 8.3 `dev.ps1` — backend + Astro dev (hot-reload de UI)

Abre **dos ventanas PowerShell**: una con `run_backend.ps1` (`:8000`) y otra con `pnpm dev` en `frontend/` (Astro en `:4321`, que proxea `/api` → `:8000`). Es la forma cómoda de desarrollar UI: editas en `frontend/src/` y recarga en vivo, sin recompilar a `backend/static`.

```powershell
.\scripts\dev.ps1
```

**Requisitos:** `uv`, Node + `pnpm`. Trabaja en **http://localhost:4321/**. *(La UI compilada en `:8000` sólo refleja cambios tras `build.ps1`.)*

### 8.4 `inline_js.py` — post-proceso del HTML (auxiliar)

No se llama a mano normalmente (lo invoca `build.ps1`). Reescribe `frontend/dist/index.html` *in place*: inyecta inline cualquier `/_astro/*.js`, y relativiza rutas absolutas (favicon, assets) para que la SPA funcione bajo un sub-path dinámico. Es **idempotente**. Ejecutarlo suelto (depurar): `uv run python scripts/inline_js.py` (requiere haber hecho `pnpm build` antes). *(En HF Spaces y Render la app se sirve en la raíz del dominio, así que la "Regla de Oro" no es estrictamente necesaria; el script queda como salvaguarda.)*

### 8.5 `deploy_hf.sh` / `deploy_hf.ps1` — despliegue a Hugging Face Spaces (**vía activa**)

Publican el gateway en un **Docker Space**. Ambos hacen `git push` del repo al Space y **HF construye el `Dockerfile`** de la raíz (multi-stage Astro→FastAPI, usuario `1000`, puerto `app_port: 8000` del `README.md`). El script Bash además compila la UI en local con `./scripts/build.sh` antes del push; el de PowerShell no compila.

**Requisitos en `.env`** (no se versiona): `HF_TOKEN` (token *write*) y `HF_SPACE_ID` (`<usuario>/<space>`). El Space debe existir (créalo en la web con **SDK: Docker**). Ver §5.3. Si `HF_SPACE_ID` falta o vale `alexprieto/agrovision`, el script Bash usa `alexp97/agrovision`.

**Linux/macOS — `deploy_hf.sh`:**

| Parámetro | Obligatorio | Descripción |
|-----------|:-----------:|-------------|
| `--dry-run` | No | Valida argumentos y entorno; muestra el plan sin compilar ni hacer push. |
| `--force` | No | Fuerza el push (necesario en el **primer** deploy: sobrescribe el commit inicial del Space). |
| `--space <u/s>` | No | Id del Space; prevalece sobre `HF_SPACE_ID` del `.env`. |

```bash
./scripts/deploy_hf.sh --dry-run         # validación sin efectos
./scripts/deploy_hf.sh --force           # primer deploy
./scripts/deploy_hf.sh                   # siguientes (cada push reconstruye el Space)
./scripts/deploy_hf.sh --space otro/space
```

**Windows — `deploy_hf.ps1`:**

| Parámetro | Obligatorio | Descripción |
|-----------|:-----------:|-------------|
| `-SpaceId <u/s>` | No | Id del Space. Si se omite, se toma de `HF_SPACE_ID` (`.env`). |
| `-Force` | No | Fuerza el push (necesario en el **primer** deploy: sobrescribe el commit inicial del Space). |

```powershell
.\scripts\deploy_hf.ps1 -Force   # primer deploy
.\scripts\deploy_hf.ps1          # siguientes (cada push reconstruye el Space)
```

> El token va en la URL solo durante el push (no se guarda como remote) y el script Bash lo redacta si git lo incluyera en un error. El `.env` está en `.gitignore`, así que no se sube al Space. Tras el push, sigue el build en la pestaña *Logs* del Space (§5.5).
