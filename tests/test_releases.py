"""Exercise real packaged scoring against in-memory AWS APIs; no AWS credentials."""
import base64
from copy import deepcopy
import hashlib
import io
import json
import os
from pathlib import Path
from types import ModuleType, SimpleNamespace
from unittest.mock import patch
import zipfile

from botocore.exceptions import ClientError
import pytest

from aws.release import Releases, ROOT, package


def error(code):
    return ClientError({"Error": {"Code": code, "Message": code}}, "test")


class S3:
    def __init__(self):
        self.objects = {}
        self.latest = {}

    def put_object(self, Bucket, Key, Body, **kwargs):
        if kwargs.get("IfNoneMatch") == "*" and (Bucket, Key) in self.latest:
            raise error("PreconditionFailed")
        version = str(len(self.objects) + 1)
        self.objects[Bucket, Key, version] = bytes(Body)
        self.latest[Bucket, Key] = version
        return {"VersionId": version}

    def get_object(self, Bucket, Key, VersionId=None):
        version = VersionId or self.latest.get((Bucket, Key))
        if (Bucket, Key, version) not in self.objects:
            raise error("NoSuchKey")
        return {"Body": io.BytesIO(self.objects[Bucket, Key, version]), "VersionId": version}

    def get_paginator(self, name):
        def paginate(Bucket, Prefix):
            return [{"Contents": [{"Key": key} for bucket, key in self.latest if bucket == Bucket and key.startswith(Prefix)]}]
        return SimpleNamespace(paginate=paginate)


class Functions:
    def __init__(self, s3):
        self.s3 = s3
        self.latest = None
        self.versions = {}
        self.alias = None
        self.counter = 0
        self.audit = []
        self.fail_candidate = False
        self.fail_live = False
        self.conflict = False
        self.concurrent_failure = False

    def revision(self):
        self.counter += 1
        return str(self.counter)

    def get_waiter(self, name):
        return SimpleNamespace(wait=lambda **kwargs: None)

    def get_alias(self, **kwargs):
        if not self.alias:
            raise error("ResourceNotFoundException")
        return deepcopy(self.alias)

    def create_alias(self, FunctionVersion, Description, **kwargs):
        if self.alias:
            raise error("ResourceConflictException")
        self.alias = {"FunctionVersion": FunctionVersion, "Description": Description, "RevisionId": self.revision()}
        return deepcopy(self.alias)

    def update_alias(self, FunctionVersion, Description, RevisionId, **kwargs):
        if self.conflict:
            self.alias["RevisionId"] = self.revision()
            self.conflict = False
        if RevisionId != self.alias["RevisionId"]:
            raise error("PreconditionFailedException")
        self.alias = {"FunctionVersion": FunctionVersion, "Description": Description, "RevisionId": self.revision()}
        return deepcopy(self.alias)

    def get_function_configuration(self, Qualifier=None, **kwargs):
        cfg = self.versions.get(Qualifier) if Qualifier else self.latest
        if cfg is None:
            raise error("ResourceNotFoundException")
        return {k: deepcopy(v) for k, v in cfg.items() if k != "zip"}

    def create_function(self, Code, Environment, **kwargs):
        self.latest = {"zip": Code["ZipFile"], "Environment": Environment, "RevisionId": self.revision(),
                       "CodeSha256": base64.b64encode(hashlib.sha256(Code["ZipFile"]).digest()).decode(),
                       **{k: kwargs[k] for k in ("Timeout", "MemorySize") if k in kwargs}}
        return self.get_function_configuration()

    def update_function_code(self, ZipFile, RevisionId, **kwargs):
        assert RevisionId == self.latest["RevisionId"]
        self.latest.update(zip=ZipFile, RevisionId=self.revision(),
                           CodeSha256=base64.b64encode(hashlib.sha256(ZipFile).digest()).decode())
        return self.get_function_configuration()

    def update_function_configuration(self, Environment, RevisionId, **kwargs):
        assert RevisionId == self.latest["RevisionId"]
        self.latest.update(Environment=Environment, RevisionId=self.revision(),
                           **{k: kwargs[k] for k in ("Timeout", "MemorySize") if k in kwargs})
        return self.get_function_configuration()

    def publish_version(self, CodeSha256, RevisionId, **kwargs):
        assert CodeSha256 == self.latest["CodeSha256"]
        assert RevisionId == self.latest["RevisionId"]
        version = str(len(self.versions) + 1)
        self.versions[version] = deepcopy(self.latest)
        return {"Version": version}

    def invoke(self, Qualifier, Payload, **kwargs):
        version = self.alias["FunctionVersion"] if Qualifier == "live" else Qualifier
        if (Qualifier == "live" and self.fail_live) or (Qualifier != "live" and self.fail_candidate):
            self.fail_live = False
            if self.concurrent_failure:
                self.alias["RevisionId"] = self.revision()
            return {"StatusCode": 200, "ExecutedVersion": version, "FunctionError": "Unhandled",
                    "Payload": io.BytesIO(b'{"errorMessage":"injected failure"}')}
        cfg = self.versions[version]
        # Execute the actual ZIP's handler, using its published environment/model.
        sdk = ModuleType("boto3")
        sdk.client = lambda name: self.s3
        sdk.resource = lambda name: SimpleNamespace(Table=lambda name: AuditTable(self.audit))
        scorer, features = ModuleType("score"), ModuleType("features")
        with zipfile.ZipFile(io.BytesIO(cfg["zip"])) as archive:
            # Load the packaged modules only, as the Lambda runtime would.
            exec(archive.read("features.py"), features.__dict__)
            with patch.dict("sys.modules", {"features": features}):
                exec(archive.read("score.py"), scorer.__dict__)
            with patch.dict("sys.modules", {"boto3": sdk, "score": scorer}), patch.dict(os.environ, cfg["Environment"]["Variables"], clear=True):
                handler = {"__name__": "release_test_handler"}
                exec(archive.read("lambda_function.py"), handler)
                result = handler["handler"](json.loads(Payload), SimpleNamespace(function_version=version))
        return {"StatusCode": 200, "ExecutedVersion": version, "Payload": io.BytesIO(json.dumps(result).encode())}


class AuditTable:
    """In-memory DynamoDB table: put_item, get_item and a conditional review update."""
    def __init__(self, items):
        self.items = items

    def put_item(self, Item):
        self.items.append(Item)

    def get_item(self, Key):
        found = [i for i in self.items if i["request_id"] == Key["request_id"]]
        return {"Item": deepcopy(found[-1])} if found else {}

    def update_item(self, Key, UpdateExpression, ConditionExpression, ExpressionAttributeValues):
        item = next(i for i in self.items if i["request_id"] == Key["request_id"])
        values = ExpressionAttributeValues
        if item.get("review_status") != values[":pending"]:
            raise error("ConditionalCheckFailedException")
        item.update(review_status=values[":done"], final_decision=values[":d"], officer_id=values[":o"],
                    review_reason=values[":r"], review_outcome=values[":c"], reviewed_ts=values[":t"])


def without_request_id(payload):
    body = json.loads(payload["body"])
    body.pop("request_id", None)
    return body


@pytest.fixture
def system():
    s3 = S3()
    functions = Functions(s3)
    releases = Releases(s3, functions, "test-bucket", role_arn="arn:aws:iam::123456789012:role/LabRole")
    sample = json.loads((ROOT / "aws/sample_request.json").read_text())
    return releases, functions, s3, sample


def test_deploy_rollback_and_forward_restore_exact_code_and_model(system, monkeypatch):
    r, functions, s3, sample = system
    first, first_result = r.deploy("logistic", sample)
    # A second release has changed source code as well as a different model.
    original_package = package()
    buffer = io.BytesIO(original_package)
    with zipfile.ZipFile(buffer, "a") as archive:
        archive.writestr("build.txt", "new code revision")
    monkeypatch.setattr("aws.release.package", lambda: buffer.getvalue())
    second, second_result = r.deploy("gbm", sample)
    assert first["code_sha256"] != second["code_sha256"]
    assert first["model"]["key"] != second["model"]["key"]
    assert json.loads(first_result["body"])["model_type"] == "logistic"
    assert json.loads(second_result["body"])["model_type"] == "gbm"
    restored, result = r.rollback()
    assert restored == first
    assert functions.alias["FunctionVersion"] == first["lambda_version"]
    # Each scoring call gets a fresh request_id for the officer review; all else must match.
    assert without_request_id(result) == without_request_id(first_result)
    assert functions.audit[-1]["release_id"] == first["release_id"]
    r.rollback(sample, second["release_id"])
    assert functions.alias["FunctionVersion"] == second["lambda_version"]
    history = r.history()
    assert len(history["releases"]) == 2
    assert len([e for e in history["events"] if e["status"] == "succeeded"]) == 4


def test_lightgbm_champion_release_and_rollback_to_gbm(system):
    """The packaged Lambda (features.py included) serves the LightGBM model, and rollback restores GBM."""
    r, functions, s3, sample = system
    with zipfile.ZipFile(io.BytesIO(package())) as archive:
        assert set(archive.namelist()) == {"lambda_function.py", "score.py", "features.py"}
    gbm, _ = r.deploy("gbm", sample)
    lgbm, result = r.deploy("lgbm", sample)
    body = json.loads(result["body"])
    assert body["model_type"] == "lgbm" and body["explanation_method"] == "tree_shap"
    assert body["final_decision"] is None and len(body["factor_contributions"]) == 3
    # CPU scales with memory: the 658-tree explanation needs more than the 128 MB default.
    assert functions.latest["MemorySize"] == 1024 and functions.latest["Timeout"] == 30
    restored, rolled = r.rollback()
    assert restored == gbm and json.loads(rolled["body"])["model_type"] == "gbm"


def test_first_managed_deploy_preserves_existing_deployment(system):
    r, functions, s3, sample = system
    data = (ROOT / "models/logistic_model.json").read_bytes()
    s3.put_object(Bucket=r.bucket, Key="models/logistic_model.json", Body=data)
    functions.create_function(Code={"ZipFile": package()}, Environment={"Variables": {
        "MODEL_BUCKET": r.bucket, "MODEL_KEY": "models/logistic_model.json", "EXTRA_SETTING": "keep"}})
    deployed, _ = r.deploy("gbm", sample)
    history = r.history()["releases"]
    baseline = next(record for record in history if record["legacy"])
    assert baseline["model_type"] == "logistic"
    assert functions.latest["Environment"]["Variables"]["EXTRA_SETTING"] == "keep"
    restored, result = r.rollback(sample)
    assert restored == baseline
    assert json.loads(result["body"])["model_type"] == "logistic"


def test_candidate_failure_keeps_current_alias(system):
    r, functions, s3, sample = system
    first, _ = r.deploy("logistic", sample)
    before = deepcopy(functions.alias)
    functions.fail_candidate = True
    with pytest.raises(ValueError, match="smoke test failed"):
        r.deploy("gbm", sample)
    assert functions.alias == before


def test_post_promotion_failure_automatically_restores_previous_alias(system):
    r, functions, s3, sample = system
    first, _ = r.deploy("logistic", sample)
    functions.fail_live = True
    with pytest.raises(RuntimeError, match="alias restored"):
        r.deploy("gbm", sample)
    assert functions.alias["FunctionVersion"] == first["lambda_version"]
    assert any(e["status"] == "reverted" for e in r.history()["events"])


def test_concurrent_promotion_is_not_overwritten(system):
    r, functions, s3, sample = system
    first, _ = r.deploy("logistic", sample)
    functions.conflict = True
    with pytest.raises(ClientError, match="PreconditionFailedException"):
        r.deploy("gbm", sample)
    assert functions.alias["FunctionVersion"] == first["lambda_version"]


def test_concurrent_change_blocks_automatic_restore(system):
    r, functions, s3, sample = system
    r.deploy("logistic", sample)
    functions.fail_live = True
    functions.concurrent_failure = True
    with pytest.raises(RuntimeError, match="automatic recovery failed"):
        r.deploy("gbm", sample)


def test_rollback_rejects_missing_target_and_bad_checksum(system):
    r, functions, s3, sample = system
    with pytest.raises(ValueError, match="No managed alias"):
        r.rollback(sample)
    first, _ = r.deploy("logistic", sample)
    with pytest.raises(ValueError, match="No previous release"):
        r.rollback(sample)
    r.deploy("gbm", sample)
    ref = first["model"]
    s3.objects[ref["bucket"], ref["key"], ref["s3_version_id"]] = b'{}'
    before = deepcopy(functions.alias)
    with pytest.raises(ValueError, match="checksum mismatch"):
        r.rollback(sample)
    assert functions.alias == before


def test_model_version_pin_survives_later_s3_overwrite(system):
    r, functions, s3, sample = system
    first, result = r.deploy("gbm", sample)
    # Later versions at the same key do not affect this published release.
    ref = first["model"]
    s3.put_object(Bucket=ref["bucket"], Key=ref["key"], Body=b'{"tampered":true}')
    r.verify(first)
    assert without_request_id(r.smoke(first, sample)) == without_request_id(result)
    assert len(functions.audit) >= 3


def test_handler_checks_checksum_before_scoring(system):
    r, functions, s3, sample = system
    first, _ = r.deploy("gbm", sample)
    ref = first["model"]
    s3.objects[ref["bucket"], ref["key"], ref["s3_version_id"]] = b'{}'
    with pytest.raises(ValueError, match="Model checksum mismatch"):
        functions.invoke(Qualifier=first["lambda_version"], Payload=json.dumps(sample).encode())


def test_manifest_write_is_immutable_and_permission_errors_propagate(system):
    r, functions, s3, sample = system
    first, _ = r.deploy("gbm", sample)
    with pytest.raises(ClientError, match="PreconditionFailed"):
        r.save_manifest(first)
    with pytest.raises(ClientError, match="AccessDeniedException"):
        r.optional(lambda: (_ for _ in ()).throw(error("AccessDeniedException")), {"ResourceNotFoundException"})


def test_requests_match_real_boto3_api_contracts(system):
    """Mocks also validate real SDK request shapes, not only application behavior."""
    import boto3
    from botocore.validate import validate_parameters
    r, functions, s3, sample = system

    class Validated:
        def __init__(self, fake, service):
            self.fake = fake
            self.sdk = boto3.client(service, region_name="us-east-1", aws_access_key_id="test", aws_secret_access_key="test")

        def __getattr__(self, name):
            call = getattr(self.fake, name)
            operation = self.sdk.meta.method_to_api_mapping.get(name)
            if not operation:
                return call

            def checked(**kwargs):
                validate_parameters(kwargs, self.sdk.meta.service_model.operation_model(operation).input_shape)
                return call(**kwargs)
            return checked

    r.s3 = Validated(s3, "s3")
    r.functions = Validated(functions, "lambda")
    r.deploy("logistic", sample)
    r.deploy("gbm", sample)
    r.rollback()
    assert r.history()["alias"]["FunctionVersion"] == "1"


def test_alias_drift_and_weighted_routing_are_rejected(system):
    r, functions, s3, sample = system
    r.deploy("logistic", sample)
    functions.alias["RoutingConfig"] = {"AdditionalVersionWeights": {"2": 0.1}}
    with pytest.raises(ValueError, match="weighted routing"):
        r.deploy("gbm", sample)
    functions.alias.pop("RoutingConfig")
    functions.alias["FunctionVersion"] = "999"
    with pytest.raises(ValueError, match="no longer matches"):
        r.deploy("gbm", sample)


def test_rollback_smoke_failure_preserves_active_release(system):
    r, functions, s3, sample = system
    r.deploy("logistic", sample)
    second, _ = r.deploy("gbm", sample)
    functions.fail_candidate = True
    with pytest.raises(ValueError, match="smoke test failed"):
        r.rollback()
    assert functions.alias["FunctionVersion"] == second["lambda_version"]


def test_officer_confirms_recommendation_once_through_live_alias(system):
    r, functions, s3, sample = system
    r.deploy("gbm", sample)
    scored = json.loads(functions.invoke(Qualifier="live", Payload=json.dumps(sample).encode())["Payload"].read())
    body = json.loads(scored["body"])
    assert body["review_status"] == "PENDING_OFFICER_REVIEW" and body["final_decision"] is None
    assert body["explanation_method"] == "tree_shap" and len(body["factor_contributions"]) == 3
    audit = next(i for i in functions.audit if i["request_id"] == body["request_id"])
    assert audit["review_status"] == "PENDING_OFFICER_REVIEW"
    review = {"action": "review", "request_id": body["request_id"], "officer_id": "officer-7",
              "final_decision": "DECLINE", "reason": "three consecutive late payments"}
    done = json.loads(functions.invoke(Qualifier="live", Payload=json.dumps(review).encode())["Payload"].read())
    assert done["statusCode"] == 200
    assert audit["final_decision"] == "DECLINE" and audit["officer_id"] == "officer-7"
    again = json.loads(functions.invoke(Qualifier="live", Payload=json.dumps(review).encode())["Payload"].read())
    assert again["statusCode"] == 409
    unknown = json.loads(functions.invoke(Qualifier="live", Payload=json.dumps({**review, "request_id": "nope"}).encode())["Payload"].read())
    assert unknown["statusCode"] == 404
