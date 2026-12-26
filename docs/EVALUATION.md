# Synthetic policy evaluation

These are simulation results on invented roads. They cannot establish real crash rates, dispatch safety or clinical benefit.

## Reproduction

Run `python -m experiments.run all` from the repository root in the activated project environment. The CLI also accepts `smoke`, `stress` and `heldout` separately. It performs finite work in one process outside the API and can be stopped with Ctrl+C. Each study writes compact CSV, JSON, Markdown and compressed heatmap observations to [experiments/reports](../experiments/reports). Full trial CSV files, including private simulated truth and question histories, stay under `artifacts/experiments`. The browser receives only summary data and seven-field observation rows. Run `python -m pytest tests/test_analytics.py` to check policy rules, timing, disjoint layouts, frozen study counts, grid aggregation and the governance contract.

The [protocol](../experiments/protocol.json) fixes the layouts, independent stream seeds, ranges, approval model, budgets and filters. Its SHA-256 over sorted compact JSON is `d3ff01a95f95965cc7f41c23d4e2afa3cff591e6ee70064c5e62fd77eb74a708`. It was set before policy measurement. Graph digests are embedded in each report. Layout seeds define the held-out road geometry in [corridors.py](../experiments/corridors.py). The evaluation was rerun after the shared road importer added landmark distances. The earlier held-out output had been seen, so this is a development holdout with fixed inputs. There was no policy tuning to those results.

| Suite | Paired incidents | Scope |
| --- | ---: | --- |
| [Smoke](../experiments/reports/smoke.md) | 21 | First three stress variants of seven showcase layouts |
| [Stress](../experiments/reports/stress.md) | 5,000 | 100 perturbations of each named layout with seed 417 |
| [Held out](../experiments/reports/heldout.md) | 4,000 | 40 new directed nested bypass networks, 100 perturbations per network, seed 59417 |

Each row in the study count produces eight paired policy rows. The named stress trials perturb base graphs independently of the deterministic acceptance scripts. They do not replay every scripted restriction or caller event. The S49 race and S50 restart are assessed separately in [load recovery](load.json). Synthetic layouts share primitives within each family. None were sampled independently from a real road population.

## Experimental unit

[paired.py](../experiments/paired.py) draws a uniformly selected directed scene edge and an observed position from independent Gaussian offsets around its midpoint. The GPS standard deviations are 8, 20, 40, 60 and 90 m. Radius is 1.4, 2 or 3 standard deviations. The ground truth is the edge. Arrival uses the projection onto that edge, so timing excludes longitudinal error and any last-mile movement beyond the road. Each perturbed case goes through the same projected candidate search, legal access matrix, recovery options, question likelihoods and planner used in the app.

Separate deterministic streams keyed by trial and purpose vary traffic speed, caller reliability, dropped calls, missing levels, sign visibility, vehicle availability, stale telemetry and network outages. Question responses sample the planner's per-site likelihood vector using a stream keyed by trial and question ID. A dropped call or a true edge outside the candidate list produces an unavailable response. Missingness is not an observation identifying a specific site. Caller and travel models are assumptions without empirical calibration.

### Primary policies

| Rule | Destination | Unit |
| --- | --- | --- |
| Nearest | Smallest GPS-to-edge distance | Smallest straight-line GPS-to-unit distance, with failure counted if unreachable |
| Network | Same GPS-derived edge | Fastest legal route to that fixed edge |
| Posterior | Largest initial posterior | Fastest legal route to that edge |
| OneQuestion | Minimum expected total arrival after positive-value questions | Minimise across eligible unit–approach actions with simulated authorisation |

The separate ablations choose the fastest direct pair regardless of location evidence, minimise expected cost without questions, ask while stationary, or ask by maximal positive information gain while stationary. Information gain is in bits. All cost-aware question decisions replan after each answer, at most twice. Caller departure, lost contact and inability to see end questioning. The experiment allows a simulated reviewer to proceed from existing evidence. Explicit conflicts escalate without an arrival. Static stale, offline and incomplete-action cases block all policies. These authorisation assumptions belong to the evaluation and grant no UI permissions.

### Timing and reporting

A final approved approach costs 4 s for every method. A commitment below 0.90 posterior or with only one candidate incurs a simulated 30 s review, varied from 0 to 120 s in the sensitivity analysis. Review does not reveal truth. All action times include travel to discovery and the better legal continuation or reassignment from that moment. The paired benchmark assumes immediate approval at recovery with unchanged availability across methods. In interactive exercises the clock can accrue additional wait before that approval, and another incident can take a backup. There is no extra penalty for an incorrect approach.

OneQuestion can separately approve the shared prefix for 4 s if the first response fits the usable window, a permitted hold exists and every immediate answer would retain the chosen unit. The unit stays locked. Travel during that first response covers its duration exactly once. The common prefix shifts all remaining costs for the locked unit by the same amount. A second question is stationary. Under this conservative rule a 10 s answer saves 6 s against stationary questioning when the terminal action is unchanged.

- Arrival averages, P90, signed extra metres and regrets are conditional on finite arrivals. The oracle knows the edge, incurs the same final approval, and takes the fastest eligible direct path. Expected regret weights per-site travel differences by terminal belief, plus uncovered time. Realised regret uses the simulated true edge.
- Wrong approach and first-road accuracy use all committed rows, including misses. Confirmation requires an informative answer and at least 0.90 posterior for a site. Confirmation accuracy and time use confirmed rows only. Selecting a road alone never counts as confirmation.
- Questions, shared eligibility, authorised movement, escalation and unresolved shares use every trial. Only the questioning policies evaluate eligibility. All unresolved rows escalate in this study. Miss counts include empty lists and may overlap other failures. The exclusive failure ledger gives each unresolved case one first applicable reason.
- Paired differences subtract network arrival on matched finite trials. Percentile intervals use 1,000 cluster bootstrap draws over contributing layout IDs, preserving all matched incidents within a sampled layout. Additional columns use complete eight-policy sets and a sensitivity rule capping all arrivals at 900 s and assigning that cap to unresolved rows. This rule is illustrative and used only for that column.
- [run.py](../experiments/run.py) also compares the expected two-question cost of greedy replanning with exhaustive depth-two evaluation in the stationary Bayesian model. They tied within numerical tolerance on the 13 eligible smoke decisions. This gives no general optimality guarantee.

## Findings and failure cases

On held-out roads, OneQuestion recorded 3,501 arrivals and network access recorded 3,519. The paired arrival change was −31.41 s, with a layout bootstrap interval of −37.33 to −25.47 s. The capped analysis narrowed the change to −24.73 s. There were 18 additional unresolved conflicts. Network and posterior policies tied because equal road weights made the nearest edge most probable. Among 254 OneQuestion confirmations, 93.3% matched truth. At GPS σ of 90 m, 40.6% of its commitments were incorrect. Among all 4,000 trials the shortlist missed 270 true edges, including 152 empty lists.

On the revised 50-layout stress bank, OneQuestion arrived in 4,261 of 5,000 trials. Network access arrived in 4,280. Across 4,261 matched arrivals from 49 layouts the paired change was −14.78 s, with a layout bootstrap interval of −18.16 to −11.63 s. Wrong commitments were 22.51% for OneQuestion and 27.55% for network access. OneQuestion left 19 more trials unresolved. All 100 S23 offsite reports remained unresolved. The pure information policy made fewer wrong commitments at 21.28%, asked more questions and left 34 additional trials unresolved compared with OneQuestion. These findings depend strongly on synthetic recovery lengths, caller likelihoods and manual-review assumptions.

## Geographic view and historical boundary

In Performance Lab, select Ambiguity heatmap to inspect the fraction of all synthetic GPS observations with more than one candidate. Each trial contributes once, independent of policy. Empty lists remain in the denominator. Grid sizes use a local approximation around 20° N of 111,195 m per latitude degree and 104,489 m per longitude degree. Change layout, simulated hour group, cell size and minimum denominator. Select a cell or its coordinate dropdown for source trials. No public map tiles or real incident reports are used.

The historical [contract](../backend/app/analytics/history.py) is disabled by default. It accepts only reviewed, deidentified monthly grid aggregates with at least 20 reports, an explicit allowlisted governance reference, bounded counts and unexpired retention. Extra fields are rejected. Geographic reidentification risk, purpose, legal basis, geographic scope and retention must be reviewed separately before any future integration. There is no HTTP import endpoint, source of real records or path from those aggregates into the demo.

