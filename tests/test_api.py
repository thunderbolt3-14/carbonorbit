from __future__ import annotations

import time

import requests

import carbonorbit.api as api_module
from carbonorbit.api import create_app
from carbonorbit.db import connect


def seed_database(path):
    with connect(path) as db:
        db.execute(
            "INSERT INTO runs VALUES (?, ?, ?, ?, ?, ?, ?)",
            ("run-1", "2026-11-20T00:00:00Z", "rev", "sha", "{}", 1, "0.1.0"),
        )
        db.execute(
            "INSERT INTO pings VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
            ("p1", "run-1", "2026-11-20T08:00:00Z", "2026-11-20", "bus-1", "route-1", "trip-1", 13.0, 77.0, 20.0, 2, "stop-2", 500.0, 8, 2.0),
        )
        db.execute(
            "INSERT INTO predictions VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
            ("p1", "run-1", "bus-1", "route-1", "stop-2", 2.5, "RandomForest", "2026-11-20T08:00:00Z"),
        )
        db.execute(
            "INSERT INTO alerts VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
            ("a1", "run-1", "delay", "route-1", "bus-1", None, "stop-2", "2026-11-20T08:00:00Z", 3.0, "Synthetic delay alert"),
        )
        db.execute(
            "INSERT INTO evaluation_metrics VALUES (?, ?, ?, ?, ?, ?)",
            ("run-1", "eta_mae_min", 0.2, "minutes", "test", "overall"),
        )


def test_api_empty_database_and_health_shapes(tmp_path):
    app = create_app(tmp_path / "empty.db", "dashboard")
    app.testing = True
    client = app.test_client()
    assert client.get("/ping").json == {"ok": True, "service": "carbonOrbit", "version": "v1"}
    assert client.get("/api/v1/buses").json == {"run_id": None, "buses": []}
    assert client.get("/api/v1/eta").json == {"run_id": None, "predictions": []}
    assert client.get("/api/v1/alerts").json == {"run_id": None, "alerts": []}
    assert client.get("/api/v1/metrics").json == {"run_id": None, "metrics": {}}
    dashboard = client.get("/")
    assert dashboard.status_code == 200
    assert b"SIMULATED DATA" in dashboard.data
    for marker in (b"Transit Operations Dashboard", b"emissions-form", b"chart-models", b"map-overlay"):
        assert marker in dashboard.data
    evaluation = client.get("/api/v1/evaluation").json
    assert evaluation["run_id"] is None
    assert evaluation["models"] == []
    assert evaluation["routes"] == []
    app.config["ROUTE_SHAPES_PATH"] = str(tmp_path / "missing-routes.json")
    routes = client.get("/api/v1/routes").json
    assert routes == {"available": False, "routes": []}


def test_api_populated_response_fields_and_filters(tmp_path):
    database = tmp_path / "populated.db"
    seed_database(database)
    app = create_app(database, "dashboard")
    app.testing = True
    client = app.test_client()

    buses = client.get("/api/v1/buses?route_id=route-1").json
    assert buses["run_id"] == "run-1"
    assert len(buses["buses"]) == 1
    assert buses["buses"][0]["timestamp_utc"] == "2026-11-20T08:00:00Z"
    assert buses["buses"][0]["next_stop_id"] == "stop-2"

    eta = client.get("/api/v1/eta?bus_id=bus-1").json
    assert eta["run_id"] == "run-1"
    assert eta["predictions"][0]["model"] == "RandomForest"
    assert eta["predictions"][0]["interval_low_min"] is None

    alerts = client.get("/api/v1/alerts?route_id=route-1&limit=1").json
    assert alerts["run_id"] == "run-1"
    assert alerts["alerts"][0]["type"] == "delay"

    metrics = client.get("/api/v1/metrics").json
    assert metrics["metrics"]["eta_mae_min"]["value"] == 0.2
    assert metrics["run"]["run_id"] == "run-1"


def test_evaluation_endpoint_groups_models_routes_and_selected_events(tmp_path):
    database = tmp_path / "evaluation.db"
    seed_database(database)
    with connect(database) as db:
        rows = [
            ("run-1", "model_RandomForest_mae_min", 0.22, "minutes", "test_model", "RandomForest"),
            ("run-1", "model_RandomForest_rmse_min", 0.65, "minutes", "test_model", "RandomForest"),
            ("run-1", "model_Ridge_mae_min", 0.30, "minutes", "test_model", "Ridge"),
            ("run-1", "route_route-1_mae_min", 0.22, "minutes", "test_route", "route-1"),
            ("run-1", "route_route-1_count", 100.0, "count", "test_route", "route-1"),
            ("run-1", "delay_selected_f1", 0.97, "ratio", "test", "overall"),
            ("run-1", "delay_selected_threshold", 3.0, "minutes", "validation", "overall"),
            ("run-1", "bunching_selected_f1", 0.96, "ratio", "test", "overall"),
            ("run-1", "bunching_selected_true_events", 59.0, "count", "test", "overall"),
        ]
        db.executemany("INSERT OR REPLACE INTO evaluation_metrics VALUES (?, ?, ?, ?, ?, ?)", rows)
    app = create_app(database, "dashboard")
    app.testing = True
    client = app.test_client()
    evaluation = client.get("/api/v1/evaluation").json
    assert evaluation["run_id"] == "run-1"
    assert evaluation["selected_model"] == "RandomForest"
    assert evaluation["models"][0]["model"] == "RandomForest"
    assert evaluation["models"][0]["mae_min"] == 0.22
    assert evaluation["routes"][0]["route_id"] == "route-1"
    assert evaluation["events"]["delay"]["f1"] == 0.97
    assert evaluation["thresholds"]["delay"]["selected_threshold"] == 3.0
    assert evaluation["events"]["bunching"]["true_events"] == 59.0


def test_buses_returns_latest_ping_per_bus(tmp_path):
    database = tmp_path / "latest.db"
    with connect(database) as db:
        db.execute("INSERT INTO runs VALUES (?, ?, ?, ?, ?, ?, ?)", ("run-1", "2026-11-20T00:00:00Z", "rev", "sha", "{}", 1, "0.1.0"))
        for pid, stamp, bus in (
            ("p-old", "2026-11-20T08:00:00Z", "bus-1"),
            ("p-new", "2026-11-20T08:00:30Z", "bus-1"),
            ("p-other", "2026-11-20T08:00:10Z", "bus-2"),
        ):
            db.execute(
                "INSERT INTO pings VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                (pid, "run-1", stamp, "2026-11-20", bus, "route-1", "trip-1", 13.0, 77.0, 20.0, 2, "stop-2", 500.0, 8, 2.0),
            )
    app = create_app(database, "dashboard")
    app.testing = True
    client = app.test_client()
    buses = client.get("/api/v1/buses").json["buses"]
    assert [(row["bus_id"], row["prediction_id"]) for row in buses] == [("bus-1", "p-new"), ("bus-2", "p-other")]
    filtered = client.get("/api/v1/buses?route_id=route-1").json["buses"]
    assert len(filtered) == 2


def test_live_feed_is_cached_and_reports_errors_without_caching_them(tmp_path, monkeypatch):
    future = int(time.time()) + 300
    payloads = {
        "status.json": {"network": "bengaluru", "vehicles": 1, "trip_updates": 1, "feed_time": 1700000000},
        "vehicle_positions.json": {
            "header": {"timestamp": 1700000000},
            "entity": [{"id": "e1", "vehicle": {"vehicle": {"id": "v1"}, "position": {"latitude": 13.0, "longitude": 77.0}, "trip": {"routeId": "r1", "tripId": "t1"}, "stopId": "s1"}}],
        },
        "trip_updates.json": {
            "entity": [{"id": "u1", "tripUpdate": {"trip": {"routeId": "r1", "tripId": "t1"}, "stopTimeUpdate": [{"stopId": "s2", "arrival": {"time": future}}]}}],
        },
    }
    calls = []

    class FakeResponse:
        def __init__(self, data):
            self.data = data

        def raise_for_status(self):
            return None

        def json(self):
            return self.data

    def fake_get(url, timeout=None):
        calls.append(url)
        return FakeResponse(payloads[url.rsplit("/", 1)[-1]])

    monkeypatch.setattr(api_module.requests, "get", fake_get)
    app = create_app(tmp_path / "live.db", "dashboard")
    app.testing = True
    client = app.test_client()

    first = client.get("/api/v1/live")
    second = client.get("/api/v1/live")
    assert first.status_code == 200
    assert second.status_code == 200
    assert len(calls) == 3
    assert first.json == second.json
    assert first.json["official"] is False
    assert [bus["bus_id"] for bus in first.json["buses"]] == ["v1"]
    assert [row["target_stop_id"] for row in first.json["predictions"]] == ["s2"]

    def failing_get(url, timeout=None):
        raise requests.RequestException("mirror offline")

    app.config["LIVE_FEED_CACHE_SECONDS"] = 0
    monkeypatch.setattr(api_module.requests, "get", failing_get)
    failed = client.get("/api/v1/live")
    assert failed.status_code == 502
    assert failed.json["error"] == "live_feed_unavailable"
    assert failed.json["buses"] == []

    monkeypatch.setattr(api_module.requests, "get", fake_get)
    recovered = client.get("/api/v1/live")
    assert recovered.status_code == 200
    assert recovered.json["buses"][0]["bus_id"] == "v1"


def test_api_rejects_invalid_alert_limit_and_unconfigured_emissions(tmp_path):
    app = create_app(tmp_path / "api.db", "dashboard")
    app.testing = True
    client = app.test_client()
    bad_limit = client.get("/api/v1/alerts?limit=not-an-int")
    assert bad_limit.status_code == 400
    assert bad_limit.json["error"]["code"] == "invalid_request"
    missing_factors = client.post("/api/v1/emissions/scenario", json={})
    assert missing_factors.status_code == 400
    assert missing_factors.json["error"]["code"] == "invalid_request"
