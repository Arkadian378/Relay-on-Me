"""Synthetic radio with hop-by-hop delivery, stop-and-wait and end-to-end ACK."""
from dataclasses import dataclass
from math import dist, exp, log10
from random import Random
from zlib import crc32


def crosses(a, b, wall):
    """Clip the segment to the XY footprint of an axis-aligned wall."""
    lo, hi = 0.0, 1.0
    for start, end, center, width in zip(a, b, wall[:2], wall[2:4]):
        if abs(end - start) < 1e-10:
            if abs(start - center) > width / 2:
                return False
            continue
        limits = [(center + offset - start) / (end - start) for offset in (-width/2, width/2)]
        lo, hi = max(lo, min(limits)), min(hi, max(limits))
    return lo < hi


@dataclass(frozen=True)
class Channel:
    walls: tuple
    wall_db: float = 38.0
    reference_dbm: float = -39.0
    exponent: float = 2.2
    midpoint_dbm: float = -72.0
    slope_db: float = 2.0

    def link(self, a, b):
        hits = sum(crosses(a, b, wall) for wall in self.walls)
        rssi = (self.reference_dbm - 10*self.exponent*log10(max(dist(a, b), 1.0))
                - hits*self.wall_db)
        # Dense custom layouts can put dozens of barriers on a single link.
        probability = 1 / (1 + exp(min(700, (self.midpoint_dbm - rssi) / self.slope_db)))
        return {"dbm": round(rssi, 3), "p": probability, "walls": hits}


class Transfer:
    """One file per mission. Each advance simulates one 100 ms hop or retry wait."""
    def __init__(self, photo, via_relay, seed):
        if not photo:
            raise ValueError("Empty photo")
        self.chunks = [photo[i:i+1150] for i in range(0, len(photo), 1150)]
        self.crc = crc32(photo)
        self.path = ("sr", "rb", "rb", "sr") if via_relay else ("sb", "sb")
        self.rng = Random(seed)
        self.base = {}
        self.received = None
        self.seq = self.hop = self.wait = self.drops = self.attempts = 0

    @property
    def confirmed(self):
        return self.seq == len(self.chunks)

    def advance(self, links):
        if self.confirmed:
            return None
        if self.wait:
            self.wait -= 1
            return None
        if self.hop == 0:
            self.attempts += 1
        edge = self.path[self.hop]
        # A symmetric link model is sampled separately in each direction.
        if self.rng.random() >= links[edge]["p"]:
            self.drops += 1
            self.wait = len(self.path) - self.hop
            self.hop = 0
            return "drop"
        self.hop += 1
        if self.hop == len(self.path)//2:
            self.base.setdefault(self.seq, self.chunks[self.seq])
            if len(self.base) == len(self.chunks) and self.received is None:
                assembled = b"".join(self.base[i] for i in range(len(self.chunks)))
                if crc32(assembled) != self.crc:
                    raise ValueError("Corrupt image at base")
                self.received = assembled
                return "received"
        if self.hop == len(self.path):
            self.seq += 1
            self.hop = 0
            return "confirmed" if self.confirmed else "ack"
        return None


class ReactiveRelay:
    """Probe the aisle towards the bend when Scout beacons go missing."""
    def __init__(self):
        self.misses = self.hits = 0
        self.moving = False

    def command(self, scout_heard, base_heard, x):
        self.misses = 0 if scout_heard else self.misses + 1
        self.hits = self.hits + 1 if scout_heard else 0
        if self.misses >= 6:
            self.moving = True
        elif self.hits >= 4:
            self.moving = False
        if not base_heard or x >= 3.8:
            return 0.0
        return 0.26 if self.moving else 0.0
