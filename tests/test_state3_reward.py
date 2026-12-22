import unittest

from relay_on_me.inspection02.rewards import MissionRewards


class RewardTest(unittest.TestCase):
    def test_bonus_paid_once_and_separable(self):
        def rewards(ablation):
            score = MissionRewards(state_version=3,ablation=ablation)
            dist = {"Scout":0.,"Relay":0.}
            event = dict(capture=1.,sha256="a")
            score.advance(1.,{"A":event},dist)
            event.update(confirmed=7.,ack_at_panel=True)
            return [score.advance(t,{"A":event},dist).team for t in (7.,8.)]
        full,slow,off = map(rewards,(None,"no-speed","no-bonus"))
        self.assertAlmostEqual(full[0]-slow[0],4.5)
        self.assertAlmostEqual(full[0]-off[0],20)
        self.assertEqual(full[1],slow[1])
        self.assertEqual(full[1],off[1])
