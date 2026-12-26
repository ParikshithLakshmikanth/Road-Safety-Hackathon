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

**Review → moving → hold → committed → complete** describes a correct first approach. Review can also commit directly. A wrong approach inserts **discovered → committed** before completion. No route, conflicting evidence, a departed caller or an offsite report can require manual review or escalation. Stale telemetry freezes progress. Before commitment a withdrawal cancels the selected unit’s approval. An override requires a feasible action and a reason. Closed snapshots preserve their recorded fleet state even after another incident takes the unit. Reset refreshes the fleet and keeps the journal revision increasing.

## Calculations

Coordinates cross the API as latitude then longitude in WGS84. MapLibre reverses to longitude then latitude at the renderer boundary. Geometry uses local UTM metres. Durations use seconds. The fixtures use constant segment speeds on versioned snapshots. Scheduled traversal is explicitly rejected in S25. There is no inferred turn where two polylines merely cross. See [the routing audit](ROADS.md).

A candidate prior is proportional to its declared fixture weight times a single Gaussian cross-track factor. Normalise only over the shortlist. An offsite or missed report is a separate unresolved condition. A displayed 100% on a singleton therefore means conditional mass only. For a response vector l, the posterior is p × l divided by its sum. Zero support preserves p. Neutral responses have equal likelihood under all sites. A copied witness statement with the same source and question has no second effect. Direction and landmark questions discount recognition. A visible unique landmark is scored by a product of quality, recognition, visibility, distinctiveness and freshness divided by 1 + distance/500. A shared name or hidden or stale cue cannot independently generate a landmark question.

The matrix contains total travel seconds until arrival for each initial action and possible true site. A wrong approach is discovered at the end of the first leg. The extra time is the faster legal continuation or a different available unit travelling from its own position at discovery. The first leg is charged once. No arbitrary penalty is added. Null denotes no feasible arrival. If a row misses a positive-probability site it has infinite risk internally and null expected loss on the wire. Equal risks use the stable action order. Alternatives stay visible even if unavailable to the policy.

For each supported answer, weight the best posterior loss by the predictive probability. Subtract this expected future loss and the uncovered response duration from the best current loss. The policy selects the largest strictly positive value above the threshold and breaks ties by semantic ID. Entropy changes are in bits and never enter the time objective. The default budget is two questions. The Engine switch explores one or two decisions. Depth two is exhaustive within the finite, fixed likelihood and action model. It does not model all real dependencies between witnesses or prove globally minimal questioning.

**Independent example.** With priors 0.75 and 0.25, action rows [10,130] and [55,25] cost 40 and 47.5 seconds on average. Perfect information would cost 13.75 seconds before asking time. With 90% informative answers and 10% neutral ones, the expected saving is 0.9 × (40 − 13.75) = 23.625 seconds. At that asking cost the policy abstains. See tests/test_decision.py for the three sides of this boundary and ROADS.md for the S22 cost reversal.

## Motion and forecast bounds

Only the ordered common initial directed edges of all candidate routes for the selected unit can be approved. The nominal split time is the sum of their remaining segment times. The indicative ETA range uses 0.8 to 1.2 times nominal speed. The usable window is max(0, nominal/1.2 − 5 s). The five seconds reserve covers assumed communication and stopping margin. Neither bound is calibrated. Synthetic holds are allowed only where a fixture designates the shared approach as a stopping zone. S47 forbids this. Approved progress cannot exceed its initial limit even after many small ticks. Movement interpolates distance within an edge. Before a fork the selected unit is locked, so progressing t seconds reduces every applicable row by the same t. Subtracting only max(0, response duration − remaining approved movement) is equivalent to adding response time to the future loss after motion. The actual clock still advances by the full response duration.

At discovery the original unit stops. Only then does the simulation confirm the site, reduce the candidate set and return a discovery record with first site, location, unit, target and timestamp. The model assumes full identification at the first stop. The continuation retains the last incoming edge for turn legality. Each available backup travels from its simulated position. The operator can approve the fastest option, override in Engine or escalate. A stale availability list returns a conflict. The transaction replaces the existing claim only if the selected unit can be claimed. Idle steps cost time while both routes remain stationary. A tick consumes at most its requested duration and ends at the next decision boundary. Compare is a forecast assuming immediate approval and unchanged availability.

S01 illustrates the distinction. Approve the lower road without an answer. An 84-second step stops at about 83.147 s. A second approval can assign MED-02, whose 123.212 s leg gives a total of about 206.359 s. A four-second wait increases that total to 210.359 s. The initial unit can instead take its legal continuation. All of these are simulation times.

On a speed change the reducer matches ordered edge IDs and geometry through the travelled point. It converts the fractional edge position to the new cost coordinate and cancels further movement pending approval. The elapsed clock and actual shared seconds remain unchanged. If position cannot be preserved the command is rejected. The temporary S19 diversion must begin before departure. Its 45-second expiry interrupts a longer committed step and restores the base routes. This is a simulation pause for replanning. It grants no authorisation for shared movement at an undesignated stop.

Question cost uses the predicted mean of the uncovered duration for each answer. With seven seconds for a normal response, a 2% chance of a 16-second timeout and eight seconds of approved overlap, the mean duration is 7.18 seconds and expected uncovered time is 0.16 seconds. Taking the positive part only after averaging would lose that cost. Depth two ends the question sequence on departure, timeout or conflict and suppresses landmark prompts after a visibility failure. Manual escalation time is outside the question tree.

## API examples and recovery

The service publishes [OpenAPI](openapi.json) and exposes interactive documentation at [local Swagger](http://127.0.0.1:8017/docs). HTTP JSON contains v=1 where applicable. POST /api/v1/incidents accepts the following synthetic body.

```json
{"scenario":"S01","scope":"training-workspace-417"}
```

The response contains state and an opaque token. Keep it in the simulation tab. Send the raw token as Authorization on GET and POST /api/v1/incidents/{id}.

Creation supports an optional launch capability in the Authorization header. The browser generates a fresh 64-character hexadecimal secret per launch and keeps it in memory until the launch succeeds. The API derives a stable incident ID with a domain-separated digest. The store checks ownership and the original scenario and scope inside its write transaction. Concurrent copies and explicit retries with that capability return the current incident and emit exactly one creation event. A different scenario or scope conflicts. Never include the capability in a URL, log or screenshot. Requests without a launch capability still receive a server-issued token. A full page reload discards unacknowledged launch keys. There is no automatic replay of approvals or answers.

The page keeps a saved reference for acknowledged incidents in session storage. After a profile change, the new database may reject that reference. The library then offers a new exercise without silently starting S01. The previous profile retains its own data. Reconnection requires a successful snapshot before the client enables live controls.

Given revision zero and the original deck question, POST the following.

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
