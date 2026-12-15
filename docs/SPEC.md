# AI Cloud Status & Uptime Radar — Especificación Técnica y Funcional (SDD v1.0)

## 1. Propósito y Principios
**AI Cloud Status & Uptime Radar** centraliza a coste **0 €** el estado operativo en vivo, el histórico de incidentes y la disponibilidad estimada (30d/90d) de APIs de IA, nubes e infraestructura de desarrollo, además de un planificador de redundancia (*Fallback & Redundancy Planner*).

Invariantes:
1. Python 3.10+ stdlib-only en `src/`, frontend estático sin bundler en `docs/`, despliegue automático en GitHub Pages.
2. `docs/HANDOFF.md` permanece solo en local (en `.gitignore`) y los commits usan el correo `noreply` de GitHub.

## 2. Adaptadores y Proveedores (`src/providers.json`)
- `statuspage_v2`: `/api/v2/summary.json` + `/api/v2/incidents.json` (OpenAI, Anthropic, Groq, Hugging Face, Perplexity, Vercel, Supabase, Cloudflare, GitHub).
- `gcp_json`: `https://status.cloud.google.com/incidents.json` (Google Cloud / Vertex AI).
- `rss_atom`: RSS/Atom públicos (AWS Bedrock, Azure).

## 3. Métricas y Esquema (`latest.json`, `incidents.csv`, `feed.xml`)
- Estado normalizado por proveedor: `operational` | `degraded` | `major_outage` | `maintenance` | `unknown`.
- Métricas 30 días (`43.200` min): `incidents_30d`, `major_incidents_30d`, `downtime_minutes_30d`, `uptime_30d_pct`, `incident_days_30d[]`.
- `daily_counts_30d[]`: conteo diario por severidad para visualización SVG.
- `changelog.json` (máx. 90 días con fusión idempotente el mismo día) e `history.json` (máx. 365 días).

## 4. Frontend (`docs/`, sin bundler)
- Paleta **MP206** Dark & Light, `EN | ES`, badge `#app-version` (`v1.0.0`).
- Grid de tarjetas de proveedores por categoría (`AI APIs`, `Cloud AI`, `Dev Infra`) con modal de detalle.
- **Fallback & Redundancy Planner (`docs/planner.js`)**: cálculo de disponibilidad combinada `1 - (1 - U1)*(1 - U2)` y solapamiento de días de incidente.
- Tabla de incidentes filtrable, Changelog colapsable, gráficos SVG (`docs/charts.js`) y enlace cruzado a `LLM Pricing Radar`, `AI Deprecation Radar` y `AI Atlas`.

## 5. Puerta de Calidad
- `python3 -m py_compile src/*.py tests/*.py`
- `python3 -m unittest discover -s tests -v`
- `node --check docs/i18n.js && node --check docs/charts.js && node --check docs/planner.js && node --check docs/app.js && node --check docs/data/bootstrap.js`
- `diff -q` entre `data/` y `docs/data/`
