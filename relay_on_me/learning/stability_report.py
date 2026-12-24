"""Audit fresh radio missions and compare training variants at two endpoints."""
import argparse
import csv
import json
from itertools import combinations

from relay_on_me import ROOT
from relay_on_me.dashboard.training import safe_name
from .ablation_sweep import STAGES, VARIANTS, validate_sources
from .cooperation import panel
from .cooperation_report import difference, stats
from .decision_audit import audit
from .evaluate import digest, write_json
from .report import paired
from .sweep_report import assemble


def matrix(cases, sources, records):
    validate_sources(sources)

    def extra(row):
        source = sources[row["method"]]
        variant = source["variant"]
        details = audit(row, 3)
        if variant != "full" and details["crossing"]:
            raise ValueError("Ablated controller planned a crossing")
        if variant == "no-support" and (details["support_opportunities"] or details["forced_support"]):
            raise ValueError("Support was available to the no-support controller")
        return dict(details, variant=variant, init_seed=source["init_seed"],
                    roles="+".join(source["roles"]), update=source["update"], steps=source["steps"])

    return assemble(cases, records, methods=sources, extra=extra)


def contrasts():
    for stage in STAGES:
        for left, right in combinations(VARIANTS, 2):
            yield (left, stage), (right, stage)
    for variant in VARIANTS:
        yield (variant, "selected"), (variant, "final")


def summarize(cells, labels, seeds):
    pairs = []
    for (a, x), (b, y) in contrasts():
        for seed in seeds:
            left, right = labels[a, seed, x], labels[b, seed, y]
            if left != right:
                pairs.append(difference(cells[left], cells[right]))
    return dict(methods={k: stats(rows) for k, rows in cells.items()}, pairs=pairs)


def pooled(cells, labels, seeds):
    """Pool only after pairing by initialization and case. A shared endpoint enters each stage once."""
    groups = {}
    for stage in STAGES:
        for variant in VARIANTS:
            groups[variant, stage] = [row for seed in seeds for row in cells[labels[variant, seed, stage]]]
    totals = [dict(variant=v, stage=s, **stats(rows)) for (v, s), rows in groups.items()]
    comparisons = []
    for left, right in contrasts():
        a, b = groups[left], groups[right]
        delta = paired(a, b)
        for row, other in zip(a, b, strict=True):
            if (row["init_seed"], row["case"]) != (other["init_seed"], other["case"]):
                raise ValueError("Unmatched cases in pooled comparison")
        changes = [dict(init_seed=r["init_seed"], case=r["case"], repeat=r["repeat"],
                        map_seed=r["map_seed"], radio_seed=r["radio_seed"],
                        gained=r["outcome"] == "success")
                   for r, t in zip(a, b) if (r["outcome"] == "success") != (t["outcome"] == "success")]
        delta.update(left="/".join(left), right="/".join(right), changed_cases=changes)
        comparisons.append(delta)
    return dict(totals=totals, pairs=comparisons)


def write_rows(path, rows):
    with path.open("w", newline="", encoding="utf-8") as file:
        writer = csv.DictWriter(file, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)


def report(name, root=ROOT/".dist"):
    folder = root/"sweeps"/safe_name(name)
    config = json.loads((folder/"config.json").read_bytes())
    sources, cases = config["sources"], config["cases"]
    labels, seeds = validate_sources(sources)
    if config["skip"] < 6 or cases != panel(config["seed"], config["repeats"], config["skip"]):
        raise ValueError("Unexpected radio panel")
    for src in sources.values():
        path = root/"training"/safe_name(src["run"])/"checkpoints"/safe_name(src["file"])
        if digest(path) != src["sha256"]:
            raise ValueError(f"Checkpoint changed after evaluation: {path.name}")

    def records():
        for variant in VARIANTS:
            with (folder/f"{variant}.jsonl").open(encoding="utf-8") as file:
                for row in map(json.loads, file):
                    if sources[row["method"]]["variant"] != variant:
                        raise ValueError("Wrong simulation variant")
                    yield row

    cells = matrix(cases, sources, records())
    result = dict(version=1, mode="state", seed=config["seed"], repeats=config["repeats"],
                  sources=sources, missions=len(cases)*len(cells), overall=summarize(cells, labels, seeds))
    for key in ("repeat", "family", "wall_db"):
        result["by_"+key] = {
            str(v): summarize({n: [r for r in rows if r[key] == v]
                               for n, rows in cells.items()}, labels, seeds)
            for v in sorted({r[key] for r in next(iter(cells.values()))})}
    comparisons = pooled(cells, labels, seeds)
    out = root/"evaluations"/name
    if out.exists() and not (out/"stability.json").is_file():
        raise FileExistsError(out)
    out.mkdir(parents=True, exist_ok=True)
    write_json(out/"stability.json", config)
    write_rows(out/"missions.csv", [row for rows in cells.values() for row in rows])
    write_json(out/"contrasts.json", comparisons)
    write_json(out/"summary.json", result)
    for r in comparisons["totals"]:
        print(f"{r['variant']:12} {r['stage']:8} {r['successes']}/{r['count']} | "
              f"{r['total_on_site']} on site | {r['arrived']}/{r['plans']} arrivals")
    return result


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("name")
    report(parser.parse_args().name)
