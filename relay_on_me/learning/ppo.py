"""On-policy updates for complete, variable-length two-rover episodes."""
from dataclasses import dataclass

import numpy as np
import torch
from torch import nn

from relay_on_me.inspection02.peer import ROLES


@dataclass(frozen=True)
class Transition:
    views: dict
    state: np.ndarray
    actions: tuple
    log_probs: torch.Tensor
    rewards: tuple


def gae(rewards, values, gamma, lam):
    """One terminal episode, shape [time, role]. The 180 s deadline is terminal."""
    if rewards.shape != values.shape or rewards.ndim != 2 or not len(rewards):
        raise ValueError("GAE requires aligned nonempty time and role axes")
    advantages = torch.empty_like(values)
    following = carry = torch.zeros_like(values[0])
    for t in reversed(range(len(values))):
        delta = rewards[t] + gamma * following - values[t]
        carry = delta + gamma * lam * carry
        advantages[t] = carry
        following = values[t]
    return advantages, advantages + values


def clipped_loss(logp, old_logp, advantages, clip):
    ratio = (logp - old_logp).exp()
    return -torch.minimum(ratio * advantages,
                          ratio.clamp(1 - clip, 1 + clip) * advantages).mean()


def optimize(model, optimizer, episodes, cfg):
    """Freeze targets for all PPO epochs. Keep images on CPU until minibatching."""
    device = next(model.parameters()).device
    rows = [t for episode in episodes for t in episode]
    states = torch.as_tensor(np.stack([t.state for t in rows]), device=device)
    actions = torch.tensor([t.actions for t in rows], device=device)
    old_logs = torch.stack([t.log_probs for t in rows])
    rewards = states.new_tensor([t.rewards for t in rows])
    with torch.no_grad():
        lengths = [len(e) for e in episodes]
        # Each rover has its own return. A reset always cuts the recurrence.
        targets = [gae(r, v, cfg.gamma, cfg.gae_lambda) for r, v in
                   zip(rewards.cpu().split(lengths), model(states).cpu().split(lengths))]
        adv, returns = [torch.cat(parts).to(device) for parts in zip(*targets)]
        adv = (adv - adv.mean(0)) / adv.std(0, unbiased=False).clamp_min(1e-6)

    totals = torch.zeros(3, device=device)
    for _ in range(cfg.epochs):
        for indices in torch.randperm(len(rows)).split(cfg.minibatch):
            batch = [rows[i] for i in indices.tolist()]
            idx = indices.to(device)
            losses = []
            for col, role in enumerate(ROLES):
                actor = model.actors[role]
                dist = actor(*actor.inputs([t.views[role] for t in batch]))
                logp = dist.log_prob(actions[idx, col])
                policy = clipped_loss(logp, old_logs[idx, col], adv[idx, col], cfg.clip)
                losses.append(policy - cfg.entropy * dist.entropy().mean())
            losses.append(nn.functional.mse_loss(model(states[idx]), returns[idx]))
            loss = losses[0] + losses[1] + cfg.value_coef * losses[2]
            if not torch.isfinite(loss):
                raise FloatingPointError("Non-finite MAPPO objective")
            optimizer.zero_grad(set_to_none=True)
            loss.backward()
            for module in (*model.actors.values(), model.critic):
                nn.utils.clip_grad_norm_(module.parameters(), cfg.max_grad, error_if_nonfinite=True)
            optimizer.step()
            totals += torch.stack(losses).detach() * len(batch)
    if not all(torch.isfinite(p).all() for p in model.parameters()):
        raise FloatingPointError("Non-finite MAPPO weights")
    return dict(zip(("scout_loss", "relay_loss", "critic_loss"),
                    (totals / (cfg.epochs * len(rows))).tolist()))
