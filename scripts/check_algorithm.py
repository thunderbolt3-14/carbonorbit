"""Check the ETA models and event detectors on data already stored on disk.

No live feed is used. By default the stored synthetic run is trained and scored
again and the result is compared with the recorded evidence metrics.
"""

from __future__ import annotations

import argparse
import json
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from carbonorbit.analytics import evaluate_run  # noqa: E402

DEFAULT_RUN = "data/simulated/88d1eb4fc1efd6c1/normal"
DEFAULT_EXPECTED = "docs/report/evidence/88d1eb4fc1efd6c1/metrics.json"


def _resolve(path: str | Path) -> Path:
    value = Path(path)
    return value if value.is_absolute() else ROOT / value


def compare_metrics(actual: dict, expected: dict, tolerance: float = 1e-6) -> list[str]:
    problems: list[str] = []
    selected_actual = actual.get("selection", {}).get("selected_model")
    selected_expected = expected.get("selection", {}).get("selected_model")
    if selected_actual != selected_expected:
        problems.append(f"selected model: expected {selected_expected}, got {selected_actual}")
    expected_models = expected.get("test", {}).get("models", {})
    actual_models = actual.get("test", {}).get("models", {})
    for name, values in expected_models.items():
        if name not in actual_models:
            problems.append(f"model {name}: missing from check output")
            continue
        for metric in ("count", "mae_min", "rmse_min", "within_2min_pct"):
            want = values.get(metric)
            got = actual_models[name].get(metric)
            if want is None:
                continue
            if got is None or abs(got - want) > tolerance:
                problems.append(f"model {name} {metric}: expected {want}, got {got}")
    for event_type, values in expected.get("events", {}).items():
        actual_events = actual.get("events", {}).get(event_type, {})
        for metric in ("true_events", "alerts", "tp", "fp", "fn", "precision", "recall", "f1"):
            want = values.get(metric)
            got = actual_events.get(metric)
            if want is None:
                continue
            if got is None or abs(got - want) > tolerance:
                problems.append(f"event {event_type} {metric}: expected {want}, got {got}")
    expected_selection = expected.get("event_threshold_selection", {})
    actual_selection = actual.get("event_threshold_selection", {})
    for event_type, values in expected_selection.items():
        got_selection = actual_selection.get(event_type, {})
        want_threshold = values.get("selected_threshold")
        got_threshold = got_selection.get("selected_threshold")
        if want_threshold is not None and (got_threshold is None or abs(got_threshold - want_threshold) > tolerance):
            problems.append(f"event {event_type} selected threshold: expected {want_threshold}, got {got_threshold}")
        for metric in ("tp", "fp", "fn", "precision", "recall", "f1"):
            want = values.get("test_metrics", {}).get(metric)
            got = got_selection.get("test_metrics", {}).get(metric)
            if want is None:
                continue
            if got is None or abs(got - want) > tolerance:
                problems.append(f"event {event_type} selected-threshold {metric}: expected {want}, got {got}")
    return problems


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--run-dir",
        default=DEFAULT_RUN,
        help="Folder with pings.csv, eta_labels.csv and manifest.json (event files are optional)",
    )
    parser.add_argument(
        "--expected",
        default=DEFAULT_EXPECTED,
        help="Recorded metrics.json to compare with; use 'none' to only print the scores",
    )
    parser.add_argument("--output-dir", default=None, help="Keep evaluation outputs here instead of a temporary folder")
    parser.add_argument("--tolerance", type=float, default=1e-6)
    args = parser.parse_args()

    run_dir = _resolve(args.run_dir)
    for name in ("pings.csv", "eta_labels.csv", "manifest.json"):
        if not (run_dir / name).is_file():
            print(f"carbonOrbit check: missing {name} in {run_dir}", file=sys.stderr)
            return 2

    temporary = None
    if args.output_dir:
        output_dir = _resolve(args.output_dir)
        output_dir.mkdir(parents=True, exist_ok=True)
    else:
        temporary = tempfile.TemporaryDirectory()
        output_dir = Path(temporary.name)

    try:
        destination = evaluate_run(run_dir, output_dir)
        actual = json.loads((destination / "metrics.json").read_text(encoding="utf-8"))
        split = actual.get("split", {})
        print(f"run_dir={run_dir}")
        print(f"run_id={actual.get('run_id')}")
        print(
            "split="
            f"train {len(split.get('train_days', []))} / "
            f"validation {len(split.get('validation_days', []))} / "
            f"test {len(split.get('test_days', []))} days"
        )
        print(f"selected_model={actual.get('selection', {}).get('selected_model')}")
        print("test_models:")
        for name, values in actual.get("test", {}).get("models", {}).items():
            print(
                f"  {name}: MAE {values['mae_min']:.4f} min, RMSE {values['rmse_min']:.4f} min, "
                f"within_2min {values['within_2min_pct']:.2f}%, n={values['count']}"
            )
        for event_type, values in actual.get("events", {}).items():
            print(
                f"event {event_type} (default detector): F1 {values.get('f1', 0.0):.4f}, "
                f"TP {values.get('tp')}, FP {values.get('fp')}, FN {values.get('fn')}, "
                f"true_events {values.get('true_events')}"
            )
            selection = actual.get("event_threshold_selection", {}).get(event_type)
            if selection and selection.get("test_metrics"):
                scored = selection["test_metrics"]
                print(
                    f"event {event_type} (selected threshold {selection['selected_threshold']:g}): "
                    f"F1 {scored.get('f1', 0.0):.4f}, precision {scored.get('precision', 0.0):.4f}, "
                    f"recall {scored.get('recall', 0.0):.4f}, TP {scored.get('tp')}, "
                    f"FP {scored.get('fp')}, FN {scored.get('fn')}, true_events {scored.get('true_events')}"
                )

        if args.expected.lower() == "none":
            print("comparison=skipped")
            return 0
        expected_path = _resolve(args.expected)
        if not expected_path.is_file():
            print(f"comparison=skipped (no recorded metrics at {expected_path})")
            return 0
        expected = json.loads(expected_path.read_text(encoding="utf-8"))
        problems = compare_metrics(actual, expected, args.tolerance)
        if problems:
            print("result=FAIL")
            for problem in problems:
                print(f"  mismatch: {problem}")
            return 1
        print(f"result=PASS (matches {expected_path} within {args.tolerance})")
        return 0
    finally:
        if temporary is not None:
            temporary.cleanup()


if __name__ == "__main__":
    raise SystemExit(main())
