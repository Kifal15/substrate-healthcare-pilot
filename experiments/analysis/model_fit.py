#!/usr/bin/env python3
"""E2: fit the block model that replaces the original paper's Eq. 1.

Usage: model_fit.py <results-dir> <out-dir>

From every block that carried load in the E1 runs (off-chain records, below and above
capacity), fit by ordinary least squares, with 95 % confidence intervals:

  size:   S_block = S0 + s_tx * k            (bytes; k = our transactions; S0 = empty block)
  weight: W_normal = W0 + w_tx * k           (picoseconds; k = our transactions in the block)

and predict the weight-bound capacity  n_max = (W_max_normal - W0) / w_tx, compared with the
largest block actually observed. The same size fit is made for Fabric blocks.
Writes <out>/model_fit.json and <out>/model_fit.md.
"""

import csv
import json
import sys
from pathlib import Path

import numpy as np
from scipy import stats

# Normal-class weight limit: 75 % of 2 s of reference time (runtime/src/configs/mod.rs).
W_MAX_NORMAL_PS = 0.75 * 2e12


def ols(x, y):
    x, y = np.asarray(x, float), np.asarray(y, float)
    r = stats.linregress(x, y)
    t = stats.t.ppf(0.975, len(x) - 2)
    return {
        "n": len(x),
        "slope": r.slope,
        "slope_ci95": [r.slope - t * r.stderr, r.slope + t * r.stderr],
        "intercept": r.intercept,
        "intercept_ci95": [r.intercept - t * r.intercept_stderr, r.intercept + t * r.intercept_stderr],
        "r2": r.rvalue ** 2,
        "residual_sd": float(np.std(y - (r.intercept + r.slope * x), ddof=2)),
    }


def rows(path):
    with open(path, newline="") as fh:
        return list(csv.DictReader(fh))


def main(results, out):
    results, out = Path(results), Path(out)
    out.mkdir(parents=True, exist_ok=True)

    sub = [b for f in sorted((results / "e1-record-offchain").glob("n*/rate*/rep*/blocks.csv"))
           for b in rows(f) if int(b["ours"]) > 0]
    # Against our transactions (not all extrinsics) so the intercept is the empty block's size:
    # header plus the timestamp inherent.
    size = ols([int(b["ours"]) for b in sub], [int(b["sizeBytes"]) for b in sub])
    weight = ols([int(b["ours"]) for b in sub], [int(b["normalRefTimePs"]) for b in sub])
    n_max_pred = (W_MAX_NORMAL_PS - weight["intercept"]) / weight["slope"]
    n_max_ci = [(W_MAX_NORMAL_PS - weight["intercept"]) / s for s in reversed(weight["slope_ci95"])]
    n_max_obs = max(int(b["ours"]) for b in sub)

    fab = [b for f in sorted((results / "fabric-baseline" / "rates" / "matched").glob("rate*/rep*/blocks.csv"))
           for b in rows(f) if int(b["ours"]) > 0]
    fab_size = ols([int(b["transactions"]) for b in fab], [int(b["sizeBytes"]) for b in fab]) if fab else None

    result = {
        "substrate_block_size_bytes_vs_our_txs": size,
        "substrate_block_weight_ps_vs_our_txs": weight,
        "substrate_capacity": {
            "weight_limit_normal_ps": W_MAX_NORMAL_PS,
            "predicted_txs_per_block": n_max_pred,
            "predicted_txs_per_block_ci95": n_max_ci,
            "observed_max_txs_per_block": n_max_obs,
            "predicted_tps": n_max_pred / 6.0,
        },
        "fabric_block_size_bytes_vs_txs": fab_size,
    }
    (out / "model_fit.json").write_text(json.dumps(result, indent=2))

    def line(name, f, unit_x, unit_y):
        return (f"| {name} | {f['slope']:,.1f} [{f['slope_ci95'][0]:,.1f}, {f['slope_ci95'][1]:,.1f}] {unit_y}/{unit_x} | "
                f"{f['intercept']:,.0f} [{f['intercept_ci95'][0]:,.0f}, {f['intercept_ci95'][1]:,.0f}] {unit_y} | "
                f"{f['r2']:.5f} | {f['n']:,} |")

    md = [
        "## E2: block model (OLS, 95 % CI)",
        "",
        "| fit | slope | intercept | R² | blocks |",
        "|---|---|---|---|---|",
        line("Substrate block size vs our txs", size, "tx", "B"),
        line("Substrate normal-class weight vs our txs", {**weight,
             "slope": weight["slope"] / 1e6, "slope_ci95": [s / 1e6 for s in weight["slope_ci95"]],
             "intercept": weight["intercept"] / 1e6, "intercept_ci95": [s / 1e6 for s in weight["intercept_ci95"]]},
             "tx", "µs"),
    ]
    if fab_size:
        md.append(line("Fabric block size vs transactions", fab_size, "tx", "B"))
    md += [
        "",
        f"Predicted weight-bound capacity: {n_max_pred:,.0f} txs/block "
        f"[{n_max_ci[0]:,.0f}, {n_max_ci[1]:,.0f}] = {n_max_pred / 6:,.1f} TPS; "
        f"largest observed block: {n_max_obs:,} of our txs.",
        "",
    ]
    (out / "model_fit.md").write_text("\n".join(md))
    print("\n".join(md))


if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2])
