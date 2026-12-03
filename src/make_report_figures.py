"""Final-report figures: architecture diagram and Sprint 4 burndown.

Burndown data comes from docs/scrum/sprint4_backlog.csv; fill in done_date
(Taiwan date) when an item is done and rerun `python -m src.make_report_figures`.
"""
from datetime import date, timedelta
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
from matplotlib.patches import FancyBboxPatch  # noqa: E402
import pandas as pd  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "docs/final/img"
SPRINT_START, SPRINT_END = date(2026, 12, 3), date(2026, 12, 10)


def box(ax, x, y, w, h, text, color, dashed=False):
    ax.add_patch(FancyBboxPatch((x, y), w, h, boxstyle="round,pad=0.02", fc=color, ec="#333",
                                lw=1.2, ls="--" if dashed else "-"))
    ax.text(x + w / 2, y + h / 2, text, ha="center", va="center", fontsize=8.5, wrap=True)


def arrow(ax, a, b, label=""):
    ax.annotate("", xy=b, xytext=a, arrowprops=dict(arrowstyle="->", lw=1.3, color="#333"))
    if label:
        vertical = abs(a[0] - b[0]) < 0.01
        x = (a[0] + b[0]) / 2 + (0.08 if vertical else 0)
        y = (a[1] + b[1]) / 2 + (0 if vertical else 0.12)
        ax.text(x, y, label, ha="left" if vertical else "center", va="center", fontsize=7.5, color="#444")


def architecture():
    fig, ax = plt.subplots(figsize=(13, 7.2))
    ax.set_xlim(0, 13)
    ax.set_ylim(0, 7.2)
    ax.axis("off")
    ax.text(0.1, 6.95, "Final architecture: AWS Region us-east-1 (Learner Lab). Solid = implemented, dashed = production design only",
            fontsize=10, weight="bold")
    ax.add_patch(FancyBboxPatch((2.55, 1.55), 10.3, 5.1, boxstyle="round,pad=0.02", fc="none", ec="#e07b00", lw=1.5))
    ax.text(2.7, 6.4, "AWS Region us-east-1", fontsize=9, color="#e07b00", weight="bold")
    dev, data, serve, gov = "#dbeafe", "#dcfce7", "#fef3c7", "#fce7f3"
    box(ax, 0.1, 5.1, 2.2, 1.1, "GitHub repo\n(UCI 350, CC BY 4.0)\nmodel update / PR", dev)
    box(ax, 0.1, 3.5, 2.2, 1.2, "GitHub Actions CI\ntests -> train -> drift\n-> fairness -> promote\nreports + AUC gates", dev)
    box(ax, 0.1, 1.9, 2.2, 1.1, "deploy.yml (manual)\nmodel risk owner\nsign-off", dev)
    box(ax, 2.9, 4.9, 3.1, 1.3, "S3 (SSE, versioned,\nblock public access)\nraw -> processed -> curated\n(token, no sex/age inputs)", data)
    box(ax, 2.9, 3.3, 3.1, 1.1, "S3 releases/\nmodel JSON + ZIP + manifest\n(VersionId + SHA-256)", data)
    box(ax, 6.5, 4.95, 2.4, 1.2, "Athena\nfincloud_risk.features\n(Query IDs as evidence)", data)
    box(ax, 6.5, 3.2, 2.4, 1.3, "Lambda risk-score:live\nPD + recommendation\n+ per-case SHAP\nversions / rollback", serve)
    box(ax, 9.5, 3.2, 3.1, 1.3, "DynamoDB risk_score_audit\nPENDING_OFFICER_REVIEW\n-> REVIEWED (once)", serve)
    box(ax, 9.5, 4.95, 3.1, 1.2, "Credit officer\nconfirms / overrides\n(final_decision)", gov)
    box(ax, 2.9, 1.8, 3.1, 1.0, "S3 release events\nprepared / succeeded /\nrejected / reverted", gov)
    box(ax, 6.5, 1.8, 2.4, 1.0, "Taipei region ap-east-2,\nKMS, VPC endpoints", "#f3f4f6", dashed=True)
    box(ax, 9.5, 1.8, 3.1, 1.0, "CloudTrail, SageMaker\nModel Registry/Pipelines", "#f3f4f6", dashed=True)
    arrow(ax, (1.2, 5.1), (1.2, 4.7), "push")
    arrow(ax, (1.2, 3.5), (1.2, 3.0), "pass")
    arrow(ax, (2.3, 2.6), (2.9, 3.6), "")
    ax.text(2.35, 3.2, "release", fontsize=7.5, color="#444")
    arrow(ax, (2.3, 5.6), (2.9, 5.6), "upload")
    arrow(ax, (6.0, 5.55), (6.5, 5.55), "query")
    arrow(ax, (6.0, 3.85), (6.5, 3.85), "pins")
    arrow(ax, (8.9, 3.85), (9.5, 3.85), "audit")
    arrow(ax, (11.05, 4.95), (11.05, 4.5), "review")
    ax.add_patch(FancyBboxPatch((0.1, 0.25), 12.75, 1.0, boxstyle="round,pad=0.02", fc=gov, ec="#be185d", lw=1.2))
    ax.text(6.47, 0.75, "Governance layer: LabRole only (no new IAM roles) | S3 encryption + versioning + block public access | "
            "no secrets in repo\nhuman review of every case | per-case explanations | fairness gate + sign-off | "
            "immutable release manifests | checked rollback | DynamoDB audit trail",
            ha="center", va="center", fontsize=8.5)
    OUT.mkdir(parents=True, exist_ok=True)
    fig.savefig(OUT / "architecture_final.png", dpi=160, bbox_inches="tight")
    plt.close(fig)


def burndown():
    items = pd.read_csv(ROOT / "docs/scrum/sprint4_backlog.csv")
    total = items["points"].sum()
    days = [SPRINT_START + timedelta(d) for d in range((SPRINT_END - SPRINT_START).days + 1)]
    done = pd.to_datetime(items["done_date"]).dt.date
    today = min(date.today() + timedelta(days=1), SPRINT_END)  # Taiwan is UTC+8
    actual = [(d, total - items.loc[done <= d, "points"].sum()) for d in days if d <= today]
    fig, ax = plt.subplots(figsize=(7, 4))
    ax.plot(days, [total * (1 - i / (len(days) - 1)) for i in range(len(days))], "--", color="#999", label="Ideal")
    ax.plot([d for d, _ in actual], [r for _, r in actual], marker="o", color="#1d4ed8", label="Actual (remaining points)")
    ax.set_title(f"Sprint 4 burndown ({SPRINT_START:%m/%d}-{SPRINT_END:%m/%d}), {total} story points")
    ax.set_ylabel("Remaining story points")
    ax.set_ylim(0, total + 2)
    ax.legend()
    ax.grid(alpha=0.3)
    fig.autofmt_xdate()
    fig.savefig(OUT / "burndown_sprint4.png", dpi=160, bbox_inches="tight")
    plt.close(fig)
    return total, actual


if __name__ == "__main__":
    architecture()
    print(burndown())
