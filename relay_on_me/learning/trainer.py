"""Reproducible MAPPO collection, optimization and held-out evaluation."""
from dataclasses import asdict, dataclass
import json
import math
from pathlib import Path
import random
from statistics import mean
from time import perf_counter

import numpy as np
import torch

from relay_on_me import ROOT
from relay_on_me.dashboard.training import TrainingLog, safe_name
from relay_on_me.inspection02.environments import manifest
from relay_on_me.inspection02.parallel import ParallelEnv
from relay_on_me.inspection02.peer import ROLES
from relay_on_me.inspection02.state3 import check_version
from .networks import MAPPO
from .ppo import Transition, optimize
from .schedules import Annealing


@dataclass(frozen=True)
class Config:
    mode: str = "state"
    state_version: int = 1
    ablation: str | None = None
    workers: int = 6
    seed: int = 7
    init_seed: int | None = None
    epochs: int = 4
    minibatch: int = 128
    lr: float = 3e-4
    gamma: float = .99
    gae_lambda: float = .95
    clip: float = .2
    entropy: float = .01
    value_coef: float = .5
    max_grad: float = .5

    @property
    def weight_seed(self):
        return self.seed if self.init_seed is None else self.init_seed

    def __post_init__(self):
        check_version(self.mode,self.state_version,self.ablation)
        if type(self.weight_seed) is not int or not 0 <= self.weight_seed < 2**31:
            raise ValueError("Invalid initialization seed")
        if (self.mode not in ("state", "vision") or not 1 <= self.workers <= 100
                or not 0 <= self.seed < 2**31 or self.epochs < 1 or self.minibatch < 1
                or not 0 < self.lr < math.inf or not 0 <= self.gamma <= 1
                or not 0 <= self.gae_lambda <= 1 or not 0 < self.clip < 1
                or not 0 <= self.entropy < math.inf or not 0 < self.value_coef < math.inf
                or not 0 < self.max_grad < math.inf):
            raise ValueError("Invalid training configuration")


def schedule(split, seed, start, count):
    """Shuffle each training cycle once. Evaluation always uses the same prefix."""
    if split not in ("train", "eval"):
        raise ValueError("Only train and eval layouts are available to the trainer")
    maps = [s for s in manifest(2) if s["split"] == split]
    if start < 0 or count < 1 or (split == "eval" and start + count > len(maps)):
        raise ValueError("Invalid episode range")
    result = []
    for index in range(start, start + count):
        cycle, offset = divmod(index, len(maps))
        if index == start or not offset:
            order = maps.copy()
            random.Random(f"mappo-v1/{split}/{seed}/{cycle}").shuffle(order)
        rng = random.Random(f"radio-v1/{split}/{seed}/{index}")
        radio_seed = rng.randrange(2**30) + (2**30 if split == "eval" else 0)
        result.append(dict(order[offset], radio=dict(seed=radio_seed, wall_db=rng.choice((12, 38)))))
    return result


def collect(pool, model, specs, *, evaluation=False, park_relay=False, record_actions=False):
    """Run one complete episode per selected slot without padding after termination."""
    if park_relay and not evaluation:
        raise ValueError("Relay intervention is only available in evaluation")
    slots = dict(enumerate(specs))
    start = pool.reset({i: s["radio"]["seed"] for i, s in slots.items()}, specs=slots)
    obs = {i: row[0] for i, row in start.items()}
    trajectories = [[] for _ in slots]
    reports = [dict(spec=spec, reward=0., steps=0) for spec in specs]
    model.train(not evaluation)
    while obs:
        # Snapshot before step replaces pool.states. Actors receive only local views.
        states = pool.states.copy()
        actions, logs = model.act(obs, deterministic=evaluation)
        if park_relay:
            # Keep the original spawn, radio hops, PeerState and Scout feedback loop.
            for pair in actions.values():
                pair["Relay"] = 0  # hold
        if record_actions:
            for i, pair in actions.items():
                reports[i].setdefault("actions", []).append([pair[r] for r in ROLES])
        results = pool.step(actions)
        for j, i in enumerate(list(obs)):
            views, reward, done, truncated, info = results[i]
            if truncated:
                raise RuntimeError("Unexpected external truncation in finite-horizon task")
            if not evaluation:
                trajectories[i].append(Transition(
                    obs[i], states[i], tuple(actions[i][r] for r in ROLES),
                    logs[j], tuple(reward[r] for r in ROLES)))
            reports[i]["reward"] += info["team_reward"]
            reports[i]["steps"] += 1
            if done:
                if "coverage" in info:
                    reports[i]["coverage"] = info["coverage"]
                if "coordination" in info:
                    reports[i]["coordination"] = info["coordination"]
                reports[i].update(outcome=info["outcome"], elapsed_s=info["elapsed_s"],
                                  acks=info["confirmed"], events=info["events"],
                                  distance_m=info["distance_m"])
                del obs[i]
            else:
                obs[i] = views
    return trajectories, reports


def summarize(reports):
    return dict(reward=mean(r["reward"] for r in reports),
                success_rate=mean(r["outcome"] == "success" for r in reports),
                acks=mean(r["acks"] for r in reports))


def save(path, model, optimizer, cfg, update, steps, episodes, device, annealing=None):
    """Checkpoint only between complete episodes, with no pending environment state."""
    tmp = path.with_suffix(".tmp")
    torch.save(dict(version=1, config=asdict(cfg), update=update, steps=steps, episodes=episodes,
                    model=model.state_dict(), optimizer=optimizer.state_dict(),
                    cpu_rng=torch.get_rng_state(), annealing=asdict(annealing) if annealing else None,
                    cuda_rng=torch.cuda.get_rng_state(device) if device.type == "cuda" else None), tmp)
    tmp.replace(path)


def append(path, row):
    with path.open("a", encoding="utf-8") as file:
        file.write(json.dumps(row, allow_nan=False) + "\n")


def train(name, *, config=None, updates=None, target_steps=None, save_every=5, eval_episodes=2, device="cpu",
          resume=None, root=ROOT / ".dist" / "training", annealing=None):
    """Run additional updates in a new directory, optionally branching from a checkpoint."""
    if target_steps is None:
        updates = 10 if updates is None else updates
    elif updates is not None or type(target_steps) is not int or target_steps < 1:
        raise ValueError("Use either updates or a positive cumulative step target")
    if updates is not None and (type(updates) is not int or updates < 1):
        raise ValueError("Expected a positive integer number of updates")
    if save_every < 1 or not 0 <= eval_episodes <= 20:
        raise ValueError("Expected positive update counts and 0 to 20 validation episodes")
    device = torch.device(device)
    if device.type not in ("cpu", "cuda") or (device.type == "cuda" and not torch.cuda.is_available()):
        raise ValueError("Choose CPU or an available CUDA device")
    previous = steps = episodes = 0
    if resume is not None:
        if config is not None:
            raise ValueError("Resume uses the saved training configuration")
        checkpoint = torch.load(resume, map_location="cpu", weights_only=True)
        if checkpoint["version"] != 1:
            raise ValueError("Unsupported checkpoint format")
        config = Config(**checkpoint["config"])
        previous, steps, episodes = (checkpoint[k] for k in ("update", "steps", "episodes"))
        if checkpoint.get("annealing"):
            saved = Annealing(**checkpoint["annealing"])
            if annealing is not None and annealing != saved:
                raise ValueError("Resume inherits the saved schedule")
            annealing = saved
        elif annealing is not None and annealing.start < steps:
            raise ValueError("A new schedule must start at or after the resumed step")
        if target_steps is not None and steps >= target_steps:
            raise ValueError("Checkpoint already reached the step target")
    cfg = config or Config()
    torch.manual_seed(cfg.weight_seed)
    model = MAPPO(cfg.mode,state_version=cfg.state_version,ablation=cfg.ablation).to(device)
    optimizer = torch.optim.Adam(model.parameters(), lr=cfg.lr)
    if resume is not None:
        model.load_state_dict(checkpoint["model"])
        optimizer.load_state_dict(checkpoint["optimizer"])
        torch.set_rng_state(checkpoint["cpu_rng"])
        if device.type == "cuda" and checkpoint["cuda_rng"] is not None:
            torch.cuda.set_rng_state(checkpoint["cuda_rng"], device)
        del checkpoint

    folder = Path(root) / safe_name(name)
    folder.mkdir(parents=True, exist_ok=False)
    log = TrainingLog(root, name)
    settings = dict(config=asdict(cfg), updates=updates, save_every=save_every,
                    eval_episodes=eval_episodes, device=str(device), torch=str(torch.__version__),
                    resume=str(resume) if resume is not None else None)
    if target_steps is not None:
        settings["target_steps"] = target_steps
    if annealing:
        settings["annealing"] = asdict(annealing)
    (folder / "config.json").write_text(json.dumps(settings, indent=2), encoding="utf-8")
    print(folder, flush=True)
    update = previous
    specs = schedule("train", cfg.seed, episodes, cfg.workers)
    options = dict(ablation=cfg.ablation) if cfg.ablation else {}
    with ParallelEnv(specs, cfg.mode, state_version=cfg.state_version, **options) as pool:
        while True:
            update += 1
            t0 = perf_counter()
            specs = schedule("train", cfg.seed, episodes, cfg.workers)
            trajectories, reports = collect(pool, model, specs)
            # With a single legal action the policy has zero log probability
            # gradient. Count choice opportunities once, before PPO reuses them.
            for episode, report in zip(trajectories, reports, strict=True):
                report["choice_steps"] = {
                    role: sum(1 for t in episode if np.count_nonzero(t.views[role].mask) > 1)
                    for role in ROLES
                }
            count = sum(map(len, trajectories))
            steps += count
            episodes += len(reports)
            current = annealing.at(cfg, steps) if annealing else cfg
            for group in optimizer.param_groups:
                group["lr"] = current.lr
            losses = optimize(model, optimizer, trajectories, current)
            del trajectories
            summary = summarize(reports)
            rate = count / (perf_counter() - t0)
            filename = None
            finished = steps >= target_steps if target_steps is not None else update == previous + updates
            if update % save_every == 0 or finished:
                filename = f"update-{update:06d}.pt"
                save(log.checkpoints / filename, model, optimizer, cfg, update, steps, episodes, device, annealing)
            append(folder / "episodes.jsonl", dict(update=update, steps_per_s=rate, train=reports,
                                                    lr=current.lr, entropy=current.entropy))
            log.update(step=steps, episodes=episodes, reward=summary["reward"],
                       success_rate=summary["success_rate"], checkpoint=filename, **losses)
            print(f"update {update} | {steps} steps | {episodes} episodes | "
                  f"reward {summary['reward']:.2f} | ACKs {summary['acks']:.2f} | "
                  f"success {summary['success_rate']:.1%} | {rate:.1f} steps/s", flush=True)
            if filename and eval_episodes:
                validation = []
                specs = schedule("eval", cfg.seed, 0, eval_episodes)
                for i in range(0, eval_episodes, cfg.workers):
                    _, group = collect(pool, model, specs[i:i + cfg.workers], evaluation=True)
                    validation.extend(group)
                stats = summarize(validation)
                append(folder / "validation.jsonl", dict(checkpoint=filename, episodes=validation,
                                                         count=len(validation), **stats))
                print(f"eval {filename} | {len(validation)} episodes | "
                      f"ACKs {stats['acks']:.2f} | success {stats['success_rate']:.1%}", flush=True)
            if finished:
                break
    return log.checkpoints / filename
