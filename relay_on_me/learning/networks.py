"""Separate local actors and a two-output centralized critic for MAPPO."""
import math

import numpy as np
import torch
from torch import nn
from torch.distributions import Categorical

from relay_on_me.inspection02.policy import HIDDEN, SCOUT_ACTIONS, RELAY_ACTIONS
from relay_on_me.inspection02.peer import ROLES
from relay_on_me.inspection02.vision import RGB_SHAPE
from relay_on_me.inspection02.state3 import EXTRA_RELAY, RELAY_V3, check_version
from relay_on_me.inspection02.wait_budget import EXTRA_SCOUT

INPUTS = {"Scout": 43, "Relay": 58}
ACTIONS = {"Scout": SCOUT_ACTIONS, "Relay": RELAY_ACTIONS}
CENTRAL_SIZE = 115


def _init(layer, gain=math.sqrt(2)):
    nn.init.orthogonal_(layer.weight, gain)
    nn.init.zeros_(layer.bias)
    return layer


def _mlp(inputs, outputs, gain):
    a, b = HIDDEN
    return nn.Sequential(_init(nn.Linear(inputs, a)), nn.Tanh(),
                         _init(nn.Linear(a, b)), nn.Tanh(),
                         _init(nn.Linear(b, outputs), gain))


def _vision_encoder():
    # 84x84 -> 20x20 -> 9x9 -> 7x7
    return nn.Sequential(
        _init(nn.Conv2d(RGB_SHAPE[0], 32, 8, stride=4)), nn.ReLU(),
        _init(nn.Conv2d(32, 64, 4, stride=2)), nn.ReLU(),
        _init(nn.Conv2d(64, 64, 3)), nn.ReLU(),
        nn.Flatten(), _init(nn.Linear(64 * 7 * 7, 128)), nn.Tanh(),
    )


class Actor(nn.Module):
    """Inputs have a batch dimension and contain only this rover's local view."""
    def __init__(self, role, mode="state", *, state_version=1):
        super().__init__()
        if role not in ROLES or mode not in ("state", "vision"):
            raise ValueError("Invalid actor role or sensing mode")
        self.role, self.mode = role, mode
        check_version(mode,state_version,None)
        extra = EXTRA_SCOUT if role=="Scout" else EXTRA_RELAY
        self.size = INPUTS[role] + (extra if state_version >= 3 else 0)
        self.actions = RELAY_V3 if state_version >= 3 and role=="Relay" else ACTIONS[role]
        features = self.size
        if mode == "vision":
            self.visual = _vision_encoder()
            self.numeric = nn.Sequential(_init(nn.Linear(features, 128)), nn.Tanh())
            features = 256
        self.policy = _mlp(features, len(self.actions), .01)

    def forward(self, observation, mask, rgb=None):
        if observation.ndim != 2 or observation.size(1) != self.size:
            raise ValueError("Unexpected local observation shape")
        batch = observation.size(0)
        if mask.dtype != torch.bool or mask.shape != (batch, len(self.actions)):
            raise ValueError("Expected one boolean action mask per observation")
        if not mask.any(dim=1).all():
            raise ValueError("At least one legal action required per observation")
        if self.mode == "vision":
            if rgb is None or rgb.shape != (batch, *RGB_SHAPE):
                raise ValueError("Expected one local RGB frame per observation")
            observation = torch.cat((self.numeric(observation), self.visual(rgb)), dim=-1)
        elif rgb is not None:
            raise ValueError("State actors do not consume camera frames")
        logits = self.policy(observation)
        return Categorical(logits=logits.masked_fill(~mask, -torch.inf))

    def inputs(self, decisions):
        """Stack this role's Decision objects for inference or PPO reevaluation."""
        device = next(self.parameters()).device
        def stack(name):
            return torch.as_tensor(np.stack([getattr(d, name) for d in decisions]), device=device)
        if not decisions or any(d.actions != self.actions for d in decisions):
            raise ValueError("Expected a nonempty batch from this actor's role")
        if any(hasattr(d, "rgb") != (self.mode == "vision") for d in decisions):
            raise ValueError("Observation mode does not match actor")
        return stack("observation"), stack("mask"), stack("rgb") if self.mode == "vision" else None


class MAPPO(nn.Module):
    """The critic returns values in ROLES order. Action selection never calls it."""
    def __init__(self, mode="state", *, state_version=1, ablation=None):
        super().__init__()
        check_version(mode,state_version,ablation)
        self.state_version, self.ablation = state_version, ablation
        self.mode = mode
        self.actors = nn.ModuleDict({r:Actor(r,mode,state_version=state_version) for r in ROLES})
        self.central_size = 3 + sum(a.size+len(a.actions) for a in self.actors.values())
        self.critic = _mlp(self.central_size, len(ROLES), 1.)

    def forward(self, states):
        if states.ndim != 2 or states.shape[1] != self.central_size:
            raise ValueError("Expected a batch of centralized states")
        return self.critic(states)

    @torch.no_grad()
    def act(self, observations, *, deterministic=False):
        """Return {slot: {role: action}} and log probabilities in the same slot order."""
        if not observations:
            raise ValueError("Empty rollout batch")
        actions, log_probs = [], []
        for role, actor in self.actors.items():
            batch = actor.inputs([obs[role] for obs in observations.values()])
            dist = actor(*batch)
            action = dist.probs.argmax(dim=-1) if deterministic else dist.sample()
            actions.append(action)
            log_probs.append(dist.log_prob(action))
        indices = torch.stack(actions, dim=1).tolist()
        return ({slot: dict(zip(ROLES, row)) for slot, row in zip(observations, indices)},
                torch.stack(log_probs, dim=1))
