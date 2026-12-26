# OneQuestion

OneQuestion is a local **emergency dispatch simulation** for investigating uncertain road access. Every incident, unit and caller is invented. No dispatch connection exists. Results do not demonstrate clinical benefit, safety, crash frequency or operational readiness.

## Explore the roads

Open **Scenarios** and use the district filter or the road previews. The green dot marks the reported GPS position. Compare the median opening in S02, the riverside crossing in S08, hospital gates in S15, the canal in S21 and the night village in S32. Each new exercise uses its own road geometry. Old incidents keep their saved network for replay. Use **Reset** or start a fresh scenario to load the revised layout.

The [road notes](docs/ROADS.md) describe the 19 synthetic settings and how the 50 opening routes are checked. The separately attributed OSM crossing remains available in the library.

## Run

**For a demo that stays open after the terminal closes**, start Docker Desktop with Linux containers, then run the following from this repository.

```sh
python run.py start
```

Open [OneQuestion](http://127.0.0.1:8017). The launcher builds the app and waits for the API, storage and all 50 catalogue entries. Docker keeps the loopback service running until you use `python run.py stop`. The Compose volume and the native SQLite file have separate simulation histories. After changing profiles, refresh an existing tab and start a case from Scenarios if the saved incident is unavailable.

### Native alternative

Use Python 3.15, Node 26 and npm. The same commands work in Windows PowerShell and a POSIX shell from this folder with Python 3.15 on PATH as `python`. Use `python3.15` in place of `python` when needed.

```sh
python run.py
```

Keep this terminal open while you use [the simulator](http://127.0.0.1:8017). The first run downloads locked dependencies, creates a local virtual environment, builds the frontend and migrates SQLite. Later runs reuse installed packages and the bundle until their inputs change. No AI, external tiles, cloud accounts, browser microphone or emergency services are used. Use a current Chrome browser with WebGL2 for the optional MapLibre view. Leaflet is the default.

| Command | Purpose |
|---|---|
| `python run.py setup` | Prepare native dependencies and build without starting the server |
| `python run.py start` | Run the project in detached Docker Compose on 127.0.0.1:8017 |
| `python run.py stop` | Stop the project’s Compose app or the foreground launcher, preserving simulation data |
| `python run.py reset` | With the server stopped, archive the default demo database under .local and begin fresh on next start |
| `python run.py verify` | Typecheck, bundle, component tests, Pytest, client parity, all traces, isolated Chrome and accessibility gates, release report |
| `python run.py full` | Verification plus Docker build, PostGIS, Valhalla, OSM, paired experiments, soak and optional local model smoke checks |
| `python run.py profiles` | Repeat the extra integration and measurement stages after a completed native verification. Uses port 8028 to check a clean container |
| `python run.py dev` | Vite hot reload at 127.0.0.1:5173, with the native API already running |
| `python run.py cases` | Validate the manifest, decisions and deterministic replays. Detailed output in artifacts/traces |
| `python run.py browser` | Regenerate paired UI and recovery evidence in an isolated Chrome profile |
| `python run.py evaluate` | Run smoke, named stress and held-out experiments |
| `python run.py load` | Bounded load, soak and restart checks on disposable port 8021 |
| `python run.py roads` | Validate the supplied local OSM extract |
| `python run.py migrate` | Apply migrations for the configured local profile |
| `python run.py scale` | Run the application against a dedicated Compose PostGIS database on port 55437 after stopping the native server |
| `python run.py release` | Recalculate counters from available local evidence |

For tests install Chrome, or install Playwright Chromium with `.venv/bin/python -m playwright install chromium` and set OQ_BROWSER to chromium. On Windows the executable is `.venv/Scripts/python.exe`. Browser verification binds port 8022. Full verification requires a Docker engine running Linux containers, free ports 55437 and 58002, and the optional local-model prerequisites in [Integrations](docs/INTEGRATIONS.md). Keep the demo on a loopback interface. Do not use patient data, real unit credentials or live service URLs.

For Docker alone, stop the native demo then run `docker compose up -d --build --wait app`. Stop with `docker compose --profile scale --profile routing stop`. The named volumes are preserved. No Git remote is required.

## Show the decision in 90 seconds

1. Start S01 in Command centre. Two roads fit the same GPS fix. Read the ETA and the cost of approaching the wrong road. Open Compare to move through the direct and recovery paths.
2. Return to Decision. Select **Yes** on the deck question. Inspect the change from 44% to about 92%, the changed route and the reason to stop questioning. Approve the simulated approach and advance to arrival.
3. Open Replay. Select earlier events to recover the original map and probabilities. Return to live, open Scenarios and select S21. The second stop lies along the same path. Asking has no positive time benefit.
4. For a longer tour use the guided selections. S02 shows the median opening, S06 a blocked nearby vehicle, S22 the lowest expected cost, S45 approved movement and S50 the stale telemetry controls under Incident. See [walkthrough](docs/DEMO.md).

## Evidence and implementation

- [Build status](docs/BUILD_STATUS.md), [requirements](docs/REQUIREMENTS.md), [technology profiles](docs/TECH_COVERAGE.md) and [machine-readable release](docs/release.json)
- [Architecture, timing and API](docs/ENGINEERING.md), [OpenAPI](docs/openapi.json), [road provenance and licences](docs/ROADS.md), [integrations](docs/INTEGRATIONS.md)
- [Scenario results](docs/SCENARIOS.json), [browser](docs/browser.json), [accessibility and faults](docs/experience.json), [load](docs/LOAD.md), [evaluation](docs/EVALUATION.md)
- [Original brief](OneQuestion-Codex-50-Scenarios.md) and [project instructions](AGENTS.md)

## Troubleshooting

**S01 remains visible but other scenarios fail to open.** The browser can still display the last loaded exercise after its server exits. Check [readiness](http://127.0.0.1:8017/ready). If unreachable, start the same profile again. Use **Retry** on the selected scenario after connectivity returns. If the browser still shows an old “Failed to fetch” message, refresh once to load the new bundle. In the new interface a launch retry in the same page recovers the original incident when the server committed the request before the reply was lost.

**S21 offers no caller question.** This is intentional. Approve the first stop and advance. If the simulator discovers a wrong approach, review the continuation and approve recovery. The two stops share the optimal path.

A blank catalogue or 403 after changing databases usually means the tab holds an old local incident capability. Open a fresh tab to start a new simulation. Browser sessions deliberately have separate queues. A shared vehicle can be occupied by another incident in the same queue. Finish or reset that incident to release it. Manual coordination is required when no feasible action exists. S41 needs the widen update under Incident. A stale session must reconnect and refresh before approval. If port 8017 is occupied, check the existing simulator first. Never terminate unrelated processes. The real-road import may take several seconds on a cold start. A new default SQLite database goes in .local/demo.db.

The large MapLibre module and worker load on demand. Vite reports a bundle-size advisory. An environment without WebGL2 falls back to Leaflet. The experiments and map views run on synthetic layouts with one small real corridor provided for inspection. No public hosting or paid integrations are configured.
