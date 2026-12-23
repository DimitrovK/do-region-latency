#!/usr/bin/env python3
"""Single-stream iperf3 on a few pairs under three TCP settings, then restore the defaults.

  default  Ubuntu 24.04 as shipped (cubic, tcp_rmem max 6 MB)
  buffers  tcp_rmem / tcp_wmem max raised to 64 MB, still cubic
  bbr      64 MB buffers plus BBR congestion control and the fq qdisc

Writes results/tune.jsonl.
"""
import json
import subprocess
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
RES = ROOT / "results"
SSH = ["ssh", "-F", str(ROOT / "lab" / "ssh_config")]
PAIRS = [("fra1", "ams3"), ("ams3", "nyc3"), ("lon1", "sgp1"), ("fra1", "syd1")]
REPS = 3

SETTINGS = {
    "default": "sysctl -qw net.ipv4.tcp_rmem='4096 131072 6291456' net.ipv4.tcp_wmem='4096 16384 4194304' "
               "net.core.rmem_max=212992 net.core.wmem_max=212992 net.ipv4.tcp_congestion_control=cubic "
               "net.core.default_qdisc=fq_codel; tc qdisc replace dev eth0 root fq_codel",
    "buffers": "sysctl -qw net.ipv4.tcp_rmem='4096 131072 67108864' net.ipv4.tcp_wmem='4096 16384 67108864' "
               "net.core.rmem_max=67108864 net.core.wmem_max=67108864 net.ipv4.tcp_congestion_control=cubic "
               "net.core.default_qdisc=fq_codel; tc qdisc replace dev eth0 root fq_codel",
    "bbr": "modprobe tcp_bbr; sysctl -qw net.ipv4.tcp_rmem='4096 131072 67108864' "
           "net.ipv4.tcp_wmem='4096 16384 67108864' net.core.rmem_max=67108864 net.core.wmem_max=67108864 "
           "net.core.default_qdisc=fq net.ipv4.tcp_congestion_control=bbr; tc qdisc replace dev eth0 root fq",
}


def hosts():
    return {l.split("\t")[1]: l.split("\t")[2] for l in (RES / "hosts.tsv").read_text().splitlines()}


def ssh(region, cmd):
    return subprocess.run(SSH + [region, cmd], capture_output=True, text=True, timeout=120)


def main():
    ip = hosts()
    nodes = sorted({n for p in PAIRS for n in p})
    out = RES / "tune.jsonl"
    out.write_text("")
    for name in ["default", "buffers", "bbr", "default"]:
        for n in nodes:
            r = ssh(n, SETTINGS[name] + "; sysctl -n net.ipv4.tcp_congestion_control")
            assert r.returncode == 0, (n, r.stderr)
        if out.read_text().count('"setting": "default"') >= len(PAIRS) * REPS and name == "default":
            print("defaults restored")
            break
        for rep in range(REPS):
            for a, b in PAIRS:
                p = ssh(a, f"iperf3 -c {ip[b]} -t 6 -O 1 -J")
                j = json.loads(p.stdout)
                end = j["end"]
                row = {"setting": name, "rep": rep, "src": a, "dst": b,
                       "mbps": end["sum_received"]["bits_per_second"] / 1e6,
                       "retransmits": end["sum_sent"].get("retransmits"),
                       "max_snd_cwnd": max(s["sender"].get("max_snd_cwnd", 0) for s in end["streams"]),
                       "t": time.time()}
                with out.open("a") as f:
                    f.write(json.dumps(row) + "\n")
                print(name, rep, a, b, round(row["mbps"]), flush=True)


if __name__ == "__main__":
    main()
