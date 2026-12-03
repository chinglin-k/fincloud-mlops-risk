"""Collect cloud evidence after a Learner Lab deployment (final-report item 8).

Runs Athena queries and records their Query IDs, lists the S3 layer paths,
reads the live Lambda alias, scores the sample request, records a simulated
credit officer review, and reads both audit states back from DynamoDB.
Writes docs/final/evidence/cloud_evidence_<UTC time>.json and .md.

Usage (CloudShell or a shell with Learner Lab credentials):
    python -m aws.collect_evidence [--region us-east-1]
"""
import argparse
from datetime import datetime, timezone
import json
from pathlib import Path
import time

import boto3

ROOT = Path(__file__).resolve().parents[1]
QUERIES = {
    "row_count_and_default_rate":
        "SELECT COUNT(*) AS n, SUM(default_next_month) AS defaults, "
        "ROUND(AVG(default_next_month) * 100, 2) AS default_rate_pct FROM fincloud_risk.features",
    "default_rate_by_latest_repayment_status":
        "SELECT pay_0, COUNT(*) AS n, ROUND(AVG(default_next_month) * 100, 2) AS default_rate_pct "
        "FROM fincloud_risk.features GROUP BY pay_0 ORDER BY pay_0",
}


def athena(client, sql, output):
    qid = client.start_query_execution(QueryString=sql, ResultConfiguration={"OutputLocation": output})["QueryExecutionId"]
    for _ in range(90):
        info = client.get_query_execution(QueryExecutionId=qid)["QueryExecution"]
        state = info["Status"]["State"]
        if state in ("SUCCEEDED", "FAILED", "CANCELLED"):
            break
        time.sleep(2)
    rows = []
    if state == "SUCCEEDED":
        data = client.get_query_results(QueryExecutionId=qid)["ResultSet"]["Rows"]
        rows = [[c.get("VarCharValue") for c in r["Data"]] for r in data]
    return {"query_execution_id": qid, "state": state, "sql": sql, "rows": rows,
            "data_scanned_bytes": info.get("Statistics", {}).get("DataScannedInBytes"),
            "engine_ms": info.get("Statistics", {}).get("EngineExecutionTimeInMillis"),
            "output_location": info.get("ResultConfiguration", {}).get("OutputLocation")}


def invoke(lam, payload):
    out = lam.invoke(FunctionName="risk-score", Qualifier="live", Payload=json.dumps(payload).encode())
    return json.loads(out["Payload"].read()), out.get("ExecutedVersion")


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--region", default="us-east-1")
    parser.add_argument("--out", type=Path, default=ROOT / "docs/final/evidence")
    args = parser.parse_args()
    session = boto3.Session(region_name=args.region)
    account = session.client("sts").get_caller_identity()["Account"]
    bucket = f"fincloud-mlops-risk-{account}"
    s3, lam = session.client("s3"), session.client("lambda")
    table = session.resource("dynamodb").Table("risk_score_audit")
    now = datetime.now(timezone.utc)
    evidence = {"collected_at_utc": now.isoformat(timespec="seconds"), "region": args.region, "bucket": bucket}

    evidence["s3_paths"] = sorted(
        f"s3://{bucket}/{o['Key']}" for prefix in ["raw/", "processed/", "curated/"]
        for o in s3.list_objects_v2(Bucket=bucket, Prefix=prefix).get("Contents", []))
    releases = s3.list_objects_v2(Bucket=bucket, Prefix="releases/risk-score/live/").get("Contents", [])
    evidence["release_manifests"] = sorted(f"s3://{bucket}/{o['Key']}" for o in releases if o["Key"].endswith("manifest.json"))
    evidence["s3_versioning"] = s3.get_bucket_versioning(Bucket=bucket).get("Status")
    evidence["s3_encryption"] = s3.get_bucket_encryption(Bucket=bucket)["ServerSideEncryptionConfiguration"]["Rules"][0]["ApplyServerSideEncryptionByDefault"]["SSEAlgorithm"]

    ath = session.client("athena")
    output = f"s3://{bucket}-athena-results/evidence/"
    evidence["athena"] = {name: athena(ath, sql, output) for name, sql in QUERIES.items()}

    alias = lam.get_alias(FunctionName="risk-score", Name="live")
    evidence["lambda_alias"] = {"name": "live", "function_version": alias["FunctionVersion"],
                                "description": alias.get("Description")}
    sample = json.loads((ROOT / "aws/sample_request.json").read_text())
    scored, executed = invoke(lam, sample)
    body = json.loads(scored["body"])
    evidence["score"] = {"executed_version": executed, "response": body}
    pending = table.get_item(Key={"request_id": body["request_id"]}).get("Item", {})
    review = {"action": "review", "request_id": body["request_id"], "officer_id": "officer-demo",
              "final_decision": "DECLINE", "reason": "evidence run: simulated officer review"}
    reviewed, _ = invoke(lam, review)
    final = table.get_item(Key={"request_id": body["request_id"]}).get("Item", {})
    evidence["officer_review"] = {"response": json.loads(reviewed["body"]),
                                  "audit_before": {k: pending.get(k) for k in ["review_status", "recommendation", "final_decision"]},
                                  "audit_after": {k: final.get(k) for k in ["review_status", "recommendation", "final_decision",
                                                                             "officer_id", "review_outcome"]}}

    args.out.mkdir(parents=True, exist_ok=True)
    stamp = now.strftime("%Y%m%dT%H%M%SZ")
    (args.out / f"cloud_evidence_{stamp}.json").write_text(json.dumps(evidence, indent=2, default=str) + "\n")
    lines = [f"# Cloud evidence {evidence['collected_at_utc']}", "",
             f"- Region: `{args.region}`", f"- Bucket: `{bucket}` (versioning {evidence['s3_versioning']}, "
             f"encryption {evidence['s3_encryption']})",
             f"- Lambda alias `risk-score:live` -> version {alias['FunctionVersion']}", "", "## Athena", "",
             "| Query | Query ID | State | Result rows |", "|---|---|---|---|"]
    for name, q in evidence["athena"].items():
        lines.append(f"| {name} | `{q['query_execution_id']}` | {q['state']} | {len(q['rows']) - 1 if q['rows'] else 0} |")
    lines += ["", "## S3 paths", ""] + [f"- `{p}`" for p in evidence["s3_paths"] + evidence["release_manifests"]]
    lines += ["", "## Scoring and officer review", "", "```json",
              json.dumps({"score": body, "officer_review": evidence["officer_review"]}, indent=2, default=str), "```", ""]
    (args.out / f"cloud_evidence_{stamp}.md").write_text("\n".join(lines))
    print(f"Wrote {args.out}/cloud_evidence_{stamp}.md")


if __name__ == "__main__":
    main()
