"""Bunching-rich scenario produces positive truth labels under the frozen rule."""

from __future__ import annotations

import hashlib
from zipfile import ZipFile

import pandas as pd

from carbonorbit.simulator import simulate


def write_feed(tmp_path):
    tables = {
        "routes.txt": "route_id,route_short_name,route_long_name,route_type\nr1,1,One,3\n",
        "trips.txt": (
            "route_id,service_id,trip_id,direction_id,shape_id\n"
            "r1,s1,t1,0,sh1\n"
            "r1,s1,t2,0,sh1\n"
        ),
        "stop_times.txt": (
            "trip_id,arrival_time,departure_time,stop_id,stop_sequence\n"
            "t1,08:00:00,08:00:00,s1,1\n"
            "t1,08:10:00,08:10:00,s2,2\n"
            "t1,08:20:00,08:20:00,s3,3\n"
            "t2,08:20:00,08:20:00,s1,1\n"
            "t2,08:30:00,08:30:00,s2,2\n"
            "t2,08:40:00,08:40:00,s3,3\n"
        ),
        "stops.txt": (
            "stop_id,stop_name,stop_lat,stop_lon\n"
            "s1,Start,13.0,77.0\n"
            "s2,Middle,13.05,77.05\n"
            "s3,End,13.1,77.1\n"
        ),
        "shapes.txt": (
            "shape_id,shape_pt_lat,shape_pt_lon,shape_pt_sequence\n"
            "sh1,13.0,77.0,1\nsh1,13.05,77.05,2\nsh1,13.1,77.1,3\n"
        ),
        "calendar.txt": (
            "service_id,monday,tuesday,wednesday,thursday,friday,saturday,sunday,start_date,end_date\n"
            "s1,1,1,1,1,1,1,1,20260101,20271231\n"
        ),
    }
    path = tmp_path / "feed.zip"
    with ZipFile(path, "w") as archive:
        for name, body in tables.items():
            archive.writestr(name, body)
    return path


def test_bunching_scenario_generates_truth_events_with_frozen_rule(tmp_path):
    archive = write_feed(tmp_path)
    config = {
        "project": {
            "name": "carbonOrbit-bunching-fixture",
            "simulator_version": "test",
            "timezone": "Asia/Kolkata",
            "gtfs_revision": "fixture",
            "gtfs_sha256": hashlib.sha256(archive.read_bytes()).hexdigest(),
            "gtfs_path": str(archive),
            "route_ids": ["r1"],
        },
        "simulation": {
            "seed": 20261207,
            "start_date": "2026-12-07",
            "days": 1,
            "ping_interval_seconds": 30,
            "gps_noise_std_m": 0.0,
            "speed_observation_factor_min": 1.0,
            "speed_observation_factor_max": 1.0,
            "ping_dropout_probability": 0.0,
            "delay_injection_probability": 0.0,
            "delay_minutes_min": 3.0,
            "delay_minutes_max": 12.0,
            "travel_time_factor_min": 1.0,
            "travel_time_factor_max": 1.0,
            "dwell_seconds_min": 0.0,
            "dwell_seconds_max": 0.0,
            "event_rules": {
                "delay_minutes": 5.0,
                "bunching_headway_ratio": 0.5,
                "delay_sensitivity_minutes": [3.0, 10.0],
                "bunching_sensitivity_ratios": [0.33, 0.75],
            },
        },
        "scenarios": {
            "bunching": {
                "bunching_injection_probability": 1.0,
                "bunching_fraction_min": 0.7,
                "bunching_fraction_max": 0.7,
                "bunching_max_headway_minutes": 60.0,
            }
        },
    }
    run_dir = simulate(config, "bunching", tmp_path / "simulated")
    labels = pd.read_csv(run_dir / "event_labels.csv")
    bunching = labels[labels.event_type == "bunching"]
    assert len(bunching) > 0
    assert (bunching.rule_version == "bunching-true-v1").all()
    assert set(bunching.route_id) == {"r1"}
    assert bunching.severity.max() <= 0.5
    manifest = pd.read_json(run_dir / "manifest.json", typ="series")
    assert manifest["bunching_injection"]["probability"] == 1.0
