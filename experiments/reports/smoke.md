# Synthetic smoke experiment

21 paired incidents across 7 synthetic layouts.
Arrival excludes unresolved trials. Differences use common arrivals with the network benchmark.
Intervals resample layouts. The last two columns show sensitivity to excluding all incomplete sets
and capping elapsed time at 900 s with every unresolved case assigned the cap.
These experiments assess synthetic routing behaviour. They do not establish real-world outcomes.

| Policy | Arrived | Mean s | P90 s | Wrong % | Questions | Paired Δ s | 95% interval | Complete Δ | Capped Δ |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | --- | ---: | ---: |
| nearest | 20 | 304.98 | 557.30 | 30.00 | 0.00 | 72.13 | 17.29 to 139.53 | 72.13 | 68.69 |
| network | 20 | 232.85 | 483.52 | 30.00 | 0.00 | 0.00 | 0.00 to 0.00 | 0.00 | 0.00 |
| posterior | 20 | 240.34 | 483.52 | 35.00 | 0.00 | 7.50 | 0.00 to 22.49 | 7.50 | 7.14 |
| onequestion | 20 | 199.27 | 324.94 | 20.00 | 0.33 | -33.58 | -74.52 to -1.60 | -33.58 | -31.98 |
| fastest | 20 | 221.47 | 380.11 | 30.00 | 0.00 | -11.38 | -23.27 to -1.76 | -11.38 | -10.84 |
| no_question | 20 | 213.35 | 343.57 | 30.00 | 0.00 | -19.50 | -67.36 to 15.78 | -19.50 | -18.57 |
| stationary | 20 | 201.17 | 325.44 | 20.00 | 0.33 | -31.68 | -73.12 to 0.10 | -31.68 | -30.17 |
| information | 20 | 203.57 | 336.24 | 20.00 | 0.90 | -29.28 | -74.27 to 5.90 | -29.28 | -27.89 |

## Unresolved trials by policy

- nearest — empty shortlist (1)
- network — empty shortlist (1)
- posterior — empty shortlist (1)
- onequestion — empty shortlist (1)
- fastest — empty shortlist (1)
- no_question — empty shortlist (1)
- stationary — empty shortlist (1)
- information — empty shortlist (1)

See [methods](../../docs/EVALUATION.md) and the matching JSON and CSV for all denominators, subgroup failures, review delays and uncertainty bins.
