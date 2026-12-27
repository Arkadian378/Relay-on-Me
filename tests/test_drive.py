import time
import unittest
from unittest.mock import Mock

from relay_on_me.inspection02.drive import DrivePair, ROLES


class DriveTests(unittest.TestCase):
    def setUp(self):
        self.robots = {r: Mock() for r in ROLES}
        self.connected = Mock(return_value=True)
        self.pair = DrivePair(self.robots, self.connected, time.monotonic()+10)
        self.drives = {"Scout": ("turn_right", 0., -.4), "Relay": ("move_forward", .2, 0.)}

    def test_disconnect_clears_both_commands(self):
        self.pair.submit(self.drives, time.monotonic()+1)
        self.pair.publish()
        self.connected.return_value = False
        self.pair.publish()
        self.connected.return_value = True
        self.pair.publish()
        for role, (cmd, v, omega) in self.drives.items():
            handle = self.robots[role].locomotion
            handle.move.assert_called_once_with(command=cmd, linear_x=v, angular_z=omega,
                                                source_type="sim_tele")
            handle.stop.assert_called_once_with(source_type="sim_tele")

    def test_expired_before_publication(self):
        self.pair.submit(self.drives, time.monotonic()-1)
        self.pair.publish()
        for robot in self.robots.values():
            robot.locomotion.move.assert_not_called()
            robot.locomotion.stop.assert_called_once()

    def test_stop_relay_even_on_scout_failure(self):
        self.robots["Scout"].locomotion.stop.side_effect = OSError
        with self.assertRaises(RuntimeError):
            self.pair.stop()
        self.robots["Relay"].locomotion.stop.assert_called_once()

    def test_brake_independently_of_blocked_control_loop(self):
        with self.pair:
            self.pair.submit(self.drives, time.monotonic()+1)
            time.sleep(.35)
            self.assertEqual(self.pair.expiries, 1)
            for robot in self.robots.values():
                robot.locomotion.stop.assert_called_once()
