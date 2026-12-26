# OneQuestion build log

## New laptop installation guide · 26 December 2026

Added [INSTALL.md](../INSTALL.md) and linked it from the README. A fresh source copy inside the workspace passed Compose configuration validation, native setup, startup and shutdown with Python 3.15.3 and Node 26 on Windows. Chrome 159 confirmed readiness, 50 previews, S01 changing from Lower road to Flyover deck after Yes and S21 opening at First stop. The disposable copy started with no virtual environment, frontend build or local database. The Docker engine remained unavailable, so this check covered configuration only for Docker. The earlier container results below are unchanged.

The local transfer bundle is `artifacts/OneQuestion-Laptop.zip`. It includes the working source, locks, simulation data, reports and guides, and excludes runtime directories and saved histories. Next, repeat the [installation check](../INSTALL.md#3-check-the-installation) on the target laptop.

## README refresh · 26 December 2026

Updated the [quick start](../README.md#start-the-demo), two-case walkthrough, screenshots, profile-specific reset instructions and recorded benchmarks. Docker Desktop's Linux engine was unavailable during this documentation check. Used the native launcher on port 8017 with a disposable SQLite database and a fresh Chrome 159 profile. Checked readiness, 50 previews, 19 districts, the guided S01 to S21 switch and the S01 recommendation change after Yes. Captured the S01 command centre and the S08 and S15 maps, then stopped the temporary server.

The recorded results below still refer to the full run on c9c37d4. The application fingerprint matches the saved release report. No application inputs changed. For a persistent demo, start the Docker engine and use `python run.py start`.

## Map and route revision · 26 December 2026

The opening recommendation repeated in 23 of the original 50 cases when measured relative to GPS at metre resolution. The revised survey has 50 distinct road sets and opening paths across 19 district settings. Case S39 initially took a new median shortcut that bypassed its intended decision. Moving the crossing further along the road restored the decision. A first Chrome inspection also found overlapping markers. The revised placement passed a second 50-case mobile sweep. Code revision c9c37d4 passed python run.py full with 125 Python tests, four component tests, 100 Chrome playthroughs, 17 combined database checks and 50 clean-container launches. The native and integration source fingerprints matched. Updated the stress study, benchmarks and [test report](TEST_REPORT.md). The ten-operator target passed. The larger groups exceeded 500 ms. See [load evidence](LOAD.md). External dispatch and live providers remain disabled.

Use http://127.0.0.1:8017 and start a fresh exercise. The prior native process was stopped with the project launcher. The detached Docker demo uses its own history. Chrome verified all 57 launch controls, reload of S21, desktop and phone library filters and preview counts. Container hashes matched the clean build. See [served evidence](served.json) and artifacts/Map-atlas.html. The next validation step is independent field review of the synthetic layouts and caller assumptions before any wider use.

## Scenario availability investigation · 26 December 2026

The previous foreground server had exited and port 8017 refused connections. With a separate test server stopped after S01 opened, Chrome reproduced the reported S21 failure on POST /api/v1/incidents. See artifacts/before-scenario-outage.png. Revision 1b9af83 adds detached startup, readiness checks, explicit launch retry and recovery from a stale profile. The previous launcher and Compose histories stay separate.

Use `python run.py start` for the persistent demo and `python run.py stop` for shutdown. The foreground option `python run.py` requires an open terminal. The updated app is served at http://127.0.0.1:8017. The direct [Chrome handover check](served.json) covered 57 distinct launches, completed S21, and restored the completed record after a reload. The separate native run passed 124 Python tests, 4 frontend tests and 100 paired Chrome playthroughs. The full `python run.py full` command passed against the same source revision, including 17 dual-database checks and all 50 clean-container launches. See artifacts/switch-full.log, [measurements](LOAD.md) and [release status](release.json). The source archive and local evidence archive are under artifacts. Next, test independently reviewed corridors with new ground truth. Keep cloud and dispatch connections disabled.

## Follow-up verification · 26 December 2026

Reproduced an 84-second clock step returning a 206.36-second S01 arrival. Changed first arrival to stop for recovery authorisation and recheck competing claims. Added position-preserving speed changes and diversion expiry during movement, terminal snapshot protection and branch-specific question costs. The new fingerprint guard correctly rejected evidence from a run where the code changed mid-test. The complete `python run.py full` command passed in one run against code revision 09b457c. Both native and profile fingerprints match. The local gates include 122 native Python tests, three frontend tests, 100 Chrome branches and 15 combined storage checks. See artifacts/final-full.log and docs/release.json. The source and evidence archives are under artifacts. Next, independently review new road corridors and turn restrictions before a fresh holdout.

## Earlier baseline · 26 December 2026

Native demo and all exercised local profiles passed. Start with `python run.py` and open http://127.0.0.1:8017. Use `python run.py stop` before changing the app profile. See [test report](TEST_REPORT.md) and [release counters](release.json). The final source archive is generated from Git HEAD into artifacts/OneQuestion.zip. The terminal and installed Chrome via Playwright were used directly. No other project was read or reused.

The native gates of `python run.py full` passed, followed by a guarded resource stop during integration load. After isolating the resource-intensive stages, `python run.py profiles` completed all remaining checks. The clean Linux container, default Compose volume and native launcher each passed readiness. SQLite and PostGIS tests passed. Valhalla and NetworkX matched reachability. Whisper and local Qwen ran on synthetic inputs. The default demo was restarted after testing shutdown. The disposable scale and route containers were stopped.

The local results cover 8 feature checks, 8 innovation checks, 50 cases, 100 paired branch traces, 7 UI experiences and 4 draft language packs. All 115 native Python tests and 3 component tests passed. The 15-test storage suite includes both database profiles. Warm answer p95 met the 500 ms target at ten operators and exceeded it at 25 and 50. See LOAD.md for the original failures and repeat measurements.

External verification remains incomplete. Hosted CI has no authorised remote. Cloud provider requests require verified accounts, current price review and separate spending authorisation. Astra Pro has no verified distinct interface. Antigravity automation was unavailable. No operational, medical or clinical validation is claimed. For the most valuable next engineering step, freeze new independently audited Indian corridors with reviewed turn restrictions and evaluate the model before seeing their outcomes. Keep the current bank as regression coverage.

## Initial environment
Fresh root on Windows, Python 3.15, Node 26, Chrome installed. Docker CLI initially lacked a running engine. No Antigravity connector detected. No PDF supplied. No remote.
Initial scope and gates in the master brief. Target warm 10-operator decision p95 below 500 ms with zero lost acknowledged events and zero duplicate claims. First step is S01 answer to route replay, followed by the complete scenario and integration gates.
 
## Native implementation
S01 rendered in installed Chrome 159 via Playwright. Answer changed A (56%) to B (92%). npm run build, python -m scripts.validate, OSM import, paired evaluation, profile DB and Valhalla comparison have run. First SQLite concurrency failure preserved in load-before-lock.json. Serialized writers corrected it. Geometry and lookup quality remain simulation assumptions. Docker image built. Local Qwen ran offline. No hosted runs or paid calls.
Paired UI automation, map sizing after WebGL switch, fault tests and packaging were still pending at this milestone. The master was reread end-to-end on continuation.

## Acceptance verification
At 08:58 IST the native release command passed 115 Pytests and three component tests, plus the generated OpenAPI client comparison. Both traces of every S01 through S50 case passed the Chrome and API gates. Six anchor cases ran Leaflet and MapLibre. The full-profile repeat is in progress. Evidence is under docs and artifacts. S01 moved from Lower road to Flyover deck after Yes. Separate restart, two-tab WebSocket resync, 150% layout, slow duplicate click and four language switches passed. The test command found no A/AA rule violations via axe on the command screen. This is not an accessibility certification.

Reproduction uses python run.py, python run.py verify and python run.py full. The original full run and integration repeat logs are retained locally under artifacts/full.log and artifacts/profiles.log.
