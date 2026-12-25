"""Replay recorded Vision actions to inspect delivery failures and matched controls."""
import argparse
import json
from pathlib import Path

from relay_on_me.inspection02.environments import build
from relay_on_me.inspection02.mission import DEADLINE
from relay_on_me.inspection02.state3 import SUPPORT
from relay_on_me.learning.cooperation_policies import bits
from relay_on_me.learning.evaluate import write_json
from relay_on_me.learning.stability_report import write_rows
from relay_on_me.learning.vision_sweep import SEEDS
from .radio_trace import RadioTrace


def blocked_panel(events):
    """The first unconfirmed transfer owns the queue, even after base reception."""
    return next((p for p in "ABC" if p in events and "confirmed" not in events[p]), None)


def select(cases, records):
    labels = {f"vision-{seed}" for seed in SEEDS}
    seen = set()
    targets = set()
    for r in records:
        i, name = r["case"], r["method"]
        if (not 0 <= i < len(cases) or cases[i] != r["spec"] or name not in labels
                or cases[i]["split"] != "eval" or (i, name) in seen):
            raise ValueError("Unexpected or duplicate radio case")
        seen.add((i, name))
        if r["outcome"] == "timeout" and len(r["events"]) == 3:
            targets.add(i)
    if len(seen) != len(labels)*len(cases):
        raise ValueError("Missing matched controls")
    return [r for r in records if r["case"] in targets]


def replay(r, *, version=3):
    spec = r["spec"]
    with RadioTrace(build(spec), "vision", state_version=version) as env:
        obs, _ = env.reset(seed=spec["radio"]["seed"])
        for pair, masks in zip(r["actions"], r["masks"], strict=True):
            if [bits(obs[role].mask) for role in ("Scout", "Relay")] != masks:
                raise ValueError("Replayed action masks diverged")
            obs, _, _, _, info = env.step(dict(Scout=pair[0], Relay=pair[1]))
        if (env.active or env.events != r["events"] or env.time != r["elapsed_s"]
                or info["coordination"] != r["coordination"] or info["outcome"] != r["outcome"]
                or env.distance != r["distance_m"]):
            raise ValueError("Recorded trajectory could not be reproduced")
        head = blocked_panel(env.events)
        panels = env.panel_report()
        for p, data in panels.items():
            tr = env.transfers[p]
            data.update(received_chunks=len(tr.base), attempts=tr.attempts,
                        left_s=round(DEADLINE-data["capture"], 1))
            if tr.drops != data["sr_drops"] + data["rb_drops"]:
                raise ValueError("Inconsistent radio retry accounting")
        return dict(case=r["case"], method=r["method"], map_seed=spec["seed"],
                    radio_seed=spec["radio"]["seed"], outcome=r["outcome"], head=head,
                    support=sum(pair[1] == SUPPORT for pair in r["actions"]),
                    coordination=info["coordination"], panels=panels)


def panel_rows(results):
    for r in results:
        for panel, p in r["panels"].items():
            yield dict(case=r["case"], method=r["method"], map_seed=r["map_seed"],
                       radio_seed=r["radio_seed"], outcome=r["outcome"], head=r["head"],
                       panel=panel, arrived_s=r["coordination"]["arrived_s"],
                       received=p.get("received"), confirmed=p.get("confirmed"),
                       **{k: p[k] for k in ("capture", "left_s", "chunks", "received_chunks",
                                             "acked_chunks", "queue_s", "service_s", "min_service_s",
                                             "sr_dbm", "rb_dbm", "sr_sent", "sr_drops",
                                             "rb_sent", "rb_drops", "sr_weak", "rb_weak")})


def source(cfg, arm):
    """Select the recorded actions and reconstruct the matching decision mask."""
    if arm is None and "arms" not in cfg:
        return "missions.jsonl", 3
    if arm not in ("vision3", "vision4", "corrected"):
        raise ValueError("Select a Vision arm for a four-way replay")
    version = 4 if arm == "vision4" else 3
    expected = dict(group=f"vision{version}", override=arm == "corrected")
    if cfg.get("arms", {}).get(arm) != expected:
        raise ValueError("Unexpected Vision arm configuration")
    return f"{arm}.jsonl", version


def run(folder, out, arm=None):
    cfg = json.loads((folder/"config.json").read_bytes())
    filename, version = source(cfg, arm)
    with (folder/filename).open(encoding="utf-8") as file:
        chosen = select(cfg["cases"], list(map(json.loads, file)))
    if not chosen:
        raise ValueError("No complete-capture timeouts")
    out.mkdir(parents=True, exist_ok=False)
    results = []
    for mission in chosen:
        row = replay(mission, version=version)
        results.append(row)
        print(row["map_seed"], row["method"], row["outcome"], row["head"], flush=True)
    write_json(out/"traces.json", results)
    write_rows(out/"panels.csv", list(panel_rows(results)))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("folder", type=Path)
    parser.add_argument("out", type=Path)
    parser.add_argument("--arm", choices=("vision3", "vision4", "corrected"))
    run(**vars(parser.parse_args()))
