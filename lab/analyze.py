#!/usr/bin/env python3
"""Turn results/*.json into charts/*.png and results/summary.json.

  uv run --with matplotlib --with numpy lab/analyze.py
"""
import json
import math
import statistics as st
from collections import defaultdict
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np

ROOT = Path(__file__).resolve().parent.parent
RES, OUT = ROOT / "results", ROOT / "charts"
OUT.mkdir(exist_ok=True)
CITIES = json.loads((ROOT / "lab" / "cities.json").read_text())
FIBER_KM_PER_MS = 200.0  # light in fiber, about 2/3 of c

plt.rcParams.update({
    "figure.dpi": 150, "font.size": 10, "axes.spines.top": False, "axes.spines.right": False,
    "axes.titleweight": "bold", "axes.titlesize": 12,
})
BLUE, ORANGE, GREY = "#0069ff", "#f5a623", "#9aa5b1"


def km(a, b):
    la1, lo1 = map(math.radians, CITIES[a[:3]][1:])
    la2, lo2 = map(math.radians, CITIES[b[:3]][1:])
    h = math.sin((la2 - la1) / 2) ** 2 + math.cos(la1) * math.cos(la2) * math.sin((lo2 - lo1) / 2) ** 2
    return 2 * 6371 * math.asin(math.sqrt(h))


def label(r):
    return f"{r}\n{CITIES[r[:3]][0]}"


ping = json.loads((RES / "ping.json").read_text())
rtt = {}
for row in ping["rows"]:
    v = sorted(x for x in row["rtt_ms"] if x is not None)
    rtt[(row["src"], row["dst"])] = {
        "min": v[0], "median": st.median(v), "p99": v[max(0, math.ceil(0.99 * len(v)) - 1)],
        "lost": len(row["rtt_ms"]) - len(v), "sent": len(row["rtt_ms"]),
    }
regions = sorted({a for a, _ in rtt}, key=lambda r: CITIES[r[:3]][2])  # west to east

# 1. heatmap of median RTT
n = len(regions)
M = np.full((n, n), np.nan)
for i, a in enumerate(regions):
    for j, b in enumerate(regions):
        if a != b:
            M[i, j] = rtt[(a, b)]["median"]
fig, ax = plt.subplots(figsize=(8.5, 7))
im = ax.imshow(M, cmap="YlOrRd", vmin=0, vmax=np.nanmax(M))
ax.set_xticks(range(n), regions, rotation=0)
ax.set_yticks(range(n), [label(r).replace("\n", "  ") for r in regions])
for i in range(n):
    for j in range(n):
        if i != j:
            v = M[i, j]
            ax.text(j, i, f"{v:.0f}", ha="center", va="center", fontsize=8,
                    color="white" if v > 0.6 * np.nanmax(M) else "black")
ax.set_title("Median round trip between DigitalOcean regions (ms)")
ax.set_xlabel("to")
ax.set_ylabel("from")
for s in ax.spines.values():
    s.set_visible(False)
fig.colorbar(im, ax=ax, shrink=0.75, label="ms")
fig.tight_layout()
fig.savefig(OUT / "rtt-heatmap.png")
plt.close(fig)

# 2. RTT vs distance, with the fiber limit
pairs = [(a, b) for a, b in rtt if a < b]
xs = [km(a, b) for a, b in pairs]
ys = [min(rtt[(a, b)]["min"], rtt[(b, a)]["min"]) for a, b in pairs]
stretch = {p: y / (2 * x / FIBER_KM_PER_MS) for p, x, y in zip(pairs, xs, ys)}
fig, ax = plt.subplots(figsize=(8.5, 5.5))
blr = ["blr1" in p for p in pairs]
ax.scatter([x for x, b in zip(xs, blr) if not b], [y for y, b in zip(ys, blr) if not b],
           s=28, color=BLUE, label="DigitalOcean backbone the whole way", zorder=3)
ax.scatter([x for x, b in zip(xs, blr) if b], [y for y, b in zip(ys, blr) if b],
           s=28, color=ORANGE, label="to or from blr1 (leaves via other carriers)", zorder=3)
line = np.linspace(0, max(xs) * 1.05, 50)
ax.plot(line, 2 * line / FIBER_KM_PER_MS, color=GREY, ls="--", label="light in fiber, straight line")
for p, x, y in zip(pairs, xs, ys):
    if p in {("mkc1", "nyc3"), ("nyc3", "tor1"), ("ams3", "syd1"), ("syd1", "tor1"), ("nyc3", "sgp1"), ("mkc1", "ric1")}:
        ax.annotate(f"{p[0]}–{p[1]}", (x, y), textcoords="offset points", xytext=(5, 4), fontsize=8)
ax.set_xlabel("great-circle distance between the cities (km)")
ax.set_ylabel("lowest round trip seen (ms)")
ax.set_title("Round trip against distance, every region pair")
ax.legend(frameon=False, loc="upper left")
ax.set_xlim(0)
ax.set_ylim(0)
fig.tight_layout()
fig.savefig(OUT / "rtt-vs-distance.png")
plt.close(fig)

# 3. laptop to each region
local = json.loads((RES / "local.json").read_text())["rows"]
local.sort(key=lambda r: st.median(r["ping_ms"]))
fig, ax = plt.subplots(figsize=(8.5, 4.5))
names = [r["region"] for r in local]
med = [st.median(r["ping_ms"]) for r in local]
conn = [st.median([c for c in r["tcp_connect_ms"] if c]) for r in local]
y = np.arange(len(names))
ax.barh(y, med, height=0.6, color=BLUE)
ax.set_yticks(y, [label(r).replace("\n", "  ") for r in names])
ax.invert_yaxis()
for yy, v in zip(y, med):
    ax.text(v + 3, yy, f"{v:.0f}", va="center", fontsize=8)
ax.set_xlabel("ping round trip, median of 50 (ms)")
ax.set_title("From a home connection in Europe to each region")
fig.tight_layout()
fig.savefig(OUT / "from-home.png")
plt.close(fig)

summary = {
    "regions": regions,
    "rtt": {f"{a}>{b}": v for (a, b), v in rtt.items()},
    "stretch": {f"{a}-{b}": round(s, 2) for (a, b), s in stretch.items()},
    "km": {f"{a}-{b}": round(x) for (a, b), x in zip(pairs, xs)},
    "local": {r["region"]: {"ping_median": st.median(r["ping_ms"]), "ping_min": min(r["ping_ms"]),
                            "tcp_median": st.median([c for c in r["tcp_connect_ms"] if c])} for r in local},
}

# 4. throughput, if iperf ran
ip = RES / "iperf.jsonl"
if ip.exists() and ip.stat().st_size:
    rows = [json.loads(l) for l in ip.read_text().splitlines()]
    tp = defaultdict(dict)
    for r in rows:
        if r["bps"]:
            tp[(r["src"], r["dst"])][r["test"]] = r["bps"] / 1e6
    ok = [(k, v) for k, v in tp.items() if "single" in v and "p8" in v]
    fig, ax = plt.subplots(figsize=(8.5, 5.5))
    x = [rtt[k]["median"] for k, _ in ok]
    ax.scatter(x, [v["single"] for _, v in ok], s=22, color=BLUE, label="1 TCP stream")
    ax.scatter(x, [v["p8"] for _, v in ok], s=22, color=ORANGE, label="8 TCP streams")
    rr = np.linspace(8, max(x) * 1.02, 100)
    ax.plot(rr, 3 * 8 * 1.048576 / (rr / 1000), color=GREY, ls="--", label="3 MB window ÷ round trip")
    ax.set_xlabel("median round trip (ms)")
    ax.set_ylabel("throughput (Mbit/s)")
    ax.set_ylim(0, 2100)
    ax.set_title("iperf3 throughput between regions, 6 s per test")
    ax.legend(frameon=False)
    ax.set_xlim(0)
    fig.tight_layout()
    fig.savefig(OUT / "throughput-vs-rtt.png")
    plt.close(fig)
    summary["iperf"] = {f"{a}>{b}": v for (a, b), v in tp.items()}
    summary["iperf_retransmits"] = {f"{r['src']}>{r['dst']}:{r['test']}": r["retransmits"] for r in rows}
    summary["iperf_errors"] = [r for r in rows if r.get("error")]

# 5. single stream under three TCP settings
tf = RES / "tune.jsonl"
if tf.exists() and tf.stat().st_size:
    trows = [json.loads(l) for l in tf.read_text().splitlines()]
    tpairs = []
    for r in trows:
        if (r["src"], r["dst"]) not in tpairs:
            tpairs.append((r["src"], r["dst"]))
    sets = [("default", GREY, "Ubuntu default (cubic, 6 MB max buffer)"),
            ("buffers", BLUE, "64 MB max buffers, cubic"),
            ("bbr", ORANGE, "64 MB max buffers, BBR + fq")]
    fig, ax = plt.subplots(figsize=(8.5, 4.8))
    xx = np.arange(len(tpairs))
    for k, (name, color, lab) in enumerate(sets):
        vals = [st.median([r["mbps"] for r in trows if r["setting"] == name and (r["src"], r["dst"]) == pp])
                for pp in tpairs]
        ax.bar(xx + (k - 1) * 0.27, vals, width=0.27, color=color, label=lab)
        for x0, v in zip(xx, vals):
            ax.text(x0 + (k - 1) * 0.27, v + 20, f"{v:.0f}", ha="center", fontsize=7.5)
    ax.set_xticks(xx, [f"{a} → {b}\n{rtt[(a, b)]['median']:.0f} ms" for a, b in tpairs])
    ax.set_ylabel("Mbit/s, median of 3 runs")
    ax.set_title("One TCP stream, same Droplets, three kernel settings")
    ax.legend(frameon=False, loc="upper right")
    fig.tight_layout()
    fig.savefig(OUT / "single-stream-tuning.png")
    plt.close(fig)
    summary["tune"] = trows

(RES / "summary.json").write_text(json.dumps(summary, indent=1))
print("charts:", sorted(p.name for p in OUT.glob("*.png")))
