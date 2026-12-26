# Synthetic smoke experiment

21 paired incidents across 7 synthetic layouts.
Arrival excludes unresolved trials. Differences use common arrivals with the network benchmark.
Intervals resample layouts. The last two columns show sensitivity to excluding all incomplete sets
and capping elapsed time at 900 s with every unresolved case assigned the cap.
These experiments assess synthetic routing behaviour. They do not establish real-world outcomes.

| Policy | Arrived | Mean s | P90 s | Wrong % | Questions | Paired Δ s | 95% interval | Complete Δ | Capped Δ |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | --- | ---: | ---: |
| nearest | 20 | 267.92 | 486.32 | 20.00 | 0.00 | 55.01 | 10.74 to 125.93 | 55.01 | 52.39 |
| network | 20 | 212.91 | 371.16 | 20.00 | 0.00 | 0.00 | 0.00 to 0.00 | 0.00 | 0.00 |
| posterior | 20 | 212.91 | 371.16 | 20.00 | 0.00 | 0.00 | 0.00 to 0.00 | 0.00 | 0.00 |
| onequestion | 20 | 208.51 | 371.56 | 20.00 | 0.38 | -4.40 | -10.00 to 0.30 | -4.40 | -4.19 |
| fastest | 20 | 233.85 | 379.76 | 30.00 | 0.00 | 20.94 | -12.02 to 66.85 | 20.94 | 19.94 |
| no_question | 20 | 217.89 | 371.16 | 25.00 | 0.00 | 4.98 | 0.00 to 14.95 | 4.98 | 4.75 |
| stationary | 20 | 210.91 | 372.06 | 20.00 | 0.38 | -2.00 | -7.14 to 3.10 | -2.00 | -1.90 |
| information | 20 | 212.71 | 382.86 | 20.00 | 0.76 | -0.20 | -6.62 to 7.60 | -0.20 | -0.19 |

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
