"""A small synthetic-data classifier for demonstration-only risk scoring."""

import logging
import os

import joblib
import numpy as np
from sklearn.ensemble import RandomForestClassifier

from config import MODEL_PATH


FEATURE_NAMES = (
    "ocr_confidence",
    "barcode_present",
    "barcode_match",
    "name_match_score",
    "batch_match",
    "manufacturer_match",
    "expiry_valid",
    "expiry_match",
)
_model = None


def make_synthetic_data(seed=42, count=500):
    """Create reproducible demonstration data shared by training and evaluation."""
    random = np.random.default_rng(seed)
    features = random.random((count, len(FEATURE_NAMES)))
    scores = (
        0.18 * features[:, 0]
        + 0.12 * features[:, 1]
        + 0.12 * features[:, 2]
        + 0.20 * features[:, 3]
        + 0.15 * features[:, 4]
        + 0.10 * features[:, 5]
        + 0.07 * features[:, 6]
        + 0.06 * features[:, 7]
    )
    labels = np.where(
        scores > 0.72,
        "genuine",
        np.where(scores < 0.24, "fake", np.where(features[:, 3] < 0.2, "unknown", "suspicious")),
    )
    return features, labels


def extract_features(medicine_data, ocr_confidence, barcode_present):
    """Build the fixed feature vector used only for synthetic ML risk assessment."""
    barcode_match = medicine_data.get("barcode_match")
    return [
        max(0.0, min(float(ocr_confidence) / 100.0, 1.0)),
        1.0 if barcode_present else 0.0,
        1.0 if barcode_match is True else (0.0 if barcode_match is False else 0.5),
        max(0.0, min(float(medicine_data.get("name_match_score", 0.0)), 1.0)),
        1.0 if medicine_data.get("batch_match") else 0.0,
        1.0 if medicine_data.get("manufacturer_match") else 0.0,
        1.0 if medicine_data.get("expiry_valid") else 0.0,
        1.0 if medicine_data.get("expiry_match") else 0.0,
    ]


def train_model():
    """Train and persist a deterministic model on illustrative synthetic examples."""
    global _model
    features, labels = make_synthetic_data()
    _model = RandomForestClassifier(n_estimators=80, random_state=42, class_weight="balanced")
    _model.fit(features, labels)
    try:
        os.makedirs(os.path.dirname(MODEL_PATH), exist_ok=True)
        joblib.dump(_model, MODEL_PATH)
    except OSError as error:
        # Prediction remains available in memory if this environment is read-only.
        logging.getLogger(__name__).warning("Could not save the trained model: %s", error)
    return _model


def _get_model():
    global _model
    if _model is not None:
        return _model
    try:
        if os.path.isfile(MODEL_PATH):
            _model = joblib.load(MODEL_PATH)
            if getattr(_model, "n_features_in_", len(FEATURE_NAMES)) != len(FEATURE_NAMES):
                _model = train_model()
        else:
            _model = train_model()
    except Exception as error:
        logging.getLogger(__name__).warning(
            "Could not load the saved model; training a replacement: %s",
            error,
        )
        _model = train_model()
    return _model


def predict(features):
    """Return a predicted status and its model probability as a percentage."""
    values = np.asarray(features, dtype=float).reshape(1, -1)
    if values.shape[1] != len(FEATURE_NAMES):
        raise ValueError(f"The classifier requires exactly {len(FEATURE_NAMES)} features.")
    if not np.isfinite(values).all():
        raise ValueError("Classifier features must all be finite numbers.")
    model = _get_model()
    probabilities = model.predict_proba(values)[0]
    index = int(np.argmax(probabilities))
    return {
        "status": str(model.classes_[index]),
        "confidence": round(float(probabilities[index]) * 100, 2),
    }
