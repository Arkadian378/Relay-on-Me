"""Audit wait probes and export per-panel radio, navigation and queue measurements."""
import argparse
from collections import Counter
import csv
import gzip
import json
import math
from pathlib import Path
from statistics import mean

from relay_on_me.inspection02.environments import build
from relay_on_me.inspection02.policy import PANELS
from relay_on_me.learning.evaluate import write_json
from relay_on_me.local_motion import HZ
from relay_on_me.radio import Transfer
from .radio_sites import compare
from .radio_wait import VARIANTS


def isolated_ack(run, panel, spec, channel):
    """Serve this file alone from capture with identical link samples and random draws."""
    row = run["panels"][panel]
    tr = Transfer(b"x" * (1150 * row["chunks"]), True, spec["radio"]["seed"]+1000+PANELS.index(panel))
    for sample in run["samples"][round(row["capture"]*HZ)+1:]:
        links = {}
        for edge in ("sr","rb"):
            z = (channel.midpoint_dbm-sample[edge])/channel.slope_db
            links[edge] = dict(p=(1-spec["radio"]["loss"])/(1+math.exp(min(z,700))))
        if tr.advance(links) == "confirmed":
            return sample["t"]
    return None


def audit(folder, config):
    original = json.loads((folder/"config.json").read_bytes())
    source = json.loads((folder/"candidate.json").read_bytes())
    checkpoint = config["sources"][source["file"].removesuffix(".pt")]
    if (source["sha256"] != checkpoint["sha256"] or original["cases"] != config["cases"]
            or original["scene_sha256"] != config["scene_sha256"]):
        raise ValueError("Mismatched sweep inputs")
    with (folder/"candidate.jsonl").open(encoding="utf-8") as file:
        records = [row for row in map(json.loads,file) if row["method"]=="candidate"]
    lookup = {row["case"]:row for row in records}
    if len(lookup) != len(records) or set(lookup) != set(range(len(config["cases"]))):
        raise ValueError("Incomplete or duplicated reference")
    return lookup


def verify(run, original, spec):
    events = original["events"]
    if (original["spec"] != spec or run["outcome"] != original["outcome"]
            or run["elapsed_s"] != original["elapsed_s"]
            or [t["actions"] for t in run["trace"]] != original["actions"]
            or set(events) != set(run["panels"])
            or any(not e.items() <= run["panels"][p].items() for p,e in events.items())
            or any(run["panels"][p].get("confirmed") != e.get("confirmed") for p,e in events.items())):
        raise ValueError("Unmodified policy did not reproduce the archived episode")


def measure(run, panel, spec, layout, sites):
    row = run["panels"][panel]
    ack = isolated_ack(run,panel,spec,layout.channel)
    if row["queue_s"] == 0 and ack != row.get("confirmed"):
        raise ValueError("Unqueued radio replay diverged")
    idx = PANELS.index(panel)
    start = run["panels"][PANELS[idx-1]]["capture"] if idx else 0
    target = sites["reserved"]["xy"]
    leg = run["samples"][round(start*HZ):round(row["capture"]*HZ)+1]
    arrival = next((s["t"] for s in leg if math.dist(s["relay"],target) <= .10), None)
    threshold = layout.channel.midpoint_dbm
    nominal = min(row["nominal_sr_dbm"],row["nominal_rb_dbm"])
    return dict(**row, isolated_ack_s=ack, nominal_viable=nominal >= threshold,
                sampled_viable=min(row["sr_dbm"],row["rb_dbm"]) >= threshold,
                best_reserved_xy=target, distance_to_best_m=round(math.dist(row["relay_xy"],target),3),
                best_arrival_from_leg_start_s=round(arrival-start,1) if arrival is not None else None,
                **{f"{k}_best_dbm":v["bottleneck_dbm"] for k,v in sites.items()},
                **{f"{k}_viable_sites":v["viable"] for k,v in sites.items()})


def summary(rows):
    result = {}
    for variant in VARIANTS:
        runs = [r[variant] for r in rows]
        pairs = [(r["policy"],r[variant]) for r in rows]
        shared = [b["elapsed_s"]-a["elapsed_s"] for a,b in pairs
                  if a["outcome"] == b["outcome"] == "success"]
        counts = {}
        for p in PANELS:
            panels = [r["panels"][p] for r in runs if p in r["panels"]]
            lat = [e["latency_s"] for e in panels if "confirmed" in e]
            counts[p] = dict(captures=len(panels), confirmed=len(lat),
                             latency_s=mean(lat) if lat else None,
                             on_site=sum(bool(e.get("ack_at_panel")) for e in panels),
                             queued=sum(e["queue_s"]>0 for e in panels))
        result[variant] = dict(outcomes=dict(Counter(r["outcome"] for r in runs)), panels=counts,
            gained=sum(a["outcome"]!="success" and b["outcome"]=="success" for a,b in pairs),
            lost=sum(a["outcome"]=="success" and b["outcome"]!="success" for a,b in pairs),
            common=len(shared), delta_time_s=mean(shared) if shared else None)
    return result


def report(folder, sweep=None):
    config = json.loads((folder/"config.json").read_bytes())
    original = audit(sweep,config) if sweep else None
    layouts, sites, rows, panels = {}, {}, [], []
    for i,spec in enumerate(config["cases"]):
        seed = spec["seed"]
        if spec["split"] != "eval":
            raise ValueError("Only eval maps are supported")
        if seed not in layouts:
            layouts[seed] = build(spec)
            sites[seed] = compare(layouts[seed])
        layout = layouts[seed]
        if layout.channel.wall_db != spec["radio"]["wall_db"]:
            raise ValueError("Wall loss changed between repeats")
        with gzip.open(folder/f"{i:03d}.json.gz") as file:
            runs = json.load(file)
        if original:
            verify(runs["policy"],original[i],spec)
        record = {}
        for v in VARIANTS:
            run = runs[v]
            record[v] = {k:run[k] for k in ("outcome","elapsed_s","panels","changes")}
            for p in run["panels"]:
                panels.append(dict(case=i, map_seed=seed, radio_seed=spec["radio"]["seed"],
                                   variant=v, panel=p, outcome=run["outcome"], elapsed_s=run["elapsed_s"],
                                   **measure(run,p,spec,layout,sites[seed][p])))
        rows.append(record)
    with (folder/"panels.csv").open("w",encoding="utf-8",newline="") as file:
        writer = csv.DictWriter(file,fieldnames=list(dict.fromkeys(k for row in panels for k in row)))
        writer.writeheader()
        writer.writerows(panels)
    write_json(folder/"sites.json", sites)
    write_json(folder/"summary.json", dict(verified=len(original or {}), results=summary(rows)))
    print(folder/"summary.json")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("folder", type=Path)
    parser.add_argument("--sweep", type=Path, help="Verify controls against the original candidate sweep")
    args = parser.parse_args()
    report(args.folder,args.sweep)
