import numpy as np
import pandas as pd
import pytest
from src.clean import to_processed, to_curated, FEATURES, SENSITIVE, TARGET
from src.monitor import psi


def records():
    row = {f"X{i}": i for i in range(1, 24)}
    row.update(ID=1, Y=1, X6=-2, X12=-100)
    return pd.DataFrame([row, row])


def test_uci_mapping_and_sensitive_separation():
    proc = to_processed(records())
    cur, fair = to_curated(proc)
    assert len(cur) == 1
    assert cur["pay_0"].iloc[0] == -2
    assert cur["bill_amt1"].iloc[0] == -100
    assert cur[TARGET].iloc[0] == 1
    assert len(FEATURES) == 19
    assert not set(SENSITIVE + ["customer_id"]) & set(cur.columns)
    assert set(SENSITIVE).issubset(fair.columns)
    assert cur["customer_token"].equals(fair["customer_token"])


def test_invalid_uci_data_rejected():
    df = records().iloc[:1].copy()
    df.loc[0, "Y"] = 2
    with pytest.raises(ValueError):
        to_processed(df)


def test_psi_detects_drift():
    rng = np.random.default_rng(0)
    a = rng.normal(0, 1, 5000)
    assert psi(a, rng.normal(0, 1, 5000)) < 0.1
    assert psi(a, rng.normal(1, 1, 5000)) > 0.25
