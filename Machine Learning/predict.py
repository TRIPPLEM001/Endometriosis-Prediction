

import math
import argparse
import joblib
import numpy as np
import pandas as pd

from prediction_explanation import explain_pipeline

MODEL_DIR = "models"
TIER1_THRESHOLD = 0.5  # standard cutoff

TIER1_FIELDS = [
    "Age", "BMI", "Cycle_Length", "Age_of_Menarche",
    "Dysmenorrhea_Score", "Pelvic_Pain_Score", "Dyspareunia_Score",
    "Dyschezia_Score", "Urinary_Symptoms_Score", "Family_History",
    "Infertility_Status", "Mental_Health_Score",
]
TIER2_EXTRA_FIELDS = ["CA_125_Level", "CRP_Level"]

FEATURE_BOUNDS: dict[str, tuple[float, float]] = {
    "Age": (12, 65),
    "BMI": (12.0, 70.0),
    "Cycle_Length": (15, 90),
    "Age_of_Menarche": (8, 20),
    "Dysmenorrhea_Score": (0, 10),
    "Pelvic_Pain_Score": (0, 10),
    "Dyspareunia_Score": (0, 10),
    "Dyschezia_Score": (0, 10),
    "Urinary_Symptoms_Score": (0, 10),
    "Family_History": (0, 1),
    "Infertility_Status": (0, 1),
    "Mental_Health_Score": (0, 10),
    "CA_125_Level": (0.0, 5000.0),
    "CRP_Level": (0.0, 500.0),
}

INTEGER_FIELDS = {
    "Age",
    "Cycle_Length",
    "Age_of_Menarche",
    "Dysmenorrhea_Score",
    "Pelvic_Pain_Score",
    "Dyspareunia_Score",
    "Dyschezia_Score",
    "Urinary_Symptoms_Score",
    "Family_History",
    "Infertility_Status",
    "Mental_Health_Score",
}


def validate_patient_inputs(patient: dict) -> None:

    missing = [f for f in TIER1_FIELDS if patient.get(f) is None]
    if missing:
        raise ValueError(f"Missing required Tier 1 fields: {missing}")

    for feature, (low, high) in FEATURE_BOUNDS.items():
        if feature not in patient or patient[feature] is None:
            continue
        val = patient[feature]
        if isinstance(val, bool) and feature not in {"Family_History", "Infertility_Status"}:
            raise ValueError(f"{feature} must be numeric, got boolean.")
        try:
            num = float(val)
        except (TypeError, ValueError) as exc:
            raise ValueError(f"{feature} must be numeric, got {val!r}.") from exc
        if not math.isfinite(num):
            raise ValueError(f"{feature} must be a finite number.")
        if num < low or num > high:
            raise ValueError(f"{feature}={val} is out of valid range [{low}, {high}].")
        if feature in INTEGER_FIELDS and not num.is_integer():
            raise ValueError(f"{feature} must be a whole number, got {val!r}.")


def load_tier_bundle(tier_name: str):
   
    model_bundle = joblib.load(f"{MODEL_DIR}/{tier_name}_model.pkl")
    scaler = joblib.load(f"data/processed/{tier_name}/scaler.pkl")
    return model_bundle["model"], scaler, model_bundle["feature_names"]


def predict_with_tier(model, scaler, feature_names, patient: dict):
    
    row = pd.DataFrame([{f: patient[f] for f in feature_names}])
    row_scaled = pd.DataFrame(scaler.transform(row), columns=feature_names)
    proba = model.predict_proba(row_scaled)[0, 1]
    return proba


def run_pipeline(patient: dict, verbose: bool = True):
    
    validate_patient_inputs(patient)

    model1, scaler1, features1 = load_tier_bundle("tier1")
    proba1 = predict_with_tier(model1, scaler1, features1, patient)
    flagged = proba1 >= TIER1_THRESHOLD

    if verbose:
        print(f"\n[Tier 1] Home-symptom risk score: {proba1:.3f} "
              f"({'ELEVATED' if flagged else 'low'} risk, threshold={TIER1_THRESHOLD})")

    result = {
        "tier1_probability": proba1,
        "tier1_flagged": flagged,
        "tier2_probability": None,
        "recommendation": None,
        "explanation": None,
    }

    if not flagged:
        result["recommendation"] = (
            "Low home-symptom risk. No lab follow-up recommended at this time."
        )
        result["explanation"] = explain_pipeline(result, TIER1_THRESHOLD)
        if verbose:
            print(f"  -> {result['recommendation']}")
            print("\n" + result["explanation"])
        return result

    have_labs = all(f in patient and patient[f] is not None for f in TIER2_EXTRA_FIELDS)

    if not have_labs:
        result["recommendation"] = (
            "Elevated home-symptom risk. Recommend a mail-in CA-125/CRP "
            "finger-prick kit to refine this estimate before seeing a doctor."
        )
        result["explanation"] = explain_pipeline(result, TIER1_THRESHOLD)
        if verbose:
            print(f"  -> {result['recommendation']}")
            print("\n" + result["explanation"])
        return result

    model2, scaler2, features2 = load_tier_bundle("tier2")
    proba2 = predict_with_tier(model2, scaler2, features2, patient)
    result["tier2_probability"] = proba2
    result["recommendation"] = (
        "Tier 2 model indicates elevated predicted risk. Recommend seeing a doctor for clinical evaluation."
        if proba2 >= 0.5 else
        "Tier 2 model indicates lower predicted risk. Monitor symptoms and "
        "see a doctor if they persist or worsen."
    )

    result["explanation"] = explain_pipeline(result, TIER1_THRESHOLD)

    if verbose:
        print(f"[Tier 2] Refined risk score: {proba2:.3f}")
        print(f"  -> {result['recommendation']}")
        print("\n" + result["explanation"])

    return result


def prompt_float(label: str, field_name: str) -> float:
    low, high = FEATURE_BOUNDS[field_name]
    must_be_int = field_name in INTEGER_FIELDS
    while True:
        try:
            val = float(input(f"  {label}: ").strip())
            if not math.isfinite(val) or val < low or val > high:
                print(f"  Please enter a value between {low} and {high}.")
                continue
            if must_be_int and not val.is_integer():
                print("  Please enter a whole number.")
                continue
            return int(val) if must_be_int else val
        except ValueError:
            print("  Please enter a valid number.")


def prompt_optional_float(label: str, field_name: str) -> float | None:
    low, high = FEATURE_BOUNDS[field_name]
    while True:
        raw = input(f"  {label}: ").strip()
        if not raw:
            return None
        try:
            val = float(raw)
            if not math.isfinite(val) or val < low or val > high:
                print(f"  Please enter a value between {low} and {high} (or press Enter to skip).")
                continue
            return val
        except ValueError:
            print("  Please enter a valid number (or press Enter to skip).")


def prompt_int01(label: str) -> int:
    while True:
        val = input(f"  {label} (0 = no, 1 = yes): ").strip()
        if val in ("0", "1"):
            return int(val)
        print("  Please enter 0 or 1.")


def interactive_patient() -> dict:
    print("Enter Tier 1 (home) symptom info:")
    patient = {
        "Age": prompt_float("Age", "Age"),
        "BMI": prompt_float("BMI", "BMI"),
        "Cycle_Length": prompt_float("Cycle length (days)", "Cycle_Length"),
        "Age_of_Menarche": prompt_float("Age at first period", "Age_of_Menarche"),
        "Dysmenorrhea_Score": prompt_float("Dysmenorrhea (period pain) score, 0-10", "Dysmenorrhea_Score"),
        "Pelvic_Pain_Score": prompt_float("Pelvic pain score, 0-10", "Pelvic_Pain_Score"),
        "Dyspareunia_Score": prompt_float("Dyspareunia (pain during sex) score, 0-10", "Dyspareunia_Score"),
        "Dyschezia_Score": prompt_float("Dyschezia (painful bowel movements) score, 0-10", "Dyschezia_Score"),
        "Urinary_Symptoms_Score": prompt_float("Urinary symptoms score, 0-10", "Urinary_Symptoms_Score"),
        "Family_History": prompt_int01("Family history of endometriosis"),
        "Infertility_Status": prompt_int01("Current infertility"),
        "Mental_Health_Score": prompt_float("Mental health score, 0-10", "Mental_Health_Score"),
    }

    print("\n(Optional) If you already have CA-125/CRP lab results, enter them now.")
    print("Otherwise press Enter to skip - you'll be told if a mail-in kit is recommended.")
    patient["CA_125_Level"] = prompt_optional_float("CA-125 level (or press Enter to skip)", "CA_125_Level")
    patient["CRP_Level"] = prompt_optional_float("CRP level (or press Enter to skip)", "CRP_Level")

    return patient


DEMO_PATIENT_NO_LABS = {
    "Age": 29, "BMI": 24.5, "Cycle_Length": 26, "Age_of_Menarche": 12,
    "Dysmenorrhea_Score": 8, "Pelvic_Pain_Score": 7, "Dyspareunia_Score": 6,
    "Dyschezia_Score": 6, "Urinary_Symptoms_Score": 5, "Family_History": 1,
    "Infertility_Status": 1, "Mental_Health_Score": 4,
    "CA_125_Level": None, "CRP_Level": None,
}


def main():
    parser = argparse.ArgumentParser(description="Two-tier endometriosis risk prediction")
    parser.add_argument("--demo", action="store_true", help="Run on a built-in example patient")
    args = parser.parse_args()

    if args.demo:
        print("Running on demo patient (no lab values supplied)...")
        run_pipeline(DEMO_PATIENT_NO_LABS)
    else:
        patient = interactive_patient()
        run_pipeline(patient)


if __name__ == "__main__":
    main()