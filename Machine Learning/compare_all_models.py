import os
import joblib
import pandas as pd
from sklearn.model_selection import StratifiedKFold, cross_val_score
from sklearn.metrics import (
    accuracy_score, precision_score, recall_score, f1_score,
    roc_auc_score, confusion_matrix,
)
from train_model import make_candidate_models, PROCESSED_DIR, MODEL_DIR, RANDOM_STATE, N_FOLDS, TIERS

REPORT_DIR = "reports"
os.makedirs(REPORT_DIR, exist_ok=True)

rows = []


for tier in TIERS:
    print(f"\nLoading data for {tier}")
    d = f"{PROCESSED_DIR}/{tier}"
    Xtr = pd.read_csv(f"{d}/X_train.csv")
    ytr = pd.read_csv(f"{d}/y_train.csv").squeeze("columns")
    Xte = pd.read_csv(f"{d}/X_test.csv")
    yte = pd.read_csv(f"{d}/y_test.csv").squeeze("columns")

    print(f"  Training data: {Xtr.shape[0]} rows x {Xtr.shape[1]} columns, label counts {ytr.value_counts().to_dict()}")
    print(f"  Test data:     {Xte.shape[0]} rows x {Xte.shape[1]} columns, label counts {yte.value_counts().to_dict()}")
    print("  First 5 rows of the training data (scaled values, so they centre around 0):")
    print("  " + Xtr.head().round(3).to_string().replace("\n", "\n  "))

    cv = StratifiedKFold(n_splits=N_FOLDS, shuffle=True, random_state=RANDOM_STATE)
    for name, model in make_candidate_models().items():
        print(f"\n  Running {name} ...")
        # cross-validation on the training data only (used to choose the best model)
        cv_scores = cross_val_score(model, Xtr, ytr, cv=cv, scoring="roc_auc")
        cv_auc = cv_scores.mean()
        # train on all training data, then test on the held-out test data
        model.fit(Xtr, ytr)
        pred = model.predict(Xte)
        prob = model.predict_proba(Xte)[:, 1]
        tn, fp, fn, tp = confusion_matrix(yte, pred).ravel()

        print(f"    {N_FOLDS}-fold AUC scores: {[round(float(s), 4) for s in cv_scores]}")
        print(f"    Test counts: caught {tp}, missed {fn}, false alarms {fp}, correctly not flagged {tn}")

        rows.append({
            "Tier": tier,
            "Model": name,
            "CV AUC": round(cv_auc, 4),
            "Test Accuracy": round(accuracy_score(yte, pred), 4),
            "Precision": round(precision_score(yte, pred), 4),
            "Recall": round(recall_score(yte, pred), 4),
            "F1": round(f1_score(yte, pred), 4),
            "Test AUC": round(roc_auc_score(yte, prob), 4)
        })


df = pd.DataFrame(rows)
print("\n\nComparison results")

for tier in TIERS:
    t = df[df.Tier == tier].drop(columns="Tier").reset_index(drop=True)
    best = t.loc[t["CV AUC"].idxmax(), "Model"]
    print(f"\n=== {tier.upper()} ===")
    print(t.to_string(index=False))
    print(f"Best by cross-validation AUC: {best}")

    
    saved_name = joblib.load(f"{MODEL_DIR}/{tier}_model.pkl")["model_name"]
    status = "matches" if str(saved_name).strip().lower() == str(best).strip().lower() else "DIFFERS FROM"
    print(f"Consistency check: best model here ({best}) {status} the model saved by train_model.py ({saved_name})")


out_path = f"{REPORT_DIR}/model_comparison.csv"
df.to_csv(out_path, index=False)
check = pd.read_csv(out_path)
print(f"\nSaved table to {out_path}")
print(f"Reload test: {out_path} has {check.shape[0]} rows and {check.shape[1]} columns")