import unittest
from types import SimpleNamespace

from relay_on_me.diagnostics.radio_trace import RadioTrace
from relay_on_me.radio import Channel, Transfer


class RadioTraceTest(unittest.TestCase):
    def test_fifo_retries_and_censored_queue(self):
        env = RadioTrace.__new__(RadioTrace)
        env.layout = SimpleNamespace(channel=Channel(()), panels={"A":(0,0), "B":(0,0)},
                                     base=(2,0), spawns={"Relay":(1,0,0)})
        env.poses = {"Scout":(0,0,0), "Relay":(1,0,0)}
        env.samples, env.service = [], {}
        env.links = {k:dict(dbm=-55, p=1) for k in ("sr","rb")}
        env.tick = 0
        env.transfers = {}
        env._deliver()
        env.photos = {"A":b"a", "B":b"b"}
        env.events = {p:dict(capture=0.) for p in env.photos}
        env.transfers = {p:Transfer(photo, True, 7) for p,photo in env.photos.items()}
        env.links["rb"] = dict(dbm=-95, p=0)
        for t in range(1, 4):
            env.tick = t
            env._deliver()
        a,b = env.panel_report().values()
        self.assertEqual((a["rb_drops"],a["rb_sent"],a["sr_drops"],a["rb_weak"]), (1,1,0,3))
        self.assertEqual((b["first_service_s"],b["queue_s"],b["service_s"]), (None,.3,0))
        env.links["rb"] = dict(dbm=-55, p=1)
        for t in range(4, 14):
            env.tick = t
            env._deliver()
        a,b = env.panel_report().values()
        self.assertEqual(a["confirmed"], b["queue_s"])
        self.assertEqual((b["service_s"],b["min_service_s"]), (.4,.4))
        self.assertEqual((b["acked_chunks"],b["sr_sent"],b["rb_sent"]), (1,2,2))
        self.assertEqual(env.samples[3]["queue"], "AB")
