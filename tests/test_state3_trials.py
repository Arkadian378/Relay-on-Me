import unittest

from relay_on_me.diagnostics.state3_trials import scripted, report
from relay_on_me.inspection02.state3 import SUPPORT
from tests.test_wait_budget import decision


class TrialTest(unittest.TestCase):
    def test_only_wait_when_allowed(self):
        from types import SimpleNamespace
        relay = SimpleNamespace(mask=[True]*8)
        obs = {"Scout":decision(0,1),"Relay":relay}
        self.assertEqual(scripted(obs,True),dict(Scout=1,Relay=SUPPORT))
        obs["Scout"].observation[42] = -1
        self.assertEqual(scripted(obs,True)["Scout"],0)
        self.assertEqual(scripted(obs,False)["Scout"],1)
        obs["Scout"].mask[0] = False
        self.assertEqual(scripted(obs,True)["Scout"],1)

    def test_reject_incomplete_or_unmatched_matrix(self):
        with self.assertRaises(ValueError):
            report([{}],[])
        with self.assertRaises(ValueError):
            report([{}],[dict(case=0,spec={"seed":2},method="reserved")])
