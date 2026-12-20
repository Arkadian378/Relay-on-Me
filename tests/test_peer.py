import math
import unittest

from relay_on_me.inspection02.peer import Inbox, LocalState, PeerNetwork, PeerState

OPEN = {"p": 1.0, "dbm": -42}
CLOSED = {"p": 0.0, "dbm": -123}
SCOUT = LocalState((1, 2, 0), "hold", last_base_ack_seq=1, mission_progress="B")
RELAY = LocalState((2, 3, 0), "advance", base_dbm=-50)


class PeerTest(unittest.TestCase):
    def test_age_uses_arrival_and_rejects_reordering(self):
        inbox = Inbox("Scout", stale_s=1)
        def packet(seq):
            return PeerState("Scout", seq, 999, (1, 1, 0), True, "hold", {}, None, "A")
        self.assertTrue(inbox.receive(packet(4), 1.0, -50))
        self.assertFalse(inbox.receive(packet(4), 1.5, -45))
        self.assertFalse(inbox.receive(packet(3), 1.9, -42))
        seen = inbox.read(2.0)
        self.assertEqual((seen["seq"], seen["age_s"], seen["rx_dbm"]), (4, 1, -50))
        self.assertEqual(inbox.obsolete, 2)
        self.assertIsNone(inbox.read(2.1)["message"])

    def test_blackout_recovery_and_masking(self):
        net = PeerNetwork(7, 10, stale_s=1, delay_ticks=(1, 1))
        first = net.advance(0, OPEN, SCOUT, RELAY)
        self.assertEqual(first["Scout"]["status"], "missing")
        received = net.advance(1, OPEN, SCOUT, RELAY)
        self.assertEqual(received["Scout"]["message"]["robot_id"], "Relay")
        self.assertEqual(received["Relay"]["message"]["last_base_ack_seq"], 1)
        self.assertEqual(received["Scout"]["message"]["local_link_summary"]["base_dbm"], -50)
        moved = LocalState((4, 4, 0), "reverse")
        for tick in range(2, 20):
            sample = net.advance(tick, CLOSED, moved, RELAY)["Relay"]
            self.assertEqual(sample["seq"], 1)
            if tick <= 11:
                self.assertEqual(sample["message"]["intent"], "hold")
            else:
                self.assertEqual(sample["status"], "stale")
                self.assertIsNone(sample["message"])
                self.assertFalse(sample["valid"])
        self.assertFalse(net.advance(20, OPEN, moved, RELAY)["Relay"]["valid"])
        restored = net.advance(21, OPEN, moved, RELAY)["Relay"]
        self.assertEqual(restored["age_s"], 0)
        self.assertEqual(restored["message"]["intent"], "reverse")
        self.assertEqual(net.summary()["receivers"]["Relay"]["dropped"], 3)

    def test_total_loss_never_exposes_peer(self):
        net = PeerNetwork(7, 10)
        for t in range(30):
            for view in net.advance(t, CLOSED, SCOUT, RELAY).values():
                self.assertIsNone(view["age_s"])
                self.assertIsNone(view["message"])
                self.assertIsNone(view["seq"])
        self.assertEqual(net.summary()["receivers"]["Relay"]["dropped"], 6)

    def test_invalid_is_masked(self):
        net = PeerNetwork(1, 10, delay_ticks=(1, 1))
        bad = LocalState((math.nan, 0, 0), "advance")
        net.advance(0, OPEN, bad, RELAY)
        view = net.advance(1, OPEN, SCOUT, RELAY)["Relay"]
        self.assertEqual(view["status"], "invalid")
        self.assertIsNone(view["message"])

    def test_reproducibility_and_accounting(self):
        def simulate(seed):
            net = PeerNetwork(seed, 10)
            trace = [net.advance(t, dict(OPEN, p=.89), SCOUT, RELAY) for t in range(1500)]
            for stats in net.summary()["receivers"].values():
                self.assertEqual(stats["sent"], 300)
                self.assertEqual(stats["sent"], sum(stats[k] for k in ("dropped","obsolete","accepted","pending")))
            return trace
        self.assertEqual(simulate(1), simulate(1))
        self.assertNotEqual(simulate(1), simulate(2))

