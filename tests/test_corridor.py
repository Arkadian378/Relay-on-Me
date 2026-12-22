import unittest
from types import SimpleNamespace

from relay_on_me.inspection02.corridor import Plan, RelayPermit, ScoutPermit, separated
from relay_on_me.inspection02.peer import LocalState, PeerNetwork


class PermitTest(unittest.TestCase):
    def test_crossing_and_clearance(self):
        path = [(0,0),(2,0)]
        self.assertFalse(separated(path,[(1,-1),(1,1)]))
        self.assertFalse(separated(path,[(2.89,0),(4,0)]))
        self.assertTrue(separated(path,[(3,0),(4,0)]))

    def test_request_grant_and_blackout(self):
        plan = Plan(object(),(0,0),(2,0),((0,0),(2,0)),((4,0),(4,2)))
        scout,relay = ScoutPermit(plan),RelayPermit(plan)
        net = PeerNetwork(7,10,delay_ticks=(1,1))
        sn = SimpleNamespace(remaining=[(4,0)],goal=(4,0))
        rn = SimpleNamespace(remaining=[],anchor=(0,0),network=None)
        for t in range(32):
            a = LocalState((4,0,0),"advance",corridor="released" if scout.granted is not None else None)
            b = LocalState((0,0,0),"hold",corridor=relay.signal())
            views = net.advance(t,dict(dbm=-45,p=float(t<8 or t>=30)),a,b)
            relay.update(t/10,views["Relay"],b.pose_xy_yaw,rn,True)
            scout.update(t/10,views["Scout"],(1 if t<7 else 4,0,0),sn,1)
            if t<7:
                self.assertIsNone(scout.granted)
            if t<31:
                self.assertIsNone(relay.accepted)
                self.assertIsNone(rn.network)
        self.assertEqual(scout.granted,.7)
        self.assertEqual(relay.accepted,3.1)
        self.assertIs(rn.network,plan.grid)

    def test_stale_grant_does_not_authorize_motion(self):
        permit = RelayPermit(Plan(object(),(0,0),(2,0),(),()))
        nav = SimpleNamespace(remaining=[],anchor=(0,0),network=None)
        view = dict(valid=True,status="fresh",age_s=1.6,
                    message=dict(robot_id="Scout",pose_valid=True,corridor="released"))
        permit.update(10,view,(0,0,0),nav,True)
        self.assertEqual(permit.signal(),"ready")
        self.assertIsNone(permit.accepted)
