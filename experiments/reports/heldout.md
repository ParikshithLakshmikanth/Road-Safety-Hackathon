# Synthetic heldout experiment

4,000 paired incidents across 40 synthetic layouts.
Arrival excludes unresolved trials. Differences use common arrivals with the network benchmark.
Intervals resample layouts. The last two columns show sensitivity to excluding all incomplete sets
and capping elapsed time at 900 s with every unresolved case assigned the cap.
These experiments assess synthetic routing behaviour. They do not establish real-world outcomes.

| Policy | Arrived | Mean s | P90 s | Wrong % | Questions | Paired Δ s | 95% interval | Complete Δ | Capped Δ |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | --- | ---: | ---: |
| nearest | 3519 | 466.97 | 694.70 | 34.96 | 0.00 | 140.25 | 120.68 to 162.28 | 140.64 | 123.09 |
| network | 3519 | 326.72 | 580.59 | 34.96 | 0.00 | 0.00 | 0.00 to 0.00 | 0.00 | 0.00 |
| posterior | 3519 | 326.72 | 580.59 | 34.96 | 0.00 | 0.00 | 0.00 to 0.00 | 0.00 | 0.00 |
| onequestion | 3501 | 294.93 | 529.77 | 26.47 | 0.54 | -31.41 | -37.33 to -25.47 | -31.18 | -24.73 |
| fastest | 3519 | 347.78 | 591.58 | 43.13 | 0.00 | 21.06 | 13.79 to 27.52 | 21.87 | 18.53 |
| no_question | 3519 | 318.48 | 544.94 | 35.23 | 0.00 | -8.24 | -12.89 to -3.84 | -7.64 | -6.97 |
| stationary | 3501 | 297.36 | 534.22 | 26.47 | 0.54 | -28.97 | -34.84 to -23.16 | -28.74 | -22.60 |
| information | 3482 | 302.16 | 549.51 | 26.47 | 0.95 | -23.76 | -29.86 to -17.70 | -23.66 | -15.63 |

## Unresolved trials by policy

- nearest — empty shortlist (152), manual coordination (25), network loss (87), stale telemetry (103), truth outside shortlist (114)
- network — empty shortlist (152), manual coordination (25), network loss (87), stale telemetry (103), truth outside shortlist (114)
- posterior — empty shortlist (152), manual coordination (25), network loss (87), stale telemetry (103), truth outside shortlist (114)
- onequestion — conflict (18), empty shortlist (152), manual coordination (25), network loss (87), stale telemetry (103), truth outside shortlist (114)
- fastest — empty shortlist (152), manual coordination (25), network loss (87), stale telemetry (103), truth outside shortlist (114)
- no_question — empty shortlist (152), manual coordination (25), network loss (87), stale telemetry (103), truth outside shortlist (114)
- stationary — conflict (18), empty shortlist (152), manual coordination (25), network loss (87), stale telemetry (103), truth outside shortlist (114)
- information — conflict (37), empty shortlist (152), manual coordination (25), network loss (87), stale telemetry (103), truth outside shortlist (114)

See [methods](../../docs/EVALUATION.md) and the matching JSON and CSV for all denominators, subgroup failures, review delays and uncertainty bins.
