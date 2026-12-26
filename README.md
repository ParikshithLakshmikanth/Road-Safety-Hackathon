# OneQuestion

**New laptop?** Follow the [step-by-step installation guide](INSTALL.md) to unpack the project, start the simulator and check S01 and S21.

When one GPS fix fits both a flyover and the road below, is it worth spending seven seconds asking whether the incident is on the deck?

OneQuestion is a local **emergency dispatch simulator**. It compares legal routes for each available ambulance, estimates the cost of a wrong turn and recommends a question only when the expected time saved justifies asking. The dispatcher approves movement, route commitments and backup assignments.

**Simulation only.** All incidents, callers and units are invented. The app has no live dispatch connection. Use synthetic data only.

![OneQuestion command centre showing two roads at the same GPS fix, a shared approach, the verification countdown and the suggested caller question](docs/screenshots/command-centre.jpg)

## Start the demo

Run commands from the repository root in PowerShell or a POSIX shell. Choose one launch method. All three serve [OneQuestion on port 8017](http://127.0.0.1:8017).

| Method | Prerequisites | Start | What stays open |
| --- | --- | --- | --- |
| Docker, recommended for a presentation | Python and Docker Compose with a running Linux container engine | `python run.py start` | Keep Docker running. You can close the terminal. |
| Docker without host Python | Docker Compose with a running Linux container engine | `docker compose up -d --build --wait app` | Keep Docker running. |
| Native development | Python 3.15, Node.js 26 and npm | `python run.py` | Keep the launcher terminal open. |

The first build downloads dependencies. Native setup creates `.venv`, installs the pinned packages, builds the frontend and migrates SQLite. Use `python3.15` in place of `python` if needed. After setup, the core demo runs locally without cloud accounts, AI or external map tiles.

1. Open [the readiness check](http://127.0.0.1:8017/ready). Expect `{"ready":true}` once the database responds and the catalogue contains 50 cases.
2. Open [the command centre](http://127.0.0.1:8017). Choose **Scenarios → Guided demo → S01** for a fresh exercise.
3. To stop or switch profiles, run `python run.py stop` in another terminal. With Docker alone, use `docker compose stop app`.

**Saved exercises stay with their profile.** Docker uses a named volume. Native mode uses `.local/demo.db`. Stopping preserves both histories. After switching profiles, refresh the tab and open a fresh scenario if the previous incident is unavailable.

## Try two decisions in 90 seconds

1. **S01 · Jayadev Vihar flyover.** Open **Compare** to inspect the recovery route if the unit takes the wrong approach. Return to **Decision** and answer **Yes** to the flyover question. The deck probability rises from 44% to about 92%, and the recommended approach changes from Lower road to Flyover deck.
2. **Approve and replay.** Approve the simulated approach and advance to arrival. Open **Replay** and select events before and after the answer to compare the probabilities, route and approval.
3. **S21 · Two stops on one path.** Return to **Scenarios → Guided demo** and select **S21**. Open **Engine** to see why identifying the stop would save no travel time. Approve the first stop and advance. If the unit needs to continue, review and approve the recovery.

The [instructor walkthrough](docs/DEMO.md) also covers the median opening in S02, a blocked ambulance in S06, the cost calculation in S22, approved shared movement in S45 and stale telemetry in S50.

## Explore 50 road layouts

Use **Scenarios** to search by ID or filter by district, environment, difficulty, ambiguity, language, source or fleet. Each card previews the open roads around the reported GPS position, marked with a green dot.

| S08 · Riverside crossing | S15 · Hospital campus |
| --- | --- |
| ![Bridge and bank road on the riverside map](docs/screenshots/S08.jpg) | ![Separate vehicle approaches to the pharmacy and emergency gates](docs/screenshots/S15.jpg) |
| Follow the bridge and bank road to see where they connect. | Compare the entrances and the detour around the internal barrier. |

The current survey has **50 distinct road networks and opening routes across 19 synthetic settings**. The original survey had 36 networks and 27 opening routes. The [geometry check](docs/ROADS.md) compares points relative to GPS at metre resolution. Rotations count as different shapes, and some exercises share junction designs.

- **Read the map.** Mint marks the shared approach, a solid line shows the recommendation, and dashed lines show alternatives. The diamond marks a decision point or checkpoint. The usable verification window can end before the unit reaches the fork.
- **Switch views.** Select **Leaflet** to try MapLibre on a WebGL2 browser. Leaflet is the default and fallback. **Inspect real OSM crossing** opens a separate read-only [OpenStreetMap corridor](docs/ROADS.md) with synthetic units.
- **Replay an older incident.** Replay uses its saved road network. Start a fresh exercise or use **Reset** in the simulation strip to use the revised layout.
- **Try another caller.** Use **Scripted** or **Alternate**, or answer manually. English, Hindi, Kannada and Odia prompts are drafts pending professional review.
- **Compare policies.** Open **Performance** to inspect arrival times, errors and unresolved cases. The ambiguity heatmap shows uncertainty in simulated trials. It cannot estimate crash frequency.

## Recorded results

The [26 December 2026 test report](docs/TEST_REPORT.md) covers code revision `c9c37d4` on Windows with Chrome 159 driven by Playwright. The [release report](docs/release.json) records matching source fingerprints for native and local integration checks. Hosted CI and live cloud providers remain unverified.

| Check | Recorded result |
| --- | --- |
| [Regression and storage](docs/TEST_REPORT.md) | 125 Python tests, 4 frontend tests and 17 SQLite/PostGIS profile checks. The storage suites overlap. |
| [Scenario acceptance](docs/SCENARIOS.json) | 50 cases with two distinct traces each, all 100 exercised in [Chrome](docs/browser.json) |
| [Served demo](docs/served.json) | 50 library cards and 7 guided shortcuts opened distinct incidents. S21 completed and survived reload. |
| [Warm answer latency](docs/LOAD.md) | At 1, 10, 25 and 50 operators, p95 was 11, 272, 631 and 1,300 ms respectively. The 500 ms target was met at 10 and exceeded at 25 and 50. |
| [Soak and recovery](docs/load.json) | 1,924 acknowledgements over 74 seconds, zero lost acknowledgements and zero duplicate claims |

The [paired experiments](docs/EVALUATION.md) compared eight policies. Against the shortest legal network-access baseline, OneQuestion reduced mean time on matched arrivals but left more incidents unresolved in both studies.

| Synthetic study | Matched arrivals | Mean time saved | Wrong commitments, OneQuestion vs baseline | Additional unresolved incidents |
| --- | ---: | ---: | ---: | ---: |
| [Named scenarios](experiments/reports/stress.md) | 4,261 / 5,000 | 14.78 s | 22.51% vs 27.55% | 19 |
| [Development holdout](experiments/reports/heldout.md) | 3,501 / 4,000 | 31.41 s | 26.47% vs 34.96% | 18 |

The holdout was reused during development. These results depend on synthetic roads, caller behaviour and recovery assumptions. They do not establish operational safety or clinical benefit.

## Develop and verify

The React and TypeScript client in [frontend/src](frontend/src) renders the maps, decisions and replay. The [FastAPI backend](backend/app) owns routing, probabilities, approvals and the event journal. Native setup uses [requirements.txt](requirements.txt) and [frontend/package-lock.json](frontend/package-lock.json). [requirements.in](requirements.in) lists direct Python dependencies.

Use the native prerequisites above and install Chrome. The standard check builds the app, runs Python and component tests, checks the generated API client, plays both branches of every case and runs accessibility and recovery checks.

```sh
python run.py verify
```

For the complete local run, use the following command on unchanged source. It includes standard verification, a clean Docker build, PostGIS, Valhalla, the OSM import, experiments, load tests and offline Whisper and Qwen checks.

```sh
python run.py full
```

Full verification also needs Docker, the [local model prerequisites](docs/INTEGRATIONS.md) and available loopback ports `8021`, `8022`, `8028`, `55437`, `58002` and `58003`. First-time preparation downloads model files. No paid credentials are required. Generated screenshots, test output and detailed traces go to `artifacts/`. The repository includes the smaller reports in [docs](docs).

<details>
<summary>Development commands and Chromium setup</summary>

| Command | Purpose |
| --- | --- |
| `python run.py setup` | Prepare native dependencies and build without starting the server |
| `python run.py dev` | Start Vite on `127.0.0.1:5173` with the API already running on port 8017 |
| `python run.py cases` | Validate all scenarios and regenerate deterministic traces in `artifacts/traces/` |
| `python run.py browser` | Run scenario, browser, accessibility and fault checks in an isolated profile |
| `python run.py evaluate` | Regenerate the smoke, stress and development holdout reports |
| `python run.py load` | Run bounded concurrency, soak and restart checks on disposable storage |
| `python run.py roads` | Validate the supplied OSM extract |
| `python run.py migrate` | Apply migrations to the configured database |
| `python run.py scale` | After stopping the demo, run against local PostGIS on port 55437. Stop with Ctrl+C. |
| `python run.py profiles` | Repeat integration and measurement stages after native verification on the same source |
| `python run.py release` | Recalculate the release report from available evidence |
| `python run.py reset` | With the server stopped, archive the default native database under `.local/`. The Docker volume is unchanged. |

To run the browser tests with Playwright Chromium instead of installed Chrome, run `python run.py setup` first. Then use the commands for your shell.

**PowerShell**

```powershell
.\.venv\Scripts\python.exe -m playwright install chromium
$env:OQ_BROWSER = "chromium"
python run.py verify
```

**POSIX**

```sh
.venv/bin/python -m playwright install chromium
OQ_BROWSER=chromium python run.py verify
```

</details>

## Troubleshooting

| Symptom | What to do |
| --- | --- |
| S01 is visible but another case says “Failed to fetch” | Check [readiness](http://127.0.0.1:8017/ready). A tab can retain the last view after a foreground server exits. Restart the same profile and choose **Retry** on the pending scenario. Refresh once if the page still shows the old interface. |
| Docker cannot connect to its engine | Start Docker Desktop in Linux container mode or use the native launcher. |
| Port 8017 is busy | Check the existing simulator before switching profiles. Only stop the project’s own launcher. |
| A saved incident returns 403 after a profile change | Open a fresh tab and start a new exercise. Each browser session has its own incident queue. |
| A unit is unavailable or approval is disabled | Check the queue for a competing assignment. Finish or reset that exercise. For stale telemetry, reconnect and resynchronise before approval. |
| No candidate is reachable | Inspect **Incident** for a supported update such as widening the search in S41. Request manual coordination if no feasible action remains. |

## Project references

- [Build status](docs/BUILD_STATUS.md) · [Requirements and all 50 cases](docs/REQUIREMENTS.md) · [Technology coverage](docs/TECH_COVERAGE.md)
- [Architecture, calculations and WebSockets](docs/ENGINEERING.md) · [OpenAPI](docs/openapi.json) · [Integration profiles](docs/INTEGRATIONS.md)
- [Map sources and licences](docs/ROADS.md) · [Dependency inventory](docs/DEPENDENCIES.md) · [Accessibility and fault results](docs/experience.json)
- [Master specification](OneQuestion-Codex-50-Scenarios.md) · [Project instructions](AGENTS.md)
