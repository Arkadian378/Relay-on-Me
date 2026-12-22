"""Paired State v2 wait interventions on development maps only."""
import argparse
from concurrent.futures import ProcessPoolExecutor
import gzip
import json
from pathlib import Path

from relay_on_me.inspection02.environments import build
from relay_on_me.inspection02.scout_rules import HOLD
from relay_on_me.inspection02.warehouse import ARCHIVE
from relay_on_me.learning.evaluate import digest, policies, write_json
from relay_on_me.learning.radio_sweep import scenarios
from relay_on_me.local_motion import HZ, ROLES
from .radio_trace import RadioTrace

VARIANTS = ("policy", "A", "B", "AB")


def intervene(events, now, variant, decision, chosen):
    if variant != "policy":
        for p in variant:
            event = events.get(p)
            if event and event["capture"] + 1 == now and "confirmed" not in event:
                decision.decode(HOLD)
                return HOLD
    return chosen


def rollout(env, model, variant):
    obs, _ = env.reset()
    trace, changes = [], []
    while env.active:
        pair = model.act({0:obs}, deterministic=True)[0][0]
        selected = pair["Scout"]
        pair["Scout"] = intervene(env.events, env.time, variant, obs["Scout"], selected)
        if selected != pair["Scout"]:
            changes.append(len(trace))
        trace.append(dict(t=env.time, selected=selected, actions=[pair[r] for r in ROLES],
                          relay_goal=obs["Relay"].decode(pair["Relay"])[1]))
        obs, _, _, _, info = env.step(pair)
    return dict(outcome=info["outcome"], elapsed_s=env.time, panels=env.panel_report(),
                distance_m=env.distance, changes=changes, trace=trace, samples=env.samples)


def check_prefix(base, trial):
    if not trial["changes"]:
        if base != trial:
            raise RuntimeError("Unmodified run diverged")
        return
    step = trial["changes"][0]
    if (base["trace"][:step] != trial["trace"][:step] or
            base["trace"][step]["actions"][0] != trial["trace"][step]["selected"] or
            base["trace"][step]["actions"][1] != trial["trace"][step]["actions"][1] or
            base["samples"][:step*HZ+1] != trial["samples"][:step*HZ+1]):
        raise RuntimeError("Trajectory diverged before intervention")


def initialize(checkpoint):
    import torch
    global actor
    torch.set_num_threads(1)
    models, _ = policies([checkpoint])
    actor = models[next(reversed(models))]
    if (actor.mode, actor.state_version) != ("state", 2):
        raise ValueError("Expected State v2")


def run_case(task):
    index, spec, folder = task
    with RadioTrace(build(spec), state_version=2) as env:
        runs = {v:rollout(env, actor, v) for v in VARIANTS}
    for v in VARIANTS[1:]:
        check_prefix(runs["policy"], runs[v])
    with gzip.open(folder / f"{index:03d}.json.gz", "xt", encoding="utf-8") as out:
        json.dump(runs, out, allow_nan=False, separators=(",",":"))
    return index, {v:r["outcome"] for v,r in runs.items()}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("checkpoint", type=Path)
    parser.add_argument("folder", type=Path)
    parser.add_argument("--workers", type=int, default=6)
    parser.add_argument("--repeats", type=int, default=3)
    parser.add_argument("--maps", nargs="+", type=int)
    args = parser.parse_args()
    if not 1 <= args.workers <= 20:
        parser.error("Use 1 to 20 workers")
    models, sources = policies([args.checkpoint])
    model = models[next(reversed(models))]
    if (model.mode, model.state_version) != ("state", 2):
        parser.error("Use a State v2 checkpoint")
    specs = scenarios(sources["initial"]["seed"], args.repeats)
    if args.maps:
        if not set(args.maps) <= {s["seed"] for s in specs}:
            parser.error("Only eval maps are available")
        specs = [s for s in specs if s["seed"] in args.maps]
    args.folder.mkdir(parents=True, exist_ok=False)
    write_json(args.folder/"config.json", dict(sources=sources, cases=specs,
               scene_sha256=digest(ARCHIVE), variants=VARIANTS, control_hz=HZ))
    tasks = [(i,s,args.folder) for i,s in enumerate(specs)]
    with ProcessPoolExecutor(max_workers=args.workers, initializer=initialize,
                             initargs=(args.checkpoint,)) as pool:
        for i, outcomes in pool.map(run_case, tasks):
            print(i, specs[i]["seed"], outcomes, flush=True)


if __name__ == "__main__":
    main()
