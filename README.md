<img src="docs/assets/logo.png" alt="AI Cloud Status Radar" width="56" align="left" />

# AI Cloud Status & Uptime Radar

[![Live Dashboard](https://img.shields.io/badge/Live%20Dashboard-GitHub%20Pages-DDFF55?style=for-the-badge&logo=githubpages&logoColor=002233&labelColor=002233)](https://jdombriz.github.io/ai-status-radar/)
[![Status Sync](https://github.com/JDombriz/ai-status-radar/actions/workflows/update-status.yml/badge.svg)](https://github.com/JDombriz/ai-status-radar/actions/workflows/update-status.yml)
[![Python 3.10+ stdlib](https://img.shields.io/badge/Python-3.10%2B%20(stdlib%20only)-11425D?style=flat-square&logo=python&logoColor=F6F2E8)](src/pipeline.py)
[![License: MIT](https://img.shields.io/badge/License-MIT-C0D6EA?style=flat-square)](LICENSE)

Automated status tracker, 30-day uptime estimator, and multi-provider fallback planner across **AI APIs** (OpenAI, Anthropic, Groq, Hugging Face, Perplexity), **Cloud AI** (Google Cloud / Vertex AI, AWS Bedrock, Azure), and **Dev Infra** (Vercel, Supabase, Cloudflare, GitHub)—at **zero cost**.

**[Open Live Dashboard → https://jdombriz.github.io/ai-status-radar/](https://jdombriz.github.io/ai-status-radar/)**

---

## Key Features

- **Zero-Dependency Python ETL (`src/`):** Pure Python 3.10+ standard library with adapters for Statuspage v2 JSON, Google Cloud `incidents.json`, and RSS/Atom feeds. Calculates 30-day estimated uptime, daily incident activity, idempotent same-day changelog merging, and exports JSON, CSV, RSS 2.0 (`feed.xml`), and offline `bootstrap.js`.
- **Fallback & Redundancy Planner (`docs/planner.js`):** 100% client-side calculator for combined availability `1 - (1 - U1)*(1 - U2)` and 30-day simultaneous incident overlap, with Markdown export and shareable URLs.
- **Bilingual `EN | ES` + MP206 Dark/Light Theme:** Modular JS without bundlers (`i18n.js`, `charts.js`, `planner.js`, `app.js`) and cross-links to [LLM Pricing Radar](https://jdombriz.github.io/llm-pricing-radar/), [AI Deprecation Radar](https://jdombriz.github.io/ai-deprecation-radar/), [AI News Radar](https://jdombriz.github.io/ai-news-radar/), and [AI Atlas](https://jdombriz.github.io/ai-atlas/).

## Open Data & RSS Endpoints

Synced every **2 hours** via GitHub Actions:

| Dataset | Format | Live URL |
|:--|:--|:--|
| Live status, 30d uptime & KPIs | JSON | [`latest.json`](https://jdombriz.github.io/ai-status-radar/data/latest.json) |
| 90-day incident log | CSV | [`incidents.csv`](https://jdombriz.github.io/ai-status-radar/data/incidents.csv) |
| Status & incident transitions | JSON | [`changelog.json`](https://jdombriz.github.io/ai-status-radar/data/changelog.json) |
| Historical uptime snapshots | JSON | [`history.json`](https://jdombriz.github.io/ai-status-radar/data/history.json) |
| Live incident feed | RSS 2.0 | [`feed.xml`](https://jdombriz.github.io/ai-status-radar/data/feed.xml) |

## Local Verification

```bash
python3 -m py_compile src/*.py tests/*.py
python3 -m unittest discover -s tests -v
python3 -m src.pipeline
node --check docs/i18n.js && node --check docs/charts.js && node --check docs/planner.js && node --check docs/app.js && node --check docs/data/bootstrap.js
```

## License

MIT — see [LICENSE](LICENSE).
