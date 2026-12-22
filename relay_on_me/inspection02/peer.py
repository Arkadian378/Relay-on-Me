"""Lossy, bidirectional coordination datagrams on the simulated Scout–Relay link."""
import heapq
import math
import random
from dataclasses import asdict, dataclass

ROLES = ("Scout", "Relay")
PEER_HZ = 2
STALE_S = 1.5


@dataclass(frozen=True)
class LocalState:
    """Only information known at the sender. ACK numbers count confirmed files."""
    pose_xy_yaw: tuple
    intent: str
    pose_valid: bool = True
    last_base_ack_seq: int | None = None
    mission_progress: str | None = None
    base_dbm: float | None = None
    corridor: str | None = None


@dataclass(frozen=True)
class PeerState:
    robot_id: str
    seq: int
    timestamp: float
    pose_xy_yaw: tuple | None
    pose_valid: bool
    intent: str
    local_link_summary: dict
    last_base_ack_seq: int | None
    mission_progress: str | None
    corridor: str | None = None


class Inbox:
    """Receiver-local clock. Never derive freshness from the sender's clock."""
    def __init__(self, sender, stale_s=STALE_S):
        self.sender = sender
        self.stale_s = stale_s
        self.last = self.received = self.rssi = None
        self.accepted = self.obsolete = 0

    def receive(self, packet, now, dbm):
        if packet.robot_id != self.sender:
            raise ValueError("Wrong peer")
        if self.last and packet.seq <= self.last.seq:
            self.obsolete += 1
            return False
        self.last, self.received, self.rssi = packet, now, dbm
        self.accepted += 1
        return True

    def read(self, now):
        """Decoder shared by observations and telemetry. Mask unavailable payloads."""
        last = self.last
        age = None if last is None else round(now - self.received, 6)
        if last is None:
            status = "missing"
        elif age > self.stale_s:
            status = "stale"
        elif not last.pose_valid:
            status = "invalid"
        else:
            status = "fresh"
        valid = status == "fresh"
        return dict(status=status, valid=valid, age_s=age, seq=last.seq if last else None,
                    received_s=self.received, rx_dbm=self.rssi if valid else None,
                    message=asdict(last) if valid else None)


class PeerNetwork:
    """One deterministic queue per episode. The two directions have independent RNGs."""
    def __init__(self, seed, hz, stale_s=STALE_S, delay_ticks=(1, 7)):
        lo, hi = delay_ticks
        if hz < PEER_HZ or hz % PEER_HZ or not 1 <= lo <= hi or not 0 < stale_s < math.inf:
            raise ValueError("Invalid peer timing")
        self.hz, self.delay, self.stale_s = hz, delay_ticks, stale_s
        self.rng = {r:random.Random(f"peer-v1/{seed}/{r}") for r in ROLES}
        self.inboxes = {r:Inbox(other, stale_s) for r,other in zip(ROLES, reversed(ROLES))}
        self.pending = []
        self.tick = -1
        self.sent = 0
        self.drops = dict.fromkeys(ROLES, 0)
        self.fresh_ticks = dict.fromkeys(ROLES, 0)

    def advance(self, tick, link, scout, relay):
        """Advance exactly one physics sample. Link loss is sampled at transmission."""
        if tick != self.tick + 1:
            raise ValueError("Expected consecutive peer ticks")
        self.tick = tick
        now = tick / self.hz
        while self.pending and self.pending[0][0] <= tick:
            _, _, receiver, packet, dbm = heapq.heappop(self.pending)
            self.inboxes[receiver].receive(packet, now, dbm)
        views = {role:box.read(now) for role,box in self.inboxes.items()}
        for role,view in views.items():
            self.fresh_ticks[role] += int(view["valid"])
        if tick % (self.hz // PEER_HZ) == 0:
            self.sent += 1
            for sender,receiver,state in (("Scout","Relay",scout), ("Relay","Scout",relay)):
                rng = self.rng[sender]
                drop = rng.random() >= link["p"]
                delay = rng.randint(*self.delay)
                if drop:
                    self.drops[receiver] += 1
                    continue
                pose = tuple(state.pose_xy_yaw)
                valid = state.pose_valid and len(pose)==3 and all(map(math.isfinite, pose))
                packet = PeerState(sender, self.sent, now, pose if valid else None, valid,
                                   state.intent, dict(peer_dbm=views[sender]["rx_dbm"],
                                                      base_dbm=state.base_dbm),
                                   state.last_base_ack_seq, state.mission_progress, state.corridor)
                heapq.heappush(self.pending, (tick+delay, self.sent, receiver, packet, link["dbm"]))
        return views

    def summary(self):
        receivers = {}
        for role,box in self.inboxes.items():
            receivers[role] = dict(sent=self.sent, dropped=self.drops[role], accepted=box.accepted,
                                   obsolete=box.obsolete,
                                   pending=sum(item[2]==role for item in self.pending),
                                   fresh_fraction=self.fresh_ticks[role]/max(1, self.tick+1))
        return dict(version=1, hz=PEER_HZ, stale_s=self.stale_s,
                    delay_s=[v/self.hz for v in self.delay], receivers=receivers)

