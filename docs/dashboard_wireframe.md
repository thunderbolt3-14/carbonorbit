# Dashboard Design

**Status:** Implemented in `dashboard/index.html`; live values are independent community data or simulated artifacts, never official BMTC data.

```text
┌ CarbonOrbit logo | Transit Operations Dashboard | [Live feed][Simulator] | status ● ┐
├──────────┬───────────────────────────────────────────────────────────────────────┤
│ Overview │ Route [all ▼] [Refresh now]                         status text       │
│ Map      ├───────────────────────────────────────────────────────────────────────┤
│ Alerts   │ KPI cards: active buses | alerts/updates | ETA MAE | freshness | model │
│ Analytics│                                                                       │
│ Scenarios├───────────────────────────────────────────────┬───────────────────────┤
│          │ Interactive Bengaluru map                     │ Selected vehicle      │
│          │ OSM tiles + route shapes + clickable buses    │ route, next stop, ETA │
│          ├───────────────────────────┬───────────────────┴───────────────────────┤
│          │ ETA performance bars      │ Reliability cards (delay / bunching F1)   │
│          │ ETA error by route bars   │ Latest ETA predictions table              │
│          ├───────────────────────────┴───────────────────────────────────────────┤
│          │ Alerts table with severity colour coding                              │
│          ├───────────────────────────────────────────────────────────────────────┤
│          │ Emissions scenario form, assumptions, boundary and result              │
└──────────┴───────────────────────────────────────────────────────────────────────┘
```

## Interaction and display rules

- Top-bar tabs switch between **Live feed** (independent GTFS-Realtime mirror, not official BMTC) and **Simulator** (stored synthetic run). The source badge and status text always state which source is active.
- The map supports drag-pan, zoom buttons and wheel zoom. OSM tiles load when the browser has network access; route shapes and bus markers render without tiles when offline. Clicking a bus marker or ETA row opens the vehicle detail panel.
- KPI cards show active buses, current alerts or feed trip updates, held-out ETA MAE, source freshness, and the selected model. Simulator freshness is the age of the latest stored ping; it is not live service.
- Charts use stored evaluation rows from `/api/v1/evaluation`; bunching is shown as not scorable when the run has zero positive truth events.
- The emissions panel calls `POST /api/v1/emissions/scenario`. No factors are prefilled; missing factors or mismatched boundaries are rejected. Results are labelled as scenarios, not observed reductions.

## Display rules (unchanged)

- Persistent label: **Simulated data — not live BMTC tracking**.
- Omit empty ETA or alert estimates; do not substitute ground-truth labels.
- Show the active model, run ID, timestamp, and route filter.
- Emissions panel shows factor sources, units, boundary, diversion and occupancy assumptions; it never attributes a scenario result to an observed passenger response.
- On API failure, retain the page and show a readable service-unavailable message.
