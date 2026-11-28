#!/usr/bin/env python3
"""Resource sampler: once a second, CPU (% of one core) and memory of every Substrate node process,
and (with --docker) CPU and memory of the Fabric containers plus the peers' ledger size.
Also records whether a load generator is running, so analysis can keep only the load window.

Usage: sample.py <out.csv> [--docker]     (stops when <out.csv>.stop exists)
"""
import os, subprocess, sys, time

OUT = sys.argv[1]; DOCKER = "--docker" in sys.argv
HZ = os.sysconf("SC_CLK_TCK")


def procs():
    res = {}; load = 0
    for p in os.listdir("/proc"):
        if not p.isdigit(): continue
        try:
            comm = open(f"/proc/{p}/comm").read().strip()
            cmd = open(f"/proc/{p}/cmdline", "rb").read().replace(b"\0", b" ").decode(errors="ignore")
        except OSError:
            continue
        if "loadgen" in cmd and "node" in comm:
            load = 1
        if comm.startswith("solochain-templ"):
            try:
                st = open(f"/proc/{p}/stat").read().rsplit(")", 1)[1].split()
                ticks = int(st[11]) + int(st[12])
                rss = int(open(f"/proc/{p}/statm").read().split()[1]) * os.sysconf("SC_PAGE_SIZE")
            except (OSError, IndexError):
                continue
            res[p] = (ticks, rss)
    return res, load


def docker_stats():
    try:
        out = subprocess.run(["docker", "stats", "--no-stream", "--format", "{{.Name}},{{.CPUPerc}},{{.MemUsage}}"],
                             capture_output=True, text=True, timeout=20).stdout
    except Exception:
        return []
    rows = []
    for line in out.strip().splitlines():
        name, cpu, mem = line.split(",", 2)
        used = mem.split("/")[0].strip()
        num = float("".join(c for c in used if c.isdigit() or c == "."))
        unit = used.lstrip("0123456789.").strip()
        mult = {"B": 1, "KiB": 2**10, "MiB": 2**20, "GiB": 2**30, "kB": 1e3, "MB": 1e6, "GB": 1e9}.get(unit, 1)
        rows.append((name, float(cpu.strip("%") or 0), num * mult))
    return rows


def ledger_bytes(name):
    try:
        out = subprocess.run(["docker", "exec", name, "du", "-sb", "/var/hyperledger/production"],
                             capture_output=True, text=True, timeout=20).stdout
        return int(out.split()[0])
    except Exception:
        return -1


with open(OUT, "w") as f:
    f.write("epochMs,kind,name,cpuPct,memBytes,loadActive\n")
    prev, prev_t = {}, time.time(); i = 0
    while not os.path.exists(OUT + ".stop"):
        time.sleep(1.0)
        now = time.time(); cur, load = procs(); ms = int(now * 1000)
        for pid, (ticks, rss) in cur.items():
            if pid in prev:
                cpu = 100.0 * (ticks - prev[pid][0]) / HZ / (now - prev_t)
                f.write(f"{ms},substrate,pid{pid},{cpu:.2f},{rss},{load}\n")
        prev, prev_t = cur, now
        if DOCKER:
            for name, cpu, mem in docker_stats():
                f.write(f"{ms},docker,{name},{cpu:.2f},{int(mem)},{load}\n")
            if i % 10 == 0:
                for peer in ("peer0.org1.example.com",):
                    lb = ledger_bytes(peer)
                    if lb >= 0: f.write(f"{ms},ledger,{peer},0,{lb},{load}\n")
        f.flush(); i += 1
