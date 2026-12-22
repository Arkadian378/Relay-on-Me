import unittest

from relay_on_me.learning.ablation_report import audit_first, incentive


class AblationTest(unittest.TestCase):
    def test_only_confirmed_photos_pay(self):
        events = dict(A=dict(confirmed=7.,latency_s=6.,ack_at_panel=True),
                      B=dict(confirmed=65.,latency_s=31.,ack_at_panel=False),C=dict(capture=90.))
        self.assertEqual(incentive(events,"no-speed"),4.5)
        self.assertEqual(incentive(events,"no-bonus"),20)
        row = dict(events=events,steps=180,acks=2,spec=dict(split="train"),outcome="timeout",
                   distance_m={},coordination={},reward=25)
        other = dict(row,reward=5)
        audit_first([row],"no-bonus",[other])
        with self.assertRaises(ValueError):
            audit_first([row],"no-speed",[other])
        with self.assertRaises(ValueError):
            audit_first([row],"no-bonus",[dict(other,steps=160)])
        with self.assertRaises(ValueError):
            audit_first([row],"no-guards",[dict(other,spec=dict(split="eval"))])
