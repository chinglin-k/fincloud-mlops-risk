#!/usr/bin/env bash
# Learner Lab (us-east-1) end-to-end slice: S3 (private, encrypted) -> Athena -> Lambda scoring -> DynamoDB audit
# Prereq: Start Lab, then either open CloudShell (uses LabRole, no keys needed) or paste AWS CLI
#         credentials into ~/.aws/credentials locally (NEVER commit them).
# In CloudShell run `python3 -m pip install -r requirements.txt && make all` first;
# `pip install --user` fails inside the CloudShell virtualenv.
set -euo pipefail
# Print AWS CLI responses directly so deployment never pauses in a pager.
export AWS_PAGER=""
MODEL_TYPE=${1:-logistic}
case "$MODEL_TYPE" in
  logistic|gbm) ;;
  *) echo "Usage: bash aws/deploy_learner_lab.sh [logistic|gbm]" >&2; exit 2 ;;
esac
MODEL_KEY=models/${MODEL_TYPE}_model.json
[ -f "$MODEL_KEY" ] || { echo "Missing $MODEL_KEY; run make train first" >&2; exit 1; }
REGION=us-east-1
ACCOUNT=$(aws sts get-caller-identity --query Account --output text)
BUCKET=fincloud-mlops-risk-${ACCOUNT}
ROLE_ARN=arn:aws:iam::${ACCOUNT}:role/LabRole

# (1) private, encrypted, versioned S3 bucket
aws s3api create-bucket --bucket "$BUCKET" --region $REGION || true
aws s3api put-public-access-block --bucket "$BUCKET" --public-access-block-configuration BlockPublicAcls=true,IgnorePublicAcls=true,BlockPublicPolicy=true,RestrictPublicBuckets=true
aws s3api put-bucket-encryption --bucket "$BUCKET" --server-side-encryption-configuration '{"Rules":[{"ApplyServerSideEncryptionByDefault":{"SSEAlgorithm":"AES256"}}]}'
aws s3api put-bucket-versioning --bucket "$BUCKET" --versioning-configuration Status=Enabled

# (2) layered upload: raw (read-only) -> processed -> curated; model artifacts
aws s3 cp data/raw/uci_credit_card.csv          s3://$BUCKET/raw/applications/uci_credit_card.csv
aws s3 cp data/processed/applications.csv    s3://$BUCKET/processed/applications/applications.csv
aws s3 cp data/curated/features.csv          s3://$BUCKET/curated/features/features.csv
aws s3 cp models/logistic_model.json         s3://$BUCKET/models/logistic_model.json
aws s3 cp "$MODEL_KEY"                    "s3://$BUCKET/$MODEL_KEY"
aws s3 cp models/registry.json               s3://$BUCKET/models/registry.json

# (3) Athena database, table, query
aws s3 mb s3://$BUCKET-athena-results --region $REGION || true
sed "s/__BUCKET__/$BUCKET/g" aws/athena/create_tables.sql > /tmp/ddl.sql
while IFS= read -r -d ';' q; do
  [ -z "$(echo "$q" | tr -d '[:space:]')" ] && continue
  QUERY_ID=$(aws athena start-query-execution --query-string "$q" --result-configuration OutputLocation=s3://$BUCKET-athena-results/ --region $REGION --query QueryExecutionId --output text)
  # Schema migration must finish before the next DDL/query starts.
  QUERY_STATE=QUEUED
  for attempt in {1..60}; do
    QUERY_STATE=$(aws athena get-query-execution --query-execution-id "$QUERY_ID" --region $REGION --query QueryExecution.Status.State --output text)
    case "$QUERY_STATE" in
      SUCCEEDED) break ;;
      FAILED|CANCELLED)
        aws athena get-query-execution --query-execution-id "$QUERY_ID" --region $REGION
        exit 1 ;;
    esac
    sleep 2
  done
  [ "$QUERY_STATE" = SUCCEEDED ] || { echo "Athena query timed out: $QUERY_ID" >&2; exit 1; }
done < /tmp/ddl.sql

# (4) DynamoDB audit table (every score is logged)
aws dynamodb create-table --table-name risk_score_audit --attribute-definitions AttributeName=request_id,AttributeType=S \
  --key-schema AttributeName=request_id,KeyType=HASH --billing-mode PAY_PER_REQUEST --region $REGION || true

# Wait until the audit table can accept scoring records.
aws dynamodb wait table-exists --table-name risk_score_audit --region $REGION

# (5) Lambda scoring service (LabRole)
rm -f /tmp/fn.zip && (cd src && zip -q /tmp/fn.zip lambda_function.py score.py)
if aws lambda get-function --function-name risk-score --region $REGION > /dev/null 2>&1; then
  aws lambda wait function-updated-v2 --function-name risk-score --region $REGION
  aws lambda update-function-code --function-name risk-score --zip-file fileb:///tmp/fn.zip --region $REGION
  aws lambda wait function-updated-v2 --function-name risk-score --region $REGION
  # Existing functions must also switch MODEL_KEY, or they keep the old model.
  aws lambda update-function-configuration --function-name risk-score --region $REGION \
    --environment "Variables={MODEL_BUCKET=$BUCKET,MODEL_KEY=$MODEL_KEY,AUDIT_TABLE=risk_score_audit}"
else
  aws lambda create-function --function-name risk-score --runtime python3.12 --handler lambda_function.handler \
    --role "$ROLE_ARN" --zip-file fileb:///tmp/fn.zip --timeout 10 --region $REGION \
    --environment "Variables={MODEL_BUCKET=$BUCKET,MODEL_KEY=$MODEL_KEY,AUDIT_TABLE=risk_score_audit}"
fi
aws lambda wait function-active-v2 --function-name risk-score --region $REGION
aws lambda wait function-updated-v2 --function-name risk-score --region $REGION
echo "Scoring with $MODEL_TYPE ($MODEL_KEY)"
aws lambda invoke --function-name risk-score --cli-binary-format raw-in-base64-out \
  --payload file://aws/sample_request.json /tmp/out.json --region $REGION && cat /tmp/out.json
