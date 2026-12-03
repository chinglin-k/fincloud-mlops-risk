"""Score the UCI-schema sample with the local JSON model."""
import json
from pathlib import Path
import sys
sys.path.insert(0, str(Path(__file__).resolve().parent))
from score import score

if __name__ == "__main__":
    import argparse
    parser = argparse.ArgumentParser()
    parser.add_argument("--model", choices=["logistic", "gbm"], default="logistic")
    args = parser.parse_args()
    model = json.loads(Path(f"models/{args.model}_model.json").read_text())
    app = json.loads(Path("aws/sample_request.json").read_text())
    print(json.dumps(score(model, app), ensure_ascii=False))
