"""Passive measurements for offline State v2 interventions. No new actor inputs."""
from collections import Counter
import math

from relay_on_me.inspection02.multiagent import MultiAgentEnv
from relay_on_me.local_motion import HZ


class RadioTrace(MultiAgentEnv):
    def reset(self, **kwargs):
        self.samples = []
        self.service = {}
        return super().reset(**kwargs)

    def _deliver(self):
        # The first unconfirmed photo alone is serviced on the current tick.
        pending = [p for p, tr in self.transfers.items() if not tr.confirmed]
        head = pending[0] if pending else None
        edge = None
        if head:
            tr = self.transfers[head]
            stats = self.service.setdefault(head, dict(first_s=self.time, drops=Counter(),
                                                       sent=Counter(), weak=Counter()))
            if not tr.wait:
                edge = tr.path[tr.hop]
                stats["sent"][edge] += 1
            for name in ("sr", "rb"):
                if self.links[name]["dbm"] < self.layout.channel.midpoint_dbm:
                    stats["weak"][name] += 1
            drops = tr.drops
        super()._deliver()
        if head and tr.drops > drops:
            stats["drops"][edge] += 1
        self.samples.append(dict(t=self.time, scout=self.poses["Scout"][:2],
                                 relay=self.poses["Relay"][:2], queue="".join(pending),
                                 attempt=edge, sr=self.links["sr"]["dbm"], rb=self.links["rb"]["dbm"]))

    def panel_report(self):
        return {p: panel_stats(self, p) for p in self.events}


def panel_stats(env, panel):
    event = env.events[panel]
    tr = env.transfers[panel]
    stats = env.service.get(panel, {})
    start = event["capture"]
    stop = event.get("confirmed", env.time)
    sample = env.samples[round(start * HZ)]
    xy = sample["relay"]
    layout = env.layout
    # Compare nominal links at the same ideal Scout point used for grid calibration.
    sr = layout.channel.link(layout.panels[panel], xy)["dbm"]
    rb = layout.channel.link(xy, layout.base)["dbm"]
    # One tick is spent servicing the first transmission, not in the queue.
    queue = round(stats["first_s"] - start - 1/HZ if stats else stop - start, 1)
    return dict(**event, relay_xy=xy, scout_xy=sample["scout"],
                sr_dbm=sample["sr"], rb_dbm=sample["rb"],
                nominal_sr_dbm=sr, nominal_rb_dbm=rb,
                relay_from_start_m=round(math.dist(xy, layout.spawns["Relay"][:2]), 3),
                chunks=len(tr.chunks), min_service_s=len(tr.chunks)*len(tr.path)/HZ,
                queue_s=queue, service_s=round(stop-start-queue, 1),
                first_service_s=stats.get("first_s"), acked_chunks=tr.seq,
                **{f"{edge}_{key}":stats.get(key, {}).get(edge, 0)
                   for edge in ("sr", "rb") for key in ("sent", "drops", "weak")})
