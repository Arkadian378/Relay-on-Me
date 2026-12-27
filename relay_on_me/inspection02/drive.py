"""Short-lived drive requests for a simulated Beast pair."""
import time
from threading import Event, Lock, Thread

from relay_on_me.local_motion import ROLES


class DrivePair:
    """Keep 20 Hz SDK publication independent of inference and REST camera reads."""
    def __init__(self, robots, connected, deadline):
        self.robots = robots
        self.connected = connected
        self.deadline = deadline
        self.lock = Lock()
        self.done = Event()
        self.thread = Thread(target=self._run, daemon=True)
        self.request = None
        self.failure = None
        self.expiries = 0
        self.sent = dict.fromkeys(ROLES, 0)

    def __enter__(self):
        self.thread.start()
        return self

    def __exit__(self, *exc):
        self.done.set()
        self.thread.join()
        self.stop()
        self.check()

    def check(self):
        if self.failure:
            raise RuntimeError("Drive publisher failed") from self.failure

    def submit(self, drives, expiry):
        self.check()
        if set(drives) != set(ROLES):
            raise ValueError("Both rover commands required")
        with self.lock:
            self.request = drives.copy(), min(expiry, self.deadline, time.monotonic()+.18)

    def _brake(self):
        self.request = None
        error = None
        for r in ROLES:
            try:
                self.robots[r].locomotion.stop(source_type="sim_tele")
            except Exception as exc:
                error = exc
        if error:
            raise RuntimeError("Stop publication failed") from error

    def stop(self):
        with self.lock:
            self._brake()

    def publish(self):
        with self.lock:
            if not self.request:
                return
            drives, expiry = self.request
            for role in ROLES:
                if time.monotonic() >= expiry or not self.connected():
                    self.expiries += 1
                    self._brake()
                    return
                cmd, v, omega = drives[role]
                handle = self.robots[role].locomotion
                if cmd == "stop":
                    handle.stop(source_type="sim_tele")
                else:
                    handle.move(command=cmd, linear_x=v, angular_z=omega, source_type="sim_tele")
                    self.sent[role] += 1

    def _run(self):
        try:
            while not self.done.wait(.05):
                self.publish()
        except Exception as exc:
            self.failure = exc
            self.stop()
