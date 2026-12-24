import unittest
from xml.etree import ElementTree

from relay_on_me.learning.stability_view import chart, table


class StabilityViewTest(unittest.TestCase):
    def test_shared_checkpoint_shows_both_marks(self):
        image = chart([dict(update=50, steps=500001, successes=17,
                            selected="True", final="True")], 500000, 10)
        svg = ElementTree.fromstring(image)
        circles = svg.findall("circle")
        self.assertEqual(len(circles), 2)
        self.assertEqual(circles[0].get("cx"), circles[1].get("cx"))
        self.assertIn("17/20", circles[1].findtext("title"))

    def test_undefined_latency_and_absent_plans(self):
        result = table([("no-support", "final", dict(successes=0, count=60, plans=0,
                         arrived=0, total_on_site=0, latency_s=None, time_s=None))])
        self.assertIn("0 / 60", result)
        self.assertEqual(result.count("—"), 3)
