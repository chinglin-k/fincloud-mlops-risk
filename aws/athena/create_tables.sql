CREATE DATABASE IF NOT EXISTS fincloud_risk;
-- Recreate because the former synthetic-data table had a different schema.
DROP TABLE IF EXISTS fincloud_risk.features;
CREATE EXTERNAL TABLE fincloud_risk.features (
  customer_token string,
  limit_bal double,
  pay_0 double,
  pay_2 double,
  pay_3 double,
  pay_4 double,
  pay_5 double,
  pay_6 double,
  bill_amt1 double,
  bill_amt2 double,
  bill_amt3 double,
  bill_amt4 double,
  bill_amt5 double,
  bill_amt6 double,
  pay_amt1 double,
  pay_amt2 double,
  pay_amt3 double,
  pay_amt4 double,
  pay_amt5 double,
  pay_amt6 double,
  default_next_month int)
ROW FORMAT DELIMITED FIELDS TERMINATED BY ','
LOCATION 's3://__BUCKET__/curated/features/'
TBLPROPERTIES ('skip.header.line.count'='1');
SELECT COUNT(*) AS n, AVG(default_next_month) AS default_rate
FROM fincloud_risk.features;
