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
  logistic|gbm|lgbm|champion) ;;
  *) echo "Usage: bash aws/deploy_learner_lab.sh [logistic|gbm|lgbm|champion]" >&2; exit 2 ;;
esac
if [ "$MODEL_TYPE" = champion ]; then
  MODEL_KEY=models/$(python -c "from aws.release import champion; print(champion())")_model.json
else
  MODEL_KEY=models/${MODEL_TYPE}_model.json
fi
[ -f "$MODEL_KEY" ] || { echo "Missing $MODEL_KEY; run make train first" >&2; exit 1; }
REGION=us-east-1
ACCOUNT=$(aws sts get-caller-identity --query Account --output text)
BUCKET=fincloud-mlops-risk-${ACCOUNT}

# (1) private, encrypted, versioned S3 bucket
aws s3api create-bucket --bucket "$BUCKET" --region $REGION || true
aws s3api put-public-access-block --bucket "$BUCKET" --public-access-block-configuration BlockPublicAcls=true,IgnorePublicAcls=true,BlockPublicPolicy=true,RestrictPublicBuckets=true
aws s3api put-bucket-encryption --bucket "$BUCKET" --server-side-encryption-configuration '{"Rules":[{"ApplyServerSideEncryptionByDefault":{"SSEAlgorithm":"AES256"}}]}'
aws s3api put-bucket-versioning --bucket "$BUCKET" --versioning-configuration Status=Enabled

# (2) Upload data layers; model/code artifacts are handled by aws.release.
aws s3 cp data/raw/uci_credit_card.csv          s3://$BUCKET/raw/applications/uci_credit_card.csv
aws s3 cp data/processed/applications.csv    s3://$BUCKET/processed/applications/applications.csv
aws s3 cp data/curated/features.csv          s3://$BUCKET/curated/features/features.csv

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

# (5) Snapshot the current deployment, publish, smoke-test, then promote live.
# Later model-only deployments and rollbacks use aws.release directly.
python -m aws.release --region "$REGION" --bucket "$BUCKET" deploy --model "$MODEL_TYPE"
