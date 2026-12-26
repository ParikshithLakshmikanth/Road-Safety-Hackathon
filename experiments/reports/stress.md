# Synthetic stress experiment

5,000 paired incidents across 50 synthetic layouts.
Arrival excludes unresolved trials. Differences use common arrivals with the network benchmark.
Intervals resample layouts. The last two columns show sensitivity to excluding all incomplete sets
and capping elapsed time at 900 s with every unresolved case assigned the cap.
These experiments assess synthetic routing behaviour. They do not establish real-world outcomes.

| Policy | Arrived | Mean s | P90 s | Wrong % | Questions | Paired Δ s | 95% interval | Complete Δ | Capped Δ |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | --- | ---: | ---: |
| nearest | 4249 | 232.72 | 381.67 | 27.58 | 0.00 | 21.90 | 10.28 to 36.52 | 21.94 | 22.97 |
| network | 4280 | 210.72 | 358.64 | 27.55 | 0.00 | 0.00 | 0.00 to 0.00 | 0.00 | 0.00 |
| posterior | 4280 | 211.56 | 359.19 | 27.62 | 0.00 | 0.85 | -0.65 to 3.26 | 0.93 | 0.72 |
| onequestion | 4261 | 195.69 | 328.01 | 22.51 | 0.31 | -14.78 | -18.16 to -11.63 | -14.82 | -10.12 |
| fastest | 4280 | 217.00 | 362.71 | 34.53 | 0.00 | 6.28 | 2.15 to 10.17 | 5.97 | 5.29 |
| no_question | 4280 | 205.40 | 348.06 | 28.28 | 0.00 | -5.32 | -8.19 to -2.82 | -5.29 | -4.49 |
| stationary | 4261 | 197.41 | 330.78 | 22.51 | 0.31 | -13.06 | -16.36 to -10.00 | -13.07 | -8.66 |
| information | 4227 | 200.47 | 333.84 | 21.28 | 0.75 | -9.94 | -12.90 to -6.99 | -10.00 | -1.29 |

## Unresolved trials by policy

- nearest — empty shortlist (249), manual coordination (167), network loss (93), stale telemetry (106), truth outside shortlist (105), unreachable commitment (31)
- network — empty shortlist (249), manual coordination (167), network loss (93), stale telemetry (106), truth outside shortlist (105)
- posterior — empty shortlist (249), manual coordination (167), network loss (93), stale telemetry (106), truth outside shortlist (105)
- onequestion — conflict (19), empty shortlist (249), manual coordination (167), network loss (93), stale telemetry (106), truth outside shortlist (105)
- fastest — empty shortlist (249), manual coordination (167), network loss (93), stale telemetry (106), truth outside shortlist (105)
- no_question — empty shortlist (249), manual coordination (167), network loss (93), stale telemetry (106), truth outside shortlist (105)
- stationary — conflict (19), empty shortlist (249), manual coordination (167), network loss (93), stale telemetry (106), truth outside shortlist (105)
- information — conflict (53), empty shortlist (249), manual coordination (167), network loss (93), stale telemetry (106), truth outside shortlist (105)

See [methods](../../docs/EVALUATION.md) and the matching JSON and CSV for all denominators, subgroup failures, review delays and uncertainty bins.
