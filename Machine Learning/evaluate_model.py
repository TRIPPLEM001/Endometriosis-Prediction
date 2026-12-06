import os
import joblib
import numpy as np
import pandas as pd
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt

from sklearn.metrics import (
    accuracy_score,
    precision_score,
    recall_score,
    f1_score,
    roc_auc_score,
    roc_curve,
    confusion_matrix,
    classification_report,
)


PROCESSED_DIR = "data/processed"
MODEL_DIR = "models"
REPORT_DIR = "reports"

TIERS = ["tier1", "tier2"]


def load_test_data(tier_name: str):
    tier_dir = f"{PROCESSED_DIR}/{tier_name}"
    for file_name in ["X_test.csv", "y_test.csv"]:
        path = f"{tier_dir}/{file_name}"
        if not os.path.exists(path):
            raise FileNotFoundError(f"{path} not found. Run the preprocessing script first.")

    X_test = pd.read_csv(f"{tier_dir}/X_test.csv")
    y_test = pd.read_csv(f"{tier_dir}/y_test.csv").squeeze("columns")
    print(f"  Loaded test data: X_test {X_test.shape[0]} rows x {X_test.shape[1]} columns, y_test {len(y_test)} labels")
    print("  First 5 rows of X_test (scaled values, so they centre around 0):")
    print("  " + X_test.head().round(3).to_string().replace("\n", "\n  "))
    print(f"  Label counts in y_test: {y_test.value_counts().to_dict()}")
    return X_test, y_test


def load_model(tier_name: str):
    model_path = f"{MODEL_DIR}/{tier_name}_model.pkl"
    if not os.path.exists(model_path):
        raise FileNotFoundError(f"{model_path} not found. Run the training script first.")

    bundle = joblib.load(model_path)
    missing_keys = [k for k in ("model", "model_name", "feature_names") if k not in bundle]
    if missing_keys:
        raise KeyError(f"{model_path} is missing these entries: {missing_keys}")

    print(f"  Loaded model file: {model_path} ({bundle['model_name']})")
    return bundle["model"], bundle["model_name"], bundle["feature_names"]


def compute_metrics(model, X_test, y_test):
    y_pred = model.predict(X_test)
    y_proba = model.predict_proba(X_test)[:, 1]

    metrics = {
        "accuracy": accuracy_score(y_test, y_pred),
        "precision": precision_score(y_test, y_pred),
        "recall": recall_score(y_test, y_pred),
        "f1": f1_score(y_test, y_pred),
        "roc_auc": roc_auc_score(y_test, y_proba),
    }

    print(f"  Test set size: {len(y_test)} rows ({int(y_test.sum())} with endometriosis, {int((y_test == 0).sum())} without)")
    print("  Decision threshold: 0.5 (flag as endometriosis when probability is 0.5 or more)")
    print("  Test set metrics:")
    for name, value in metrics.items():
        print(f"    {name:<10} {value:.4f}")

    print("\n  Classification report:")
    report = classification_report(
        y_test, y_pred, target_names=["No Endometriosis", "Endometriosis"]
    )
    print("  " + report.replace("\n", "\n  "))

    return y_pred, y_proba, metrics


def print_confusion_counts(y_test, y_pred):
    tn, fp, fn, tp = confusion_matrix(y_test, y_pred).ravel()
    print("\n  Confusion matrix counts (test set):")
    print(f"    Correctly flagged (true positives):      {tp}")
    print(f"    Missed cases (false negatives):          {fn}")
    print(f"    False alarms (false positives):          {fp}")
    print(f"    Correctly not flagged (true negatives):  {tn}")


def print_sample_predictions(X_test, y_test, y_pred, y_proba, n=10):
    sample = pd.DataFrame({
        "row": X_test.index[:n],
        "actual": y_test.values[:n],
        "predicted": y_pred[:n],
        "probability": np.round(y_proba[:n], 3),
    })
    sample["correct"] = sample["actual"] == sample["predicted"]
    print(f"\n  First {n} test predictions (actual vs predicted):")
    print("  " + sample.to_string(index=False).replace("\n", "\n  "))


def print_importances(model, feature_names, top=12):
    if hasattr(model, "coef_"):
        importance = model.coef_[0]
    elif hasattr(model, "feature_importances_"):
        importance = model.feature_importances_
    else:
        return
    order = np.argsort(np.abs(importance))[::-1][:top]
    print(f"\n  Feature importance values (top {top} by size):")
    for i in order:
        print(f"    {feature_names[i]:<26} {importance[i]:+.4f}")


def plot_confusion_matrix(y_test, y_pred, title, out_path):
    cm = confusion_matrix(y_test, y_pred)
    fig, ax = plt.subplots(figsize=(5, 4))
    im = ax.imshow(cm, cmap="Blues")

    labels = ["No Endometriosis", "Endometriosis"]
    ax.set_xticks([0, 1])
    ax.set_yticks([0, 1])
    ax.set_xticklabels(labels)
    ax.set_yticklabels(labels)
    ax.set_xlabel("Predicted")
    ax.set_ylabel("Actual")
    ax.set_title(title)

    for i in range(2):
        for j in range(2):
            ax.text(j, i, str(cm[i, j]), ha="center", va="center",
                    color="white" if cm[i, j] > cm.max() / 2 else "black")

    fig.colorbar(im)
    fig.tight_layout()
    fig.savefig(out_path, dpi=150)
    plt.close(fig)


def plot_roc_curve(y_test, y_proba, auc, title, out_path):
    fpr, tpr, _ = roc_curve(y_test, y_proba)
    fig, ax = plt.subplots(figsize=(5, 4))
    ax.plot(fpr, tpr, label=f"AUC = {auc:.3f}")
    ax.plot([0, 1], [0, 1], linestyle="--", color="gray", label="Chance")
    ax.set_xlabel("False Positive Rate")
    ax.set_ylabel("True Positive Rate")
    ax.set_title(title)
    ax.legend()
    fig.tight_layout()
    fig.savefig(out_path, dpi=150)
    plt.close(fig)


def plot_feature_importance(model, model_name, feature_names, title, out_path):
    if hasattr(model, "coef_"):
        importance = model.coef_[0]
    elif hasattr(model, "feature_importances_"):
        importance = model.feature_importances_
    else:
        print("  Model has no coef_/feature_importances_ attribute; skipping plot.")
        return

    order = np.argsort(importance)
    fig, ax = plt.subplots(figsize=(7, 5))
    ax.barh(np.array(feature_names)[order], importance[order])
    ax.set_title(title)
    fig.tight_layout()
    fig.savefig(out_path, dpi=150)
    plt.close(fig)


def evaluate_tier(tier_name: str):
    print(f"\n=== {tier_name.upper()} ===")
    out_dir = f"{REPORT_DIR}/{tier_name}"
    os.makedirs(out_dir, exist_ok=True)

    X_test, y_test = load_test_data(tier_name)
    model, model_name, feature_names = load_model(tier_name)
    print(f"  Model: {model_name} | {len(feature_names)} features")

    if list(X_test.columns) == list(feature_names):
        print("  Feature check: test columns match the model's training features")
    else:
        print("  WARNING: test columns do not match the model's training features")

    y_pred, y_proba, metrics = compute_metrics(model, X_test, y_test)
    print_confusion_counts(y_test, y_pred)
    print_sample_predictions(X_test, y_test, y_pred, y_proba)
    print_importances(model, feature_names)

    plot_confusion_matrix(
        y_test, y_pred, f"{tier_name.capitalize()} Confusion Matrix",
        f"{out_dir}/confusion_matrix.png"
    )
    plot_roc_curve(
        y_test, y_proba, metrics["roc_auc"], f"{tier_name.capitalize()} ROC Curve",
        f"{out_dir}/roc_curve.png"
    )
    plot_feature_importance(
        model, model_name, feature_names, f"{tier_name.capitalize()} - {model_name} Importances",
        f"{out_dir}/feature_importance.png"
    )
    print(f"\n  Saved plots to '{out_dir}/': {sorted(os.listdir(out_dir))}")
    return model_name, metrics


def main():
    summary = []
    for tier_name in TIERS:
        model_name, metrics = evaluate_tier(tier_name)
        summary.append({"tier": tier_name, "model": model_name, **metrics})

    print("\n=== SUMMARY (held-out test set) ===")
    print(pd.DataFrame(summary).round(4).to_string(index=False))


if __name__ == "__main__":
    main()