"""Versioned Lambda/model releases with checked promotion and alias rollback.

Only the live alias serves managed traffic. $LATEST is a staging area.
"""
import argparse
import base64
from datetime import datetime, timezone
import hashlib
import io
import json
import math
import os
from pathlib import Path
import re
import sys
import uuid
import zipfile

import boto3
from botocore.exceptions import BotoCoreError, ClientError

ROOT = Path(__file__).resolve().parents[1]
RECOMMENDATIONS = {"RECOMMEND_APPROVE", "RECOMMEND_STANDARD_REVIEW", "RECOMMEND_ENHANCED_REVIEW"}
LEGACY_DECISIONS = {"AUTO_APPROVE", "MANUAL_REVIEW", "MANUAL_REVIEW_HIGH_RISK"}


# The LightGBM artifact has 658 trees (about 5 MB of JSON); TreeSHAP for one
# application takes about 0.3 s on a full vCPU. Lambda CPU scales with memory,
# so 1024 MB keeps a cold start plus one explanation well inside the timeout.
LAMBDA_SIZE = {"Timeout": 30, "MemorySize": 1024}
MODEL_KINDS = ("logistic", "gbm", "lgbm")


def digest(data):
    return hashlib.sha256(data).hexdigest()


def package():
    """Stable ZIP hash: timestamps must not change the package identity."""
    stream = io.BytesIO()
    with zipfile.ZipFile(stream, "w", zipfile.ZIP_DEFLATED) as archive:
        for name in ["lambda_function.py", "score.py", "features.py"]:
            item = zipfile.ZipInfo(name, date_time=(2020, 1, 1, 0, 0, 0))
            item.compress_type = zipfile.ZIP_DEFLATED
            archive.writestr(item, (ROOT / "src" / name).read_bytes())
    return stream.getvalue()


class Releases:
    def __init__(self, s3, functions, bucket, function="risk-score", alias="live", audit_table="risk_score_audit", role_arn=None):
        self.s3, self.functions = s3, functions
        self.bucket, self.function, self.alias = bucket, function, alias
        self.audit_table = audit_table
        self.role_arn = role_arn
        # Separate histories for each managed function / alias in the same bucket.
        self.prefix = f"releases/{function}/{alias}/"

    @staticmethod
    def optional(call, missing, **kwargs):
        try:
            return call(**kwargs)
        except ClientError as exc:
            if exc.response["Error"]["Code"] in missing:
                return None
            raise

    def current(self):
        result = self.optional(self.functions.get_alias, {"ResourceNotFoundException"},
                               FunctionName=self.function, Name=self.alias)
        if result and result.get("RoutingConfig", {}).get("AdditionalVersionWeights"):
            raise ValueError("Managed releases require an alias without weighted routing")
        return result

    @staticmethod
    def description(alias):
        if not alias:
            return {}
        try:
            value = json.loads(alias.get("Description", ""))
        except json.JSONDecodeError:
            raise ValueError("Existing alias is not managed; select a different --alias") from None
        if not isinstance(value, dict) or not value.get("release_id"):
            raise ValueError("Existing alias is not managed; select a different --alias")
        return value

    def wait(self):
        self.functions.get_waiter("function_updated_v2").wait(FunctionName=self.function)

    def config(self, version=None):
        args = {"FunctionName": self.function}
        if version:
            args["Qualifier"] = version
        return self.functions.get_function_configuration(**args)

    def object(self, key, version=None, bucket=None):
        args = {"Bucket": bucket or self.bucket, "Key": key}
        if version:
            args["VersionId"] = version
        return self.s3.get_object(**args)

    def write_new(self, key, data, content_type="application/json"):
        # Prevent even accidental overwrite by another release process.
        return self.s3.put_object(Bucket=self.bucket, Key=key, Body=data,
                                  ContentType=content_type, IfNoneMatch="*")

    def save_manifest(self, release):
        self.write_new(self.prefix + release["release_id"] + "/manifest.json",
                       json.dumps(release, indent=2).encode())

    def manifest(self, release_id):
        if not re.fullmatch(r"[A-Za-z0-9_-]+", release_id):
            raise ValueError("Invalid release ID")
        obj = self.object(self.prefix + release_id + "/manifest.json")
        record = json.loads(obj["Body"].read())
        if record["function"] != self.function or record["alias"] != self.alias or record["release_id"] != release_id:
            raise ValueError("Release belongs to another function or alias")
        return record

    def event(self, operation, status, before, after, detail=None):
        event = {"time": datetime.now(timezone.utc).isoformat(), "operation": operation,
                 "status": status, "from_release": before, "to_release": after, "detail": detail}
        key = self.prefix + "events/" + self.new_id("event") + ".json"
        self.write_new(key, json.dumps(event).encode())

    @staticmethod
    def new_id(kind):
        return datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ") + "-" + kind + "-" + uuid.uuid4().hex[:12]

    def store_model(self, release_id, data):
        key = self.prefix + release_id + "/model.json"
        obj = self.write_new(key, data)
        version = obj.get("VersionId")
        if not version or version == "null":
            raise ValueError("Enable S3 bucket versioning before deploying")
        return {"bucket": self.bucket, "key": key, "s3_version_id": version, "sha256": digest(data)}

    def verify(self, record):
        model = record["model"]
        obj = self.object(model["key"], model["s3_version_id"], model["bucket"])
        if digest(obj["Body"].read()) != model["sha256"]:
            raise ValueError("Stored model checksum mismatch")
        cfg = self.config(record["lambda_version"])
        if cfg["CodeSha256"] != record["code_sha256"]:
            raise ValueError("Published Lambda code checksum mismatch")
        env = cfg["Environment"]["Variables"]
        expected = self.model_env(record)
        if any(env.get(key) != value for key, value in expected.items()):
            raise ValueError("Published Lambda configuration does not match release manifest")

    @staticmethod
    def model_env(record):
        model = record["model"]
        return {"MODEL_BUCKET": model["bucket"], "MODEL_KEY": model["key"],
                "MODEL_VERSION_ID": model["s3_version_id"], "MODEL_SHA256": model["sha256"],
                "RELEASE_ID": record["release_id"]}

    def smoke(self, record, sample, qualifier=None):
        response = self.functions.invoke(FunctionName=self.function,
                                          Qualifier=qualifier or record["lambda_version"],
                                          Payload=json.dumps(sample).encode())
        payload = json.loads(response["Payload"].read())
        if response.get("FunctionError") or response.get("StatusCode") != 200 or payload.get("statusCode") != 200:
            raise ValueError(f"Lambda smoke test failed: {payload}")
        body = json.loads(payload["body"])
        if response.get("ExecutedVersion") != record["lambda_version"]:
            raise ValueError("Smoke test executed an unexpected Lambda version")
        if body.get("model_version") != record["model_version"]:
            raise ValueError("Smoke test returned an unexpected model version")
        if not isinstance(body.get("pd"), (int, float)) or not math.isfinite(body["pd"]) or not 0 <= body["pd"] <= 1:
            raise ValueError("Smoke test returned an invalid probability")
        if sample == record["smoke_sample"] and any(body.get(k) != v for k, v in record["expected_prediction"].items()):
            raise ValueError("Smoke test prediction does not match the saved local prediction")
        # Current releases return a recommendation pending officer review; releases
        # created before the human-in-the-loop change returned a legacy "decision".
        if body.get("recommendation") not in RECOMMENDATIONS and body.get("decision") not in LEGACY_DECISIONS:
            raise ValueError("Smoke test returned an invalid recommendation")
        if "recommendation" in body and body.get("final_decision") is not None:
            raise ValueError("Scoring must not return a final decision before officer review")
        if not record.get("legacy") and (body.get("release_id") != record["release_id"] or body.get("model_type") != record["model_type"]):
            raise ValueError("Smoke test returned an unexpected release or model type")
        return payload

    def promote(self, record, previous, sample, operation):
        before = self.description(previous).get("release_id")
        try:
            self.verify(record)
            self.smoke(record, sample)
        except Exception as failure:
            self.event(operation, "rejected", before, record["release_id"], str(failure))
            raise
        description = json.dumps({"release_id": record["release_id"], "previous_release_id": before}, separators=(",", ":"))
        self.event(operation, "prepared", before, record["release_id"])
        if previous:
            updated = self.functions.update_alias(FunctionName=self.function, Name=self.alias,
                       FunctionVersion=record["lambda_version"], Description=description,
                       RevisionId=previous["RevisionId"], RoutingConfig={"AdditionalVersionWeights": {}})
        else:
            updated = self.functions.create_alias(FunctionName=self.function, Name=self.alias,
                       FunctionVersion=record["lambda_version"], Description=description)
        try:
            result = self.smoke(record, sample, self.alias)
            self.event(operation, "succeeded", before, record["release_id"])
            return result
        except BaseException as failure:
            # Only undo OUR switch. A concurrent alias change must never be overwritten.
            try:
                if previous:
                    self.functions.update_alias(FunctionName=self.function, Name=self.alias,
                        FunctionVersion=previous["FunctionVersion"], Description=previous["Description"],
                        RevisionId=updated["RevisionId"], RoutingConfig={"AdditionalVersionWeights": {}})
                    restored = self.manifest(before)
                    self.smoke(restored, restored["smoke_sample"], self.alias)
                else:
                    # Keep a failed first release visible for explicit recovery, rather
                    # than deleting an alias that another operator may have changed.
                    raise RuntimeError("No previous release exists; no automatic recovery target")
            except Exception as recovery:
                raise RuntimeError(f"Promotion failed ({failure}); automatic recovery failed ({recovery}). Inspect status before retrying.") from recovery
            self.event(operation, "reverted", record["release_id"], before, str(failure))
            raise RuntimeError(f"Promotion failed; alias restored to {before}: {failure}") from failure

    def record(self, release_id, model, model_data, code_hash, sample, legacy=False):
        from src.score import score
        prediction = score(model_data, sample)
        return {"release_id": release_id, "created_at": datetime.now(timezone.utc).isoformat(),
                "function": self.function, "alias": self.alias,
                "model_type": model_data.get("model_type", "logistic"), "model_version": model_data["version"],
                "model": model, "code_sha256": code_hash, "legacy": legacy, "smoke_sample": sample,
                # Legacy (adopted) code may predate the recommendation field.
                "expected_prediction": {"pd": prediction["pd"]} if legacy else
                                       {"pd": prediction["pd"], "recommendation": prediction["recommendation"]}}

    def publish(self, record, expected_code):
        self.wait()
        cfg = self.config()
        env = cfg.get("Environment", {}).get("Variables", {})
        if cfg["CodeSha256"] != expected_code or any(env.get(k) != v for k, v in self.model_env(record).items()):
            raise ValueError("Concurrent function update detected; release was not published")
        published = self.functions.publish_version(FunctionName=self.function, CodeSha256=expected_code,
                    RevisionId=cfg["RevisionId"], Description=record["release_id"])
        record["lambda_version"] = published["Version"]
        # Published versions may briefly be Pending before they can be invoked.
        self.functions.get_waiter("function_active_v2").wait(FunctionName=self.function, Qualifier=record["lambda_version"])
        self.save_manifest(record)
        return record

    def adopt(self, cfg, sample):
        """Snapshot a pre-existing deployment before its first managed update."""
        env = dict(cfg.get("Environment", {}).get("Variables", {}))
        if not env.get("MODEL_BUCKET"):
            raise ValueError("Existing Lambda lacks MODEL_BUCKET; cannot snapshot it safely")
        old = self.object(env.get("MODEL_KEY", "models/logistic_model.json"),
                          env.get("MODEL_VERSION_ID"), env["MODEL_BUCKET"])
        data = old["Body"].read()
        release_id = self.new_id("baseline")
        record = self.record(release_id, self.store_model(release_id, data), json.loads(data), cfg["CodeSha256"], sample, legacy=True)
        env.update(self.model_env(record))
        self.functions.update_function_configuration(FunctionName=self.function, RevisionId=cfg["RevisionId"],
                                                     Environment={"Variables": env})
        self.publish(record, cfg["CodeSha256"])
        self.promote(record, None, sample, "adopt")
        return self.current()

    def deploy(self, kind, sample, baseline_sample=None):
        data = (ROOT / "models" / f"{kind}_model.json").read_bytes()
        model_data = json.loads(data)
        if model_data.get("model_type", "logistic") != kind:
            raise ValueError("Model type does not match requested deployment")
        # Validate the sample and artifact locally before changing AWS resources.
        from src.score import score
        score(model_data, sample)
        previous = self.current()
        previous_info = self.description(previous)
        if previous:
            previous_record = self.manifest(previous_info["release_id"])
            if previous_record["lambda_version"] != previous["FunctionVersion"]:
                raise ValueError("Live alias no longer matches its release manifest")
            self.verify(previous_record)
        cfg = self.optional(self.config, {"ResourceNotFoundException"})
        if cfg:
            self.wait()
            cfg = self.config()
            if not previous:
                previous = self.adopt(cfg, baseline_sample if baseline_sample is not None else sample)
        release_id = self.new_id(kind)
        reference = self.store_model(release_id, data)
        code = package()
        expected_code = base64.b64encode(hashlib.sha256(code).digest()).decode()
        record = self.record(release_id, reference, model_data, expected_code, sample)
        self.write_new(self.prefix + release_id + "/function.zip", code, "application/zip")
        env = dict(cfg.get("Environment", {}).get("Variables", {})) if cfg else {}
        env.update(self.model_env(record))
        env["AUDIT_TABLE"] = self.audit_table
        if cfg:
            # Refresh after adoption, and use revision checks for all mutations.
            cfg = self.config()
            self.functions.update_function_code(FunctionName=self.function, ZipFile=code, RevisionId=cfg["RevisionId"])
            self.wait()
            cfg = self.config()
            if cfg["CodeSha256"] != expected_code:
                raise ValueError("Concurrent function code update detected")
            env = {**cfg.get("Environment", {}).get("Variables", {}), **self.model_env(record), "AUDIT_TABLE": self.audit_table}
            self.functions.update_function_configuration(FunctionName=self.function, RevisionId=cfg["RevisionId"],
                  Environment={"Variables": env}, Runtime="python3.12", Handler="lambda_function.handler", **LAMBDA_SIZE)
        else:
            if not self.role_arn:
                raise ValueError("A role ARN is required to create a new function")
            self.functions.create_function(FunctionName=self.function, Runtime="python3.12", Handler="lambda_function.handler",
                    Role=self.role_arn, Code={"ZipFile": code}, **LAMBDA_SIZE,
                    Environment={"Variables": env})
            self.functions.get_waiter("function_active_v2").wait(FunctionName=self.function)
        self.publish(record, expected_code)
        return record, self.promote(record, previous, sample, "deploy")

    def rollback(self, sample=None, release_id=None):
        previous = self.current()
        if not previous:
            raise ValueError("No managed alias exists; deploy once before rolling back")
        current = self.description(previous)
        if self.manifest(current["release_id"])["lambda_version"] != previous["FunctionVersion"]:
            raise ValueError("Live alias no longer matches its release manifest")
        release_id = release_id or current.get("previous_release_id")
        if not release_id:
            raise ValueError("No previous release; use --release to select a recorded release")
        if release_id == current["release_id"]:
            raise ValueError("Requested release is already live")
        record = self.manifest(release_id)
        return record, self.promote(record, previous, sample if sample is not None else record["smoke_sample"], "rollback")

    def history(self):
        records, events = [], []
        pages = self.s3.get_paginator("list_objects_v2").paginate(Bucket=self.bucket, Prefix=self.prefix)
        for page in pages:
            for obj in page.get("Contents", []):
                if obj["Key"].endswith("/manifest.json"):
                    record = json.loads(self.object(obj["Key"])["Body"].read())
                    records.append(record)
                elif "/events/" in obj["Key"] and obj["Key"].endswith(".json"):
                    events.append(json.loads(self.object(obj["Key"])["Body"].read()))
        return {"releases": sorted(records, key=lambda r: r["created_at"], reverse=True),
                "events": sorted(events, key=lambda e: e["time"], reverse=True),
                "alias": self.current()}


def champion():
    """Model type selected by the promotion gate for the latest registry entry."""
    latest = json.loads((ROOT / "models/registry.json").read_text())[-1]
    if "promotion" not in latest:
        raise ValueError("Run `make promote` before deploying the champion")
    return latest["champion"]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--region", default=os.environ.get("AWS_REGION", "us-east-1"))
    parser.add_argument("--function", default="risk-score")
    parser.add_argument("--alias", default="live")
    parser.add_argument("--bucket")
    sub = parser.add_subparsers(dest="command", required=True)
    deploy = sub.add_parser("deploy")
    deploy.add_argument("--model", choices=["champion", *MODEL_KINDS], default="champion",
                        help="'champion' deploys the model selected by src/promote.py")
    deploy.add_argument("--baseline-input", type=Path, help="Sample for a legacy deployment with a different schema")
    rollback = sub.add_parser("rollback")
    rollback.add_argument("--release", help="Release ID; defaults to the previous live release")
    for command in [deploy, rollback]:
        command.add_argument("--input", type=Path, help="Smoke-test input; rollback defaults to the saved target sample")
        command.add_argument("--output", type=Path, default=Path("/tmp/out.json"))
    sub.add_parser("status")
    sub.add_parser("history")
    args = parser.parse_args()
    session = boto3.Session(region_name=args.region)
    account = session.client("sts").get_caller_identity()["Account"]
    manager = Releases(session.client("s3"), session.client("lambda"),
                       args.bucket or f"fincloud-mlops-risk-{account}", args.function, args.alias, role_arn=f"arn:aws:iam::{account}:role/LabRole")
    if args.command == "status":
        alias = manager.current()
        print(json.dumps({"alias": alias, "release": manager.manifest(manager.description(alias)["release_id"]) if alias else None}, indent=2, default=str))
    elif args.command == "history":
        print(json.dumps(manager.history(), indent=2))
    else:
        if args.command == "deploy":
            sample = json.loads((args.input or ROOT / "aws/sample_request.json").read_text())
            baseline_sample = json.loads(args.baseline_input.read_text()) if args.baseline_input else None
            kind = champion() if args.model == "champion" else args.model
            record, result = manager.deploy(kind, sample, baseline_sample)
        else:
            sample = json.loads(args.input.read_text()) if args.input else None
            record, result = manager.rollback(sample, args.release)
        args.output.write_text(json.dumps(result, indent=2) + "\n")
        print(json.dumps({"release_id": record["release_id"], "lambda_version": record["lambda_version"],
                          "invoke_target": f"{args.function}:{args.alias}", "result": result}, indent=2))


if __name__ == "__main__":
    try:
        main()
    except (BotoCoreError, ClientError, ValueError, RuntimeError, OSError) as exc:
        print(f"Release operation failed: {exc}", file=sys.stderr)
        sys.exit(1)
