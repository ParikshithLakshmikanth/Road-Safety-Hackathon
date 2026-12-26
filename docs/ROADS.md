# Road data, routing and scenario checks

## Reproduce from the repository root

Run these commands with the project virtual environment active. The default path reads local data only.

```sh
python -m backend.app.geospatial.osm
python -m pytest -q tests/test_roads.py tests/test_cases.py
python -m scripts.validate
python -m scripts.validate --ui
```

The last command also requires both browser traces in `docs/browser.json`. The validator regenerates `docs/SCENARIOS.json` and detailed per-branch evidence in `artifacts/traces`. It creates a disposable SQLite database. It queries the live application through an in-process FastAPI client, reduces each accepted command independently from the initial conditions, and compares every public snapshot with its historical replay. The separate browser suite is necessary to verify rendering. S49 contention and S50 restart require separate concurrency and recovery checks.

## Source and licence

`data/road_networks/jayadev.osm` contains **© [OpenStreetMap contributors](https://www.openstreetmap.org/copyright)** under the [Open Database License 1.0](https://opendatacommons.org/licenses/odbl/1-0/). Retain attribution and applicable share-alike terms when redistributing this extract or a derived database. The project includes the original XML data for offline reproduction. It includes no map tiles.

| Field | Value |
|---|---|
| Read-only source | [Overpass API](https://overpass-api.de/api/interpreter) |
| Data timestamp, UTC | 2026-12-25T19:08:06Z |
| Query bounds, south west north east | 20.291, 85.815, 20.306, 85.831 |
| SHA-256 of original bytes | `6afa754e3ada9df0fad9fb93b808b47f7a97b1de0279f6c5e8f4a2e92cd4e251` |
| Preprocessing | `oq.osm.1`, offline OSMnx unsimplified graph and separate relation audit |
| Observed graph | 2,536 nodes, 3,658 eligible directed arcs after filtering 994 access-restricted and 2 other road-class arcs |
| Restriction relations returned | 0. Missing restrictions remain possible. |

The [OpenStreetMap editing API policy](https://operations.osmfoundation.org/policies/api/) points read-only users to alternative data providers. The script uses one bounded query to Overpass and [OSMnx's XML importer](https://osmnx.readthedocs.io/en/stable/user-reference.html#osmnx.graph.graph_from_xml). The query selects roads intersecting the rectangle and their restriction relations, then includes referenced nodes and ways. Full ways can extend past the rectangle. A new snapshot may have different IDs, geometry and legal restrictions.

For an explicit refresh, run `python -m backend.app.geospatial.osm --download data/road_networks/review.osm` with an unused filename and permitted network access. The command refuses to overwrite an existing file. The 6 MiB response limit, query timeout and ID in the user agent apply. Verify the new snapshot offline with `python -m backend.app.geospatial.osm --file data/road_networks/review.osm`. Review changes before adopting it. The validation routine targets this specific corridor.

### Observed ambiguity

GeoPandas spatially joins tagged Jaydev Vihar Flyover bridge arcs with crossing non-bridge arcs in EPSG:32645. A proper interior crossing of separate endpoints occurs at **20.295234571° N, 85.824812901° E**. Projection onto both Jaydev Vihar Flyover (layer 1, way 44948784) and Bidyut Marg (layer unspecified, way 1208491993) gives 0 m offset to three decimals. Thirteen distinct way and heading pairs occur within 35 m. These are possible directed matches and can include adjacent pieces of the same road. This verifies a geometric ambiguity. It establishes neither incident frequency nor field access.

`backend.app.geospatial.osm.real_scene()` builds a read-only illustrative scene on the two selected directed arcs with synthetic units four predecessors upstream where possible. It uses the same fleet and recovery engine as the catalogue. `data/landmarks/crossing.geojson` contains two fictional recognition cues. A projected nearest join within 10 m attaches them to the arcs. Visibility is a separate declared field. The real-road overlay is a separate technical check from the 50 synthetic acceptance cases.

### Limits on imported routing

* Access is filtered conservatively by the declared road class, vehicle and access tags. Numeric maxspeed is interpreted as km/h and capped at 16 m/s for this experiment. Other or absent limits use a synthetic 10 m/s planning assumption. These speeds do not certify legal speed limits.
* The graph retains parallel edges and components. No junction is invented at a geometric crossing. Missing layers remain null. The importer keeps raw way tags and records skipped arcs. Tag completeness, signs, barriers, lanes and emergency exemptions have no independent field verification.
* The XML pass translates basic via-node `no_*` and `only_*` relations into forbidden incoming–outgoing edge pairs. Conditional, via-way, exception and ambiguous relations are reported as unsupported. Conditional and reversible links are excluded. Review the audit before interpreting results. An absent relation is insufficient evidence of legal permission.
* Candidate generation uses explicit, directed, eligible stopping arcs in each scenario. An STRtree finds projected road segments within the declared radius. A perpendicular foot splits an arc into a head and continuation carrying the original turn identity. Opposite directions remain separate. The reported WGS84 point order is latitude then longitude. GeoJSON uses longitude then latitude. Distances and speeds are metres and metres per second. Use local corridors within a single suitable UTM zone.

## Routing and cost assumptions

The NetworkX directed multigraph search state is the current node and incoming edge. Dijkstra and A* use identical transitions. A* divides the Euclidean distance to the target in the same projected metric by the largest edge speed. Any legal path has length at least this straight-line distance and cannot travel faster than the maximum speed. Triangle inequality gives a consistent lower bound per arc. Disabling edges or turns cannot shorten that lower bound. A separate Bellman–Ford line graph checks both searches under generated changes. Static snapshots use positive constant edge travel times and meet FIFO within a snapshot. S25 explicitly blocks the time-dependent routing mode.

Wrong-site discovery occurs upon reaching the intended stop. The original unit can continue along the directed network under its actual incoming turn constraints. A standby unit can start at that instant. A cell charges the initial leg and the faster feasible continuation once. Travel distance sums the legs actually chosen. An unreachable outcome has null duration and distance. On a designated turnaround arc the displayed marker is the furthest vertex along the incoming heading. The recorded distance to that vertex includes the intervening continuation from discovery. No inferred U-turn is added. A staging point for a restricted vehicle is the nearest reachable graph vertex by straight-line distance. This point has no scored arrival benefit. It does not resolve the final approach.

### S22 hand calculation

Both stops have 14 m lateral offset, so the GPS factors cancel and the prior remains 0.62 for A and 0.38 for B. Sum Euclidean lengths between successive local vertices. For example, the first trunk lengths are hypot(216,10), hypot(162,85), and hypot(162,5) m. Their sum is about 561.254 m. Entry adds 316.510 m and projection adds 120 m. At 12 m/s the first unit takes 83.147 s either way. The second starts 360.585 m behind at 1 m/s, so its direct time is 443.732 s.

After a mistake, continuing takes 140/12 + 1668.227/v + (316.510 + 120)/12 seconds. The A return speed is 4 m/s and the B return speed is 22 m/s. Continuing from A takes about 465.10 s. Starting the reserve unit takes 443.73 s. Continuing from B takes about 123.87 s. The first unit is a faster backup in both reverse assignments.

| First approach | True A, s | True B, s | Expected arrival, s |
|---|---:|---:|---:|
| MED-01 A | 83.147 | 526.878 | 251.765 |
| MED-01 B | 207.018 | 83.147 | 159.947 |
| MED-02 A | 443.732 | 526.878 | 475.327 |
| MED-02 B | 526.878 | 443.732 | 495.283 |

Each expectation is 0.62 times column A plus 0.38 times column B. MED-01 B is preferred before clarification despite B having less posterior mass. The route regression compares all four rows with a 0.02 s rounding tolerance.

## Scenario bank

The second survey in `backend/app/simulation/landscapes.py` uses local UTM coordinates for approach streets, station locations, turns, relief roads and return paths. Directed edges determine connectivity even where lines cross. Changing an edge changes the distance, travel time and downstream decisions through the existing routing engine. The two calibration examples retain their hand-checked lengths. S39 has a more distant median opening because a shorter one allowed the original vehicle to avoid the intended recovery decision.

The library outlines show open road geometry relative to the GPS origin, rounded to whole metres and flipped vertically for the SVG coordinate system. They omit incident truth and policy scores. The Leaflet and MapLibre views use a local background drawn from the graph checksum, orientation and district. The browser caches up to three backgrounds. Ground textures, vegetation, lights and buildings illustrate the setting. Only the directed graph supports routing. Markers keep their coordinates when the captions move. Read the shared leg up to the decision diamond in mint. On shared road segments MapLibre can also show the dashed alternative over the mint line. Leaflet draws the shared leg on top.

The regression in `tests/test_roads.py::test_F07_distinct_geometry` subtracts the GPS origin in UTM and rounds coordinates to whole metres. It compares sorted sets of directed polylines and the ordered points on the opening recommended route. The original 50 exercises had 36 different road sets and 27 different recommended paths. The second survey has 50 of each across 19 settings. The initial recommended trip length changed by at least one metre in 47 cases. See artifacts/maps.json for paired measurements. This test counts rotations as different shapes. Cases still share junction designs, so the count is a visual diversity check, not a claim of independent geography.

New incidents and resets select the current graph checksum. A matching original checksum retrieves that exercise's prior graph from `original_cases()`. An unknown checksum raises an error. Preserve that generator and the previous edge identity when changing the survey.

The 50 versioned files under `data/scenarios` contain private synthetic truth, observable graph and uncertainty, two timed caller branches, language codes, origin identifiers, graph checksum, held approach policy and assertions. Their road layouts are illustrative. Similar names or coordinates do not identify real incident sites. Scenario IDs are used in the fixture generator and regression oracles only. All numerical decisions use graph and observation fields. The prior is a positive scenario weight multiplied once by exp(−0.5 × squared offset / σ²), with exponent floor −80 to avoid vanishing support. Showing a missing layer explicitly avoids inferring a preferred grade. The synthetic hold flag designates the shared approach as suitable for a simulated stop before its final divergence. No stop permission follows from geometry alone.

`scripts/validate.py` records conventional nearest-unit and nearest-candidate outcomes for the pre-question state. It uses the deterministic scripts where clarification is useful. In no-question cases the alternative branch can instead exercise a documented override. Blocked or missed outcomes retain an explicit reason. The trace summaries are acceptance evidence. Treat the paired evaluation in `docs/EVALUATION.md` separately. The stress cases reuse network primitives and cannot establish field performance.

To regenerate synthetic JSON after an intentional fixture edit, run `python -m backend.app.simulation.fixtures` in a clean checkout and review the diff before testing. The package imports the fixtures during startup so Python can print a module-already-imported warning when running this generator. The checked-in JSON remains the application input.
