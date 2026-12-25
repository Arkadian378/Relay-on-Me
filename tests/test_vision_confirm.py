import unittest

from relay_on_me.learning.vision_confirm import check_panel


class ConfirmationTest(unittest.TestCase):
    def test_require_new_streams_and_matching_simulation(self):
        fixed = dict(seed=7, repeats=3, workers=6, scene_sha256="same", torch="same",
                     mujoco="same", decision_hz=1, control_hz=10, deadline_s=180,
                     wheel_torque_nm=.16)
        old = dict(fixed, skip=18, cases=[dict(radio=dict(seed=1))])
        new = dict(fixed, skip=21, cases=[dict(radio=dict(seed=2))])
        check_panel(old, new)
        for change in (dict(skip=20), dict(scene_sha256="other"), dict(workers=2),
                       dict(cases=old["cases"]), dict(cases=new["cases"]*2)):
            with self.subTest(change=change), self.assertRaises(ValueError):
                check_panel(old, dict(new, **change))
