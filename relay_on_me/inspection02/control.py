"""Single-threaded manual driving on the offline Inspection 02 export."""
import math

import mujoco as mj

from relay_on_me import ROOT
from relay_on_me.inspection02.camera import configure_camera
from relay_on_me.inspection02.mission import Radio, verify_scene
from relay_on_me.inspection02.peer import LocalState, PeerNetwork
from relay_on_me.inspection02.physics import WHEEL_TORQUE_NM, configure_drive
from relay_on_me.inspection02.warehouse import ARCHIVE, WALLS, offline_scene
from relay_on_me.local_motion import HZ, ROLES, capture, load_scene, pose, steer
from relay_on_me.radio import Channel


# Mean and differential wheel speeds, m/s. At this speed one zero-command
# pulse also gives the simulated wheels enough time to brake.
DRIVES = {
    "forward": (0.30, 0),
    "backward": (-0.30, 0),
    "left": (0, 0.30),
    "right": (0, -0.30),
    "stop": (0, 0),
}


class LocalControl:
    """One bounded simulation tick per request, no background motion.

    All operations including rendering must run on the same thread. Simulation
    time stands still between calls. A collision freezes the run until reset.
    """

    def __init__(self, layout=None):
        self.layout = layout
        source = layout.scene() if layout else (ARCHIVE if ARCHIVE.exists() else offline_scene(ROOT / ".dist" / "scene.zip"))
        self.model, self.prefixes = load_scene(source)
        configure_drive(self.model)
        configure_camera(self.model, self.prefixes)
        self.data = mj.MjData(self.model)
        self.steps = round(1 / (HZ * self.model.opt.timestep))
        self.floor = self.model.body("cyberwave_ground_plane").id
        self.renderer = None
        self.reset()
        verify_scene(self.model, self.data, layout)

    def reset(self):
        mj.mj_resetData(self.model, self.data)
        if self.layout and self.layout.perimeter:
            self.layout.place(self.data,self.prefixes)
        mj.mj_step(self.model, self.data, nstep=HZ * self.steps)
        mj.mj_forward(self.model, self.data)
        self.start = self.data.time
        if self.layout:
            cfg = self.layout.spec["radio"]
            self.radio = Radio(self.layout.channel, cfg["seed"], cfg["sigma"], cfg["loss"], self.layout.base)
        else:
            self.radio = Radio(Channel(tuple(WALLS.values())), seed=7, sigma=2, loss=.02)
        self.network = PeerNetwork(cfg["seed"] if self.layout else 7, HZ)
        self.distance = dict.fromkeys(ROLES, 0.0)
        self.poses = {}
        self.action = "stop"
        self._observe()
        return self.state()

    def _observe(self, active=None):
        current = {r: pose(self.data, self.prefixes[r]) for r in ROLES}
        for r, point in current.items():
            if not all(map(math.isfinite, point)):
                raise ValueError(f"{r}: invalid pose. Reset the simulation.")
            if self.poses:
                self.distance[r] += math.dist(self.poses[r][:2], point[:2])
        self.poses = current
        self.sample_time = self.data.time
        self.links = self.radio.sample(current["Scout"][:2], current["Relay"][:2])
        def local(role):
            return LocalState(current[role], self.action if role == active else "stop",
                              pose_valid=self.action != "stale")
        self.peers = self.network.advance(self.network.tick+1, self.links["sr"],
                                          local("Scout"), local("Relay"))

    def _speed(self, role):
        vx, vy = self.data.joint(self.prefixes[role] + "spawn").qvel[:2]
        yaw = self.poses[role][2]
        return float(vx * math.cos(yaw) + vy * math.sin(yaw))

    def state(self):
        return dict(t=round(self.sample_time - self.start, 3),
                    wheel_torque_nm=WHEEL_TORQUE_NM,
                    scout=self.poses["Scout"], relay=self.poses["Relay"],
                    scout_v=self._speed("Scout"), relay_v=self._speed("Relay"),
                    distance_m=self.distance.copy(), links=self.links, peers=self.peers,
                    state=self.action, collision=self.action == "collision")

    def step(self, role, action):
        """Only the selected rover receives a nonzero command for this pulse."""
        self.data.ctrl[:] = 0
        if role not in ROLES or action not in DRIVES:
            raise ValueError("Invalid rover or drive command")
        if self.action == "collision":
            return self.state()

        # Compare on the simulator clock. A paused scene remains current, but
        # missing even one observation inhibits driving and forces a brake tick.
        if not 0 <= self.data.time - self.sample_time < 0.5 / HZ:
            action = "stale"
        try:
            if action != "stale":
                steer(self.data, role, *DRIVES[action])
            mj.mj_step(self.model, self.data, nstep=self.steps)
            mj.mj_forward(self.model, self.data)
        finally:
            self.data.ctrl[:] = 0
        self.action = action
        if any(self.floor not in self.model.geom_bodyid[c.geom] for c in self.data.contact):
            self.action = "collision"
        self._observe(role)
        return self.state()

    def frame(self, role):
        if role not in ROLES:
            raise ValueError("Invalid rover")
        if self.renderer is None:
            self.renderer = mj.Renderer(self.model, height=480, width=640)
        return capture(self.renderer, self.data, self.prefixes[role])

    def close(self):
        self.data.ctrl[:] = 0
        if self.renderer is not None:
            self.renderer.close()
            self.renderer = None
