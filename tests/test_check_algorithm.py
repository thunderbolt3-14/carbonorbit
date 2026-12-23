from __future__ import annotations

import importlib.util
import json
from pathlib import Path

import pandas as pd

from carbonorbit.analytics import evaluate_run

ROOT = Path(__file__).resolve().parents[1]


def write_supplied_run(root: Path) -> Path:
    """Write a small run folder using the same CSV layout as the simulator."""
    root.mkdir(parents=True, exist_ok=True)
    pings, labels = [], []
    for day in range(28):
        service_date = f"2026-11-{day + 1:02d}"
        for leg in range(4):
            prediction_id = f"p-{day}-{leg}"
            distance = 400.0 + 150.0 * leg
            speed = 18.0 + 2.0 * ((day + leg) % 5)
            eta = distance * 60.0 / (speed * 1000.0) + 0.05 * (day % 3)
            pings.append({
                "prediction_id": prediction_id,
                "timestamp_utc": f"{service_date}T08:{leg:02d}:00Z",
                "service_date": service_date,
                "route_id": "r1",
                "direction_id": "0",
                "current_stop_index": leg,
                "target_stop_id": "s2",
                "distance_to_next_stop_m": distance,
                "speed_kmh": speed,
                "hour_local": 8,
            })
            labels.append({"prediction_id": prediction_id, "actual_eta_min": eta})
    pd.DataFrame(pings).to_csv(root / "pings.csv", index=False)
    pd.DataFrame(labels).to_csv(root / "eta_labels.csv", index=False)
    manifest = {
        "run_id": "supplied-test",
        "event_rules": {
            "delay_minutes": 5.0,
            "bunching_headway_ratio": 0.5,
            "delay_sensitivity_minutes": [3.0, 10.0],
            "bunching_sensitivity_ratios": [0.33, 0.75],
        },
    }
    (root / "manifest.json").write_text(json.dumps(manifest), encoding="utf-8")
    return root


def test_evaluate_run_fits_and_scores_supplied_csv_data(tmp_path):
    run_dir = write_supplied_run(tmp_path / "supplied")
    destination = evaluate_run(run_dir, tmp_path / "out")
    metrics = json.loads((destination / "metrics.json").read_text(encoding="utf-8"))
    split = metrics["split"]
    assert (len(split["train_days"]), len(split["validation_days"]), len(split["test_days"])) == (18, 5, 5)
    assert metrics["selection"]["selected_model"] in {
        "HistoricalMean", "MovingSpeed", "Ridge", "RandomForest", "GradientBoosting",
    }
    assert set(metrics["test"]["models"]) == {
        "HistoricalMean", "MovingSpeed", "Ridge", "RandomForest", "GradientBoosting",
    }
    assert metrics["test"]["models"][metrics["selection"]["selected_model"]]["count"] == 20
    predictions = pd.read_csv(destination / "test_predictions.csv")
    assert len(predictions) == 20
    assert (predictions["predicted_eta_min"] > 0).all()


def load_check_script():
    spec = importlib.util.spec_from_file_location("check_algorithm", ROOT / "scripts" / "check_algorithm.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_check_comparison_detects_mismatches():
    module = load_check_script()
    expected = {
        "selection": {"selected_model": "RandomForest"},
        "test": {"models": {"RandomForest": {"count": 20, "mae_min": 0.20, "rmse_min": 0.50, "within_2min_pct": 95.0}}},
        "events": {"delay": {"true_events": 5, "alerts": 4, "tp": 4, "fp": 0, "fn": 1, "f1": 0.888}},
    }
    assert module.compare_metrics(expected, expected) == []
    changed = json.loads(json.dumps(expected))
    changed["test"]["models"]["RandomForest"]["mae_min"] = 0.25
    changed["events"]["delay"]["f1"] = 0.5
    problems = module.compare_metrics(changed, expected)
    assert len(problems) == 2
    assert any("mae_min" in problem for problem in problems)
    assert any("event delay f1" in problem for problem in problems)
