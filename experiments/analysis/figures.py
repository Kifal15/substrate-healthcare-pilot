#!/usr/bin/env python3
"""Paper figures from the committed experiment results.

Usage: figures.py <results-dir> <out-dir>

Writes PDF (vector, for the manuscript) and PNG (300 dpi) for:
  fig1_throughput      throughput vs offered load: Substrate N=3/5/7 and Fabric
  fig2_latency         latency vs offered load: Substrate inclusion/finality, Fabric commit
  fig3_capacity        capacity per operation: Substrate vs Fabric
  fig4_storage         ledger bytes per record vs record size, plus Substrate DB growth
  fig5_faults          best and finalized block during an authority outage (within / beyond f < N/3)
  fig6_delay           finality vs emulated one-way network delay, N=3/5/7
  fig7_block_model     E2 block model: block size vs transactions, with fits

Palette: the first four validated categorical slots (blue, orange, aqua, yellow), checked with
the dataviz validator on a white surface; aqua and yellow are below 3:1 contrast, so every
series is also direct-labelled and has its own marker/line style.
"""

import csv
import json
import sys
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402

BLUE, ORANGE, AQUA, YELLOW = "#2a78d6", "#eb6834", "#1baf7a", "#eda100"
INK, INK2, MUTED, GRID, AXIS = "#0b0b0b", "#52514e", "#898781", "#e1e0d9", "#c3c2b7"

plt.rcParams.update({
    "font.family": "sans-serif",
    "font.size": 9,
    "axes.edgecolor": AXIS,
    "axes.labelcolor": INK2,
    "axes.titlesize": 10,
    "axes.titlecolor": INK,
    "axes.titleweight": "bold",
    "axes.titlelocation": "left",
    "axes.grid": True,
    "grid.color": GRID,
    "grid.linewidth": 0.6,
    "axes.axisbelow": True,
    "axes.spines.top": False,
    "axes.spines.right": False,
    "xtick.color": MUTED,
    "ytick.color": MUTED,
    "xtick.labelcolor": INK2,
    "ytick.labelcolor": INK2,
    "legend.frameon": False,
    "legend.fontsize": 8,
    "lines.linewidth": 1.6,
    "lines.markersize": 5,
    "figure.dpi": 100,
    "savefig.bbox": "tight",
    "pdf.fonttype": 42,
})


def read(path):
    with open(path, newline="") as fh:
        return list(csv.DictReader(fh))


def f(x):
    return float(x) if x not in ("", None, "None") else np.nan


def save(fig, out, name):
    for ext in ("pdf", "png"):
        fig.savefig(out / f"{name}.{ext}", dpi=300)
    plt.close(fig)
    print(f"wrote {name}")


# ---------- data ----------

def substrate_rates(results):
    rows = read(results / "e1-record-offchain" / "aggregate.csv")
    by_n = {}
    for r in rows:
        by_n.setdefault(int(r["authorities"]), []).append(r)
    for n in by_n:
        by_n[n].sort(key=lambda r: f(r["offered_tps"]))
    return by_n


def fabric_rows(results, part):
    return [r for r in read(results / "fabric-baseline" / "aggregate_fabric.csv") if r["part"] == part]


# ---------- figures ----------

def fig_throughput(results, out):
    sub = substrate_rates(results)
    fab = sorted(fabric_rows(results, "rates-matched"), key=lambda r: f(r["case"]))
    fig, ax = plt.subplots(figsize=(5.2, 3.6))
    lim = [8, 1200]
    ax.plot(lim, lim, color=MUTED, lw=0.8, ls=":", zorder=1)
    ax.annotate("throughput = offered", (12, 17), color=MUTED, fontsize=7, rotation=38)
    styles = {3: (BLUE, "o", "-"), 5: (ORANGE, "s", "--"), 7: (AQUA, "^", "-.")}
    for n, (c, m, ls) in styles.items():
        xs = [f(r["offered_tps"]) for r in sub[n]]
        ys = [f(r["throughput_tps_mean"]) for r in sub[n]]
        ax.plot(xs, ys, color=c, marker=m, ls=ls, label=f"Substrate, N={n}", zorder=3)
    xs = [f(r["case"]) for r in fab]
    ys = [f(r["throughput_tps_mean"]) for r in fab]
    ax.plot(xs, ys, color=YELLOW, marker="D", ls="-", label="Fabric (matched)", zorder=3)
    ax.axhline(233, color=BLUE, lw=0.6, ls=(0, (2, 3)))
    ax.annotate("Substrate capacity 233 TPS", (9, 250), color=INK2, fontsize=7)
    ax.set(xscale="log", yscale="log", xlim=lim, ylim=lim, xlabel="Offered load (tx/s)",
           ylabel="Sustained throughput (tx/s)", title="Throughput vs offered load")
    ax.legend(loc="upper left")
    save(fig, out, "fig1_throughput")


def fig_latency(results, out):
    sub = substrate_rates(results)[3]
    fab = sorted(fabric_rows(results, "rates-matched"), key=lambda r: f(r["case"]))
    fig, ax = plt.subplots(figsize=(5.2, 3.6))
    xs = [f(r["offered_tps"]) for r in sub]
    series = [
        (xs, [f(r["finality_p50_s_mean"]) for r in sub], BLUE, "o", "-", "Substrate finality"),
        (xs, [f(r["inclusion_p50_s_mean"]) for r in sub], ORANGE, "s", "--", "Substrate inclusion"),
        ([f(r["case"]) for r in fab], [f(r["commit_p50_s_mean"]) for r in fab], YELLOW, "D", "-", "Fabric commit (final)"),
    ]
    for x, y, c, m, ls, lab in series:
        ax.plot(x, y, color=c, marker=m, ls=ls, label=lab)
        # Direct label above each line's first point, where the plot is clear.
        ax.annotate(lab, (x[0], y[0]), xytext=(0, 7), textcoords="offset points", color=INK2, fontsize=7.5)
    ax.axvline(233, color=MUTED, lw=0.6, ls=":")
    ax.annotate("Substrate\ncapacity", (240, 110), color=MUTED, fontsize=7)
    ax.set(xscale="log", yscale="log", xlabel="Offered load (tx/s)", ylabel="Median latency (s)",
           title="Latency vs offered load (Substrate N=3; Fabric matched)", ylim=(0.5, 200), xlim=(8, 1300))
    ax.legend(loc="upper left")
    save(fig, out, "fig2_latency")


def fig_capacity(results, out):
    sub = {r["mode"]: r for r in read(results / "e5-storage" / "aggregate_e5.csv") if r["part"] == "capacity"}
    fab = {r["case"]: r for r in fabric_rows(results, "capacity")}
    ops = [("transfer", "Transfer"), ("appointment", "Appointment"), ("offchain", "Off-chain\nrecord"),
           ("onchain-1024", "On-chain\n1 KiB"), ("onchain-4096", "On-chain\n4 KiB"),
           ("onchain-16384", "On-chain\n16 KiB"), ("onchain-65536", "On-chain\n64 KiB")]
    x = np.arange(len(ops))
    w = 0.38
    sv = [f(sub[o]["capacity_tps_mean"]) if o in sub else np.nan for o, _ in ops]
    fv = [f(fab[o]["throughput_tps_mean"]) if o in fab else np.nan for o, _ in ops]
    fe = [f(fab[o]["throughput_tps_sd"]) if o in fab else 0 for o, _ in ops]
    fig, ax = plt.subplots(figsize=(6.4, 3.4))
    b1 = ax.bar(x - w / 2 - 0.01, sv, w, color=BLUE, label="Substrate (weight / length bound)")
    b2 = ax.bar(x + w / 2 + 0.01, fv, w, color=YELLOW, yerr=fe, ecolor=INK2, capsize=2, label="Fabric (sustained, matched)")
    for bars, errs in ((b1, [0] * len(ops)), (b2, fe)):
        for b, e in zip(bars, errs):
            h = b.get_height()
            cx = b.get_x() + b.get_width() / 2
            if np.isfinite(h):
                # Above the error bar, so the value never sits on the whisker.
                ax.annotate(f"{h:.0f}" if h >= 10 else f"{h:.1f}", (cx, h + (e if np.isfinite(e) else 0)),
                            xytext=(0, 2), textcoords="offset points", ha="center", fontsize=7, color=INK2)
            else:
                ax.annotate("n/a", (cx, 6), ha="center", fontsize=7, color=MUTED)
    ax.set_xticks(x, [l for _, l in ops], fontsize=7.5)
    ax.set(yscale="log", ylim=(5, 1500), ylabel="Capacity (tx/s)", title="Capacity per operation")
    ax.grid(axis="x", visible=False)
    ax.legend(loc="upper right")
    save(fig, out, "fig3_capacity")


def fig_storage(results, out):
    sub = {r["mode"]: r for r in read(results / "e5-storage" / "aggregate_e5.csv") if r["part"] == "fixed"}
    fab = {r["case"]: r for r in fabric_rows(results, "fixed")}
    modes = [("offchain", 0), ("onchain-1024", 1024), ("onchain-4096", 4096), ("onchain-16384", 16384), ("onchain-65536", 65536)]
    labels = ["off-chain", "1 KiB", "4 KiB", "16 KiB", "64 KiB"]
    x = np.arange(len(modes))
    sub_body = [f(sub[m]["extrinsic_bytes_mean"]) for m, _ in modes]
    sub_db = [f(sub[m]["db_growth_per_record_bytes_mean"]) for m, _ in modes]
    fab_body = [f(fab[m]["block_size_mean_bytes_mean"]) / f(fab[m]["block_txs_mean_mean"]) for m, _ in modes]
    fig, ax = plt.subplots(figsize=(5.2, 3.6))
    for ys, c, mk, ls, lab in (
        (fab_body, YELLOW, "D", "-", "Fabric block bytes / record"),
        (sub_db, ORANGE, "s", "--", "Substrate node DB growth / record"),
        (sub_body, BLUE, "o", "-", "Substrate block bytes / record"),
    ):
        ax.plot(x, ys, color=c, marker=mk, ls=ls, label=lab)
    ax.set_xticks(x, labels)
    ax.set(yscale="log", xlabel="Record stored", ylabel="Bytes per record", title="Storage cost per record (5 tx/s)")
    ax.legend(loc="upper left")
    save(fig, out, "fig4_storage")


def fig_faults(results, out):
    cases = [("n5-f1", "N=5, f=1 (f < N/3): finality continues"), ("n5-f2", "N=5, f=2 (f ≥ N/3): finality stalls")]
    fig, axes = plt.subplots(1, 2, figsize=(7.2, 3.0), sharey=True)
    for ax, (case, title) in zip(axes, cases):
        run = results / "e4-faults" / "faults" / case / "rep1"
        ev = {r["event"]: int(r["epochMs"]) for r in read(run / "events.csv")}
        t0 = ev["load_start"]
        stop = next(v for k, v in ev.items() if k.startswith("fault_stop"))
        restart = next(v for k, v in ev.items() if k.startswith("fault_restart"))
        rows = [r for r in read(run / "probe.csv") if r["node"] == "0" and r["rpcMs"] != "down" and r["finalized"]]
        t = [(int(r["epochMs"]) - t0) / 1000 for r in rows]
        ax.axvspan((stop - t0) / 1000, (restart - t0) / 1000, color=GRID, alpha=0.7, lw=0)
        ax.annotate("authorities\noffline", ((stop - t0) / 1000 + 2, 2), color=INK2, fontsize=7)
        ax.plot(t, [int(r["best"]) for r in rows], color=BLUE, lw=1.6, label="best block")
        ax.plot(t, [int(r["finalized"]) for r in rows], color=ORANGE, lw=1.6, ls="--", label="finalized block")
        ax.set(title=title, xlabel="Time since load start (s)", xlim=(0, 200))
        ax.title.set_fontsize(8.5)
    axes[0].set_ylabel("Block number (node 0)")
    axes[0].legend(loc="upper left")
    save(fig, out, "fig5_faults")


def fig_delay(results, out):
    rows = read(results / "e6-network-delay" / "aggregate_e6.csv")
    fig, ax = plt.subplots(figsize=(5.2, 3.4))
    for n, c, m, ls in ((3, BLUE, "o", "-"), (5, ORANGE, "s", "--"), (7, AQUA, "^", "-.")):
        rs = sorted((r for r in rows if int(r["authorities"]) == n), key=lambda r: int(r["delay_ms"]))
        x = [int(r["delay_ms"]) for r in rs]
        y = [f(r["finality_p50_s_mean"]) for r in rs]
        e = [f(r["finality_p50_s_sd"]) for r in rs]
        ax.errorbar(x, y, yerr=e, color=c, marker=m, ls=ls, capsize=2, label=f"N={n}")
        ax.annotate(f"N={n}", (x[-1], y[-1]), xytext=(9, {3: -9, 5: 0, 7: 9}[n]), textcoords="offset points",
                    color=INK2, fontsize=8, va="center")
    ax.set(xlabel="Emulated one-way p2p delay (ms)", ylabel="Median finality latency (s)",
           title="Finality vs network delay (50 tx/s): +0.8 s at 100 ms", xlim=(-5, 120))
    ax.legend(loc="upper left")
    save(fig, out, "fig6_delay")


def fig_block_model(results, out, fit):
    sub = [(int(b["ours"]), int(b["sizeBytes"])) for p in sorted((results / "e1-record-offchain").glob("n*/rate*/rep*/blocks.csv"))
           for b in read(p) if int(b["ours"]) > 0]
    fab = [(int(b["transactions"]), int(b["sizeBytes"])) for p in sorted((results / "fabric-baseline" / "rates" / "matched").glob("rate*/rep*/blocks.csv"))
           for b in read(p) if int(b["ours"]) > 0]
    fig, axes = plt.subplots(1, 2, figsize=(7.2, 3.0))
    for ax, pts, key, c, title in (
        (axes[0], sub, "substrate_block_size_bytes_vs_our_txs", BLUE, "Substrate"),
        (axes[1], fab, "fabric_block_size_bytes_vs_txs", YELLOW, "Fabric"),
    ):
        x, y = np.array(pts).T
        ax.scatter(x, y / 1e6, s=6, color=c, alpha=0.35, lw=0)
        fr = fit[key]
        xx = np.linspace(0, x.max(), 50)
        ax.plot(xx, (fr["intercept"] + fr["slope"] * xx) / 1e6, color=INK, lw=1.0)
        ax.annotate(f"{fr['slope']:,.1f} B/tx + {fr['intercept']:,.0f} B\nR² = {fr['r2']:.5f}, n = {fr['n']:,}",
                    (0.04, 0.83), xycoords="axes fraction", fontsize=7.5, color=INK2)
        ax.set(title=f"{title}: block size vs transactions", xlabel="Transactions in block", ylabel="Block size (MB)")
        ax.title.set_fontsize(8.5)
    save(fig, out, "fig7_block_model")


def main(results, out):
    results, out = Path(results), Path(out)
    out.mkdir(parents=True, exist_ok=True)
    fit = json.loads((results / "analysis" / "model_fit.json").read_text())
    fig_throughput(results, out)
    fig_latency(results, out)
    fig_capacity(results, out)
    fig_storage(results, out)
    fig_faults(results, out)
    fig_delay(results, out)
    fig_block_model(results, out, fit)


if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2])
