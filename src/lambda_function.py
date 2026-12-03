"""AWS Lambda: API/S3 trigger -> load model JSON from S3 -> return PD & decision, write audit record to DynamoDB."""
import hashlib, json, os, time, uuid
import boto3
from score import score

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


def handler(event, context):
    app = json.loads(event["body"]) if "body" in event else event
    result = score(_model(), app)
    result["release_id"] = os.environ.get("RELEASE_ID", "unmanaged")
    result["lambda_version"] = getattr(context, "function_version", "$LATEST")
    item = {"request_id": str(uuid.uuid4()), "ts": int(time.time()), **result,
            "pd": str(result["pd"]), "top_factors": ",".join(result["top_factors"])}
    ddb.Table(os.environ.get("AUDIT_TABLE", "risk_score_audit")).put_item(Item=item)
    return {"statusCode": 200, "body": json.dumps(result)}
