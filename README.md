# do-region-latency

Round trips, routes and TCP throughput between 11 DigitalOcean regions, measured from one
small Droplet in each region on 2026-12-23. Write-up:
[Measuring the network between DigitalOcean regions](https://dev.to/remdore).

![Median round trip between regions](charts/rtt-heatmap.png)

## What's here

| Path | What it is |
|---|---|
| `lab/regions.txt` | Region and Droplet size for each node |
| `lab/up.sh` | Creates one Droplet per region (tag `latlab`) with a throwaway SSH key |
| `lab/hosts.sh` | Writes `results/hosts.tsv` and an `ssh_config` for the nodes |
| `lab/run.py ping` | `fping`, 180 probes at 1 s from every node to every other node, all at once |
| `lab/run.py mtr` | `mtr` with AS numbers for every ordered pair |
| `lab/run.py iperf` | `iperf3` for every pair, 1 and 8 streams, both directions, in rounds where no node is in two tests |
| `lab/run.py local` | Ping from the machine running the script to each node |
| `lab/tune.py` | One stream on four pairs under three kernel settings (default, 64 MB buffers, 64 MB buffers + BBR) |
| `lab/analyze.py` | Builds `charts/*.png` and `results/summary.json` |
| `lab/down.sh` | Deletes the Droplets and the SSH key |
| `results/` | Raw output from the run in the write-up |

## Run it yourself

Needs `doctl` signed in, Python 3, and [uv](https://docs.astral.sh/uv/) for the charts.

```sh
./lab/up.sh                 # 11 Droplets, about $0.10 an hour together
./lab/hosts.sh              # wait until all are active, then until /root/ready exists on each
python3 lab/run.py ping
python3 lab/run.py mtr
python3 lab/run.py iperf    # about 25 minutes
python3 lab/tune.py
uv run --with matplotlib --with numpy lab/analyze.py
./lab/down.sh
```

The whole run took about 90 minutes of Droplet time.

## Setup used

- `s-1vcpu-1gb` Basic Droplets, except `ric1` and `mkc1`, which only offer the 1 GB Premium Intel size (`s-1vcpu-1gb-intel`).
- Ubuntu 24.04.5, kernel 6.8, iperf3 3.16, cubic and fq_codel by default.
- `atl1` and `mem1` were left out because they had no Basic sizes on the day.
- All traffic went over the public interfaces.

## Charts

| | |
|---|---|
| ![](charts/rtt-vs-distance.png) | ![](charts/throughput-vs-rtt.png) |
| ![](charts/single-stream-tuning.png) | ![](charts/from-home.png) |
