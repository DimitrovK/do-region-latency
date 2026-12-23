#!/usr/bin/env python3
"""Measure latency and throughput between every pair of lab Droplets.

Run from the laptop after lab/up.sh and lab/hosts.sh. Writes raw output to results/.

  python3 lab/run.py ping      # fping from every Droplet to every other one, all sources at once
  python3 lab/run.py mtr       # mtr report with AS numbers for every ordered pair
  python3 lab/run.py iperf     # iperf3 for every pair, node-disjoint rounds
  python3 lab/run.py local     # ping and TCP connect time from this machine to every Droplet
"""
import json
import socket
import subprocess
import sys
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
RES = ROOT / "results"
SSH = ["ssh", "-F", str(ROOT / "lab" / "ssh_config")]


def hosts():
    out = []
    for line in (RES / "hosts.tsv").read_text().splitlines():
        name, region, ip, *_ = line.split("\t")
        out.append((region, ip))
    return out


def ssh(region, cmd, timeout=600):
    return subprocess.run(SSH + [region, cmd], capture_output=True, text=True, timeout=timeout)


def ping(count=180, interval_ms=1000):
    hs = hosts()
    started = time.time()

    def one(src):
        targets = " ".join(ip for r, ip in hs if r != src)
        # fping -C prints per-target samples on stderr: "ip : 12.3 12.1 - 12.4 ..."
        p = ssh(src, f"fping -C {count} -p {interval_ms} -t {interval_ms - 1} -q {targets}")
        return src, p.stderr

    with ThreadPoolExecutor(len(hs)) as ex:
        raw = dict(ex.map(one, [r for r, _ in hs]))
    ip2r = {ip: r for r, ip in hs}
    rows = []
    for src, text in raw.items():
        for line in text.splitlines():
            if " : " not in line:
                continue
            ip, samples = line.split(" : ", 1)
            vals = [None if s == "-" else float(s) for s in samples.split()]
            rows.append({"src": src, "dst": ip2r[ip.strip()], "rtt_ms": vals})
    (RES / "ping.json").write_text(json.dumps({"started": started, "count": count,
                                               "interval_ms": interval_ms, "rows": rows}))
    print(f"ping: {len(rows)} pairs")


def mtr(cycles=10):
    hs = hosts()

    def one(src):
        res = []
        for dst, ip in hs:
            if dst == src:
                continue
            p = ssh(src, f"mtr -rwz -j -c {cycles} {ip}")
            try:
                res.append({"src": src, "dst": dst, "report": json.loads(p.stdout)})
            except json.JSONDecodeError:
                res.append({"src": src, "dst": dst, "error": p.stderr[-300:]})
        return res

    with ThreadPoolExecutor(len(hs)) as ex:
        rows = [r for part in ex.map(one, [r for r, _ in hs]) for r in part]
    (RES / "mtr.json").write_text(json.dumps(rows))
    print(f"mtr: {len(rows)} pairs")


def rounds(nodes):
    """Round-robin schedule: every unordered pair once, no node in two pairs per round."""
    ns = list(nodes) + ([None] if len(nodes) % 2 else [])
    n = len(ns)
    for _ in range(n - 1):
        yield [(ns[i], ns[n - 1 - i]) for i in range(n // 2) if ns[i] and ns[n - 1 - i]]
        ns = [ns[0]] + [ns[-1]] + ns[1:-1]


def iperf(seconds=6):
    hs = hosts()
    ip = dict(hs)
    tests = [("single", ""), ("single_rev", "-R"), ("p8", "-P 8"), ("p8_rev", "-P 8 -R")]
    out = RES / "iperf.jsonl"
    out.write_text("")

    def pair(a, b):
        res = []
        for label, flags in tests:
            for attempt in range(3):
                p = ssh(a, f"iperf3 -c {ip[b]} -t {seconds} -O 1 -J {flags}", timeout=120)
                try:
                    j = json.loads(p.stdout)
                except json.JSONDecodeError:
                    j = {"error": p.stderr[-300:]}
                if "error" not in j:
                    break
                time.sleep(3)  # server busy or still starting
            src, dst = (b, a) if label.endswith("rev") else (a, b)
            end = j.get("end", {})
            res.append({
                "src": src, "dst": dst, "test": label.replace("_rev", ""),
                "bps": end.get("sum_received", {}).get("bits_per_second"),
                "retransmits": end.get("sum_sent", {}).get("retransmits"),
                "error": j.get("error"),
                "t": time.time(),
            })
        return res

    for i, rnd in enumerate(rounds([r for r, _ in hs]), 1):
        with ThreadPoolExecutor(len(rnd)) as ex:
            parts = list(ex.map(lambda ab: pair(*ab), rnd))
        with out.open("a") as f:
            for part in parts:
                for row in part:
                    f.write(json.dumps(row) + "\n")
        print(f"iperf round {i}: {len(rnd)} pairs", flush=True)


def local(count=50):
    rows = []
    for region, ip in hosts():
        p = subprocess.run(["ping", "-c", str(count), "-i", "0.2", ip], capture_output=True, text=True)
        rtts = [float(l.split("time=")[1].split()[0]) for l in p.stdout.splitlines() if "time=" in l]
        conns = []
        for _ in range(20):
            t0 = time.perf_counter()
            try:
                with socket.create_connection((ip, 22), timeout=5):
                    conns.append((time.perf_counter() - t0) * 1000)
            except OSError:
                conns.append(None)
            time.sleep(0.1)
        rows.append({"region": region, "ping_ms": rtts, "sent": count, "tcp_connect_ms": conns})
        print(region, f"{min(rtts):.1f} ms" if rtts else "no reply", flush=True)
    (RES / "local.json").write_text(json.dumps({"started": time.time(), "rows": rows}))


if __name__ == "__main__":
    {"ping": ping, "mtr": mtr, "iperf": iperf, "local": local}[sys.argv[1]]()
