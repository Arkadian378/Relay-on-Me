import unittest

from relay_on_me import ROOT
from relay_on_me.inspection02.environments import build, manifest
from relay_on_me.inspection02.multiagent import MultiAgentEnv
from relay_on_me.inspection02.scout_rules import ADVANCE, HOLD, RETURN, CAPTURE
from relay_on_me.inspection02.state3 import State3, SUPPORT, check_version
from relay_on_me.inspection02.warehouse import ARCHIVE


def warehouse():
    spec = next(s for s in manifest(2) if s["split"]=="eval" and s["seed"]==600002)
    return build(dict(spec,radio=dict(wall_db=38,seed=1864801200)))


class State3Test(unittest.TestCase):
    def test_return_reserve_needs_no_live_observations(self):
        layout = warehouse()
        self.assertGreater(State3(layout).reserve,8)
        self.assertEqual(State3(layout,"no-recovery").reserve,0)
        layout.coverage["C"]["viable"] = 1
        self.assertEqual(State3(layout).reserve,0)

    def test_strict_version(self):
        for args in (("vision",3,None),("state",2,"no-speed"),("state",3,"bad")):
            with self.assertRaises(ValueError):
                check_version(*args)


@unittest.skipUnless(ARCHIVE.exists() or (ROOT / ".dist/scene.zip").exists(), "No local scene")
class HandoffTest(unittest.TestCase):
    def test_complete_local_crossing_and_reset(self):
        with MultiAgentEnv(warehouse(),state_version=3) as env:
            obs,_ = env.reset()
            self.assertEqual(env.state().shape,(135,))
            self.assertEqual(obs["Scout"].observation.shape,(50,))
            self.assertEqual(obs["Relay"].observation.shape,(70,))
            while env.active:
                s,r = obs["Scout"].mask, obs["Relay"].mask
                if env.v3.scout.granted is not None:
                    self.assertFalse(s[RETURN])
                action = CAPTURE if s[CAPTURE] else ADVANCE if s[ADVANCE] else HOLD if s[HOLD] else RETURN
                obs,_,_,_,info = env.step(dict(Scout=action,Relay=SUPPORT if r[SUPPORT] else HOLD))
            self.assertEqual(info["outcome"],"success")
            row = info["coordination"]
            self.assertLess(row["ready_s"],row["granted_s"])
            self.assertLess(row["granted_s"],row["accepted_s"])
            self.assertLess(row["accepted_s"],row["arrived_s"])
            self.assertLess(row["arrived_s"],env.events["B"]["capture"])
            self.assertFalse(row["waits"]["A"]["allowed"])
            env.reset()
            self.assertIsNone(env.v3.scout.granted)
            self.assertIsNone(env.v3.relay.accepted)
            self.assertEqual(env.v3.summary()["waits"],{})
            self.assertIs(env.nav["Relay"].network,env.layout.grid)

    def test_support_ablations_and_parked_mask(self):
        for ablation,setup,enabled in (("no-crossing","mobile",True),("no-support","mobile",False),
                                       (None,"fixed",False)):
            with MultiAgentEnv(warehouse(),setup=setup,state_version=3,ablation=ablation) as env:
                obs,_ = env.reset()
                self.assertEqual(obs["Relay"].mask[SUPPORT],enabled)
                if ablation:
                    self.assertIsNone(env.v3.plan)
                self.assertFalse(obs["Scout"].observation.flags.writeable)
                self.assertFalse(obs["Relay"].mask.flags.writeable)
