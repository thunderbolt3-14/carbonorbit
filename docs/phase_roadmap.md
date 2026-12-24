# carbonOrbit — Phase Roadmap

**Updated:** 24 December 2026
**Repository baseline:** `main` with the December hardening and dashboard work (not pushed); PRs #24–#26 and the live-feed PR were previously merged.
**Purpose:** Track prototype status, remaining evidence limits, and release decisions.

## Current status

- **Phase 0 — Repository setup: complete.** Setup and collaboration documents are in `main`.
- **Phase 1 — Research framing: document set complete.** The literature notes and consolidated survey, base-paper analysis, problem statement, objectives, and contribution statement are merged. The IEEE ETA review and Springer Amogha chapter full texts were not reviewed; current claims are restricted to their publisher records/abstracts, so this is an access limitation rather than a release blocker.
- **Phase 2 — Inputs and evaluation design: approved and frozen.** Team approval is accepted per project-owner instruction dated 20 November 2026; guide approval is not a gate. Individual reviewer names were not provided.
- **Phase 3 — Implementation: complete for the synthetic prototype.** The pinned archive checksum was verified. The seeded normal, noisy-GPS, and high-dropout suite completes locally; repeating the normal run reproduced checksums for all eight output files. GTFS/API validation and regression coverage are in the verification work; the regression suite has 50 tests, including the `tests/test_leakage.py` checks for future-derived columns, split overlap, and training-only preprocessing, the `tests/test_robustness.py` checks that robustness scoring uses the saved selected model or fails explicitly, the `tests/test_check_algorithm.py` checks that the full evaluation runs on supplied CSV data, and the `tests/test_bunching.py` check that the bunching scenario produces positive truth labels under the frozen rule. `scripts/check_algorithm.py` rescoring the stored run reproduces the recorded metrics. This phase does not provide live BMTC ingestion.
- **Phase 4 — Analytics: corrected evaluation complete, plus separate bunching-rich scenario.** ETA model selection and held-out scoring remain as reported for run `88d1eb4fc1efd6c1`. A 21 November audit corrected event sensitivity so detector thresholds are compared against fixed truth labels, and delay events are matched at trip level. Delay test F1 is 0.974; bunching cannot be scored in that run because the frozen 50% truth rule produces zero positive events in validation and test. A dated amendment (24 December 2026) added scenario `bunching` on a new 28-day held-out period (run `4a35f7e7c5939f78`, seed 20261207, 7 December 2026–3 January 2027): 94 validation and 59 test bunching truth events, validation-selected 50% threshold, test bunching F1 0.965 (55 TP / 0 FP / 4 FN), delay F1 0.995 at the 5-minute threshold. The original run and frozen protocol are unchanged, and no test-set tuning was performed.
- **Phase 5 — Dashboard and validation: redesign complete.** The pipeline loads generated predictions, alerts, metrics, model comparison, and route breakdown into SQLite. The dashboard is now a transit operations layout with CarbonOrbit branding, an interactive Bengaluru map (OSM tiles, route shapes, pan/zoom, clickable buses and detail panel), KPI cards, ETA/reliability/route charts, colour-coded alerts, distinct Live/Simulator tabs with source status, and an emissions scenario panel with explicit assumptions. The `/api/v1/live` proxy caches successful mirror responses for 10 seconds and returns a `502` error shape without caching failures; the latest-ping query uses an indexed per-bus maximum; `/api/v1/evaluation` and `/api/v1/routes` support the dashboard.
- **Phase 6 — Reporting: submission review package prepared.** Report and citation audit are in `docs/report/final_report.md` and `docs/citation_audit.md`. The reproducible evidence package and API/dashboard checks are under `docs/report/evidence/88d1eb4fc1efd6c1/`. Named citation metadata checks are closed; full texts that were unavailable remain explicitly abstract-only. Emissions are deliberately unquantified.

## Immediate decisions and deliverables

### 1. Accept the route-data basis

The pinned Vonter GTFS snapshot is the route-data basis. It is unofficial and its schedule caveats remain; generated operations must continue to be labelled synthetic. The raw archive stays local and must not be added to Git.

### 2. Evaluation protocol

The team-approved [`evaluation_plan.md`](evaluation_plan.md) records the ETA, split, metrics and event-threshold rules. Those thresholds are project assumptions, not universal transit standards. Change the method only through a dated amendment.

### 3. Verify dashboard and API

The architecture, data dictionary, database schema, API contract and dashboard wireframe are documented. The populated dashboard received a manual browser review. A local serial latency check measured 50 calls per endpoint; all p95 values were below the 1,000 ms target. This is not a production load test.

## Phase 0–4 closeout

Phases 0–4 are closed for the project’s current, bounded synthetic proof of concept. Delay detection exceeds the proposed H4 F1 threshold on the synthetic held-out block, but the bunching half of H4 is **not evaluable** because there are no positive truth events. This is not sufficient evidence to claim the combined event hypothesis is met. The project must retain this limitation and the simulator-only boundary in presentations and reports.

## Remaining evidence limits and release steps

| Stage | Work | Exit condition |
|---|---|---|
| **Phase 3 — Foundation** | Complete for the synthetic prototype; merged validation fixes and tests, suite, and repeat-run check pass. | Reopen only for defects or new authorized real-feed integration work. |
| **Phase 4 — Analytics** | Corrected metrics and evidence for run `88d1eb4fc1efd6c1` are documented. The separate bunching-rich run `4a35f7e7c5939f78` on a new held-out split has positive truth events and documented test scores. | Real-world bunching still needs independently collected operational observations. Never tune on an existing test set. |
| **Phase 5 — Dashboard and robustness** | Redesigned dashboard and API contract are implemented; local endpoint checks and regression tests pass. | The current local prototype has no production deployment target, so production load testing was not run. If deployment is planned, specify infrastructure, concurrency/load profile, and acceptance target first. |
| **Phase 6 — Reporting and release** | Report/evidence package updated with the bunching scenario, dashboard changes, and documented emissions limits. | Project owner reviews the final report, accepts abstract-only citation boundaries and remaining scientific limits, then decides whether to push the release commit and tag. Real-world validation and numerical emissions remain future research, not prototype release gates. |

## Critical path

1. Review route-level sample imbalance before interpreting the aggregate ETA result.
2. Have the project owner perform the final report/evidence review and approve a prototype version/tag if desired.
3. Keep emissions unquantified until compatible factors and explicit, supportable activity/diversion inputs are available.
4. Treat authorized BMTC observations, operational validation, and any production load assessment as separate future-work gates; do not present them as completed.

Keep the remaining full-text access limits visible in the citation audit. Current report claims are constrained to source records/abstracts where full text was not reviewed; additional access is needed only before expanding those claims.
