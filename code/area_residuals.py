"""Training-only area diagnostics for the original linear and quadratic rent models."""

import numpy as np
import pandas as pd
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt

from common import ROOT, FULL, QUADRATIC, vector
from figures import _configure_style, DEST, TEAL, OCHRE

EDGES = [-np.inf, 40, 50, 60, 70, 80, np.inf]
BANDS = ["<40", "40–<50", "50–<60", "60–<70", "70–<80", "≥80"]


def area_residuals():
    data = pd.read_csv(ROOT / "data/processed/listings.csv")
    # Refit both specifications on the same training rows. The final models
    # are fit on the combined development sample and must not be used here.
    d = data.loc[data.split.eq("训练"), ["source_row", "split", "rent", "area_m2",
                 "rooms", "market", "elevator", "metro", "south", "floor_band"]].copy()
    if len(d) != 764 or not d.source_row.is_unique:
        raise ValueError("训练集应包含 764 个互异的原表行号")
    y = d.rent.to_numpy()
    for key, fields in [("linear", FULL), ("quadratic", QUADRATIC)]:
        x = np.array([vector(row, fields) for row in d.to_dict("records")])
        coef = np.linalg.lstsq(x, y, rcond=None)[0]
        d[key] = y - x @ coef
    d["band"] = pd.cut(d.area_m2, EDGES, right=False, labels=BANDS)
    agg = d.groupby("band", observed=True, sort=True).agg(
        n=("rent", "size"), mean_area=("area_m2", "mean"),
        linear_mean=("linear", "mean"), quadratic_mean=("quadratic", "mean")
    ).reset_index()
    agg.insert(0, "scope", "训练集")
    dest = ROOT / "report/tables"
    dest.mkdir(exist_ok=True, parents=True)
    agg.to_csv(dest / "area_residuals.csv", index=False, encoding="utf-8-sig",
               float_format="%.8f")
    d[["source_row", "split", "area_m2", "rent", "linear", "quadratic", "band"]].to_csv(
        dest / "area_residual_points.csv", index=False, encoding="utf-8-sig", float_format="%.10f")
    _configure_style()
    fig, (ax, bx) = plt.subplots(1, 2, figsize=(10.4, 3.05), gridspec_kw={"width_ratios":[1.05,1]})
    for a in (ax, bx):
        a.grid(axis="y", color="#e1e7ea", linewidth=.6)
        a.set_axisbelow(True)
        a.axhline(0, color="#434950", lw=.85, linestyle="--")
    ax.scatter(d.area_m2, d.linear, s=9, alpha=.31, linewidths=0, color=TEAL)
    ax.plot(agg.mean_area, agg.linear_mean, "o-", color=OCHRE, ms=5, lw=2.1,
            markeredgecolor="white", markeredgewidth=.65, label="面积段均值")
    ax.set(xlim=(12,132), ylim=(-1650,1750), xticks=range(20,121,20),
           xlabel="整套面积（平方米）", ylabel="残差（元/月）")
    ax.set_title(f"扩展线性回归的面积与残差（训练集 {len(d)} 条）")
    ax.legend(frameon=False, loc="upper right", fontsize=8.5)
    u = np.arange(len(agg))
    for field, delta, color, label in [("linear_mean", -.19, OCHRE, "扩展线性回归"),
                                       ("quadratic_mean", .19, TEAL, "加入面积平方项")]:
        bars = bx.bar(u+delta, agg[field], width=.36, color=color, label=label)
        bx.bar_label(bars, fmt="%.0f", padding=2, fontsize=8)
    bx.set_xticks(u, BANDS)
    bx.set(ylim=(-400,360), yticks=range(-300,201,100), xlabel="面积段（平方米）",
           ylabel="平均残差（元/月）")
    bx.set_title("各面积段的平均残差")
    bx.legend(frameon=False, loc="upper center", ncol=2, fontsize=8.5, columnspacing=1.4)
    fig.tight_layout(pad=.55, w_pad=1.2)
    DEST.mkdir(exist_ok=True, parents=True)
    fig.savefig(DEST / "area_residuals.png", dpi=240, facecolor="white")
    plt.close(fig)


if __name__ == "__main__":
    area_residuals()
