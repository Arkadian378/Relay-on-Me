"""Replay a State checkpoint and inspect deterministic Scout decisions on eval maps."""
import argparse
from datetime import datetime, timezone
from itertools import groupby, takewhile
import math
from pathlib import Path

from relay_on_me import ROOT
from relay_on_me.inspection02.environments import build
from relay_on_me.inspection02.multiagent import MultiAgentEnv
from relay_on_me.inspection02.policy import PANELS, SCOUT_ACTIONS
from relay_on_me.learning.evaluate import eval_cases, policies, write_json


def summarize(trace):
    tail = list(takewhile(lambda r: r["executed"] == "hold", reversed(trace)))
    tail.reverse()
    if not tail:
        return dict(steps=0)
    return dict(steps=len(tail), start_s=tail[0]["t"], panel=tail[0]["panel"],
                first_distance_m=tail[0]["distance_m"],
                legal_counts={a:sum(a in r["legal"] for r in tail) for a in SCOUT_ACTIONS},
                hold_probability=[f(r["prob"]["hold"] for r in tail) for f in (min, max)],
                fresh_peer_steps=sum(r["peer_valid"] for r in tail))


def longest_hold(trace):
    """Include stalls that end before timeout. Resolve equal lengths by earliest start."""
    groups = groupby(trace, key=lambda row: row["executed"])
    longest = max((list(group) for action, group in groups if action == "hold"),
                  key=len, default=[])
    return summarize(longest)


def rollout(env, model, intervention=None):
    obs, _ = env.reset()
    trace = []
    actor = model.actors["Scout"]
    while env.active:
        view = obs["Scout"]
        probs = actor(*actor.inputs([view])).probs[0].tolist()
        actions, _ = model.act({0:obs}, deterministic=True)
        pair = actions[0]
        chosen = pair["Scout"]
        if intervention and env.time == intervention[0]:
            if chosen != 0:
                raise ValueError("Intervention must replace a hold")
            view.decode(intervention[1])
            pair["Scout"] = intervention[1]
        panel = PANELS[len(env.events)] if len(env.events) < len(PANELS) else None
        distance = math.dist(env.poses["Scout"][:2], env.layout.panels[panel]) if panel else None
        trace.append(dict(t=env.time, panel=panel, distance_m=distance, confirmed=len(env.score.acks),
                          peer_valid=env.inboxes["Scout"]["valid"], observation=view.observation.tolist(),
                          legal=[a for a, ok in zip(view.actions, view.mask) if ok],
                          prob=dict(zip(view.actions, probs)), selected=view.actions[chosen],
                          executed=view.actions[pair["Scout"]], joint=[pair["Scout"], pair["Relay"]]))
        obs, _, _, _, info = env.step(pair)
    return dict(outcome=info["outcome"], elapsed_s=env.time, events=env.events, trace=trace,
                final_hold=summarize(trace), longest_hold=longest_hold(trace), intervention=intervention)


def replay(env, model, probe, *, longest=False):
    original = rollout(env, model)
    result = dict(original=original)
    window = original["longest_hold" if longest else "final_hold"]
    if not probe or not window["steps"] or original["outcome"] != "timeout":
        return result
    index = next(i for i, row in enumerate(original["trace"]) if row["t"] == window["start_s"])
    first = original["trace"][index]
    for action in ("capture", "advance"):
        if action in first["legal"]:
            trial = rollout(env, model, (first["t"], SCOUT_ACTIONS.index(action)))
            if (len(trial["trace"]) <= index or trial["trace"][:index] != original["trace"][:index]
                    or trial["trace"][index]["observation"] != first["observation"]):
                raise RuntimeError("Probe diverged before the intervention")
            result["probe"] = trial
            break
    return result


def main():
    import torch

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("checkpoint", type=Path)
    parser.add_argument("maps", type=int, nargs="+", help="V2 eval geometry seeds")
    group = parser.add_mutually_exclusive_group()
    group.add_argument("--probe", action="store_true", help="Probe the final hold sequence")
    group.add_argument("--probe-longest", action="store_true", help="Probe the longest hold sequence")
    args = parser.parse_args()
    torch.set_num_threads(1)
    models, sources = policies([args.checkpoint])
    name = next(reversed(models))
    if models[name].mode != "state":
        parser.error("Expected a State checkpoint")
    specs = {s["seed"]:s for s in eval_cases(sources["initial"]["seed"], 20)}
    if not set(args.maps) <= specs.keys():
        parser.error("Only V2 eval geometry seeds are supported")
    folder = ROOT / ".dist/runs" / datetime.now(timezone.utc).strftime("holds-%Y%m%dT%H%M%S%fZ")
    folder.mkdir(parents=True)
    print(folder, flush=True)
    with torch.inference_mode():
        for seed in dict.fromkeys(args.maps):
            with MultiAgentEnv(build(specs[seed]), state_version=models[name].state_version,
                               ablation=models[name].ablation) as env:
                runs = replay(env, models[name], args.probe or args.probe_longest,
                              longest=args.probe_longest)
                write_json(folder / f"{seed}.json", dict(sources=sources, spec=specs[seed], **runs))
                for label, run in runs.items():
                    window = run["longest_hold" if args.probe_longest else "final_hold"]
                    print(seed, label, run["outcome"], run["elapsed_s"], window, flush=True)


if __name__ == "__main__":
    main()
