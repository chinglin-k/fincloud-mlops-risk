"""Behavioural features for the LightGBM model, in pure Python.

The same function builds the features during training and inside the Lambda
scorer, so training and serving cannot drift apart. Inputs are the 19 UCI model
features; sensitive attributes (sex, education, marriage, age) are never used.

The 42 derived features summarise the six-month history: delinquency counts and
recency, credit utilisation and its trend, payment-to-bill ratios, minimum
payment shortfalls and estimated new spending (see docs/final/13_challenger_model.md).
Index 0 of every series is the most recent month (September 2005).
"""
PAY = ["pay_0", "pay_2", "pay_3", "pay_4", "pay_5", "pay_6"]
BILL = [f"bill_amt{i}" for i in range(1, 7)]
PAMT = [f"pay_amt{i}" for i in range(1, 7)]
BASE = ["limit_bal"] + PAY + BILL + PAMT

DERIVED = (["n_late", "max_delay", "n_late_recent3", "util1", "util_mean", "util_max"]
           + [f"pay_ratio{i}" for i in range(1, 6)]
           + ["pay_ratio_mean", "bill_trend", "n_zero_pay", "avail1", "n_paid_duly", "n_no_use", "n_revolving",
              "sum_delay", "wsum_delay", "delay_change", "delay_vs_past", "late_streak_recent", "months_since_late"]
           + [f"util{i}" for i in range(2, 7)]
           + ["util_slope", "util_std", "n_over_limit", "n_credit_bal", "short_mean_lim", "short1_lim",
              "n_below_minpay", "n_below_minpay_recent2", "spend_mean_lim", "spend1_lim",
              "payamt_mean_lim", "payamt1_lim", "bill_change1_lim"])
ENGINEERED = BASE + DERIVED
_WEIGHTS = (6, 5, 4, 3, 2, 1)
_TIME = (2.5, 1.5, 0.5, -0.5, -1.5, -2.5)  # centred month index, oldest month last


def engineer(values):
    """Map the 19 base inputs (dict or sequence in BASE order) to the 61 model inputs, in ENGINEERED order."""
    if isinstance(values, dict):
        values = [values[f] for f in BASE]
    x = [float(v) for v in values]
    if len(x) != len(BASE):
        raise ValueError(f"Expected {len(BASE)} base features, got {len(x)}")
    limit = x[0]
    if limit <= 0:
        raise ValueError("limit_bal must be positive")
    pay, bill, amt = x[1:7], x[7:13], x[13:19]
    late = [p > 0 for p in pay]
    delay = [max(p, 0.0) for p in pay]
    util = [b / limit for b in bill]
    util_mean = sum(util) / 6
    prev_bill = bill[1:]                       # statement each payment settles
    short = [prev_bill[i] - amt[i] for i in range(5)]
    spend = [bill[i] - short[i] for i in range(5)]
    minpay = [amt[i] < 0.1 * max(prev_bill[i], 0.0) and prev_bill[i] > 0 for i in range(5)]
    streak = 0
    for flag in late:
        if not flag:
            break
        streak += 1
    derived = [
        sum(late), max(pay), sum(late[:3]), util[0], util_mean, max(util),
        *[amt[i] / max(prev_bill[i], 1.0) for i in range(5)],
        sum(amt[:5]) / max(sum(max(b, 0.0) for b in prev_bill), 1.0),
        (bill[0] - bill[5]) / limit,
        sum(a == 0 for a in amt),
        (limit - bill[0]) / limit,
        sum(p == -1 for p in pay), sum(p == -2 for p in pay), sum(p == 0 for p in pay),
        sum(delay),
        sum(d * w for d, w in zip(delay, _WEIGHTS)) / sum(_WEIGHTS),
        pay[0] - pay[1],
        pay[0] - sum(pay[1:]) / 5,
        streak,
        late.index(True) if any(late) else 7,
        *util[1:],
        sum(u * t for u, t in zip(util, _TIME)) / sum(t * t for t in _TIME),
        (sum((u - util_mean) ** 2 for u in util) / 6) ** 0.5,
        sum(u > 1 for u in util), sum(b < 0 for b in bill),
        sum(short) / 5 / limit, short[0] / limit,
        sum(minpay), sum(minpay[:2]),
        sum(spend) / 5 / limit, spend[0] / limit,
        sum(amt) / 6 / limit, amt[0] / limit,
        (bill[0] - bill[1]) / limit,
    ]
    return x + [float(v) for v in derived]
