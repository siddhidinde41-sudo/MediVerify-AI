"""Train and evaluate the demonstration-only synthetic medicine risk classifier."""

import json
import os
from pathlib import Path

import joblib
import numpy as np
from sklearn.ensemble import RandomForestClassifier
from sklearn.metrics import accuracy_score, classification_report, confusion_matrix, f1_score, precision_score, recall_score
from sklearn.model_selection import train_test_split

from modules.ai_predictor import make_synthetic_data
from config import MODEL_PATH


def main():
    features, labels = make_synthetic_data()
    train_features, test_features, train_labels, test_labels = train_test_split(
        features, labels, test_size=0.25, random_state=42, stratify=labels
    )
    model = RandomForestClassifier(
        n_estimators=80,
        random_state=42,
        class_weight="balanced",
    )
    model.fit(train_features, train_labels)
    predictions = model.predict(test_features)

    os.makedirs(os.path.dirname(MODEL_PATH), exist_ok=True)
    joblib.dump(model, MODEL_PATH)

    reports_dir = Path(__file__).resolve().parent / "reports"
    reports_dir.mkdir(parents=True, exist_ok=True)
    class_names = sorted(np.unique(labels).tolist())
    metrics = {
        "dataset": "synthetic",
        "dataset_disclaimer": "These results measure only illustrative synthetic behavior and are not real-world counterfeit detection accuracy.",
        "seed": 42,
        "training_rows": len(train_features),
        "test_rows": len(test_features),
        "accuracy": float(accuracy_score(test_labels, predictions)),
        "precision_weighted": float(precision_score(test_labels, predictions, average="weighted", zero_division=0)),
        "recall_weighted": float(recall_score(test_labels, predictions, average="weighted", zero_division=0)),
        "f1_weighted": float(f1_score(test_labels, predictions, average="weighted", zero_division=0)),
        "confusion_matrix_labels": class_names,
        "confusion_matrix": confusion_matrix(test_labels, predictions, labels=class_names).tolist(),
    }
    (reports_dir / "model_metrics.json").write_text(json.dumps(metrics, indent=2), encoding="utf-8")
    (reports_dir / "classification_report.txt").write_text(
        classification_report(test_labels, predictions, labels=class_names, zero_division=0),
        encoding="utf-8",
    )
    print(json.dumps(metrics, indent=2))


if __name__ == "__main__":
    main()
