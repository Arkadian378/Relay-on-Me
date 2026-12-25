"""Replay the last radio block without optional Scout holds between inspections."""
import argparse
import json
from pathlib import Path

from relay_on_me.inspection02.scout_rules import ADVANCE, CAPTURE, HOLD
from .cooperation import record
from .evaluate import write_json
from .stability_report import write_rows
from .sweep_report import assemble
from .vision_report import contrast, describe, details, verify
from .vision_sweep import MissionTrace, SEEDS, episodes, load_selected


def progress(view, action):
    """Only override a hold if no ACK is pending and there is a unique legal way forward."""
    if action != HOLD or any(view.observation[34:37] != view.observation[37:40]):
        return action
    legal = [a for a in (ADVANCE, CAPTURE) if view.mask[a]]
    return legal[0] if len(legal) == 1 else action


class NoIdle(MissionTrace):
    def act(self, observations, *, deterministic):
        if not deterministic:
            raise ValueError("Evaluation only")
        # The evaluation loop ignores sampled log probabilities. Keep both original masks.
        actions, logs = super().act(observations, deterministic=True)
        for i, pair in actions.items():
            pair["Scout"] = progress(observations[i]["Scout"], pair["Scout"])
        return actions, logs


def check_prefix(base, trial, first):
    """Only the first intervention can be checked against the unmodified trajectory."""
    if first is None:
        if any(base[k] != trial[k] for k in ("actions", "masks", "events", "outcome")):
            raise ValueError("Unexplained divergence without intervention")
        return
    if (len(trial["actions"]) <= first or base["actions"][:first] != trial["actions"][:first]
            or base["masks"][:first+1] != trial["masks"][:first+1]):
        raise ValueError("Divergence before intervention")
    scout, relay = trial["actions"][first]
    if scout not in (ADVANCE, CAPTURE) or relay != base["actions"][first][1]:
        raise ValueError("Wrong first intervention")


def summarize(cases, originals, trials):
    labels = [f"vision-{seed}" for seed in SEEDS]
    original = assemble(cases, originals, methods=labels, extra=details)
    trial = assemble(cases, trials, methods=labels, extra=details)
    raw = {(r["method"], r["case"]): r for r in originals}
    for row in trials:
        name, i = row["method"], row["case"]
        first = original[name][i]["first_idle_s"]
        check_prefix(raw[name, i], row, first)
        if trial[name][i]["idle_choices"]:
            raise ValueError("Optional idle action remained")

    def comparison(names):
        base = [r for n in names for r in original[n]]
        changed = [r for n in names for r in trial[n]]
        return dict(original=describe(base), intervention=describe(changed),
                    affected=sum(r["first_idle_s"] is not None for r in base),
                    delta=dict(contrast(changed, base), left="no-idle", right="vision"))

    result = dict(overall=comparison(labels), by_seed={n: comparison([n]) for n in labels})
    return result, [r for n in labels for r in trial[n]]


def run(folder):
    import torch
    from .trainer import schedule

    torch.set_num_threads(1)
    cfg = verify(folder)
    if cfg["repeats"] < 2:
        raise ValueError("Reserve the last block for the intervention")
    cases = cfg["cases"][-20:]
    offset = len(cfg["cases"])-len(cases)
    workers = cfg["workers"]
    expected = schedule("eval", 7, 0, 20)
    models = {}
    for seed in SEEDS:
        name = f"vision-{seed}"
        model, source = load_selected("vision", seed, expected)
        if source["sha256"] != cfg["sources"][name]["sha256"]:
            raise ValueError("Weights changed")
        models[name] = model.to(cfg["sources"][name]["device"])
    with (folder/"vision.jsonl").open(encoding="utf-8") as file:
        originals = [dict(r, case=r["case"]-offset) for r in map(json.loads, file) if r["case"] >= offset]
    out = folder/"no-idle"
    out.mkdir(exist_ok=False)
    write_json(out/"config.json", dict(cases=cases, offset=offset, workers=workers, sources=cfg["sources"]))
    path = out/"missions.jsonl"
    record(path, episodes("vision", models, cases, workers, NoIdle), len(models)*len(cases))
    with path.open(encoding="utf-8") as file:
        summary, rows = summarize(cases, originals, list(map(json.loads, file)))
    write_rows(out/"missions.csv", rows)
    write_json(out/"summary.json", summary)
    for key in ("original", "intervention"):
        row = summary["overall"][key]
        print(key, row["successes"], row["count"], row["timeout_stages"])


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("folder", type=Path)
    run(parser.parse_args().folder)
