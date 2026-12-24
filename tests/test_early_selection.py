import unittest

from relay_on_me.learning.early_selection import select


def row(update, wins=18, on_site=40, latency=3.0):
    return dict(update=update, step=100*update, successes=wins,
                total_on_site=on_site, latency_s=latency)


class PatienceTests(unittest.TestCase):
    def test_warmup_and_no_lookahead(self):
        def validations():
            yield from [row(1, 19), row(2), row(3), row(4, 19)]
            self.fail("Consumed a future validation")

        self.assertEqual(select(validations(), 2, 300), (row(1, 19), row(4, 19)))

    def test_secondary_improvements_reset_patience(self):
        rows = [row(1), row(2), row(3, on_site=41), row(4),
                row(5, on_site=41, latency=2), row(6), row(7), row(8, 20)]
        self.assertEqual(select(rows, 2, 0), (rows[4], rows[6]))
        self.assertEqual(select(rows, 3, 0), (rows[7], rows[7]))

    def test_invalid_inputs(self):
        for args in (([], 3, 0), ([row(1)], 0, 0), ([row(1)], 2, -1)):
            with self.assertRaises(ValueError):
                select(*args)
