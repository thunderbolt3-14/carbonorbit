# Evidence package: `4a35f7e7c5939f78` (bunching-rich scenario)

This directory contains compact, reviewable outputs from the separate bunching-rich synthetic run described in the 24 December 2026 amendment to [`../../../evaluation_plan.md`](../../../evaluation_plan.md). It does not contain full-size generated telemetry or the raw GTFS archive.

- `run_manifest.json`, `metrics.json`: run configuration, model/event results, and the bunching-injection settings.
- `eta_error_by_route.csv` / `.png`, `eta_error_by_hour.csv` / `.png`: held-out ETA errors by subgroup.
- `eta_cluster_bootstrap.csv`: 95% intervals from 10,000 bootstrap resamples of the five held-out service days, seed 20261121.
- `event_threshold_sensitivity.csv` / `.png`: validation and test values for the declared delay and bunching threshold candidates. Test values are descriptive and do not select thresholds.

Run facts:

- Scenario: `bunching`; seed `20261207`; simulated period 7 December 2026 to 3 January 2027 (28 days).
- Frozen 18/5/5 chronological split on the new period: train 7–24 December, validation 25–29 December, test 30 December–3 January.
- Bunching injection: 45% probability for a trip with a following trip on the same route and direction within 60 minutes; delay of 55–80% of the scheduled headway, starting early enough to recover gradually. Truth rule stays at headway <= 50% of scheduled headway.
- Test truth counts: 59 bunching events and 92 delay events. Bunching test F1 is 0.965 at the selected 50% threshold (55 TP / 0 FP / 4 FN); delay test F1 is 0.995 at the selected 5-minute threshold.
- Selected ETA model by the validation rule: RandomForest, test MAE 0.8372 minutes over 21,085 predictions. GradientBoosting had a lower descriptive test MAE (0.6752 minutes) but was not selected on validation.

This run is a controlled synthetic scenario. The large injected delays explain the higher ETA error and are not estimates of BMTC operations. The original run `88d1eb4fc1efd6c1` is unchanged and remains the main synthetic evaluation.
