import os
import pandas as pd
from sklearn.model_selection import train_test_split
from sklearn.preprocessing import StandardScaler    
import joblib

RAW_DATA_PATH = "data/endometriosis_data.csv"
OUTPUT_DIR = "data/processed"
TARGET_COL = "Endometriosis_Stage"

TIER1_DROP_COLS = ["CA_125_Level", "CRP_Level"]
TIER2_DROP_COLS = []

TEST_SIZE = 0.2
RANDOM_STATE = 42


def load_data(path: str = RAW_DATA_PATH) -> pd.DataFrame:
    df = pd.read_csv(path)
    print(f"Loaded {df.shape[0]} rows, {df.shape[1]} columns from {path}")
    print("\nFirst 5 rows of the loaded data:")
    print(df.head().to_string())
    print("\nColumn types:")
    print(df.dtypes.to_string())
    return df


def inspect_data(df: pd.DataFrame): 
  
    print("\n=== DATA INSPECTION ===")
    print(f"Shape: {df.shape[0]} rows x {df.shape[1]} columns")
    print(f"Duplicate rows: {df.duplicated().sum()}")

    print("\n--- Summary of values ---")
    print(df.describe().T.round(2).to_string())

    print("\n--- Missing (null) entries per column ---")
    print(df.isnull().sum().to_string())
    rows_with_nulls = df.index[df.isnull().any(axis=1)].tolist()
    if rows_with_nulls:
        print(f"Rows with missing values ({len(rows_with_nulls)}): {rows_with_nulls[:20]}")
    else:
        print("No missing values found in any row.")

    print("\n--- Outliers (IQR rule: below Q1 - 1.5*IQR or above Q3 + 1.5*IQR) ---")
    total_outliers = 0
    for col in df.select_dtypes(include="number").columns:
        if col == TARGET_COL:
            continue
        if df[col].nunique() <= 2:
            print(f"{col}: yes/no column, outlier check skipped")
            continue
        q1, q3 = df[col].quantile([0.25, 0.75])
        iqr = q3 - q1
        low, high = q1 - 1.5 * iqr, q3 + 1.5 * iqr
        mask = (df[col] < low) | (df[col] > high)
        n = int(mask.sum())
        total_outliers += n
        if n > 0:
            print(f"{col}: {n} outliers (normal range {low:.2f} to {high:.2f}); first row numbers: {df.index[mask].tolist()[:10]}")
        else:
            print(f"{col}: no outliers (normal range {low:.2f} to {high:.2f})")
    print(f"Total outlier values flagged: {total_outliers} (reported only, not removed)")
 

def drop_columns(df_raw: pd.DataFrame, drop_cols: list) -> pd.DataFrame:
   
    cols_present = [c for c in drop_cols if c in df_raw.columns]
    df = df_raw.drop(columns=cols_present)
    print(f"  After dropping columns {cols_present}: {df.shape[0]} rows, {df.shape[1]} columns (including the target)")

    n_missing_target = int(df[TARGET_COL].isnull().sum())
    if n_missing_target > 0:
        print(f"  Warning: {n_missing_target} rows have a missing target and were removed.")
        df = df.dropna(subset=[TARGET_COL])
    return df


def split_data(df: pd.DataFrame):
    X = df.drop(columns=[TARGET_COL])
    y = df[TARGET_COL]

    is_binary = y.nunique() <= 2

    X_train, X_test, y_train, y_test = train_test_split(
        X, y,
        test_size=TEST_SIZE,
        random_state=RANDOM_STATE,
        stratify=y,
    )
    print(f"  Split: {len(X_train)} training rows, {len(X_test)} test rows ({TEST_SIZE:.0%} kept for testing)")

    if is_binary:
        print(f"  Proportion of positive class (Target) - training: {y_train.mean():.3f}, test: {y_test.mean():.3f}")
    else:
        print("  Class distribution (training):\n", y_train.value_counts(normalize=True).round(3).to_string())
        print("  Class distribution (test):\n", y_test.value_counts(normalize=True).round(3).to_string())

    return X_train, X_test, y_train, y_test


def clean_and_impute_data(X_train: pd.DataFrame, X_test: pd.DataFrame):
    
    X_train = X_train.copy()
    X_test = X_test.copy()

    n_missing_train = int(X_train.isnull().sum().sum())
    n_missing_test = int(X_test.isnull().sum().sum())
    print(f"  Missing values before imputing - training: {n_missing_train}, test: {n_missing_test}")

    num_cols = X_train.select_dtypes(include="number").columns
    cat_cols = X_train.select_dtypes(exclude="number").columns

    if len(num_cols) > 0:
        train_medians = X_train[num_cols].median()
        X_train[num_cols] = X_train[num_cols].fillna(train_medians)
        X_test[num_cols] = X_test[num_cols].fillna(train_medians)

    if len(cat_cols) > 0:
        train_modes = X_train[cat_cols].mode().reindex([0]).iloc[0].fillna("Unknown")
        X_train[cat_cols] = X_train[cat_cols].fillna(train_modes)
        X_test[cat_cols] = X_test[cat_cols].fillna(train_modes)

    return X_train, X_test


def encode_categoricals(X_train: pd.DataFrame, X_test: pd.DataFrame):
   
    cat_cols = X_train.select_dtypes(exclude="number").columns.tolist()
    if not cat_cols:
        return X_train, X_test

    print(f"  One-hot encoding categorical columns: {cat_cols}")
    X_train = pd.get_dummies(X_train, columns=cat_cols, dtype=int)
    X_test = pd.get_dummies(X_test, columns=cat_cols, dtype=int)
    X_test = X_test.reindex(columns=X_train.columns, fill_value=0)
    return X_train, X_test


def scale_features(X_train: pd.DataFrame, X_test: pd.DataFrame, cols_to_scale: list):
   
    scaler = StandardScaler()

    X_train_scaled = X_train.copy()
    X_test_scaled = X_test.copy()

    X_train_scaled[cols_to_scale] = scaler.fit_transform(X_train[cols_to_scale])
    X_test_scaled[cols_to_scale] = scaler.transform(X_test[cols_to_scale])

    print(f"  Scaling check - training data: mean {X_train_scaled[cols_to_scale].values.mean():.3f}, std {X_train_scaled[cols_to_scale].values.std():.3f}")
    print(f"  Scaling check - test data: mean {X_test_scaled[cols_to_scale].values.mean():.3f}, std {X_test_scaled[cols_to_scale].values.std():.3f}")

    return X_train_scaled, X_test_scaled, scaler


def save_outputs(X_train, X_test, y_train, y_test, scaler, feature_names, out_dir):
    os.makedirs(out_dir, exist_ok=True)

    pd.DataFrame(X_train, columns=feature_names).to_csv(f"{out_dir}/X_train.csv", index=False)
    pd.DataFrame(X_test, columns=feature_names).to_csv(f"{out_dir}/X_test.csv", index=False)
    y_train.to_csv(f"{out_dir}/y_train.csv", index=False)
    y_test.to_csv(f"{out_dir}/y_test.csv", index=False)
    joblib.dump(scaler, f"{out_dir}/scaler.pkl")

    print(f"  -> saved to '{out_dir}/' ({len(feature_names)} features: {feature_names})")
    print(f"  Files saved: {sorted(os.listdir(out_dir))}")
    check = pd.read_csv(f"{out_dir}/X_train.csv")
    print(f"  Reload test: X_train.csv has {check.shape[0]} rows and {check.shape[1]} columns")


def build_tier(df_raw: pd.DataFrame, drop_cols: list, tier_name: str):
    print(f"\n--- Building {tier_name} ---")
    df = drop_columns(df_raw, drop_cols)

    X_train, X_test, y_train, y_test = split_data(df)

  
    X_train, X_test = clean_and_impute_data(X_train, X_test)

    numeric_cols = X_train.select_dtypes(include="number").columns.tolist()

    X_train, X_test = encode_categoricals(X_train, X_test)
    feature_names = X_train.columns.tolist()

    X_train_scaled, X_test_scaled, scaler = scale_features(X_train, X_test, numeric_cols)
    out_dir = f"{OUTPUT_DIR}/{tier_name}"
    save_outputs(X_train_scaled, X_test_scaled, y_train, y_test, scaler, feature_names, out_dir)


def main():
    df_raw = load_data()
    inspect_data(df_raw)

    build_tier(df_raw, TIER1_DROP_COLS, "tier1")
    build_tier(df_raw, TIER2_DROP_COLS, "tier2")


if __name__ == "__main__":
    main()