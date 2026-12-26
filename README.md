# carbonOrbit

Real-Time Bus Tracking and ETA Prediction for Sustainable Urban Mobility

## Summary
An open, reproducible project for bus arrival-time prediction, delay and
bus-bunching detection, and scenario-based environmental estimates. Its first
28-day synthetic evaluation is recorded in `docs/simulation_results.md`. It does
not validate live BMTC vehicle operations. Environmental outputs remain
assumption-based scenarios, not measured effects.

## Team
| Name | Role |
|------|------|
| R.Dhrutvan  | Backend, API, database, CI |
| Rahul A.M   | Data, simulator, reliability labels |
| L.Daneswar  | Dashboard, figures, testing |
| V.Rahul     | ETA models, emissions, statistics |

## Setup (Windows PowerShell)
    git clone https://github.com/thunderbolt3-14/carbonorbit.git
    cd carbonorbit
    py -3.12 -m venv venv
    .\venv\Scripts\Activate.ps1
    python -m pip install -r requirements-lock.txt

Python 3.12 is the recommended runtime for the locked dependency set. The pinned GTFS ZIP is not included in Git.
Download the archive pinned in `docs/data_sources.md` to
`data/raw/bmtc.zip`; the simulator checks its SHA-256 before reading it.
For the exact download URL, expected SHA-256, clean test commands, run configuration,
and release gates, see [`docs/release_baseline.md`](docs/release_baseline.md).

## Run the pipeline

    python scripts/carbonorbit.py all

This generates the normal synthetic run, trains and evaluates the ETA model
ladder on the declared chronological split, scores delay/bunching events, and
loads public artifacts into the local SQLite database.

For the normal, noisy-GPS, and high-dropout scenarios, applying the normal-run
selected model unchanged to the robustness runs:

    python scripts/carbonorbit.py suite

Run the bunching-rich scenario on a separate held-out period (new seed and dates, same frozen rules):

    python scripts/carbonorbit.py bunching

Check the algorithm on data already stored on disk (no live feed needed):

    python scripts/check_algorithm.py

This trains and scores the ETA models and event detectors on the stored run
under `data/simulated/88d1eb4fc1efd6c1/normal` and compares the scores with the
recorded evidence. It prints `result=PASS` and exits `0` when they match. To use
your own data in the same CSV layout (`pings.csv`, `eta_labels.csv`, and a
`manifest.json`), run `python scripts/check_algorithm.py --run-dir <folder>`.
The script compares with recorded metrics only when
`docs/report/evidence/<run_id>/metrics.json` exists; otherwise it prints the
scores and skips the comparison.

Start the local API and dashboard:

    python scripts/carbonorbit.py serve

Open http://127.0.0.1:5000. The dashboard opens in **Live feed** mode and polls
an independent Bengaluru GTFS-Realtime mirror every 15 seconds. It has an
interactive Bengaluru map (OpenStreetMap tiles with route and bus overlays,
drag-pan and zoom), KPI cards, charts for model performance and reliability,
clickable buses with route/next stop/ETA details, colour-coded alerts, and an
emissions scenario panel with explicit assumptions. The source is not an
official BMTC feed. Use **Simulator** to view the stored synthetic run and its
evaluation metrics. The live feed can be empty or unavailable; the dashboard
reports its status instead of substituting simulated vehicles into the live
view. Without network access the map still renders routes and buses on a
plain grid.

The live API is available at `/api/v1/live`. The source endpoints, attribution,
and current verification limits are recorded in `docs/data_sources.md`.

## Structure
- docs/ : literature survey, evaluation plan, SDG mapping, diary, report
- config/ : simulation, emissions and threshold settings
- data/ : raw (ignored) and processed route files
- src/ : simulator, api, analytics, common
- dashboard/ : simulated-service monitor and API-connected views
- notebooks/ and results/ : experiments, tables, figures
- tests/ and scripts/ : automated tests and run scripts

## Status
Phases 0–4 are complete for the current synthetic proof of concept. The
corrected normal/noisy-GPS/high-dropout run is reproducible and the regression
suite has 50 tests.
After correcting event scoring, delay detection reached test F1 0.974 against
fixed 5-minute truth using validation-selected settings. In the original
frozen run, bunching could not be scored because the configured truth rule
produced no positive events. A separate bunching-rich scenario (`4a35f7e7c5939f78`,
7 December 2026–3 January 2027) generated positive truth events on a new
held-out split and reached bunching test F1 0.965 at the frozen 50% threshold.
These results do not establish live BMTC performance. Emissions remain
unquantified because compatible factors and observed passenger diversion are
unavailable; the API and dashboard scenario calculator are complete and
require explicit sourced inputs.
Phase 5 has a redesigned local dashboard and API review. Phase 6's report and
evidence package are updated; a project-owner release review remains. See
`docs/phase_roadmap.md` and `docs/report/evidence/` for compact run artifacts.
