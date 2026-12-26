# Synthetic stress experiment

5,000 paired incidents across 50 synthetic layouts.
Arrival excludes unresolved trials. Differences use common arrivals with the network benchmark.
Intervals resample layouts. The last two columns show sensitivity to excluding all incomplete sets
and capping elapsed time at 900 s with every unresolved case assigned the cap.
These experiments assess synthetic routing behaviour. They do not establish real-world outcomes.

| Policy | Arrived | Mean s | P90 s | Wrong % | Questions | Paired Δ s | 95% interval | Complete Δ | Capped Δ |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | --- | ---: | ---: |
| nearest | 4272 | 237.80 | 396.93 | 27.32 | 0.00 | 38.20 | 26.24 to 53.71 | 38.38 | 33.48 |
| network | 4278 | 199.60 | 345.23 | 27.31 | 0.00 | 0.00 | 0.00 to 0.00 | 0.00 | 0.00 |
| posterior | 4278 | 201.24 | 347.37 | 27.58 | 0.00 | 1.64 | -0.18 to 4.97 | 1.63 | 1.34 |
| onequestion | 4258 | 186.22 | 326.99 | 21.84 | 0.34 | -13.29 | -16.81 to -9.98 | -13.41 | -8.59 |
| fastest | 4278 | 209.07 | 361.15 | 34.61 | 0.00 | 9.46 | 5.20 to 13.30 | 9.14 | 8.04 |
| no_question | 4278 | 196.55 | 340.33 | 27.99 | 0.00 | -3.05 | -5.71 to -0.68 | -3.27 | -2.61 |
| stationary | 4258 | 188.20 | 329.28 | 21.84 | 0.34 | -11.31 | -14.73 to -8.17 | -11.43 | -6.91 |
| information | 4225 | 190.42 | 334.11 | 20.88 | 0.75 | -8.99 | -12.19 to -5.78 | -9.06 | -0.33 |

## Unresolved trials by policy

- nearest — empty shortlist (245), manual coordination (170), network loss (95), stale telemetry (107), truth outside shortlist (105), unreachable commitment (6)
- network — empty shortlist (245), manual coordination (170), network loss (95), stale telemetry (107), truth outside shortlist (105)
- posterior — empty shortlist (245), manual coordination (170), network loss (95), stale telemetry (107), truth outside shortlist (105)
- onequestion — conflict (20), empty shortlist (245), manual coordination (170), network loss (95), stale telemetry (107), truth outside shortlist (105)
- fastest — empty shortlist (245), manual coordination (170), network loss (95), stale telemetry (107), truth outside shortlist (105)
- no_question — empty shortlist (245), manual coordination (170), network loss (95), stale telemetry (107), truth outside shortlist (105)
- stationary — conflict (20), empty shortlist (245), manual coordination (170), network loss (95), stale telemetry (107), truth outside shortlist (105)
- information — conflict (53), empty shortlist (245), manual coordination (170), network loss (95), stale telemetry (107), truth outside shortlist (105)

See [methods](../../docs/EVALUATION.md) and the matching JSON and CSV for all denominators, subgroup failures, review delays and uncertainty bins.
