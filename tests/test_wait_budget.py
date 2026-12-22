import unittest

from relay_on_me.inspection02.environments import generate
from relay_on_me.inspection02.peer import Inbox

from relay_on_me.inspection02.wait_budget import estimate, remaining_time
from relay_on_me.inspection02.policy import Decision, SCOUT_ACTIONS
import numpy as np


def decision(*legal):
    return Decision(np.zeros(43,dtype=np.float32), SCOUT_ACTIONS,
                    np.array([i in legal for i in range(4)]), (None,)*4)


class WaitTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.layout = generate("warehouse",7,shape="u",version=2)
        cls.view = dict(valid=True,status="fresh",age_s=.4,rx_dbm=-50,
                        message=dict(local_link_summary=dict(base_dbm=-50)))

    def budget(self, view=None, now=31, queue=False):
        shots = {"A":b"x"*14500, "B":b"y"*14500}
        return estimate(self.layout, {"B":40}, now, self.view if view is None else view,
                        shots, () if queue else ("A",), {"A":10,"B":now-1})

    def test_deadline_and_links_gate_only_voluntary_wait(self):
        good = self.budget()
        self.assertTrue(good.feasible)
        self.assertGreater(good.service_s, 5.2)
        for bad in (self.budget(Inbox("Relay").read(1)),self.budget(dict(self.view,age_s=1.6)),
                    self.budget(dict(self.view,rx_dbm=-72)),self.budget(queue=True),
                    self.budget(now=140)):
            self.assertFalse(bad.feasible)
            self.assertFalse(bad.extend(decision(0,1),True).mask[0])
            self.assertTrue(bad.extend(decision(0),True).mask[0])
            self.assertTrue(bad.extend(decision(0,1),False).mask[0])
        times = remaining_time(self.layout)
        self.assertGreater(times["A"],times["B"])
        self.assertGreater(times["B"],times["C"])
