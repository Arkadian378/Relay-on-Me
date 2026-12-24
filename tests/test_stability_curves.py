import unittest

from relay_on_me.learning.stability_curves import points, trend
from tests.test_evaluation_report import episode


class CurveTest(unittest.TestCase):
    def setUp(self):
        case = dict(version=2, seed=600002, family="warehouse", shape="u", split="eval",
                    radio=dict(seed=42, wall_db=38))
        self.metrics = []
        self.val = []
        for i in range(1, 14):
            point = dict(step=i*10, success_rate=i/13, reward=i, critic_loss=20-i)
            self.metrics.append(point)
            if i % 2 == 0 or i == 13:
                point["checkpoint"] = f"update-{i:06d}.pt"
                acks = 3 if i <= 6 else 1
                row = episode(case, "policy", 0, acks)
                row["coordination"] = dict(support_steps=i, crossing=True, ready_s=1, arrived_s=5)
                self.val.append(dict(count=1, success_rate=int(acks==3), acks=acks, episodes=[row],
                                     checkpoint=point["checkpoint"]))
        self.args = [self.metrics, self.val, [case], "update-000002.pt", "update-000013.pt", 2, 125]

    def test_equal_windows_exclude_short_final_interval(self):
        data = points(*self.args)
        self.assertEqual(len(data), 7)
        self.assertTrue(data[0]["selected"])
        self.assertTrue(data[-1]["final"])
        self.assertEqual(data[-1]["train_reward"], 12.5)
        self.assertEqual(data[-1]["warehouse_acks"], 1)
        self.assertEqual(data[-1]["failed_maps"], "600002")
        windows = trend(data)
        self.assertEqual(windows["previous"]["successes"], 1)
        self.assertEqual(windows["late"]["updates"], [8, 10, 12])
        self.assertEqual(windows["late"]["successes"], 0)
        with self.assertRaises(ValueError):
            trend(data[2:])

    def test_reject_incomplete_or_reselected_history(self):
        for index, value in ((3, "update-000004.pt"), (6, 135), (1, self.val[1:])):
            args = self.args.copy()
            args[index] = value
            with self.assertRaises(ValueError):
                points(*args)
