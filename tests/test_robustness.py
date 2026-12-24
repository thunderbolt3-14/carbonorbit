from __future__ import annotations

from pathlib import Path

import numpy as np
import pandas as pd
import pytest

from carbonorbit.robustness import _predict_selected


def frame():
    return pd.DataFrame({
        "route_id": ["r1", "r1"],
        "direction_id": ["0", "0"],
        "target_stop_id": ["s1", "s1"],
        "current_stop_index": [0, 1],
        "distance_to_next_stop_m": [600.0, 300.0],
        "speed_kmh": [36.0, 36.0],
        "hour_local": [8, 8],
        "actual_eta_min": [1.0, 0.5],
    })


class ConstantModel:
    def predict(self, features):
        assert list(features.columns) == [
            "route_id",
            "direction_id",
            "current_stop_index",
            "distance_to_next_stop_m",
            "speed_kmh",
            "hour_local",
        ]
        return np.full(len(features), 7.5)


def test_saved_normal_model_is_applied_unchanged():
    prediction = _predict_selected("RandomForest", ConstantModel(), Path("eta_model.joblib"), frame(), frame())
    assert list(prediction) == [7.5, 7.5]


def test_stale_saved_model_is_ignored_for_baseline_selection():
    historical = _predict_selected("HistoricalMean", ConstantModel(), Path("eta_model.joblib"), frame(), frame())
    assert list(historical) == [0.75, 0.75]


def test_baseline_selected_models_need_no_saved_file():
    historical = _predict_selected("HistoricalMean", None, Path("eta_model.joblib"), frame(), frame())
    assert list(historical) == [0.75, 0.75]
    moving = _predict_selected("MovingSpeed", None, Path("eta_model.joblib"), frame(), frame())
    assert np.allclose(moving, [1.0, 0.5])


@pytest.mark.parametrize("selected", ["Ridge", "RandomForest", "GradientBoosting"])
def test_learned_selected_model_without_saved_file_is_an_error(selected):
    with pytest.raises(FileNotFoundError, match="needs the saved model file"):
        _predict_selected(selected, None, Path("eta_model.joblib"), frame(), frame())
