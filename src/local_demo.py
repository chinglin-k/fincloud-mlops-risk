"""Score the UCI-schema sample with the local JSON model, then (optionally)
record a simulated credit officer review, mirroring the Lambda flow offline."""
import json
from pathlib import Path
import sys
import uuid
sys.path.insert(0, str(Path(__file__).resolve().parent))
from score import FINAL_DECISIONS, review_outcome, score, validate_review

if __name__ == "__main__":
    import argparse
    parser = argparse.ArgumentParser()
    parser.add_argument("--model", choices=["logistic", "gbm", "lgbm"], default="logistic")
    parser.add_argument("--input", default="aws/sample_request.json")
    parser.add_argument("--officer-decision", choices=FINAL_DECISIONS,
                        help="Simulate the credit officer's final decision")
    parser.add_argument("--reason", default="demo review")
    args = parser.parse_args()
    model = json.loads(Path(f"models/{args.model}_model.json").read_text())
    app = json.loads(Path(args.input).read_text())
    result = {"request_id": str(uuid.uuid4()), **score(model, app)}
    print(json.dumps(result, ensure_ascii=False, indent=2))
    if args.officer_decision:
        review = validate_review({"request_id": result["request_id"], "officer_id": "officer-demo",
                                  "final_decision": args.officer_decision, "reason": args.reason})
        result.update(review_status="REVIEWED", final_decision=review["final_decision"],
                      officer_id=review["officer_id"], review_reason=review["reason"],
                      review_outcome=review_outcome(result["recommendation"], review["final_decision"]))
        print("Officer review recorded:")
        print(json.dumps({k: result[k] for k in ["request_id", "recommendation", "review_status",
                                                  "final_decision", "officer_id", "review_outcome"]}, indent=2))
