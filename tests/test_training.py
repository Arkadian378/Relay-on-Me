import json
import tempfile
import unittest
from pathlib import Path

from relay_on_me.dashboard.maps import key, write
from relay_on_me.dashboard.training import TrainingLog, monitor

JOB = "20261220T000000Z"


class TrainingTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name).resolve()
        self.spec = dict(family="office", seed=7, radio=dict(seed=17, wall_db=38))
        self.sample = dict(step=10, episodes=2, reward=-1.5, success_rate=.5,
                           scout_loss=-.1, relay_loss=.2, critic_loss=.8)

    def test_idle_invalid_and_partial(self):
        self.assertEqual(monitor(self.root,{})["history"], [])
        with self.assertRaises(ValueError):
            monitor(self.root, {"run":"../other"})
        log = TrainingLog(self.root/"training", "sample")
        with self.assertRaises(ValueError):
            log.update(**dict(self.sample,reward=float("nan")))
        with self.assertRaises(ValueError):
            log.update(**self.sample,checkpoint="../not-a-weight")
        log.update(**self.sample)
        log.update(**dict(self.sample,step=11))
        with (log.folder/"metrics.jsonl").open("a") as out:
            out.write('{"step":')
        data = monitor(self.root,{})
        self.assertEqual(data["updates"], 2)
        self.assertEqual(data["history"][0], self.sample)

    def test_matched_comparison(self):
        log = TrainingLog(self.root/"training","learner")
        (log.checkpoints/"model.pt").write_bytes(b"placeholder for unit test")
        log.update(**self.sample,checkpoint="model.pt")
        row = dict(family="office", method="fixed", config=key(self.spec), depart=False,
                   coverage=.9, elapsed_s=180, acks=2, on_site=1, outcome="timeout")
        other = dict(self.spec, radio=dict(seed=18,wall_db=38))
        write(self.root/"environments"/"batches"/(JOB+".json"),dict(status="complete",
              rows=[row,dict(row,config=key(other)),dict(row,method="return",depart=True)]))
        report = monitor(self.root,{})
        self.assertIsNone(report["comparison"]["methods"][0]["policy"])
        self.assertTrue(report["checkpoints"][0]["available"])
        log.evaluate("model.pt",dict(deadline_s=180, depart_immediately=False,
                     environment={"spec":self.spec}, elapsed_s=100, outcome="success",
                     distance_m={"Scout":2,"Relay":1},
                     coverage={"above_threshold_fraction":.8,"longest_below_threshold_s":4},
                     events={k:dict(confirmed=1,latency_s=.1,ack_at_panel=True) for k in "ABC"}))
        a,b = monitor(self.root,{"batch":JOB,"checkpoint":"model.pt"})["comparison"]["methods"]
        self.assertEqual(a["baseline"]["count"],2)
        self.assertEqual(a["paired"]["count"],1)
        self.assertEqual(a["policy"]["won"],1)
        self.assertEqual(a["paired"]["won"],0)
        self.assertIsNone(b["policy"])

