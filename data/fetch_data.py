"""Download UCI 350 once; cache original records, metadata and variable definitions."""
import argparse
import json
from pathlib import Path
from ucimlrepo import fetch_ucirepo


def fetch(out="data/raw", refresh=False):
    dest = Path(out)
    dest.mkdir(parents=True, exist_ok=True)
    csv = dest / "uci_credit_card.csv"
    if csv.exists() and not refresh:
        print(f"Using cached {csv}; pass --refresh to download again")
        return csv
    dataset = fetch_ucirepo(id=350)
    # Keep the original ID, 23 features and target together for traceability.
    dataset.data.original.to_csv(csv, index=False)
    (dest / "uci_metadata.json").write_text(json.dumps(dataset.metadata, indent=2, default=str))
    dataset.variables.to_csv(dest / "uci_variables.csv", index=False)
    print(f"Downloaded {len(dataset.data.features):,} rows -> {csv}")
    return csv


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--refresh", action="store_true")
    args = parser.parse_args()
    fetch(refresh=args.refresh)
