"""AWS Lambda: score an application or record a credit officer's review.

Scoring loads the pinned model JSON from S3, returns PD + a *recommendation* with
per-application factor contributions, and writes a PENDING_OFFICER_REVIEW audit
record to DynamoDB. The model never makes the final credit decision.

A review event ``{"action": "review", "request_id", "officer_id",
"final_decision", "reason"}`` lets a credit officer confirm or override the
recommendation. The update is conditional, so each case is decided only once.
"""
import hashlib, json, os, time, uuid
import boto3
from score import PENDING, review_outcome, score, validate_review

s3 = boto3.client("s3")
ddb = boto3.resource("dynamodb")
_MODEL = None


def _model():
    global _MODEL
    if _MODEL is None:
        args = {"Bucket": os.environ["MODEL_BUCKET"], "Key": os.environ.get("MODEL_KEY", "models/logistic_model.json")}
        if os.environ.get("MODEL_VERSION_ID"):
            args["VersionId"] = os.environ["MODEL_VERSION_ID"]
        obj = s3.get_object(**args)
        data = obj["Body"].read()
        if os.environ.get("MODEL_SHA256") and hashlib.sha256(data).hexdigest() != os.environ["MODEL_SHA256"]:
            raise ValueError("Model checksum mismatch")
        _MODEL = json.loads(data)
    return _MODEL


def _table():
    return ddb.Table(os.environ.get("AUDIT_TABLE", "risk_score_audit"))


def _review(event):
    review = validate_review(event)
    table = _table()
    record = table.get_item(Key={"request_id": review["request_id"]}).get("Item")
    if not record:
        return {"statusCode": 404, "body": json.dumps({"error": "Unknown request_id"})}
    if record.get("review_status") != PENDING:
        return {"statusCode": 409, "body": json.dumps({"error": "Case already reviewed"})}
    outcome = review_outcome(record.get("recommendation"), review["final_decision"])
    table.update_item(
        Key={"request_id": review["request_id"]},
        UpdateExpression="SET review_status = :done, final_decision = :d, officer_id = :o, "
                         "review_reason = :r, review_outcome = :c, reviewed_ts = :t",
        ConditionExpression="review_status = :pending",
        ExpressionAttributeValues={":done": "REVIEWED", ":d": review["final_decision"], ":o": review["officer_id"],
                                   ":r": review["reason"], ":c": outcome, ":t": int(time.time()), ":pending": PENDING})
    return {"statusCode": 200, "body": json.dumps({"request_id": review["request_id"], "review_status": "REVIEWED",
                                                   "final_decision": review["final_decision"], "review_outcome": outcome})}


def handler(event, context):
    app = json.loads(event["body"]) if "body" in event else event
    if app.get("action") == "review":
        return _review(app)
    result = score(_model(), app)
    result["request_id"] = str(uuid.uuid4())
    result["release_id"] = os.environ.get("RELEASE_ID", "unmanaged")
    result["lambda_version"] = getattr(context, "function_version", "$LATEST")
    item = {"ts": int(time.time()), **result, "pd": str(result["pd"]),
            "top_factors": ",".join(result["top_factors"]),
            "factor_contributions": json.dumps(result["factor_contributions"])}
    _table().put_item(Item=item)
    return {"statusCode": 200, "body": json.dumps(result)}
