import unittest

from relay_on_me.diagnostics.state3_trials import SENSOR_PAIR, scripted, report
from relay_on_me.inspection02.state3 import SUPPORT
from tests.test_evaluation_report import episode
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

    def test_matched_sensors_and_odometry_error(self):
        spec = dict(seed=5, family="office", shape="u", radio=dict(seed=42, wall_db=12))
        rows = [dict(episode(spec, name, 0, acks), mode=mode, separation_m=1.,
                     coordination={}, max_position_error_m=errors)
                for name, mode, acks, errors in (
                    ("recovery", "state", 3, {}),
                    ("vision-recovery", "vision", 2, dict(Scout=.04, Relay=.02)))]
        summary, groups = report([spec], rows, SENSOR_PAIR)
        self.assertEqual(summary["pairs"][0]["lost"], [5])
        self.assertEqual(groups["vision-recovery"][0]["Scout_max_error_m"], .04)
        rows[1]["mode"] = "state"
        with self.assertRaisesRegex(ValueError, "sensor mode"):
            report([spec], rows, SENSOR_PAIR)
