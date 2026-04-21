from ryu.base import app_manager
from ryu.controller import ofp_event
from ryu.controller.handler import CONFIG_DISPATCHER, MAIN_DISPATCHER, set_ev_cls
from ryu.ofproto import ofproto_v1_3
from ryu.lib.packet import packet, ethernet
from ryu.lib import hub
import time
from collections import defaultdict


class BroadcastTrafficController(app_manager.RyuApp):
    OFP_VERSIONS = [ofproto_v1_3.OFP_VERSION]

    BROADCAST_THRESHOLD = 10
    MONITOR_INTERVAL = 5
    BLOCK_DURATION = 30

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)

        self.mac_to_port = {}
        self.datapaths = {}
        self.broadcast_count = defaultdict(lambda: defaultdict(int))
        self.blocked_ports = {}

        self.stats = {
            'total_packets': 0,
            'total_broadcast_detected': 0,
            'total_unicast': 0,
            'blocking_events': [],
        }

        self.snapshot_before = None

        # 🔥 FIX: store previous drop counts
        self.prev_drop_count = defaultdict(int)

        self.monitor_thread = hub.spawn(self._monitor_loop)

        self.logger.info("=" * 60)
        self.logger.info("  BROADCAST TRAFFIC CONTROLLER STARTED")
        self.logger.info("=" * 60)

    # --------------------------------------------------
    # Monitoring Loop
    # --------------------------------------------------

    def _monitor_loop(self):
        while True:
            hub.sleep(self.MONITOR_INTERVAL)
            self._evaluate_broadcast_rates()
            self._unblock_expired()

            # Request flow stats (for drop count)
            for dp in self.datapaths.values():
                self._request_flow_stats(dp)

    def _evaluate_broadcast_rates(self):
        for dpid in list(self.broadcast_count.keys()):
            for in_port, count in list(self.broadcast_count[dpid].items()):
                if count > self.BROADCAST_THRESHOLD:
                    self.logger.warning(
                        "\n🚨 BROADCAST STORM DETECTED!\n"
                        "Switch: s%s | Port: %s | Packets: %d\n",
                        dpid, in_port, count
                    )
                    self._install_drop_rule(dpid, in_port)

        self.broadcast_count = defaultdict(lambda: defaultdict(int))

    # --------------------------------------------------
    # Install Drop Rule
    # --------------------------------------------------

    def _install_drop_rule(self, dpid, in_port):
        if (dpid, in_port) in self.blocked_ports:
            return

        datapath = self.datapaths.get(dpid)
        if not datapath:
            return

        if self.snapshot_before is None:
            self.snapshot_before = {
                'time': time.strftime('%H:%M:%S'),
                'broadcast': self.stats['total_broadcast_detected'],
                'unicast': self.stats['total_unicast'],
            }
            self.logger.info("📸 Snapshot BEFORE mitigation saved")

        parser = datapath.ofproto_parser
        ofproto = datapath.ofproto

        match = parser.OFPMatch(
            in_port=in_port,
            eth_dst='ff:ff:ff:ff:ff:ff'
        )

        inst = [parser.OFPInstructionActions(
            ofproto.OFPIT_APPLY_ACTIONS, [])]  # DROP

        mod = parser.OFPFlowMod(
            datapath=datapath,
            priority=100,
            match=match,
            instructions=inst,
            hard_timeout=self.BLOCK_DURATION,
        )
        datapath.send_msg(mod)

        self.blocked_ports[(dpid, in_port)] = time.time() + self.BLOCK_DURATION

        self.stats['blocking_events'].append({
            'switch': dpid,
            'port': in_port
        })

        print("\n" + "=" * 50)
        self.logger.info(
            "🛡️ RULE INSTALLED — DROP broadcast on s%s port %s for %ds",
            dpid, in_port, self.BLOCK_DURATION
        )

    def _unblock_expired(self):
        now = time.time()
        expired = [k for k, t in self.blocked_ports.items() if now >= t]

        for dpid, port in expired:
            del self.blocked_ports[(dpid, port)]
            self.logger.info("🔓 UNBLOCKED s%s port %s", dpid, port)

    # --------------------------------------------------
    # 🔥 FLOW STATS (REAL DROP COUNT)
    # --------------------------------------------------

    def _request_flow_stats(self, datapath):
        parser = datapath.ofproto_parser
        req = parser.OFPFlowStatsRequest(datapath)
        datapath.send_msg(req)

    @set_ev_cls(ofp_event.EventOFPFlowStatsReply, MAIN_DISPATCHER)
    def flow_stats_reply_handler(self, ev):
        dpid = ev.msg.datapath.id

        for stat in ev.msg.body:
            if stat.priority == 100:
                current = stat.packet_count
                prev = self.prev_drop_count[dpid]

                # ✅ Print ONLY if value changed
                if current != prev:
                    self.logger.info(
                        "🔥 DROPPED (switch s%s): %d packets",
                        dpid, current
                    )
                    self.prev_drop_count[dpid] = current

    # --------------------------------------------------
    # Switch Connection
    # --------------------------------------------------

    @set_ev_cls(ofp_event.EventOFPSwitchFeatures, CONFIG_DISPATCHER)
    def switch_features_handler(self, ev):
        dp = ev.msg.datapath
        ofproto = dp.ofproto
        parser = dp.ofproto_parser

        self.datapaths[dp.id] = dp

        match = parser.OFPMatch()
        actions = [parser.OFPActionOutput(
            ofproto.OFPP_CONTROLLER,
            ofproto.OFPCML_NO_BUFFER)]

        self._add_flow(dp, 0, match, actions)

        self.logger.info("🔌 Switch s%s connected (dpid=%s)", dp.id, dp.id)

    def _add_flow(self, dp, priority, match, actions):
        parser = dp.ofproto_parser
        ofproto = dp.ofproto

        inst = [parser.OFPInstructionActions(
            ofproto.OFPIT_APPLY_ACTIONS, actions)]

        mod = parser.OFPFlowMod(
            datapath=dp,
            priority=priority,
            match=match,
            instructions=inst
        )
        dp.send_msg(mod)

    # --------------------------------------------------
    # Packet Handling
    # --------------------------------------------------

    @set_ev_cls(ofp_event.EventOFPPacketIn, MAIN_DISPATCHER)
    def packet_in_handler(self, ev):
        msg = ev.msg
        dp = msg.datapath
        parser = dp.ofproto_parser
        ofproto = dp.ofproto
        dpid = dp.id
        in_port = msg.match['in_port']

        pkt = packet.Packet(msg.data)
        eth = pkt.get_protocol(ethernet.ethernet)
        if not eth:
            return

        dst = eth.dst
        src = eth.src

        self.stats['total_packets'] += 1

        self.mac_to_port.setdefault(dpid, {})
        self.mac_to_port[dpid][src] = in_port

        # -------- BROADCAST --------
        if dst == 'ff:ff:ff:ff:ff:ff':
            self.stats['total_broadcast_detected'] += 1
            self.broadcast_count[dpid][in_port] += 1

            actions = [parser.OFPActionOutput(ofproto.OFPP_FLOOD)]

        # -------- UNICAST --------
        else:
            self.stats['total_unicast'] += 1

            if dst in self.mac_to_port[dpid]:
                out_port = self.mac_to_port[dpid][dst]
            else:
                out_port = ofproto.OFPP_FLOOD

            actions = [parser.OFPActionOutput(out_port)]

        out = parser.OFPPacketOut(
            datapath=dp,
            buffer_id=msg.buffer_id,
            in_port=in_port,
            actions=actions,
            data=msg.data if msg.buffer_id == ofproto.OFP_NO_BUFFER else None,
        )
        dp.send_msg(out)
