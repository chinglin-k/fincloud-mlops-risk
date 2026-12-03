"""UCI 350 raw -> processed -> curated, with demographic attributes separated."""
import hashlib
import json
import os
from pathlib import Path
import pandas as pd

FEATURES = (["limit_bal", "pay_0"] + [f"pay_{i}" for i in range(2, 7)]
            + [f"bill_amt{i}" for i in range(1, 7)] + [f"pay_amt{i}" for i in range(1, 7)])
SENSITIVE = ["sex", "education", "marriage", "age"]
TARGET = "default_next_month"
NAMES = ["limit_bal", "sex", "education", "marriage", "age", "pay_0"] + [f"pay_{i}" for i in range(2, 7)] + [f"bill_amt{i}" for i in range(1, 7)] + [f"pay_amt{i}" for i in range(1, 7)]
RENAME = {f"X{i}": name for i, name in enumerate(NAMES, 1)}
RENAME.update({"ID": "customer_id", "Y": TARGET, "default payment next month": TARGET})


def to_processed(raw):
    df = raw.rename(columns=RENAME).copy()
    required = ["customer_id"] + NAMES + [TARGET]
    if missing := set(required) - set(df.columns):
        raise ValueError(f"Missing UCI columns: {sorted(missing)}")
    df = df[required].drop_duplicates()
    if df["customer_id"].duplicated().any():
        raise ValueError("Conflicting records for the same customer ID")
    for col in NAMES + [TARGET]:
        df[col] = pd.to_numeric(df[col], errors="raise")
    if df[required].isna().any().any() or not df[TARGET].isin([0, 1]).all():
        raise ValueError("UCI data must have complete fields and a binary target")
    # Preserve negative repayment codes and negative bill balances from the source.
    return df


def tokenize(cid, salt):
    return hashlib.sha256((salt + str(cid)).encode()).hexdigest()[:16]


def to_curated(proc, salt=None):
    salt = salt or os.environ.get("TOKEN_SALT", "demo-salt-change-me")
    df = proc.copy()
    df["customer_token"] = df["customer_id"].map(lambda cid: tokenize(cid, salt))
    return df[["customer_token"] + FEATURES + [TARGET]], df[["customer_token"] + SENSITIVE]


def main(raw_path="data/raw/uci_credit_card.csv", base="data"):
    raw = pd.read_csv(raw_path)
    proc = to_processed(raw)
    cur, fair = to_curated(proc)
    for layer in ["processed", "curated"]:
        Path(base, layer).mkdir(parents=True, exist_ok=True)
    proc.to_csv(Path(base, "processed/applications.csv"), index=False)
    cur.to_csv(Path(base, "curated/features.csv"), index=False)
    fair.to_csv(Path(base, "curated/fairness_attrs.csv"), index=False)
    # Random split is a reproducibility check, NOT evidence of temporal drift.
    from sklearn.model_selection import train_test_split
    reference, comparison = train_test_split(cur, test_size=0.25, random_state=42, stratify=cur[TARGET])
    reference.to_csv(Path(base, "curated/drift_reference.csv"), index=False)
    comparison.to_csv(Path(base, "curated/drift_comparison.csv"), index=False)
    report = {"dataset": "UCI 350", "rows": len(raw), "duplicates": int(raw.duplicated().sum()),
              "missing_values": int(raw.isna().sum().sum()), "rows_after_clean": len(cur),
              "default_rate": round(float(cur[TARGET].mean()), 4), "model_features": len(FEATURES)}
    Path("reports").mkdir(exist_ok=True)
    Path("reports/data_quality.json").write_text(json.dumps(report, indent=2))
    print(json.dumps(report))


if __name__ == "__main__":
    main()
