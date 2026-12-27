# API Contract

**Version:** v1 proposal
**Base URL:** `http://127.0.0.1:5000/api/v1` (health is also exposed at `/ping`)

All responses are JSON. Timestamps use ISO-8601 UTC (`Z`). Distances use metres, speed uses km/h, ETA and delay use minutes. Route and bus IDs are strings. Responses include `run_id` where data is run-specific.

## Endpoints

| Method and path | Purpose | Success response |
|---|---|---|
| `GET /ping` | Health/readiness | `{"ok":true,"service":"carbonOrbit","version":"v1"}` |
| `GET /buses?route_id=...` | Latest simulated position per bus | `{"run_id":"...","buses":[{"prediction_id":"...","bus_id":"...","route_id":"...","trip_id":"...","timestamp_utc":"...Z","lat":0.0,"lon":0.0,"speed_kmh":0.0,"next_stop_id":"...","distance_to_next_stop_m":0.0}]}` |
| `GET /eta?bus_id=...` | Stored held-out predictions | `{"run_id":"...","predictions":[{"prediction_id":"...","bus_id":"...","route_id":"...","target_stop_id":"...","predicted_eta_min":0.0,"interval_low_min":null,"interval_high_min":null,"model":"...","timestamp_utc":"...Z"}]}` |
| `GET /alerts?route_id=...&limit=100` | Detector alerts (never ground-truth labels) | `{"run_id":"...","alerts":[{"alert_id":"...","type":"delay|bunching","route_id":"...","bus_id":"...","related_bus_id":null,"target_stop_id":"...","timestamp_utc":"...Z","severity":0.0,"message":"..."}]}` |
| `GET /metrics` | Latest evaluation summary and run metadata | `{"run_id":"...","run":{"run_id":"...","created_at":"...Z","scenario":"normal","seed":0,"start_date":"...","days":0},"metrics":{"eta_mae_min":{"value":0.0,"unit":"minutes","partition":"test","group":"overall"}}}` |
| `GET /evaluation` | Stored model comparison, route breakdown, and selected event results | `{"run_id":"...","selected_model":"RandomForest","models":[{"model":"RandomForest","mae_min":0.0,"rmse_min":0.0,"within_2min_pct":0.0}],"routes":[{"route_id":"...","mae_min":0.0,"count":0}],"events":{"delay":{"f1":0.0,"true_events":0},"bunching":{}},"thresholds":{"delay":{"selected_threshold":0.0}}}` |
| `GET /routes` | Precomputed simplified shapes for the configured GTFS routes (map overlay) | `{"available":true,"routes":[{"route_id":"...","short_name":"...","long_name":"...","points":[[13.0,77.0]]}]}`; returns `{"available":false,"routes":[]}` when `dashboard/routes.json` is absent |
| `GET /live` | Proxy the independent Bengaluru GTFS-Realtime mirror (not an official BMTC feed) | `{"source":"...","official":false,"network":"bengaluru","feed_time_utc":"...Z","feed_age_seconds":0,"stale":false,"reported_vehicle_count":0,"reported_trip_update_count":0,"buses":[{"bus_id":"...","route_id":"...","trip_id":"...","lat":0.0,"lon":0.0,"bearing":null,"speed_mps":null,"timestamp_utc":"...Z","next_stop_id":"...","current_status":null}],"predictions":[{"bus_id":"...","route_id":"...","trip_id":"...","target_stop_id":"...","predicted_eta_min":0.0,"arrival_time_utc":"...Z"}]}` |
| `POST /emissions/scenario` | Calculate a declared scenario | Input and output below |

`/live` fetches `status.json`, `vehicle_positions.json` and `trip_updates.json` from the configured mirror and caches a successful response for `LIVE_FEED_CACHE_SECONDS` (default 10 seconds) to reduce load on the community mirror. The cached payload keeps the feed age measured at fetch time, so the reported age can lag by at most one cache period. If any remote request fails or returns an unexpected payload, `/live` returns `502` with `{"source":"...","official":false,"error":"live_feed_unavailable","message":"...","buses":[]}`; errors are not cached. Live results are not stored in the SQLite database.

Where the pinned GTFS archive (`project.gtfs_path` in `config/simulation.yaml`) has a matching route or stop, responses add `route_short_name` and `route_long_name` to rows with a `route_id`, and `next_stop_name` (on `/buses` and `/live` buses) or `target_stop_name` (on `/eta`, `/alerts` and `/live` predictions) to rows with a stop ID. When the feed omits `route_id`, the API fills it from the pinned GTFS `trips.txt` using `trip_id`. IDs that are absent from the archive keep only their code, and no name is invented.

An empty collection is a valid `200` response when no artifact has been loaded. Unknown route or bus IDs return an empty collection, not a fabricated estimate. The `buses` position is the latest stored ping for each bus; `eta` currently returns up to 500 stored test predictions, newest first. The alerts `limit` must be an integer; values are bounded to 1–500. `/evaluation` groups stored rows by model and route; `events` and `thresholds` report the validation-selected detector settings. `/routes` serves the small committed `dashboard/routes.json`, which is generated from the pinned GTFS archive with `scripts/export_route_shapes.py`; it never fabricates geometry when the file is absent. The API uses the field name `timestamp_utc` (not `timestamp`) for all returned event and position timestamps. ETA interval fields are `null` because the current evaluation does not produce calibrated intervals.

## Emissions request

Runtime validation requires separate private-mode and bus boundaries and rejects a mismatch. Both source descriptions must be supplied. This makes the shared-boundary requirement explicit for each factor.

```json
{
  "scenario_id": "central",
  "diverted_passengers": 100,
  "trip_distance_km": 8.0,
  "private_mode_factor_g_per_pkm": 1.0,
  "bus_factor_g_per_pkm": 1.0,
  "private_mode_boundary": "operational",
  "bus_boundary": "operational",
  "pollutant": "CO2",
  "factor_sources": {
    "private_mode": "source URL and context",
    "bus": "source URL and context"
  }
}
```

The factor values above are deliberately toy values to illustrate the JSON shape; they are not defaults, evidence, or approved BMTC factors. Do not use them for a project result. The calculator reports `private_avoided_kg`, `bus_added_kg`, `net_avoided_kg`, units, the common boundary, and echoed factor sources. Requests without source descriptions, a positive private-mode factor, a non-negative bus factor, or matching boundaries return `400` with an error.

## Error shape

`{"error":{"code":"invalid_request","message":"..."}}`
