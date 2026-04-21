# Broadcast Traffic Control — SDN Project

## Overview

This project implements **broadcast traffic detection and control** using an SDN architecture with **Ryu controller** and **Mininet**.

### Architecture

```
    h1 ──┐              ┌── h3
          ├── s1 ──── s2 ──┤
    h2 ──┘              └── h4

    Controller: Ryu (OpenFlow 1.3) @ 127.0.0.1:6653
```

### How It Works

| Step | What Happens |
|------|-------------|
| **1. Detect** | Controller monitors every packet. Broadcast packets (`ff:ff:ff:ff:ff:ff`) are counted per switch/port in a sliding time window. |
| **2. Limit** | When broadcast count exceeds the threshold (default: 10 pkts / 5s), the controller flags a **broadcast storm**. |
| **3. Control** | An OpenFlow **drop rule** (priority 100) is installed on the offending port to block further broadcasts for 30 seconds. |
| **4. Evaluate** | Real-time stats are printed every 5 seconds showing total broadcasts detected, dropped, unicast count, and improvement percentage. |

---

## Prerequisites

Install these on a **Linux machine or VM** (e.g., Ubuntu 20.04+):

```bash
# Mininet
sudo apt-get install -y mininet

# Ryu controller
pip install ryu

# Optional: scapy (for advanced traffic generation)
pip install scapy
```

---

## How to Run

### Step 1: Start the Ryu Controller

Open **Terminal 1**:

```bash
ryu-manager controller.py --verbose
```

You should see:
```
  BROADCAST TRAFFIC CONTROLLER STARTED
  Threshold : 10 pkts / 5s
  Block dur : 30s
```

### Step 2: Start the Mininet Topology

Open **Terminal 2**:

```bash
sudo python topology.py
```

You should see the topology banner and drop into the `mininet>` prompt.

### Step 3: Verify Connectivity

```bash
mininet> pingall
```

Expected output — all hosts can reach each other:
```
h1 -> h2 h3 h4
h2 -> h1 h3 h4
h3 -> h1 h2 h4
h4 -> h1 h2 h3
```

### Step 4: Generate a Broadcast Storm

```bash
mininet> h1 ping -b -c 50 -i 0.05 10.0.0.255
```

This sends 50 broadcast pings at 20 pkts/sec from h1 — enough to trigger the threshold.

### Step 5: Observe Detection & Control (Terminal 1)

Watch the Ryu controller output:

```
⚠️  BROADCAST STORM on switch s1 port 1 — 15 pkts in 5s  (threshold: 10)
🛡️  RULE INSTALLED — DROP broadcast on s1 port 1 for 30s
📊 STATS | Total: 62 | Broadcast: 50 | Dropped: 12 | Unicast: 12 | Active blocks: 1
📈 IMPROVEMENT | Broadcast drop rate: 24.0%
```

### Step 6: Inspect Flow Tables

```bash
mininet> sh ovs-ofctl -O OpenFlow13 dump-flows s1
```

You'll see the drop rule:
```
priority=100,in_port=1,dl_dst=ff:ff:ff:ff:ff:ff actions=drop
```

### Step 7: Test Recovery

After 30 seconds, the rule auto-expires:
```
🔓 UNBLOCKED s1 port 1
```

Broadcasts from h1 will flow normally again.

---

## Tunable Parameters (controller.py)

| Parameter | Default | Description |
|-----------|---------|-------------|
| `BROADCAST_THRESHOLD` | `10` | Max broadcast packets per port before blocking |
| `MONITOR_INTERVAL` | `5` | Seconds between each rate check |
| `BLOCK_DURATION` | `30` | How long (seconds) the drop rule stays active |

Adjust these in the controller class to experiment with different sensitivity levels.

---

## Advanced: Heavy Broadcast Flood with Scapy

For a more aggressive test:

```bash
mininet> h1 python3 -c "
from scapy.all import *
sendp(Ether(dst='ff:ff:ff:ff:ff:ff')/IP(dst='10.0.0.255')/ICMP(),
      iface='h1-eth0', count=200, inter=0.01)"
```

This sends 200 broadcast packets at 100 pkts/sec.

---

## Project Files

| File | Description |
|------|-------------|
| `controller.py` | Ryu SDN controller — detection, control, and evaluation logic |
| `topology.py` | Mininet topology — 2 switches, 4 hosts, remote controller |
| `README.md` | This file |
