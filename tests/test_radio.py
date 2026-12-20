import unittest

from relay_on_me.radio import Channel, ReactiveRelay, Transfer, crosses


def links(sr=1, rb=1, sb=1):
    return {"sr": {"p": sr}, "rb": {"p": rb}, "sb": {"p": sb}}


class RadioTests(unittest.TestCase):
    def test_intersection_and_attenuation(self):
        wall = (2, 0, 0.2, 2, 1)
        self.assertTrue(crosses((4, 0), (0, 0), wall))
        self.assertFalse(crosses((2.2, -2), (2.2, 2), wall))
        self.assertFalse(crosses((0, 0), (1, 0), wall))
        channel = Channel((wall,))
        blocked = channel.link((0, 0), (4, 0))
        clear = channel.link((0, 2), (4, 2))
        self.assertAlmostEqual(clear["dbm"] - blocked["dbm"], channel.wall_db)
        self.assertLess(blocked["p"], clear["p"])
        self.assertGreater(channel.link((0, 2), (1, 2))["dbm"], clear["dbm"])

    def test_no_bypass_when_either_hop_is_down(self):
        for unavailable in (links(sr=0), links(rb=0)):
            tx = Transfer(b"A"*2500, True, 7)
            for _ in range(50):
                tx.advance(unavailable)
            self.assertFalse(tx.confirmed)
            self.assertFalse(tx.base)
            for _ in range(20):
                tx.advance(links(sb=0))
            self.assertEqual(tx.received, b"A"*2500)
            self.assertTrue(tx.confirmed)

    def test_lost_final_ack_does_not_duplicate_image(self):
        tx = Transfer(b"photo", True, 0)
        self.assertIsNone(tx.advance(links()))
        self.assertEqual(tx.advance(links()), "received")
        self.assertIsNone(tx.advance(links()))
        self.assertEqual(tx.advance(links(sr=0)), "drop")
        self.assertFalse(tx.confirmed)
        self.assertEqual(tx.received, b"photo")
        events = [tx.advance(links()) for _ in range(10)]
        self.assertEqual(len(tx.base), 1)
        self.assertNotIn("received", events)
        self.assertEqual(events.count("confirmed"), 1)

    def test_direct_uses_only_direct_ack(self):
        tx = Transfer(b"photo", False, 1)
        self.assertEqual(tx.advance(links(sr=0, rb=0)), "received")
        self.assertEqual(tx.advance(links(sr=0, rb=0)), "confirmed")

    def test_relay_hysteresis_and_limit(self):
        relay = ReactiveRelay()
        for _ in range(5):
            self.assertEqual(relay.command(False, True, 0), 0)
        self.assertGreater(relay.command(False, True, 0), 0)
        self.assertEqual(relay.command(False, False, 0), 0)
        self.assertEqual(relay.command(False, True, 3.8), 0)
        for _ in range(3):
            self.assertGreater(relay.command(True, True, 1), 0)
        self.assertEqual(relay.command(True, True, 1), 0)
