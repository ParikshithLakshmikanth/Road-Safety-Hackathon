# Instructor walkthrough

All controls operate on synthetic simulations. The caller prompts in all four languages are drafts. Keep the English operator interface visible to the presenter.

| Case | Try this | What to inspect |
|---|---|---|
| S01 | Compare, then Decision → Yes → Approve → Advance to arrival | Changed approach, posterior, wrong-turn backup and replay |
| S01 | Reset, approve the initial lower road without answering and advance. Inspect both options, approve recovery and advance again | First stop, dispatcher control, separate travel times and final unit |
| S24 | Approve shared movement, step, then Incident → congestion | Updated travel time from the same position and renewed approval required |
| S02 | Compare, select the opposite carriageway as true and play the comparison | Red recovery path, legal turn distance and backup timing |
| S06 | Inspect both GPS offsets, then Engine | Why the unit farther from the point has a faster legal approach |
| S21 | Read the top question under Engine | Positive information with zero expected time saving before asking cost |
| S22 | Compare probabilities and the expected arrival rows | Why choosing B is cheaper even though A has more prior mass |
| S45 | Start shared path, answer, then step until hold | Approved progress covers response time. Only Approve crosses the fork |
| S50 | Start shared path, step once, Incident → Stale telemetry, then Resynchronise | Disabled approval, progress retained and explicit decision after recovery |

The tabs in the right panel select decision, evidence, calculations or comparison. The simulation strip controls play, step, reset and speed. The first unlabeled three-dot list exposes additional answers, including Cannot see. Scripted advances the canonical branch one response at a time. Alternate advances the alternate branch. When a question has no benefit, use Engine to inspect alternatives or explicitly override with a recorded reason. For duplicate reports use S40 and advance Scripted twice. S35 demonstrates a language switch between two answers. Switch under Decision and inspect the source and language preserved in Incident.

To create contention, approve a unit in one S49 session and open another S49 from Scenarios in the same tab. The original remains in the queue. The new incident will rank remaining available units. For a concurrent race the automated checks start both before either is approved.

The Performance view shows the synthetic development holdout. Select a different policy, expose ablations, or change the uncertainty metric. Open Ambiguity heatmap, adjust the denominator and select a cell to see its source trials. Incident frequency is not measured. The separate real OSM audit is available above the scenario filters.
