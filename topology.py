#!/usr/bin/env python
# topology.py
# Mininet Topology for Broadcast Traffic Control Experiment
#
# Topology:
#
#    h1 ──┐          ┌── h3
#          ├── s1 ── s2 ──┤
#    h2 ──┘          └── h4
#
# 4 hosts, 2 switches, 1 inter-switch link
#
# Run with:
#   sudo python topology.py
#
# Then in the Mininet CLI you can:
#   • pingall                           — verify connectivity
#   • h1 ping -b 10.0.0.255 -c 100 &   — generate broadcast storm
#   • h1 python generate_traffic.py &   — custom broadcast flood

from mininet.net import Mininet
from mininet.node import RemoteController, OVSKernelSwitch
from mininet.cli import CLI
from mininet.log import setLogLevel, info
from mininet.link import TCLink
import time
import os


def create_topology():
    """Create and start the broadcast traffic control topology."""

    setLogLevel('info')

    info('*** Creating network\n')
    net = Mininet(
        controller=RemoteController,
        switch=OVSKernelSwitch,
        link=TCLink,
        autoSetMacs=True,       # auto-assign MACs (00:00:00:00:00:01, etc.)
        autoStaticArp=False,    # let ARP broadcasts happen naturally
    )

    # ------------------------------------------------------------------
    #  Controller (Ryu running on localhost:6653)
    # ------------------------------------------------------------------
    info('*** Adding Ryu controller\n')
    c0 = net.addController(
        'c0',
        controller=RemoteController,
        ip='127.0.0.1',
        port=6653,
    )

    # ------------------------------------------------------------------
    #  Switches
    # ------------------------------------------------------------------
    info('*** Adding switches\n')
    s1 = net.addSwitch('s1', protocols='OpenFlow13')
    s2 = net.addSwitch('s2', protocols='OpenFlow13')

    # ------------------------------------------------------------------
    #  Hosts
    # ------------------------------------------------------------------
    info('*** Adding hosts\n')
    h1 = net.addHost('h1', ip='10.0.0.1/24')
    h2 = net.addHost('h2', ip='10.0.0.2/24')
    h3 = net.addHost('h3', ip='10.0.0.3/24')
    h4 = net.addHost('h4', ip='10.0.0.4/24')

    # ------------------------------------------------------------------
    #  Links
    # ------------------------------------------------------------------
    info('*** Creating links\n')
    # Hosts to switches
    net.addLink(h1, s1, bw=10)    # h1 <-> s1  (10 Mbps)
    net.addLink(h2, s1, bw=10)    # h2 <-> s1
    net.addLink(h3, s2, bw=10)    # h3 <-> s2
    net.addLink(h4, s2, bw=10)    # h4 <-> s2

    # Inter-switch link
    net.addLink(s1, s2, bw=10)    # s1 <-> s2

    # ------------------------------------------------------------------
    #  Start Network
    # ------------------------------------------------------------------
    info('*** Starting network\n')
    net.start()

    info('\n')
    info('=' * 60 + '\n')
    info('  BROADCAST TRAFFIC CONTROL — TOPOLOGY READY\n')
    info('=' * 60 + '\n')
    info('  Hosts  : h1 (10.0.0.1), h2 (10.0.0.2)\n')
    info('           h3 (10.0.0.3), h4 (10.0.0.4)\n')
    info('  Switches: s1 (h1,h2)  <-->  s2 (h3,h4)\n')
    info('  Controller: Ryu @ 127.0.0.1:6653\n')
    info('=' * 60 + '\n')
    info('\n')
    info('  TESTING COMMANDS:\n')
    info('  ─────────────────────────────────────────────\n')
    info('  1. Verify connectivity:\n')
    info('       mininet> pingall\n')
    info('\n')
    info('  2. Generate broadcast storm from h1:\n')
    info('       mininet> h1 ping -b -c 50 -i 0.05 10.0.0.255\n')
    info('\n')
    info('  3. Generate heavy broadcast flood (scapy):\n')
    info('       mininet> h1 python3 -c "\n')
    info('         from scapy.all import *;\n')
    info("         sendp(Ether(dst='ff:ff:ff:ff:ff:ff')/\n")
    info("         IP(dst='10.0.0.255')/\n")
    info("         ICMP(), iface='h1-eth0', count=200, inter=0.01)\"\n")
    info('  4. Monitor switch flow tables:\n')
    info('       mininet> sh ovs-ofctl -O OpenFlow13 dump-flows s1\n')
    info('       mininet> sh ovs-ofctl -O OpenFlow13 dump-flows s2\n')
    info('\n')
    info('  5. Watch broadcast stats (in Ryu terminal):\n')
    info('       Look for 📊 STATS lines in ryu-manager output\n')
    info('  ─────────────────────────────────────────────\n')
    info('\n')

    # ------------------------------------------------------------------
    #  Drop to CLI
    # ------------------------------------------------------------------
    CLI(net)

    # ------------------------------------------------------------------
    #  Cleanup
    # ------------------------------------------------------------------
    info('*** Stopping network\n')
    net.stop()


if __name__ == '__main__':
    create_topology()
