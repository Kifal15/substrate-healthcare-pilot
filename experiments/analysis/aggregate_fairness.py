#!/usr/bin/env python3
"""Aggregate the fairness experiments (experiments/fairness/sweep.sh).

Usage: aggregate_fairness.py <root>

  s2       per offered rate: processed tx/s (steady), completed %, median inclusion, median and
           95th-percentile finality, largest queue; mean ± SD over repetitions
  ffaults  per Fabric fault case: blocks committed during the 60 s failure, longest gap
           between blocks during the failure, time until commits resumed after the restart
           (only where they stopped), completed %, rejected transactions, slowest commit time
  equiv    per Substrate case: blocks finalized while the duplicates ran, largest finality lag,
           slots with two blocks from one author, GRANDPA rounds with a detected equivocation,
           finalized heights compared across honest nodes and mismatches, completed %,
           slowest finality time
  fraft4   Fabric on four orderers: processed tx/s, completed %, median and p95 commit time
Writes <root>/fairness.md and prints it.
"""
import csv
import json
import re
import statistics
import sys
from pathlib import Path


def rd(p):
    with open(p, newline="") as fh:
        return list(csv.DictReader(fh))


def ms(xs, d=2):
    xs = [x for x in xs if x is not None]
    if not xs:
        return "–"
    m = statistics.fmean(xs)
    sd = statistics.stdev(xs) if len(xs) > 1 else 0.0
    return f"{m:.{d}f} ± {sd:.{d}f}"


def events(run):
    return {r["event"]: int(r["epochMs"]) for r in rd(run / "events.csv")}


def summ(run):
    return json.loads((run / "summary.json").read_text())


def get(d, path):
    for k in path.split("."):
        if d is None:
            return None
        d = d.get(k)
    return d


def backlog_max(run):
    blocks = rd(run / "blocks.csv")
    subs = sorted(float(t["tSubmit"]) for t in rd(run / "txs.csv") if t.get("tSubmit"))
    j = inc = best = 0
    for b in blocks:
        t = int(b["timestampMs"])
        while j < len(subs) and subs[j] <= t:
            j += 1
        inc += int(b["ours"])
        best = max(best, j - inc)
    return best


out = []
root = Path(sys.argv[1])

# ---- s2 ----
rates = sorted({int(p.name[4:]) for p in (root / "s2").glob("rate*") if p.is_dir()})
if rates:
    out += ["## Substrate, 2 s blocks (3 nodes, off-chain records, 120 s)", "",
            "| Sent (tx/s) | Runs | Processed (tx/s) | Completed (%) | Median inclusion (s) | Median finality (s) | p95 finality (s) | Largest queue (tx) | Block interval (s) |",
            "|---|---|---|---|---|---|---|---|---|"]
    for r in rates:
        runs = [p.parent for p in sorted((root / "s2" / f"rate{r}").glob("rep*/summary.json"))]
        S = [summ(p) for p in runs]
        out.append(f"| {r} | {len(S)} | {ms([get(s, 'throughput.steady.tps') for s in S], 1)} | "
                   f"{ms([100 * s['counts']['dispatchSucceeded'] / s['counts']['planned'] for s in S], 1)} | "
                   f"{ms([get(s, 'latencyS.inclusion.p50') for s in S])} | {ms([get(s, 'latencyS.finality.p50') for s in S])} | "
                   f"{ms([get(s, 'latencyS.finality.p95') for s in S])} | {ms([backlog_max(p) for p in runs], 0)} | "
                   f"{ms([get(s, 'blockIntervalS.mean') for s in S])} |")
    out.append("")

# ---- ffaults ----
CASES = [("o1", "1 of 4 orderers (follower)", "Yes"), ("oleader", "1 of 4 orderers (leader)", "Yes"),
         ("o2", "2 of 4 orderers (incl. leader)", "No"), ("p1", "1 of 2 peers (peer0.org2)", "No")]
if (root / "ffaults").exists():
    out += ["## Fabric node failures (4 etcdraft orderers, 60 s at 10 tx/s)", "",
            "| Nodes stopped | Within limit? | Runs | Blocks committed during failure | Longest gap between blocks during failure (s) | Commits resumed after restart (s) | Completed (%) | Rejected (tx) | Slowest commit (s) |",
            "|---|---|---|---|---|---|---|---|---|"]
    for c, label, within in CASES:
        runs = [p.parent for p in sorted((root / "ffaults" / c).glob("rep*/summary.json"))]
        if not runs:
            continue
        nb, gap, rec, comp, rej, slow = [], [], [], [], [], []
        for run in runs:
            ev = events(run)
            st = next(v for k, v in ev.items() if k.startswith("fault_stop"))
            rs = next(v for k, v in ev.items() if k.startswith("fault_restart"))
            bl = sorted(float(b["tArrived"]) for b in rd(run / "blocks.csv") if int(b["ours"]) > 0)
            during = [t for t in bl if st <= t < rs]
            nb.append(len(during))
            pts = [st] + during + [rs]
            gap.append(max(b - a for a, b in zip(pts, pts[1:])) / 1000)
            after = [t for t in bl if t >= rs]
            stalled = (rs - (during[-1] if during else st)) > 10_000
            rec.append(((after[0] - rs) / 1000) if (stalled and after) else None)
            s = summ(run)
            comp.append(100 * s["counts"]["dispatchSucceeded"] / s["counts"]["planned"])
            rej.append(sum(1 for t in rd(run / "txs.csv") if t["rpcError"]))
            lat = [(float(t["tCommitted"]) - float(t["tSubmit"])) / 1000 for t in rd(run / "txs.csv")
                   if t["tCommitted"] and t["success"] == "true"]
            slow.append(max(lat) if lat else None)
        out.append(f"| {label} | {within} | {len(runs)} | {ms(nb, 1)} | {ms(gap, 1)} | {ms(rec, 1)} | {ms(comp, 1)} | "
                   f"{ms(rej, 0)} | {ms(slow, 1)} |")
    out.append("")

# ---- equiv ----
if (root / "equiv").exists():
    out += ["## Substrate equivocating authorities (duplicate node with the same keys for 60 s, 10 tx/s)", "",
            "| Equivocating | Runs | Blocks finalized while equivocating | Largest finality lag (blocks) | Slots with two blocks (seen by honest nodes) | GRANDPA rounds with a detected vote equivocation | Heights compared | Mismatches | Completed (%) | Slowest finality (s) |",
            "|---|---|---|---|---|---|---|---|---|---|"]
    for case in sorted((root / "equiv").glob("n*-f*")):
        n, f = map(int, re.findall(r"\d+", case.name))
        runs = [p.parent for p in sorted(case.glob("rep*/summary.json"))]
        fin, lag, slots, rounds, hts, mis, comp, slow = [], [], [], [], [], [], [], []
        for run in runs:
            ev = events(run)
            a, b = ev["equiv_start"], ev["equiv_stop"]
            n0 = [r for r in rd(run / "probe.csv") if int(r["node"]) == 0 and r["rpcMs"] != "down" and r["finalized"]
                  and a <= int(r["epochMs"]) < b]
            fin.append(int(n0[-1]["finalized"]) - int(n0[0]["finalized"]) if len(n0) > 1 else None)
            lag.append(max((int(r["best"]) - int(r["finalized"]) for r in n0), default=None))
            sl, rn = set(), set()
            for i in range(n):  # block equivocations seen by the honest nodes
                txt = (run / f"node{i}.log").read_text(errors="replace")
                sl |= set(re.findall(r"Slot author is equivocating at slot (\d+)", txt))
            for lf in run.glob("*.log"):  # GRANDPA vote equivocations detected by any node
                rn |= set(re.findall(r"Detected (?:prevote|precommit) equivocation.*?round_number: (\d+)",
                                     lf.read_text(errors="replace")))
            slots.append(len(sl))
            rounds.append(len(rn))
            m = re.search(r"heights_checked=(\d+) mismatches=(\d+)", (run / "safety.txt").read_text())
            hts.append(int(m.group(1)))
            mis.append(int(m.group(2)))
            s = summ(run)
            comp.append(100 * s["counts"]["dispatchSucceeded"] / s["counts"]["planned"])
            slow.append(get(s, "latencyS.finality.max"))
        out.append(f"| {f} of {n} | {len(runs)} | {ms(fin, 1)} | {ms(lag, 1)} | {ms(slots, 1)} | {ms(rounds, 1)} | "
                   f"{ms(hts, 0)} | {sum(mis)} | {ms(comp, 1)} | {ms(slow, 1)} |")
    out.append("")

# ---- fraft4 ----
if (root / "fraft4").exists():
    out += ["## Fabric on 4 etcdraft orderers (matched setting, off-chain records, 120 s)", "",
            "| Sent (tx/s) | Runs | Processed (tx/s) | Completed (%) | Median commit (s) | p95 commit (s) |", "|---|---|---|---|---|---|"]
    for rd_ in sorted((root / "fraft4").glob("rate*"), key=lambda p: int(p.name[4:])):
        S = [summ(p.parent) for p in sorted(rd_.glob("rep*/summary.json"))]
        out.append(f"| {rd_.name[4:]} | {len(S)} | {ms([get(s, 'throughput.steady.tps') for s in S], 1)} | "
                   f"{ms([100 * s['counts']['dispatchSucceeded'] / s['counts']['planned'] for s in S], 1)} | "
                   f"{ms([get(s, 'latencyS.finality.p50') for s in S])} | {ms([get(s, 'latencyS.finality.p95') for s in S])} |")
    out.append("")

(root / "fairness.md").write_text("\n".join(out) + "\n")
print("\n".join(out))
