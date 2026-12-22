import unittest

from relay_on_me.diagnostics.benchmark_training import order, summarize


def row(device="cpu",repeat=0,speed=100):
    return dict(device=device,mode="state",repeat=repeat,warmup=repeat<0,steps=1080,
                steps_per_s=speed,collect_s=9.,ppo_s=1.,cases=[7],config={"workers":6},
                peak_allocated_mib=0. if device=="cpu" else 24.)


class TimingTest(unittest.TestCase):
    def test_order_and_excluded_warmup(self):
        devices = ["cpu","cuda"]
        self.assertEqual(order(devices,0),devices)
        self.assertEqual(order(devices,1),devices[::-1])
        rows = [row(repeat=-1,speed=1),row(),row("cuda",speed=130),
                row("cuda",1,150),row("cpu",1,100)]
        stats = summarize(rows,devices)["state"]
        self.assertEqual(stats["cuda_over_cpu"],1.4)
        self.assertEqual(stats["cpu"]["steps"],2160)
        self.assertEqual(stats["cuda"]["peak_allocated_mib"],24.)
        self.assertEqual(stats["cuda"]["median_update_s"],10.)
        for r in rows:
            if r["device"]=="cpu":
                r["replay"] = dict(seconds=.25)
        paired = summarize(rows,devices)["state"]["same_batch_ppo"]
        self.assertEqual(paired["median_speedup"],4.)

    def test_rejects_missing_or_incomparable_pairs(self):
        for rows in ([row()], [row(),row()], [row(),dict(row("cuda"),cases=[8])],
                     [row(),dict(row("cuda"),config={})], [row(repeat=-1)]):
            with self.assertRaises(ValueError):
                summarize(rows,["cpu","cuda"])
