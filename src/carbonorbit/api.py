"""Flask API for the local carbonOrbit simulation dashboard."""

from __future__ import annotations

import csv
import io
import json
import sqlite3
import threading
import time
from datetime import datetime, timezone
from pathlib import Path
from zipfile import BadZipFile, ZipFile

from flask import Flask, g, jsonify, request, send_from_directory
import requests

from .config import load_config
from .db import connect, latest_run_id
from .emissions import ScenarioInputError, calculate_scenario

_NAMES_CACHE: dict = {}
_NAMES_LOCK = threading.Lock()
_EMPTY_NAMES = {"routes": {}, "stops": {}, "trips": {}}


def _as_dicts(rows) -> list[dict]:
    return [dict(row) for row in rows]


def _gtfs_rows(archive: ZipFile, filename: str):
    try:
        member = archive.open(filename)
    except KeyError:
        return
    with member:
        text = io.TextIOWrapper(member, encoding="utf-8-sig", newline="")
        yield from csv.DictReader(text)


def _load_gtfs_names(gtfs_path: str | Path) -> dict:
    """Read route names, stop names and trip-to-route links from the pinned GTFS archive."""
    names: dict = {"routes": {}, "stops": {}, "trips": {}}
    archive_path = Path(gtfs_path)
    if not archive_path.is_file():
        return names
    try:
        with ZipFile(archive_path) as archive:
            for row in _gtfs_rows(archive, "routes.txt"):
                route_id = (row.get("route_id") or "").strip()
                if route_id:
                    names["routes"][route_id] = {
                        "short_name": (row.get("route_short_name") or "").strip(),
                        "long_name": (row.get("route_long_name") or "").strip(),
                    }
            for row in _gtfs_rows(archive, "stops.txt"):
                stop_id = (row.get("stop_id") or "").strip()
                stop_name = (row.get("stop_name") or "").strip()
                if stop_id and stop_name:
                    names["stops"][stop_id] = stop_name
            for row in _gtfs_rows(archive, "trips.txt"):
                trip_id = (row.get("trip_id") or "").strip()
                route_id = (row.get("route_id") or "").strip()
                if trip_id and route_id:
                    names["trips"][trip_id] = route_id
    except (OSError, BadZipFile, ValueError, csv.Error):
        return {"routes": {}, "stops": {}, "trips": {}}
    return names


def _names_for(path: str | Path) -> dict:
    """Cache the GTFS name lookup per archive path and modification time."""
    archive_path = Path(path)
    try:
        key = str(archive_path.resolve())
        stamp = archive_path.stat().st_mtime_ns
    except OSError:
        return _EMPTY_NAMES
    with _NAMES_LOCK:
        cached = _NAMES_CACHE.get(key)
        if cached and cached.get("mtime") == stamp:
            return cached["names"]
    names = _load_gtfs_names(archive_path)
    with _NAMES_LOCK:
        _NAMES_CACHE[key] = {"mtime": stamp, "names": names}
    return names


def _configured_gtfs_path() -> Path:
    """Find the pinned GTFS archive from the project config, relative to the project root."""
    root = Path(__file__).resolve().parents[2]
    configured = "data/raw/bmtc.zip"
    try:
        config = load_config(root / "config" / "simulation.yaml")
        configured = config.get("project", {}).get("gtfs_path") or configured
    except (OSError, ValueError):
        pass
    path = Path(configured)
    if not path.is_absolute():
        path = root / path
    return path


def _attach_names(names: dict, row: dict, stop_key: str | None = None, stop_name_key: str | None = None) -> dict:
    """Add readable route and stop names when the pinned GTFS archive has them."""
    route_id = row.get("route_id")
    if not route_id and row.get("trip_id"):
        route_id = names["trips"].get(row["trip_id"])
        if route_id:
            row["route_id"] = route_id
    if route_id:
        route = names["routes"].get(route_id)
        if route:
            if route.get("short_name"):
                row["route_short_name"] = route["short_name"]
            if route.get("long_name"):
                row["route_long_name"] = route["long_name"]
    if stop_key and stop_name_key:
        stop_id = row.get(stop_key)
        if stop_id:
            stop_name = names["stops"].get(stop_id)
            if stop_name:
                row[stop_name_key] = stop_name
    return row


def _fetch_live_feed(base: str, names: dict | None = None) -> dict:
    """Fetch the three mirror endpoints and normalise them for the dashboard."""
    status_response = requests.get(f"{base}/status.json", timeout=(3, 8))
    status_response.raise_for_status()
    feed_status = status_response.json()
    positions_response = requests.get(f"{base}/vehicle_positions.json", timeout=(3, 8))
    positions_response.raise_for_status()
    feed = positions_response.json()
    updates_response = requests.get(f"{base}/trip_updates.json", timeout=(3, 8))
    updates_response.raise_for_status()
    updates_feed = updates_response.json()

    header = feed.get("header") or {}
    feed_timestamp = header.get("timestamp") or feed_status.get("feed_time")
    try:
        feed_epoch = int(feed_timestamp) if feed_timestamp is not None else None
        age_seconds = max(0, int(datetime.now(timezone.utc).timestamp()) - feed_epoch) if feed_epoch is not None else None
        feed_time_utc = datetime.fromtimestamp(feed_epoch, timezone.utc).isoformat().replace("+00:00", "Z") if feed_epoch is not None else None
    except (TypeError, ValueError, OSError):
        age_seconds, feed_time_utc = None, None

    buses = []
    for entity in feed.get("entity", []):
        vehicle = entity.get("vehicle") or {}
        position = vehicle.get("position") or {}
        trip = vehicle.get("trip") or {}
        if position.get("latitude") is None or position.get("longitude") is None:
            continue
        bus = {
            "bus_id": (vehicle.get("vehicle") or {}).get("id") or entity.get("id"),
            "route_id": trip.get("routeId"),
            "trip_id": trip.get("tripId"),
            "lat": position["latitude"],
            "lon": position["longitude"],
            "bearing": position.get("bearing"),
            "speed_mps": position.get("speed"),
            "timestamp_utc": feed_time_utc,
            "next_stop_id": vehicle.get("stopId"),
            "current_status": vehicle.get("currentStatus"),
        }
        if names:
            _attach_names(names, bus, "next_stop_id", "next_stop_name")
        buses.append(bus)
    buses.sort(key=lambda bus: (bus.get("route_id") or "", bus.get("bus_id") or ""))
    predictions = []
    now_epoch = int(datetime.now(timezone.utc).timestamp())
    for entity in updates_feed.get("entity", []):
        update = entity.get("tripUpdate") or {}
        trip = update.get("trip") or {}
        vehicle = update.get("vehicle") or {}
        bus_id = (vehicle.get("id") if isinstance(vehicle, dict) else None) or trip.get("tripId") or entity.get("id")
        for stop_update in update.get("stopTimeUpdate", []):
            stop_id = stop_update.get("stopId")
            arrival = stop_update.get("arrival") or {}
            departure = stop_update.get("departure") or {}
            predicted_epoch = arrival.get("time") or departure.get("time")
            if predicted_epoch is None:
                continue
            try:
                eta_min = (int(predicted_epoch) - now_epoch) / 60
            except (TypeError, ValueError):
                continue
            if eta_min < -2:
                continue
            prediction = {
                "bus_id": bus_id,
                "route_id": trip.get("routeId"),
                "trip_id": trip.get("tripId"),
                "target_stop_id": stop_id,
                "predicted_eta_min": max(0, round(eta_min, 1)),
                "arrival_time_utc": datetime.fromtimestamp(int(predicted_epoch), timezone.utc).isoformat().replace("+00:00", "Z"),
            }
            if names:
                _attach_names(names, prediction, "target_stop_id", "target_stop_name")
            predictions.append(prediction)
    predictions.sort(key=lambda row: (row["predicted_eta_min"], row.get("route_id") or ""))
    return {
        "source": "Independent GTFS-Realtime mirror (not an official BMTC feed)",
        "official": False,
        "network": feed_status.get("network", "bengaluru"),
        "feed_time_utc": feed_time_utc,
        "feed_age_seconds": age_seconds,
        "stale": age_seconds is None or age_seconds > 120,
        "reported_vehicle_count": feed_status.get("vehicles"),
        "reported_trip_update_count": feed_status.get("trip_updates"),
        "buses": buses,
        "predictions": predictions,
    }


def create_app(database: str | Path = "data/carbonorbit.db", dashboard_dir: str | Path = "dashboard") -> Flask:
    app = Flask(__name__)
    app.config["DATABASE"] = str(database)
    dashboard_path = Path(dashboard_dir)
    if not dashboard_path.is_absolute():
        dashboard_path = Path(__file__).resolve().parents[2] / dashboard_path
    app.config["DASHBOARD_DIR"] = str(dashboard_path.resolve())
    app.config["LIVE_FEED_BASE_URL"] = "https://maps.reclaim.city/bengaluru/rt"
    # The dashboard polls every 15 seconds; a short cache coalesces clients and
    # repeated refreshes without hiding the feed age (at most one TTL behind).
    app.config["LIVE_FEED_CACHE_SECONDS"] = 10.0
    app.config["ROUTE_SHAPES_PATH"] = str(dashboard_path / "routes.json")
    gtfs_names = _names_for(_configured_gtfs_path())
    live_cache: dict = {}
    live_lock = threading.Lock()

    def db() -> sqlite3.Connection:
        if "database" not in g:
            g.database = connect(app.config["DATABASE"])
        return g.database

    @app.teardown_appcontext
    def close_db(_error=None):
        connection = g.pop("database", None)
        if connection is not None:
            connection.close()

    @app.get("/")
    def dashboard():
        return send_from_directory(app.config["DASHBOARD_DIR"], "index.html")

    @app.get("/ping")
    @app.get("/api/v1/ping")
    def ping():
        return jsonify({"ok": True, "service": "carbonOrbit", "version": "v1"})

    @app.get("/api/v1/live")
    def live_feed():
        """Proxy the independent Bengaluru GTFS-Realtime feed and report freshness."""
        base = app.config["LIVE_FEED_BASE_URL"].rstrip("/")
        ttl = float(app.config["LIVE_FEED_CACHE_SECONDS"])
        with live_lock:
            cached = live_cache.get("payload")
            cached_at = live_cache.get("fetched_at", 0.0)
            if cached is not None and ttl > 0 and time.monotonic() - cached_at < ttl:
                return jsonify(cached)
        try:
            payload = _fetch_live_feed(base, gtfs_names)
        except (requests.RequestException, ValueError, TypeError, AttributeError) as exc:
            return jsonify({
                "source": "Independent GTFS-Realtime mirror (not an official BMTC feed)",
                "official": False,
                "error": "live_feed_unavailable",
                "message": str(exc),
                "buses": [],
            }), 502
        with live_lock:
            live_cache["payload"] = payload
            live_cache["fetched_at"] = time.monotonic()
        return jsonify(payload)

    @app.get("/api/v1/routes")
    def routes():
        """Return precomputed simplified route shapes for the dashboard map."""
        try:
            payload = json.loads(Path(app.config["ROUTE_SHAPES_PATH"]).read_text(encoding="utf-8"))
            if not isinstance(payload, dict) or not isinstance(payload.get("routes"), list):
                raise ValueError("invalid route shape file")
            return jsonify(payload)
        except (OSError, ValueError, json.JSONDecodeError):
            return jsonify({"available": False, "routes": []})

    @app.get("/api/v1/evaluation")
    def evaluation():
        """Return the stored test model comparison, events, and route breakdown."""
        run_id = latest_run_id(db())
        if not run_id:
            return jsonify({"run_id": None, "selected_model": None, "models": [], "routes": [], "events": {}, "thresholds": {}})
        rows = db().execute(
            "SELECT metric_name, metric_value, partition_name, group_key FROM evaluation_metrics WHERE run_id=?",
            (run_id,),
        ).fetchall()
        model_row = db().execute(
            "SELECT model_name FROM predictions WHERE run_id=? LIMIT 1", (run_id,)
        ).fetchone()
        selected_model = model_row["model_name"] if model_row else None
        by_name = {row["metric_name"]: row["metric_value"] for row in rows}
        models: dict[str, dict] = {}
        routes: dict[str, dict] = {}
        for row in rows:
            name = row["metric_name"]
            if row["partition_name"] == "test_model" and name.startswith("model_"):
                prefix = f"model_{row['group_key']}_"
                if name.startswith(prefix):
                    models.setdefault(row["group_key"], {})[name[len(prefix):]] = row["metric_value"]
            elif row["partition_name"] == "test_route" and name.startswith("route_"):
                prefix = f"route_{row['group_key']}_"
                if name.startswith(prefix):
                    routes.setdefault(row["group_key"], {})[name[len(prefix):]] = row["metric_value"]
        events = {}
        thresholds = {}
        for event_type in ("delay", "bunching"):
            summary = {}
            for metric in ("precision", "recall", "f1", "true_events", "alerts", "tp", "fp", "fn"):
                value = by_name.get(f"{event_type}_selected_{metric}")
                if value is not None:
                    summary[metric] = value
            events[event_type] = summary
            threshold = by_name.get(f"{event_type}_selected_threshold")
            if threshold is not None:
                thresholds[event_type] = {"selected_threshold": threshold}
        route_rows = []
        for route_id, values in sorted(routes.items()):
            route_row = {"route_id": route_id, **values}
            _attach_names(gtfs_names, route_row)
            route_rows.append(route_row)
        return jsonify({
            "run_id": run_id,
            "selected_model": selected_model,
            "models": [{"model": name, **values} for name, values in sorted(models.items(), key=lambda item: item[1].get("mae_min", 0.0))],
            "routes": route_rows,
            "events": events,
            "thresholds": thresholds,
        })

    @app.get("/api/v1/buses")
    def buses():
        run_id = latest_run_id(db())
        route_id = request.args.get("route_id")
        if not run_id:
            return jsonify({"run_id": None, "buses": []})
        params: list = [run_id, run_id]
        where = ""
        if route_id:
            where = "WHERE p.route_id = ?"
            params.append(route_id)
        # CROSS JOIN fixes the join order so each bus is looked up by its
        # indexed (run_id, bus_id, timestamp_utc) key instead of scanning all pings.
        sql = f"""
          SELECT p.prediction_id, p.bus_id, p.route_id, p.trip_id, p.timestamp_utc,
                 p.lat, p.lon, p.speed_kmh, p.target_stop_id AS next_stop_id,
                 p.distance_to_next_stop_m
          FROM (
            SELECT bus_id, MAX(timestamp_utc) AS latest_ts
            FROM pings WHERE run_id = ? GROUP BY bus_id
          ) latest
          CROSS JOIN pings p
            ON p.run_id = ? AND p.bus_id = latest.bus_id AND p.timestamp_utc = latest.latest_ts
          {where}
          ORDER BY p.route_id, p.bus_id
        """
        rows = _as_dicts(db().execute(sql, params).fetchall())
        for row in rows:
            _attach_names(gtfs_names, row, "next_stop_id", "next_stop_name")
        return jsonify({"run_id": run_id, "buses": rows})

    @app.get("/api/v1/eta")
    def eta():
        run_id = latest_run_id(db())
        if not run_id:
            return jsonify({"run_id": None, "predictions": []})
        sql = """
          SELECT e.prediction_id, e.bus_id, e.route_id, e.target_stop_id,
                 e.predicted_eta_min, NULL AS interval_low_min, NULL AS interval_high_min,
                 e.model_name AS model, p.timestamp_utc
          FROM predictions e
          LEFT JOIN pings p ON p.prediction_id=e.prediction_id
          WHERE e.run_id=?
        """
        params: list = [run_id]
        bus_id = request.args.get("bus_id")
        if bus_id:
            sql += " AND e.bus_id=?"
            params.append(bus_id)
        sql += " ORDER BY p.timestamp_utc DESC LIMIT 500"
        rows = _as_dicts(db().execute(sql, params).fetchall())
        for row in rows:
            _attach_names(gtfs_names, row, "target_stop_id", "target_stop_name")
        return jsonify({"run_id": run_id, "predictions": rows})

    @app.get("/api/v1/alerts")
    def alerts():
        try:
            limit = max(1, min(500, int(request.args.get("limit", "100"))))
        except ValueError:
            return jsonify({"error": {"code": "invalid_request", "message": "limit must be an integer"}}), 400
        run_id = latest_run_id(db())
        if not run_id:
            return jsonify({"run_id": None, "alerts": []})
        route_id = request.args.get("route_id")
        sql = "SELECT alert_id, alert_type AS type, route_id, bus_id, related_bus_id, target_stop_id, timestamp_utc, severity, message FROM alerts WHERE run_id=?"
        params: list = [run_id]
        if route_id:
            sql += " AND route_id=?"
            params.append(route_id)
        sql += " ORDER BY timestamp_utc DESC LIMIT ?"
        params.append(limit)
        rows = _as_dicts(db().execute(sql, params).fetchall())
        for row in rows:
            _attach_names(gtfs_names, row, "target_stop_id", "target_stop_name")
        return jsonify({"run_id": run_id, "alerts": rows})

    @app.get("/api/v1/metrics")
    def metrics():
        run_id = latest_run_id(db())
        if not run_id:
            return jsonify({"run_id": None, "metrics": {}})
        rows = db().execute(
            "SELECT metric_name, metric_value, unit, partition_name, group_key FROM evaluation_metrics WHERE run_id=? ORDER BY metric_name",
            (run_id,),
        ).fetchall()
        run_row = db().execute(
            "SELECT created_at, config_json, simulator_version, gtfs_revision FROM runs WHERE run_id=?", (run_id,)
        ).fetchone()
        try:
            run_config = json.loads(run_row["config_json"]) if run_row else {}
        except (TypeError, ValueError):
            run_config = {}
        run_info = {
            "run_id": run_id,
            "created_at": run_row["created_at"] if run_row else None,
            "simulator_version": run_row["simulator_version"] if run_row else None,
            "gtfs_revision": run_row["gtfs_revision"] if run_row else None,
            **(run_config if isinstance(run_config, dict) else {}),
        }
        return jsonify({"run_id": run_id, "run": run_info, "metrics": {row["metric_name"]: {"value": row["metric_value"], "unit": row["unit"], "partition": row["partition_name"], "group": row["group_key"]} for row in rows}})

    @app.post("/api/v1/emissions/scenario")
    def emissions():
        payload = request.get_json(silent=True)
        if not isinstance(payload, dict):
            return jsonify({"error": {"code": "invalid_request", "message": "Request body must be a JSON object"}}), 400
        try:
            result = calculate_scenario(payload)
        except (ScenarioInputError, TypeError, ValueError) as exc:
            return jsonify({"error": {"code": "invalid_request", "message": str(exc)}}), 400
        return jsonify(result)

    return app
