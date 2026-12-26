# Technology coverage

For a clean machine, see [INSTALL.md](../INSTALL.md) for Docker Compose and native setup, including version checks and shutdown commands.

The [launch guide](../README.md#start-the-demo) covers Docker and native SQLite histories. The [verification guide](../README.md#develop-and-verify) lists local prerequisites, ports and browser setup for PowerShell and POSIX shells.

All paths are project-relative. The Python lock is requirements.txt and the UI lock is frontend/package-lock.json. Use Python 3.15 and Node 26. The [release records](release.json) count test evidence separately from provider access. The commands with -m assume an activated virtual environment.

| Stack or profile | Where used | Verification | Observed boundary |
|---|---|---|---|
| React 19, Vite 8, strict TypeScript 5.9, Tailwind 4 | frontend/src/main.tsx, Library.tsx, style.css, vite.config.ts, tsconfig.json | python run.py verify | Production bundle, 4 Vitest tests, guided launches, retry and paired UI passes. TypeScript 7 lacked the code generator API. 5.9 is pinned |
| Leaflet, React Leaflet | frontend/src/Map.tsx, Corridor.tsx, Analytics.tsx | scripts/browser.py and scripts/experience.py | Local vector overlays on deterministic district backgrounds |
| Canvas, SVG, UTM | frontend/src/terrain.ts, placeLabels.ts, Library.tsx, backend/app/simulation/landscapes.py | tests/test_roads.py and scripts/experience.py | 50 distinct opening paths and previews across 19 settings. Roads are simulated. No remote tile requests |
| MapLibre GL JS | frontend/src/GL.tsx and shared Map.tsx | Same Chrome scripts | All six anchor cases, movement, selection and route update. Worker bundled via Vite. WebGL2 required for this renderer |
| Python, FastAPI, Pydantic | backend/app/api, schemas, simulation | tests/test_api.py, tests/test_cases.py | Versioned state, typed discovery, capability checks, clock boundaries, atomic recovery claim, immutable closed snapshots. Single API process |
| REST, JSON, OpenAPI and WebSockets | docs/openapi.json, frontend/src/api.d.ts, domain.ts and main.tsx | scripts/schema.py, generated type comparison, scripts/experience.py | Tested HTTP and revisioned socket sync including restart. Browser tokens limited to the tab session |
| OpenStreetMap, OSMnx | data/road_networks/jayadev.osm, backend/app/geospatial/osm.py | python run.py roads | Local audited crossing. No returned turn restrictions. See ROADS.md |
| GeoPandas, Shapely, pyproj | backend/app/geospatial | tests/test_roads.py | UTM projection, spatial join, directed edge splitting and crossing tests |
| NetworkX, A*, Dijkstra | backend/app/routing/engine.py, fleet | tests/test_roads.py | Restriction-aware state, comparisons and legal recovery. Unsupported schedules explicitly blocked |
| Valhalla and osmium | backend/app/integrations/valhalla.py, scripts/valhalla.py, compose.yaml | python -m scripts.valhalla benchmark | 28 matched source queries, zero access disagreements. Route differences retained |
| NumPy, Pandas | backend/app/decision, experiments/paired.py and experiments/run.py | tests/test_decision.py, python run.py evaluate | Synthetic 5,000 stress and 4,000 held-out trials. Failure counts included |
| Recharts | frontend/src/Analytics.tsx | scripts/experience.py, tests/test_analytics.py | Charts and denominator-aware heatmap verified against local report endpoints |
| SQLite | backend/app/persistence, 001.sql, 002.sqlite.sql | tests/test_persistence.py, scripts/load.py | Migrations, writer lock, backup, recovery, contention and optimistic concurrency |
| PostgreSQL with PostGIS | backend/app/persistence/profile.py, 002.postgres.sql, init.sql | python -m backend.app.persistence.profile verify | 15 combined profile tests including geographic round trips, claims and restart. Container on loopback |
| Pytest, Hypothesis, Vitest, Testing Library, Playwright, axe, Ruff | tests, frontend/src/app.test.tsx, scripts/browser.py, scripts/experience.py | python run.py verify (native Python 3.14.7 remediation checks + Ruff 0 errors) | Multi-view WCAG 2.0/2.1 A/AA scan (0 violations across Command, Library, Performance, Heatmap, Replay). Not a manual accessibility certification |
| Docker, Docker Compose | Dockerfile, compose.yaml, run.py, scripts/container_smoke.py | docker compose config --quiet (engine stopped during remediation) | Detached demo with readiness check, `--ws-max-size 2048`, `--timeout-graceful-shutdown 5`, digest-pinned base images. Live container smoke pending running Docker engine |
| Git, GitHub, GitHub Actions | .gitignore, .gitattributes, .github/workflows/verify.yml | python scripts/check_source.py, npm audit in frontend | Local Git and scan run. No remote or hosted workflow result |
| Google Chrome, Antigravity | scripts/browser.py, scripts/experience.py, same workspace files | docs/browser.json and docs/experience.json | Chrome 159 via isolated Playwright. No Antigravity control interface or CLI found. Edits and diagnostics via project terminal |
| GPT-6, Astra Pro, DeepSeek, OpenRouter, Gemini, Vertex AI, Qwen | backend/app/integrations/models.py | tests/test_integrations.py | Provider transport doubles only. Astra Pro identity unavailable. No paid or live account activity |
| Whisper, local Qwen and deterministic explanations | backend/app/integrations/speech.py, local.py, models.py | python -m backend.app.integrations.speech smoke and python -m backend.app.integrations.local smoke | Offline synthetic demonstration and manual consent checks. Language outputs remain unreviewed |
| Future telemetry, incidents, traffic, callers, dispatch and historical data | backend/app/integrations/ports.py and backend/app/analytics/history.py | tests/test_integrations.py and tests/test_analytics.py | Local substitution, stale frames, missing fields, outage and disabled historical import contract |

The launcher fingerprints application, test and verification code, lockfiles, road data, scenario inputs and language packs. The release command checks the fingerprint saved on native verification and separately checks the one from the integration run. Missing or mismatched evidence keeps the corresponding verification flag false. This local consistency check does not authenticate external reports.

## Compatibility references

The package locks record the versions actually installed. [Vite worker imports](https://vite.dev/guide/features.html#web-workers), [MapLibre worker URL](https://maplibre.org/maplibre-gl-js/docs/API/functions/setWorkerUrl/), [Tailwind Vite integration](https://tailwindcss.com/docs/installation/using-vite), [React Leaflet installation](https://react-leaflet.js.org/docs/start-installation/) and [FastAPI WebSockets](https://fastapi.tiangolo.com/advanced/websockets/) inform the build and implementation. Provider documentation is linked in [INTEGRATIONS.md](INTEGRATIONS.md). Refer to [ROADS.md](ROADS.md) for the data licence. Preserve the package licences supplied through npm and pip. No project-wide redistribution licence has been chosen.
