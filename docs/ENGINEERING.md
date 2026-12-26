# Architecture and decision model

## Runtime

The modular monolith has one Python authority and one compiled React client. The browser requests a scenario ID, renders a projection and sends commands. The server loads the private fixture, selects a graph version, projects the GPS fix, computes the legal action matrix and evaluates question value. A reducer returns a proposed state. The store checks revision and assignment, persists snapshot and command in the same transaction and returns the committed revision. Each subscribed socket receives a small invalidation notice. The browser fetches a fresh snapshot when behind. Replays select earlier snapshots without changing the live revision.

| Module | Authority |
|---|---|
| backend/app/geospatial, routing, fleet | Projected geometry, directed incoming-edge search and per-unit recovery costs |
| backend/app/decision | Belief, risk minimisation, evidence partitions, short-horizon policy and ordered prefix |
| backend/app/simulation | Versioned fixtures, hidden outcome, movement, caller scripts and state transitions |
| backend/app/schemas, api | Validated models, REST boundary, WebSockets, overload and capability checks |
| backend/app/persistence | Migrations, journal, claims, backup and spatial queries |
| backend/app/analytics, experiments | Bounded aggregate reads and reproducible offline paired simulation |
| backend/app/integrations | Explicit opt-in tools and replaceable simulation inputs outside the live planner |
| frontend/src | Strict client types, command UI, inspector, map renderers, catalogue, performance and timeline |

The default backend uses one process. A synchronous worker pool runs routing and writes off the asynchronous event loop. SQLite WAL and a process writer lock are appropriate only for these local short transactions. A partial unique fleet concept is implemented by a separate active claim table keyed by scope and unit. The DB enforces exclusivity even when clients read availability simultaneously. PostGIS uses database locks, per-test schemas and GiST indexes. Multiple app workers would also require distributed socket notifications and clock coordination.

**Review → moving → hold → committed → complete** is the longest normal path. Review may commit directly. A negative, neutral or unaffordable question is skipped. No route, flagged conflict, departed caller and offsite reports can require manual review or escalation. Stale telemetry freezes progress. The operator can withdraw units before commitment. An unavailable selected unit loses its approval. Changing a network while a unit is locked is refused. Reopen an incident with a reset to run a different network. Reset never rewinds journal revisions. An override must name a feasible action and include a reason.

## Calculations

Coordinates cross the API as latitude then longitude in WGS84. MapLibre reverses to longitude then latitude at the renderer boundary. Geometry uses local UTM metres. Durations use seconds. The fixtures use constant segment speeds on versioned snapshots. Scheduled traversal is explicitly rejected in S25. There is no inferred turn where two polylines merely cross. See [the routing audit](ROADS.md).

A candidate prior is proportional to its declared fixture weight times a single Gaussian cross-track factor. Normalise only over the shortlist. An offsite or missed report is a separate unresolved condition. A displayed 100% on a singleton therefore means conditional mass only. For a response vector l, the posterior is p × l divided by its sum. Zero support preserves p. Neutral responses have equal likelihood under all sites. A copied witness statement with the same source and question has no second effect. Direction and landmark questions discount recognition. A visible unique landmark is scored by a product of quality, recognition, visibility, distinctiveness and freshness divided by 1 + distance/500. A shared name or hidden or stale cue cannot independently generate a landmark question.

The matrix contains total travel seconds until arrival for each initial action and possible true site. A wrong approach is discovered at the end of the first leg. The extra time is the faster legal continuation or a different available unit travelling from its own position at discovery. The first leg is charged once. No arbitrary penalty is added. Null denotes no feasible arrival. If a row misses a positive-probability site it has infinite risk internally and null expected loss on the wire. Equal risks use the stable action order. Alternatives stay visible even if unavailable to the policy.

For each supported answer, weight the best posterior loss by the predictive probability. Subtract this expected future loss and the uncovered response duration from the best current loss. The policy selects the largest strictly positive value above the threshold and breaks ties by semantic ID. Entropy changes are in bits and never enter the time objective. The default budget is two questions. The Engine switch explores one or two decisions. Depth two is exhaustive within the finite, fixed likelihood and action model. It does not model all real dependencies between witnesses or prove globally minimal questioning.

**Independent example.** With priors 0.75 and 0.25, action rows [10,130] and [55,25] cost 40 and 47.5 seconds on average. Perfect information would cost 13.75 seconds before asking time. With 90% informative answers and 10% neutral ones, the expected saving is 0.9 × (40 − 13.75) = 23.625 seconds. At that asking cost the policy abstains. See tests/test_decision.py for the three sides of this boundary and ROADS.md for the S22 cost reversal.

## Motion and forecast bounds

Only the ordered common initial directed edges of all candidate routes for the selected unit can be approved. The nominal split time is the sum of their remaining segment times. The indicative ETA range uses 0.8 to 1.2 times nominal speed. The usable window is max(0, nominal/1.2 − 5 s). The five seconds reserve covers assumed communication and stopping margin. Neither bound is calibrated. Synthetic holds are allowed only where a fixture designates the shared approach as a stopping zone. S47 forbids this. Approved progress cannot exceed its initial limit even after many small ticks. Movement interpolates distance within an edge. Before a fork the selected unit is locked, so progressing t seconds reduces every applicable row by the same t. Subtracting only max(0, response duration − remaining approved movement) is equivalent to adding response time to the future loss after motion. The actual clock still advances by the full response duration.

At discovery a wrong-choice simulation resolves the modelled remainder as one outcome. The Compare scrubber visualises the route and backup path separately. A modelled backup cost never creates a real or parallel dispatch. The main map can show the original unit at discovery while the outcome includes backup time. Costs use the fleet available in the snapshot. Live operational reassignment and multi-incident optimisation are outside this simulation.

## API examples and recovery

The service publishes [OpenAPI](openapi.json) and exposes interactive documentation at [local Swagger](http://127.0.0.1:8017/docs). HTTP JSON contains v=1 where applicable. POST /api/v1/incidents accepts the following synthetic body.

```json
{"scenario":"S01","scope":"training-workspace-417"}
```

The response contains state and an opaque token. Keep it in the simulation tab. Send the raw token as Authorization on GET and POST /api/v1/incidents/{id}. For example, given revision zero and the original deck question, POST the following.

```json
{"v":1,"revision":0,"key":"example-answer-417","kind":"answer","question":"deck:1","answer":"yes"}
```

Reuse exactly the same key and content only for the same operation. Changed content or stale revisions fail with HTTP 409. Unit approvals echo the displayed unavailable IDs in the value field. A read after a conflict refreshes the ranking. HTTP 403 protects capabilities and permitted origins, 413 rejects excessive input, 422 rejects invalid schema, and 503 signals overload. Responses normally include X-Correlation-ID. Safe reads retry twice with jitter. Mutations have no blind retry. A history GET adds /history, with an optional revision query to inspect a particular projection.

Open /api/v1/incidents/{id}/events as a WebSocket. Send the opaque token as the first text frame within five seconds. The server sends JSON such as the following.

```json
{"v":1,"id":"example","revision":1,"kind":"answer"}
```

Older notices are ignored. Reconnect uses capped backoff and a full snapshot. Queues retain at most eight notices per socket, with periodic sync after ten idle seconds. A disconnected tab stops emitting clock advances. Automatic clocks use per-tab identifiers and a 2.5 second process lease. Manual steps use optimistic concurrency. The 80-request admission bound, 8 KiB mutation limit, bounded graph loader, 160-entry scene cache and separate offline experiment processes keep the demo bounded under the exercised load. Event history accumulates for a session. Long-running deployments would need paged history, retention limits, stronger identity and a single distributed clock. The capability scheme and local allowlist are appropriate only to synthetic loopback tests.

GET /health, /ready and /metrics provide liveness, catalogue and storage readiness, latency, counts, cache statistics and contention. The expansion total counts route expansions represented in served projections, including reuses. Logs avoid request bodies and tokens. Ctrl+C cancels a foreground experiment. No remote job queue exists.
