"""Synchronous Scout and Relay environment on an offline MuJoCo V2 map."""
import hashlib
import math
import random
from collections import deque
from dataclasses import replace

import mujoco as mj
import numpy as np

from relay_on_me.local_motion import HZ, ROLES, load_scene, pose, steer
from relay_on_me.radio import Transfer
from .camera import configure_camera, inspection_frame
from .mission import Coverage, Radio, verify_scene
from .navigation import Navigator
from .peer import LocalState, PeerNetwork
from .physics import configure_drive
from .policy import PANELS, critic_state, relay_decision, scout_decision
from .rewards import MissionRewards
from .scout_rules import ScoutRules
from .state3 import State3, check_version
from .vision import VisionSensors


class MultiAgentEnv:
    """Fixed geometry per instance. Reset the radio, sensor and mission state per episode."""
    def __init__(self, layout, mode="state", *, setup="mobile", state_version=1, ablation=None):
        if layout.spec.get("version") != 2 or mode not in ("state", "vision"):
            raise ValueError("Expected a V2 layout and state or vision mode")
        if setup not in ("mobile", "fixed", "direct"):
            raise ValueError("Expected mobile, fixed or direct setup")
        check_version(mode,state_version,ablation)
        self.ablation = ablation
        self.v3 = State3(layout,ablation) if state_version >= 3 else None
        self.state_version = state_version
        self.setup = setup
        self.layout, self.mode = layout, mode
        self.model, self.prefixes = self._load_scene(layout)
        configure_drive(self.model)
        configure_camera(self.model, self.prefixes)
        self.data = mj.MjData(self.model)
        self.floor = self.model.body("cyberwave_ground_plane").id
        self.substeps = round(1 / (HZ * self.model.opt.timestep))
        self.renderer = None
        self.active = False

    @staticmethod
    def _load_scene(layout):
        return load_scene(layout.scene())

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        self.close()

    def close(self):
        self.data.ctrl[:] = 0
        self.active = False
        if self.renderer is not None:
            self.renderer.close()
            self.renderer = None

    def _camera(self):
        if self.renderer is None:
            self.renderer = mj.Renderer(self.model, height=480, width=640)
        return self.renderer

    @property
    def time(self):
        return self.tick / HZ

    def reset(self, *, seed=None):
        cfg = self.layout.spec["radio"]
        seed = cfg["seed"] if seed is None else seed
        if type(seed) is not int or not 0 <= seed <= 2147483647:
            raise ValueError("Invalid episode seed")
        self.active = False
        self.seed = seed
        mj.mj_resetData(self.model, self.data)
        self.layout.place(self.data, self.prefixes, fixed=self.setup == "fixed")
        mj.mj_step(self.model, self.data, nstep=self.substeps * HZ)
        mj.mj_forward(self.model, self.data)
        verify_scene(self.model, self.data, self.layout)
        poses = {r: pose(self.data, self.prefixes[r]) for r in ROLES}
        observations = self._start_observations(poses)
        self.active = True
        return observations, self._info()

    def _start_observations(self, poses):
        """Reset the observation pipeline independently of the source of the poses."""
        cfg = self.layout.spec["radio"]
        seed = self.seed
        self.tick = 0
        self.poses = poses
        self.distance = dict.fromkeys(ROLES, 0.)
        self.intent = dict.fromkeys(ROLES, "hold")
        self.nav = {r: Navigator(self.layout, r) for r in ROLES}
        self.sensors = {}
        if self.mode == "vision":
            self.sensors = {r: VisionSensors(self.layout, r, self.prefixes, self.poses[r], seed)
                            for r in ROLES}
            if self.setup == "fixed":
                odometry = self.sensors["Relay"].odometry
                odometry.estimate = (*self.layout.fixed_xy, odometry.estimate[2])
        self.events, self.photos, self.transfers = {}, {}, {}
        if self.v3:
            self.v3.reset()
        self.scout_rules = (ScoutRules(guards=self.ablation != "no-guards",
                                       require_progress=self.state_version == 4)
                            if self.state_version >= 2 else None)
        self.score = MissionRewards(state_version=self.state_version,ablation=self.ablation)
        self.coverage = Coverage(self.setup != "direct", self.layout.channel.midpoint_dbm)
        self.radio = Radio(self.layout.channel, seed, cfg["sigma"], cfg["loss"], self.layout.base)
        self.beacons = random.Random(seed)
        self.relay_beacons = deque(maxlen=HZ)
        self.scout_beacons = random.Random(f"scout-base/{seed}")
        self.peers = PeerNetwork(seed, HZ)
        self._sample()
        return self._observe()

    def _sample(self):
        self.links = self.radio.sample(self.poses["Scout"][:2], self.poses["Relay"][:2])
        self._deliver()
        # Preserve the baseline's two independent beacon draws at each tick.
        heard = tuple(self.beacons.random() < self.links[k]["p"] for k in ("sr", "rb"))
        self.relay_beacons.append(heard)
        self.local = {}
        for role, edge in (("Scout", "sb"), ("Relay", "rb")):
            link = self.links[edge]
            received = self.scout_beacons.random() < link["p"] if role == "Scout" else heard[1]
            fields = dict(base_dbm=link["dbm"] if received else None)
            if self.v3:
                fields["corridor"] = self.v3.signal(role)
            if role == "Scout":
                panel = PANELS[min(len(self.photos), 2)]
                fields.update(last_base_ack_seq=sum(tr.confirmed for tr in self.transfers.values()),
                              mission_progress=f"{panel} · {len(self.photos)}/3 captured")
            if self.sensors:
                self.local[role] = self.sensors[role].local_state(self.intent[role], **fields)
            else:
                self.local[role] = LocalState(self.poses[role], self.intent[role], **fields)
        if self.setup == "direct":
            self.inboxes = {r: self.peers.inboxes[r].read(self.time) for r in ROLES}
        else:
            self.inboxes = self.peers.advance(self.tick, self.links["sr"],
                                              self.local["Scout"], self.local["Relay"])
        if self.v3:
            self.v3.receive(self.time,self.inboxes,self.local,self.nav,len(self.photos))

    def _observe(self):
        progress = dict(captured=tuple(self.photos), confirmed=tuple(self.score.acks))
        decisions = {}
        for role in ROLES:
            args = self.time, self.local[role], self.inboxes[role]
            if self.sensors:
                decisions[role] = self.sensors[role].decision(
                    self._camera(), self.data, *args, **(progress if role == "Scout" else {}))
            elif role == "Scout":
                decisions[role] = scout_decision(self.layout, *args, **progress)
            else:
                decisions[role] = relay_decision(self.layout, *args)
            if role == "Relay" and self.v3:
                decisions[role] = self.v3.relay_view(decisions[role],self.local[role])
            if role == "Relay" and self.setup != "mobile":
                decisions[role].mask[1:] = False
            if role == "Scout" and self.scout_rules:
                self.scout_rules.restrict(decisions[role], len(self.photos) > len(self.score.acks))
                if self.v3:
                    decisions[role] = self.v3.scout_view(
                        decisions[role],self.time,self.inboxes[role],self.photos,self.score.acks,
                        {p:e["capture"] for p,e in self.events.items()},self.scout_rules)
            decisions[role].mask.setflags(write=False)
            decisions[role].observation.setflags(write=False)
        self.decisions = decisions
        return decisions.copy()

    def state(self):
        """Privileged critic input, separate from the local actor observations."""
        if not hasattr(self, "decisions"):
            raise RuntimeError("Call reset before requesting state")
        scout, relay = (self.decisions[r] for r in ROLES)
        if self.sensors:
            # Use simulator poses only here. Keep the actual masks used for sampling.
            actual = {r: replace(self.local[r], pose_xy_yaw=self.poses[r]) for r in ROLES}
            a = scout_decision(self.layout, self.time, actual["Scout"], self.inboxes["Scout"],
                               self.photos, self.score.acks)
            b = relay_decision(self.layout, self.time, actual["Relay"], self.inboxes["Relay"])

            def privileged(base, view):
                # Preserve local v3 features without advancing the coordination rules twice.
                extra = view.observation[len(base.observation):]
                return replace(base, mask=view.mask, observation=np.concatenate((base.observation, extra)))

            scout, relay = privileged(a, scout), privileged(b, relay)
        return critic_state(scout, relay, self.links)

    def _photo(self):
        return inspection_frame(self._camera(), self.data, self.prefixes["Scout"])

    def _capture(self):
        index = len(self.photos)
        panel = PANELS[index]
        if math.dist(self.poses["Scout"][:2], self.layout.panels[panel]) > .10:
            # A noisy estimate alone cannot certify a valid inspection.
            return
        photo = self._photo()
        if photo in self.photos.values():
            raise RuntimeError("Repeated inspection image")
        self.photos[panel] = photo
        self.events[panel] = dict(capture=self.time, sha256=hashlib.sha256(photo).hexdigest())
        self.transfers[panel] = Transfer(photo, via_relay=self.setup != "direct",
                                         seed=self.seed + 1000 + index)

    def _deliver(self):
        for panel, transfer in self.transfers.items():
            if transfer.confirmed:
                continue
            result = transfer.advance(self.links)
            event = self.events[panel]
            if result == "received":
                if transfer.received != self.photos[panel]:
                    raise RuntimeError("Corrupt image at base")
                event["received"] = self.time
            elif result == "confirmed":
                onsite = math.dist(self.poses["Scout"][:2], self.layout.panels[panel]) <= .10
                event.update(confirmed=self.time, latency_s=round(self.time - event["capture"], 1),
                             ack_at_panel=onsite)
            break

    def _tick(self, commands):
        drives = self._drives(commands)
        for role, (speed, turn) in drives.items():
            steer(self.data, role, speed, turn)
        return self._advance_physics()

    def _drives(self, commands):
        drives = {}
        for role, (action, goal) in commands.items():
            if action == "peer" and not self.inboxes[role]["valid"]:
                # Resume only after the next policy decision, even if a packet arrives.
                commands[role] = ("hold", None)
                goal = None
            # Both modes share the simulator waypoint controller. Only the high-level
            # Vision policy and its transmitted state use dead reckoning.
            intent, speed, turn = self.nav[role].command(self.poses[role], goal)
            if action == "return" and intent == "approach":
                intent = "returning"
            self.intent[role] = intent
            drives[role] = speed, turn
        return drives

    def _advance_physics(self):
        """Integrate one pair of motor commands, also used to verify recorded controls."""
        mj.mj_step(self.model, self.data, nstep=self.substeps)
        mj.mj_forward(self.model, self.data)
        poses = {r: pose(self.data, self.prefixes[r]) for r in ROLES}
        bodies = self.model.geom_bodyid[self.data.contact.geom]
        collision = bool(np.any((bodies[:, 0] != self.floor) & (bodies[:, 1] != self.floor)))
        return self._advance_poses(poses, collision=collision)

    def _advance_poses(self, poses, *, collision):
        # Each interval uses its left endpoint, matching mission.run's samples[:-1].
        self.coverage.advance(self.links)
        self.tick += 1
        for role in ROLES:
            current = poses[role]
            self.distance[role] += math.dist(self.poses[role][:2], current[:2])
            self.poses[role] = current
            if self.sensors:
                self.sensors[role].odometry.update(current)
        self._sample()
        return self.score.advance(self.time, self.events, self.distance, collision=collision)

    def _info(self, team=0.):
        info = dict(elapsed_s=self.time, outcome=self.score.outcome, team_reward=team,
                    seed=self.seed, confirmed=len(self.score.acks))
        if self.score.outcome:
            info["coverage"] = self.coverage.summary()
            if self.v3:
                info["coordination"] = self.v3.summary()
        return info

    def _begin_decision(self, actions):
        if not isinstance(actions, dict) or set(actions) != set(ROLES):
            raise ValueError("One action required per rover")
        commands = {r: self.decisions[r].decode(actions[r]) for r in ROLES}
        if self.v3:
            self.v3.record(actions["Relay"])
        cost = 0.
        if self.scout_rules:
            cost = self.scout_rules.record(actions["Scout"], self.decisions["Scout"].mask,
                                           len(self.photos) > len(self.score.acks))
        if commands["Scout"][0] == "capture":
            self._capture()
        return commands, cost

    def step(self, actions):
        """Advance up to one second. A terminal physics tick stops both drives immediately."""
        if not self.active:
            raise RuntimeError("Call reset before stepping")
        commands, cost = self._begin_decision(actions)
        rewards = dict.fromkeys(ROLES, 0.)
        rewards["Scout"] -= cost
        team = 0.
        try:
            for _ in range(HZ):
                result = self._tick(commands)
                team += result.team
                rewards["Scout"] += result.scout
                rewards["Relay"] += result.relay
                if result.outcome:
                    self.active = False
                    break
        finally:
            self.data.ctrl[:] = 0
        # The observed 180 s budget is intrinsic to the task. No external truncation.
        return self._observe(), rewards, not self.active, False, self._info(team)
