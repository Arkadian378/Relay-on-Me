"""Evaluate v3 decision interfaces with scripted actions on matched eval cases."""
import argparse
from concurrent.futures import ProcessPoolExecutor
import csv
import json
import math
from pathlib import Path

from relay_on_me.inspection02.environments import build
from relay_on_me.inspection02.scout_rules import ADVANCE, CAPTURE, HOLD, RETURN
from relay_on_me.inspection02.state3 import SUPPORT
from relay_on_me.inspection02.warehouse import ARCHIVE
from relay_on_me.learning.evaluate import digest, write_json
from relay_on_me.learning.radio_sweep import scenarios
from relay_on_me.learning.report import aggregate, flatten, paired
from .radio_trace import RadioTrace

VARIANTS = {"reserved":"no-crossing", "crossing":None, "selective":"no-recovery",
            "unconditional":"no-gate", "recovery":None}
SENSOR_PAIR = {"recovery":None, "vision-recovery":None}


def scripted(obs, wait):
    """Use only the two local decisions. Keep advancing except during allowed waits."""
    scout = obs["Scout"]
    mask = scout.mask
    if mask[CAPTURE]:
        action = CAPTURE
    elif mask[HOLD] and wait and scout.observation[42] == -1:
        action = HOLD
    elif mask[ADVANCE]:
        action = ADVANCE
    else:
        action = HOLD if mask[HOLD] else RETURN
    return dict(Scout=action,Relay=SUPPORT if obs["Relay"].mask[SUPPORT] else HOLD)


def trial(task):
    index,spec,variant = task
    vision = variant == "vision-recovery"
    mode = "vision" if vision else "state"
    arm = "recovery" if vision else variant
    with RadioTrace(build(spec),mode,state_version=3,ablation=VARIANTS[arm]) as env:
        obs,_ = env.reset()
        actions = []
        reward = 0.
        drift = dict.fromkeys(env.sensors, 0.)
        while env.active:
            pair = scripted(obs,arm in ("selective","unconditional","recovery"))
            actions.append([pair["Scout"],pair["Relay"]])
            obs,_,_,_,info = env.step(pair)
            for role, sensor in env.sensors.items():
                error = math.dist(sensor.odometry.estimate[:2], env.poses[role][:2])
                drift[role] = max(drift[role], error)
            reward += info["team_reward"]
        return dict(case=index,spec=spec,method=variant,actions=actions,reward=reward,
                    mode=mode, max_position_error_m=drift,
                    events=env.events,elapsed_s=env.time,outcome=info["outcome"],acks=info["confirmed"],
                    distance_m=env.distance,coverage=info["coverage"],coordination=info["coordination"],
                    separation_m=min(math.dist(s["scout"],s["relay"]) for s in env.samples))


def report(cases,records,variants=VARIANTS):
    groups = {v:[None]*len(cases) for v in variants}
    for r in records:
        i,v = r["case"],r["method"]
        if not 0<=i<len(cases) or cases[i]!=r["spec"] or groups[v][i] is not None:
            raise ValueError("Duplicate or mismatched trial")
        groups[v][i] = dict(flatten(r), separation_m=r["separation_m"],
                             **{k:x for k,x in r["coordination"].items() if k != "waits"})
        if "vision-recovery" in variants:
            if r["mode"] != ("vision" if v == "vision-recovery" else "state"):
                raise ValueError("Wrong sensor mode")
            for role in ("Scout", "Relay"):
                groups[v][i][role+"_max_error_m"] = r["max_position_error_m"].get(role)
    if any(None in group for group in groups.values()):
        raise ValueError("Incomplete trial matrix")
    pairs = [paired(groups[a],groups[b]) for a,b in (
        ("crossing","reserved"),("selective","crossing"),("selective","unconditional"),
        ("recovery","selective"),("recovery","crossing"),
        ("vision-recovery","recovery")) if a in groups and b in groups]
    return dict(methods={k:aggregate(g) for k,g in groups.items()},pairs=pairs),groups


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("folder",type=Path)
    parser.add_argument("--workers",type=int,default=6)
    parser.add_argument("--repeats",type=int,default=3)
    parser.add_argument("--seed",type=int,default=7)
    pair = parser.add_mutually_exclusive_group()
    pair.add_argument("--recovery-pair",action="store_true")
    pair.add_argument("--sensor-pair",action="store_true",
                      help="Compare scripted recovery using State and Vision v3 sensors")
    args = parser.parse_args()
    if not 1<=args.workers<=20:
        parser.error("Use 1 to 20 workers")
    cases = scenarios(args.seed,args.repeats)
    args.folder.mkdir(parents=True)
    variants = {k:v for k,v in VARIANTS.items() if not args.recovery_pair or k in ("selective","recovery")}
    if args.sensor_pair:
        variants = SENSOR_PAIR
    write_json(args.folder/"config.json",dict(cases=cases,variants=variants,seed=args.seed,
               scene_sha256=digest(ARCHIVE),controller="scripted",state_version=3))
    tasks = [(i,s,v) for i,s in enumerate(cases) for v in variants]
    records = []
    with ProcessPoolExecutor(max_workers=args.workers) as pool, (
            args.folder/"trials.jsonl").open("x",encoding="utf-8") as file:
        for record in pool.map(trial,tasks):
            print(json.dumps(record,allow_nan=False),file=file,flush=True)
            records.append(record)
            if len(records)%20 == 0:
                print(len(records),"/",len(tasks),flush=True)
    summary,groups = report(cases,records,variants)
    write_json(args.folder/"summary.json",summary)
    with (args.folder/"missions.csv").open("x",encoding="utf-8",newline="") as file:
        writer = csv.DictWriter(file,fieldnames=list(next(iter(groups.values()))[0]))
        writer.writeheader()
        for group in groups.values():
            writer.writerows(group)


if __name__ == "__main__":
    main()
