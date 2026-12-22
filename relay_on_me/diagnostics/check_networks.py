"""Short disposable MAPPO network check using real MuJoCo observations and rewards."""
import argparse
import json

import numpy as np
import torch
from torch import nn

from relay_on_me.inspection02.environments import generate
from relay_on_me.inspection02.multiagent import MultiAgentEnv
from relay_on_me.inspection02.peer import ROLES
from relay_on_me.learning.networks import MAPPO


def check(mode, device, steps=32, seed=7, *, state_version=1):
    if steps < 2:
        raise ValueError("Check at least two transitions")
    torch.manual_seed(seed)
    model = MAPPO(mode,state_version=state_version).to(device)
    layout = generate("warehouse", 7, version=2, shape="u")
    views, states, chosen, old_logs, rewards = [], [], [], [], []
    with MultiAgentEnv(layout,mode,state_version=state_version) as env:
        obs, _ = env.reset(seed=seed)
        for _ in range(steps):
            views.append(obs)
            states.append(env.state())
            actions, logs = model.act({0: obs})
            chosen.append([actions[0][r] for r in ROLES])
            old_logs.append(logs[0])
            obs, reward, done, truncated, _ = env.step(actions[0])
            rewards.append([reward[r] for r in ROLES])
            if done or truncated:
                break
        states.append(env.state())

    inputs = torch.as_tensor(np.stack(states), device=device)
    actions = torch.tensor(chosen, device=device)
    old_logs = torch.stack(old_logs)
    if not torch.isfinite(old_logs).all():
        raise RuntimeError("Invalid sampled action probabilities")
    with torch.no_grad():
        values = model(inputs)
        # Bootstrap an unfinished rollout. Use zero only at a task terminal.
        running = torch.zeros_like(values[-1]) if done else values[-1]
        returns = torch.empty_like(values[:-1])
        for t in reversed(range(len(rewards))):
            running = values.new_tensor(rewards[t]) + .99 * running
            returns[t] = running
        advantages = returns - values[:-1]
        advantages = (advantages - advantages.mean(0)) / advantages.std(0, unbiased=False).clamp_min(1e-6)

    batches = {r: model.actors[r].inputs([o[r] for o in views]) for r in ROLES}
    modules = {**model.actors, "critic": model.critic}
    optimizer = torch.optim.Adam(model.parameters(), lr=3e-4)
    initial = {k: [p.detach().clone() for p in m.parameters()] for k, m in modules.items()}
    losses = []
    for epoch in range(2):
        prediction = model(inputs[:-1])
        loss = .5 * nn.functional.mse_loss(prediction, returns)
        for i, role in enumerate(ROLES):
            dist = model.actors[role](*batches[role])
            logp = dist.log_prob(actions[:, i])
            if epoch == 0:
                torch.testing.assert_close(logp, old_logs[:, i], atol=1e-5, rtol=1e-5)
            ratio = (logp - old_logs[:, i]).exp()
            unclipped = ratio * advantages[:, i]
            clipped = ratio.clamp(.8, 1.2) * advantages[:, i]
            loss = loss - torch.minimum(unclipped, clipped).mean() - .01 * dist.entropy().mean()
        if not torch.isfinite(loss):
            raise RuntimeError("Non-finite objective")
        optimizer.zero_grad(set_to_none=True)
        loss.backward()
        nn.utils.clip_grad_norm_(model.parameters(), .5, error_if_nonfinite=True)
        optimizer.step()
        losses.append(loss.item())

    changes = {}
    for name, module in modules.items():
        changes[name] = max((a - b.detach()).abs().max().item()
                            for a, b in zip(initial[name], module.parameters()))
        if not changes[name] > 0 or not all(torch.isfinite(p).all() for p in module.parameters()):
            raise RuntimeError(f"Invalid parameter update in {name}")
    return dict(mode=mode, state_version=state_version, device=str(device), seed=seed, transitions=len(chosen),
                parameters={k: sum(p.numel() for p in m.parameters()) for k, m in modules.items()},
                losses=losses, max_weight_change=changes)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--steps", type=int, default=32)
    parser.add_argument("--state-version",type=int,choices=(1,2,3),default=1)
    parser.add_argument("--device", default="cuda" if torch.cuda.is_available() else "cpu")
    args = parser.parse_args()
    torch.set_num_threads(1)
    for mode in ("state", "vision"):
        version = args.state_version if mode=="state" else 1
        print(json.dumps(check(mode,args.device,args.steps,state_version=version), allow_nan=False), flush=True)


if __name__ == "__main__":
    main()
