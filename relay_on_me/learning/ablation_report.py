"""Audit one-factor State v3 training comparisons on common scenarios and initial weights."""
import argparse
import json
import math
from pathlib import Path

from .evaluate import write_json
from .report import aggregate, flatten, paired


def incentive(events, arm):
    confirmed = [e for e in events.values() if "confirmed" in e]
    if arm == "no-bonus":
        return 20*sum(e["ack_at_panel"] for e in confirmed)
    if arm == "no-speed":
        return sum(max(0.,6.-.25*e["latency_s"]) for e in confirmed)
    raise ValueError("Expected a reward-only arm")


def audit_first(full, arm, variant):
    if not full or len(full) != len(variant):
        raise ValueError("Mismatched first rollout sizes")
    for a,b in zip(full,variant):
        if a["spec"] != b["spec"] or a["spec"]["split"] != "train":
            raise ValueError("Mismatched training scenarios")
        if arm in ("no-speed","no-bonus"):
            if any(a[k]!=b[k] for k in ("events","steps","outcome","distance_m","coordination")):
                raise ValueError("First rollout diverged before optimization")
            if not math.isclose(a["reward"]-b["reward"],incentive(a["events"],arm),abs_tol=1e-6):
                raise ValueError("First reward delta does not match ACK history")
    return dict(episodes=len(full),steps=sum(r["steps"] for r in variant),
                acknowledgments=sum(r["acks"] for r in variant),
                team_reward_difference=sum(a["reward"]-b["reward"] for a,b in zip(full,variant)))


def step_endpoint(folder, config):
    """Find the first complete rollout batch reaching the requested training budget."""
    target = config["target_steps"]
    workers = config["config"]["workers"]
    previous = 0
    with (folder/"metrics.jsonl").open(encoding="utf-8") as file:
        for update, row in enumerate(map(json.loads, file), 1):
            if (previous >= target or row["step"] <= previous
                    or row["episodes"] != workers * update):
                raise ValueError("Invalid training history at step target")
            previous = row["step"]
    if previous < target or previous == 0:
        raise ValueError("Training has not reached the step target")
    name = f"update-{update:06d}.pt"
    if row.get("checkpoint") != name or not (folder/"checkpoints"/name).is_file():
        raise ValueError("Missing checkpoint at step target")
    return dict(checkpoint=name, steps=previous, episodes=row["episodes"])


def read(folder):
    config = json.loads((folder/"config.json").read_bytes())
    cfg = config["config"]
    arm = cfg.pop("ablation") or "full"
    if cfg["mode"]!="state" or cfg["state_version"]!=3 or config["resume"] is not None:
        raise ValueError("Expected a fresh State v3 run")
    endpoint = step_endpoint(folder, config) if config["updates"] is None else None
    with (folder/"episodes.jsonl").open(encoding="utf-8") as file:
        first = json.loads(next(file))
    if first["update"] != 1:
        raise ValueError("Missing first rollout")
    with (folder/"validation.jsonl").open(encoding="utf-8") as file:
        records = [json.loads(line) for line in file]
    final = endpoint["checkpoint"] if endpoint else f"update-{config['updates']:06d}.pt"
    if not records or records[-1]["checkpoint"] != final:
        raise ValueError("Missing final validation")
    validations = {}
    for entry in records:
        name = entry["checkpoint"]
        if name in validations or len(entry["episodes"])!=config["eval_episodes"]:
            raise ValueError("Invalid validation record")
        validations[name] = entry["episodes"]
    if endpoint:
        # Equal update indices can represent different amounts of training.
        validations = {"target_steps": validations[final]}
    return config,arm,first["train"],validations,endpoint


def compare(full, alternatives):
    from .trainer import schedule
    config,arm,first,validation,endpoint = read(full)
    if arm!="full":
        raise ValueError("Use the full model as the reference")
    cases = schedule("eval",config["config"]["seed"],0,config["eval_episodes"])
    result = dict(config=config,arms={})

    def metrics(episodes):
        if [r["spec"] for r in episodes]!=cases:
            raise ValueError("Mismatched validation scenarios")
        return [flatten(dict(row,case=i,method="validation"),validation=True)
                for i,row in enumerate(episodes)]

    for folder in alternatives:
        other,label,train,logs,other_endpoint = read(folder)
        if other!=config or label=="full" or label in result["arms"] or logs.keys()!=validation.keys():
            raise ValueError("Expected unique ablations with the same run settings")
        audit = audit_first(first,label,train)
        comparisons = {}
        for name,episodes in logs.items():
            a,b = metrics(validation[name]),metrics(episodes)
            comparisons[name] = dict(full=aggregate(a),alternative=aggregate(b),delta=paired(a,b))
            if endpoint:
                comparisons[name]["endpoints"] = dict(full=endpoint, alternative=other_endpoint)
        result["arms"][label] = dict(run=folder.name,first_rollout=audit,validation=comparisons)
    return result


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("full",type=Path)
    parser.add_argument("alternatives",type=Path,nargs="+")
    args = parser.parse_args()
    output = args.full/"ablations.json"
    write_json(output,compare(args.full,args.alternatives))
    print(output)
