# Requirement to evidence ledger

The [new laptop check](../INSTALL.md#3-check-the-installation) exercises F04, F06 and F07 through S01 and S21. The [build log](BUILD_STATUS.md) records the clean Windows setup and its limits.

The [master directive](../OneQuestion-Codex-50-Scenarios.md) is authoritative. Module paths are relative to backend/app unless prefixed. Test names refer to tests/test_*.py. The measured counters in [release.json](release.json) are regenerated from JUnit, Vitest, browser, profile and experiment results. Tested means the listed local acceptance proof passed. Every row is restricted to synthetic training.

ID | Capability | Code | Operator path | Test or evidence | Boundary | Status
---|---|---|---|---|---|---
F01 | Intelligent location ambiguity detection | geospatial, routing | Incident and Scenarios → OSM | roads / F01 | OSM turn data incomplete | Tested
F02 | Smart ambulance selection | fleet | Response units and Engine | roads / F02, S06 | Synthetic fleet and speeds | Tested
F03 | Dynamic route optimisation | routing/engine.py, simulation | Incident → network controls | roads / F03, api / F03_expiry, F03_update_after_approval, OQ_BUG_002, S13–25 | Position-preserving pre- and post-fork graph snapshots, scheduled traversal rejected | Tested
F04 | Intelligent question generation | decision | Decision → Ask the caller | decision / hand_loss, OQ_BUG_001, S01–04 | Fixed likelihood model; complete 1-vs-(n-1) partitions for 3+ candidates | Tested
F05 | Multilingual emergency assistance | multilingual | Caller language selector | api / manual_review_and_language, S35 | Draft scripts, road names preserved | Tested
F06 | Interactive emergency dashboard | api, frontend/src/main.tsx | Command centre | api, components, experience.json including outage recovery | Single process, no production identity | Tested
F07 | Emergency simulation engine | simulation, frontend/src/Library.tsx, persistence | Scenarios, [guided S01 and S21 walkthrough](../README.md#try-two-decisions-in-90-seconds), transport and Replay | cases, SCENARIOS.json, api / F07_idempotent_launch, experience.json, container.json | Named cases are known during development. Pending launch retry is scoped to one page | Tested
F08 | Performance analytics | analytics, experiments | Performance | analytics / F08, experiments/reports | Synthetic holdout reused after importer changes | Tested
I01 | Cost-aware location disambiguation | decision, fleet | S22 → Engine | roads / I01_hand_cost_matrix | Travel time is the only utility | Tested
I02 | Minimum-question decision engine | decision | Engine → Lookahead | decision, analytics / exact_tree, S21 | Finite tree under fixed likelihoods | Tested
I03 | Last-turn countdown | decision, simulation | Verification window | api / fixed_deadline, S46 | Illustrative speed bound and reserve | Tested
I04 | Dispatch while resolving uncertainty | simulation | Start shared path | api / fixed_deadline, decision / authorized_time_only | Designated synthetic approach holding zones | Tested
I05 | Reverse landmark questioning | routing, decision | Engine → Likelihoods | cases / S03, S31–34 | Visibility and reliability are supplied | Tested
I06 | Counterfactual wrong-turn simulation | fleet, simulation, frontend/src/playback.ts | Compare → Play comparison, Decision → Approve recovery | roads / I06, api / I06_bounded_recovery_restart, I06_competing_backup, browser.json | Full scene identification at discovery, explicit recovery approval | Tested
I07 | Uncertainty-aware caller handling | simulation, decision | Incident → Witness history | cases / S35–41 | Requires provenance identifiers | Tested
I08 | Emergency ambiguity heatmap | analytics, frontend/src/Analytics.tsx | Performance → Ambiguity heatmap | analytics / I08, experience.json | Simulated frequency only | Tested

## Named exercises

All 50 use simulation/fixtures.py, simulation/landscapes.py and the same simulation reducer. For F01 and F03, the revised survey changes actual directed road geometry, including alternative access and recovery links. F06 and F07 expose the 19 settings through a district filter, 50 road previews and interactive maps. The release check requires tests/test_roads.py::test_F07_distinct_geometry and the Chrome library inspection. See [road checks](ROADS.md) for interpretation and replay compatibility.

Open Scenarios, search for an ID, start the exercise and use its evidence and decision panels. Each row uses tests/test_cases.py::test_F07_replay_and_oracles with the matching ID, scripts/validate.py and scripts/browser.py. S49 and S50 also use tests/test_api.py, scripts/load.py and scripts/experience.py. The simulator uses shared graph primitives and invented observations. These are regression cases, not independent geographic samples.

Each row has two verified branches. [SCENARIOS.json](SCENARIOS.json) records outcomes, baseline, hashes and backend, UI, decision, counterfactual and replay status per ID. [browser.json](browser.json) records branch and renderer status. Regenerate detailed commands, actions and recommendations in artifacts/traces with `python run.py cases`. Use `python run.py browser` to require fresh Chrome evidence.

ID | Setup | Required behavior | Private inputs
---|---|---|---
S01 | Jayadev Vihar flyover and lower road share a GPS fix. | A reliable answer about the deck changes the preferred approach. Show the probability and recovery-cost changes. | [fixture](../data/scenarios/S01.json)
S02 | Divided highway with a distant median opening. | The opposite carriageway requires a legal turnaround. Show its distance, recovery path and extra time. | [fixture](../data/scenarios/S02.json)
S03 | Main highway beside a one-way service road. | An answer identifying local shops on the service lane selects a reachable exit before the split. | [fixture](../data/scenarios/S03.json)
S04 | Rural village with an incomplete address and uncertain road levels. | A visible railway crossing separates candidates through a reviewed or clearly marked draft recognition prompt. | [fixture](../data/scenarios/S04.json)
S05 | Unsure caller followed by conflicting directional reports. | Uninformative evidence preserves uncertainty. Log the conflict, suppress repeated wording and escalate when appropriate. | [fixture](../data/scenarios/S05.json)
S06 | The closest ambulance is trapped behind a barrier. | Rank a farther unit ahead by legal travel time. Show when backup reassignment after an error beats continuing. | [fixture](../data/scenarios/S06.json)
S07 | Three-level interchange with an elevated deck, surface and tunnel. | Maintain all three hypotheses independently and show which question is worthwhile after the first answer. | [fixture](../data/scenarios/S07.json)
S08 | Bridge and riverside access road with missing layer tags. | Preserve unknown level and use explicit connectivity. No shortcut through an apparent map crossing. | [fixture](../data/scenarios/S08.json)
S09 | Tunnel crash with GPS last observed at a portal. | Account for observation age and distinguish portal reports from evidence of an interior scene. | [fixture](../data/scenarios/S09.json)
S10 | Two parallel flyover ramps enter different corridors. | Match direction and legal entry. Compare the cost of committing to each ramp. | [fixture](../data/scenarios/S10.json)
S11 | Cloverleaf junction with a looping slip road. | A route that appears to turn directly across the interchange must follow the legal loop instead. | [fixture](../data/scenarios/S11.json)
S12 | Busy roundabout with multiple similar exits. | Compare clockwise permitted approaches and reject a prohibited reverse traversal. | [fixture](../data/scenarios/S12.json)
S13 | Underpass below a railway line beside a gated level crossing. | A simulated gate closure changes arrival times without creating a path across the tracks. | [fixture](../data/scenarios/S13.json)
S14 | Narrow urban lane accessible only from its far end. | Route to the legal entry point and explain why a physically adjacent link is unusable. | [fixture](../data/scenarios/S14.json)
S15 | Hospital campus with two entrances and an internal barrier. | Route to the correct vehicle-accessible gate and disclose any remaining distance beyond vehicle access. | [fixture](../data/scenarios/S15.json)
S16 | Expressway and collector road divide before a distant toll plaza. | Ask before the last usable exit and recompute recovery after a missed exit. | [fixture](../data/scenarios/S16.json)
S17 | Accident beside a toll booth on an entry slip. | Distinguish the booth approach from through traffic and respect directed connectors. | [fixture](../data/scenarios/S17.json)
S18 | A mapped median opening is temporarily blocked. | Invalidate prior routes and use the next legal opening. Older cached paths must not reappear. | [fixture](../data/scenarios/S18.json)
S19 | Construction diverts traffic onto the opposite carriageway. | Apply a time-limited, versioned synthetic diversion and restore the base graph on expiry. | [fixture](../data/scenarios/S19.json)
S20 | Accident reported near a highway kilometre marker visible from both sides. | Reject a nondiscriminating marker question and compare a direction question against asking nothing. | [fixture](../data/scenarios/S20.json)
S21 | Two possible stops lie one after another on the same optimal path. | Demonstrate that a location question can convey information while saving no time. Prefer no question. | [fixture](../data/scenarios/S21.json)
S22 | A lower-probability candidate carries a long recovery penalty. | Show an independently checked cost matrix where the lowest expected-time action differs from the most probable road. | [fixture](../data/scenarios/S22.json)
S23 | Passenger reports a crash on a different road after driving past. | Model the reporter’s displacement and keep the scene separate from the phone location. | [fixture](../data/scenarios/S23.json)
S24 | Congestion reverses the ranking of the two fastest units. | Update the recommendation and ETA ranges after a speed change, preserving any existing approval boundary. | [fixture](../data/scenarios/S24.json)
S25 | A one-way restriction changes at a scheduled time. | Evaluate the applicable restriction at traversal time, or explicitly block unsupported time-dependent routing. | [fixture](../data/scenarios/S25.json)
S26 | Two villages share the same name in different blocks. | Preserve distinct locality IDs and use an identifiable local feature to separate them. | [fixture](../data/scenarios/S26.json)
S27 | Two similar bridges serve neighbouring rural settlements. | Distinguish the approach by the reachable bank and a recognisable junction. | [fixture](../data/scenarios/S27.json)
S28 | Flooding isolates a village access road. | Remove the affected link. If every road is cut, display unreachable and request manual coordination. | [fixture](../data/scenarios/S28.json)
S29 | An unpaved final approach excludes one vehicle type. | Apply declared vehicle constraints, show the closest accessible approach and disclose unresolved last-mile access. | [fixture](../data/scenarios/S29.json)
S30 | A rural report gives only a bus stop and a district name. | Search multiple matching stops and retain locality uncertainty until supporting evidence arrives. | [fixture](../data/scenarios/S30.json)
S31 | A petrol station is nearby but hidden by a sound barrier. | Suppress a visibility-dependent prompt unless independent visibility evidence supports it. | [fixture](../data/scenarios/S31.json)
S32 | Nighttime rural report near an unlit school. | Lower recognition reliability and demonstrate a change in question ranking or a justified abstention. | [fixture](../data/scenarios/S32.json)
S33 | A landmark has closed or been renamed. | Surface data freshness, suppress stale recognition evidence and use a better-supported alternative. | [fixture](../data/scenarios/S33.json)
S34 | A roadside market and a bus depot share the same landmark name. | Avoid asking about the shared name alone. Compare an entrance or direction question. | [fixture](../data/scenarios/S34.json)
S35 | A multilingual caller switches between Odia and Hindi mid-call. | Preserve question IDs, answer history and posterior when changing language. Include English and Kannada replay variants. | [fixture](../data/scenarios/S35.json)
S36 | A Kannada-speaking witness cannot see the victim from their position. | Record Cannot see without converting it into No. Offer a nonvisual question only if worthwhile. | [fixture](../data/scenarios/S36.json)
S37 | A caller leaves the scene and can no longer answer. | Stop scene-dependent prompts, retain the last defensible belief and escalate unresolved ambiguity. | [fixture](../data/scenarios/S37.json)
S38 | A call drops before a response arrives. | Apply a response timeout once, preserve probabilities and prevent a late duplicate from being counted twice. | [fixture](../data/scenarios/S38.json)
S39 | Two independent callers report opposite directions. | Track source-specific reliability and evidence provenance. Flag an unresolved conflict without forcing certainty. | [fixture](../data/scenarios/S39.json)
S40 | Several reports forward the same original witness statement. | Detect the common source, avoid multiplying the same evidence and show the difference from independent reports. | [fixture](../data/scenarios/S40.json)
S41 | The actual accident lies outside the initial uncertainty radius. | Retain outside-shortlist risk, widen the search on observable evidence or abstain, and count the original miss. | [fixture](../data/scenarios/S41.json)
S42 | Wide GPS uncertainty produces several nearly equivalent approaches. | Quantify uncertainty and compare information gain with time saved. Explain the selected question or abstention. | [fixture](../data/scenarios/S42.json)
S43 | The shortest routes diverge immediately at the ambulance’s position. | Return a zero useful shared window and disable shared movement. Require an explicit choice. | [fixture](../data/scenarios/S43.json)
S44 | Candidate routes share a road again only after separate initial turns. | Reject the later overlap as a common start. Show the actual first divergence. | [fixture](../data/scenarios/S44.json)
S45 | A long common approach permits movement while the caller answers. | Require approval, move the unit along the ordered prefix and compare time with a stationary questioning policy. | [fixture](../data/scenarios/S45.json)
S46 | A response arrives after the usable decision window closes. | Hold only at the designated simulated point or decline movement. Replan from the actual position with no automatic branch. | [fixture](../data/scenarios/S46.json)
S47 | A shared segment ends without a permitted holding point. | Decline an unsafe movement recommendation even though a geometric overlap exists. | [fixture](../data/scenarios/S47.json)
S48 | The chosen ambulance becomes unavailable while the incident is unresolved. | Invalidate its pending approval, rank the remaining units and handle a second run with no available unit. | [fixture](../data/scenarios/S48.json)
S49 | Two simultaneous incidents compete for the same ambulance. | Simulate two dispatchers, commit at most one assignment and calculate an alternative for the other incident. | [fixture](../data/scenarios/S49.json)
S50 | Network loss, stale position updates and a server restart near a fork. | Freeze unsafe changes, restore acknowledged events, reject stale approvals, resynchronise both clients and verify replay parity. | [fixture](../data/scenarios/S50.json)

## Cross-cutting controls

The engineering rules and resume procedure are in AGENTS.md and BUILD_STATUS.md. See [technology verification](TECH_COVERAGE.md), [runtime and state machine](ENGINEERING.md), [load test](LOAD.md), [data provenance](ROADS.md), [external boundaries](INTEGRATIONS.md) and [experimental protocol](EVALUATION.md). The GitHub workflow is prepared only. External account access, chargeable calls, production authentication, field use and native IDE operation have no passing claim.
