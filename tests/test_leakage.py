"""Leakage checks required by the frozen evaluation plan (section 3)."""

from __future__ import annotations

import hashlib
from zipfile import ZipFile

import numpy as np
import pandas as pd
import pytest
from sklearn.exceptions import NotFittedError
from sklearn.utils.validation import check_is_fitted

from carbonorbit.analytics import _make_pipeline, chronological_days
from carbonorbit.simulator import simulate

STOP_TIMES = (
    "trip_id,arrival_time,departure_time,stop_id,stop_sequence\n"
    "t1,08:00:00,08:00:00,s1,1\n"
    "t1,08:10:00,08:10:00,s2,2\n"
)
SHAPE_POINTS = (
    "shape_id,shape_pt_lat,shape_pt_lon,shape_pt_sequence\n"
    "sh1,13.0,77.0,1\n"
    "sh1,13.05,77.05,2\n"
    "sh1,13.1,77.1,3\n"
)
# Diagnostic columns that must never reach a model feature table.
FORBIDDEN_FEATURE_COLUMNS = {
    "actual_eta_min",
    "actual_arrival_utc",
    "future_arrival_utc",
    "stop_truth",
    "delay_minutes",
    "is_delayed",
    "is_bunched",
    "event_id",
}


def write_feed(tmp_path):
    tables = {
        "routes.txt": "route_id,route_short_name,route_long_name,route_type\nr1,1,One,3\n",
        "trips.txt": "route_id,service_id,trip_id,direction_id,shape_id\nr1,s1,t1,0,sh1\n",
        "stop_times.txt": STOP_TIMES,
        "stops.txt": (
            "stop_id,stop_name,stop_lat,stop_lon\n"
            "s1,Start,13.0,77.0\n"
            "s2,End,13.1,77.1\n"
        ),
        "shapes.txt": SHAPE_POINTS,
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


def simulation_config(archive):
    digest = hashlib.sha256(archive.read_bytes()).hexdigest()
    return {
        "project": {
            "name": "carbonOrbit-leakage-fixture",
            "simulator_version": "test",
            "timezone": "Asia/Kolkata",
            "gtfs_revision": "fixture",
            "gtfs_sha256": digest,
            "gtfs_path": str(archive),
            "route_ids": ["r1"],
        },
        "simulation": {
            "seed": 7,
            "start_date": "2026-11-09",
            "days": 3,
            "ping_interval_seconds": 30,
            "gps_noise_std_m": 8.0,
            "speed_observation_factor_min": 0.75,
            "speed_observation_factor_max": 1.25,
            "ping_dropout_probability": 0.0,
            "delay_injection_probability": 0.0,
            "delay_minutes_min": 3.0,
            "delay_minutes_max": 12.0,
            "travel_time_factor_min": 0.85,
            "travel_time_factor_max": 1.25,
            "dwell_seconds_min": 8,
            "dwell_seconds_max": 40,
            "event_rules": {
                "delay_minutes": 5.0,
                "bunching_headway_ratio": 0.5,
                "delay_sensitivity_minutes": [3.0, 10.0],
                "bunching_sensitivity_ratios": [0.33, 0.75],
            },
        },
        "scenarios": {"normal": {}},
    }


@pytest.fixture(scope="module")
def fixture_run(tmp_path_factory):
    tmp_path = tmp_path_factory.mktemp("leakage")
    config = simulation_config(write_feed(tmp_path))
    run_dir = simulate(config, "normal", tmp_path / "simulated")
    return run_dir, config


def test_ping_table_carries_no_target_future_or_label_columns(fixture_run):
    run_dir, _ = fixture_run
    pings = pd.read_csv(run_dir / "pings.csv")
    labels = pd.read_csv(run_dir / "eta_labels.csv")
    assert not FORBIDDEN_FEATURE_COLUMNS & set(pings.columns)
    # The target lives in its own file and joins only on the row identifier.
    assert list(labels.columns) == ["prediction_id", "actual_eta_min"]
    assert not (FORBIDDEN_FEATURE_COLUMNS - {"actual_eta_min"}) & set(labels.columns)
    assert set(labels.prediction_id) <= set(pings.prediction_id)


def test_observed_speed_is_not_derived_from_realized_leg_duration(fixture_run):
    run_dir, config = fixture_run
    pings = pd.read_csv(run_dir / "pings.csv")
    settings = config["simulation"]
    # A speed reconstructed from the realized leg duration would be one constant
    # per leg. Observation-time speed varies ping to ping inside the declared
    # observation band around the scheduled leg speed.
    grouped = pings.groupby(["trip_id", "current_stop_index"])["speed_kmh"]
    assert grouped.nunique().min() > 1
    # Scheduled leg: 600 s over ~14.6 km, so ~87.6 km/h before the factor band.
    assert settings["speed_observation_factor_min"] < settings["speed_observation_factor_max"]
    assert (pings.speed_kmh > 0).all()
    assert pings.speed_kmh.between(60.0, 120.0).all()


def test_feature_frame_join_keeps_split_days_disjoint(fixture_run):
    run_dir, _ = fixture_run
    pings = pd.read_csv(run_dir / "pings.csv")
    labels = pd.read_csv(run_dir / "eta_labels.csv")
    frame = pings.merge(labels, on="prediction_id", how="inner", validate="one_to_one")
    frame["service_date"] = pd.to_datetime(frame["service_date"]).dt.date.astype(str)

    # Three simulated days are fewer than the declared 18/5/5 split.
    with pytest.raises(ValueError, match="Need 28 distinct service days"):
        chronological_days(frame)

    train, validation, test = chronological_days(frame, train_days=2, validation_days=1, test_days=0)
    train_days = set(train.service_date)
    validation_days = set(validation.service_date)
    assert train_days.isdisjoint(validation_days)
    assert not test.service_date.size
    assert max(train_days) < min(validation_days)
    # Splitting is by service day, so no trip instance is divided across
    # partitions; a GTFS trip_id may still recur on several service dates.
    assert not (
        set(zip(train.service_date, train.trip_id))
        & set(zip(validation.service_date, validation.trip_id))
    )


def test_preprocessing_is_fitted_on_training_rows_only():
    train = pd.DataFrame({
        "route_id": ["r1", "r1", "r2"],
        "direction_id": ["0", "0", "1"],
        "current_stop_index": [1, 2, 3],
        "distance_to_next_stop_m": [100.0, 200.0, 300.0],
        "speed_kmh": [10.0, 20.0, 30.0],
        "hour_local": [8, 9, 10],
    })
    validation = pd.DataFrame({
        "route_id": ["r1", "r2"],
        "direction_id": ["0", "1"],
        "current_stop_index": [1, 3],
        "distance_to_next_stop_m": [9000.0, 9000.0],
        "speed_kmh": [99.0, 99.0],
        "hour_local": [23, 23],
    })
    from sklearn.linear_model import Ridge

    model = _make_pipeline(Ridge(alpha=1.0))
    with pytest.raises(NotFittedError):
        check_is_fitted(model)

    model.fit(train, np.array([1.0, 2.0, 3.0]))
    scaler = (
        model.named_steps["features"]
        .named_transformers_["numeric"]
        .named_steps["scale"]
    )
    assert np.allclose(scaler.mean_, train[["current_stop_index", "distance_to_next_stop_m", "speed_kmh", "hour_local"]].mean().to_numpy())

    # Transforming unseen rows must not move the training-fitted statistics.
    before = scaler.mean_.copy()
    model.predict(validation)
    assert np.array_equal(before, scaler.mean_)
