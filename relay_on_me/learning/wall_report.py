"""Compare attenuation within each geometry, radio stream and initialization."""
import argparse
from itertools import combinations
import json

from relay_on_me import ROOT
from relay_on_me.dashboard.training import safe_name
from relay_on_me.inspection02.mission import DEADLINE
from .ablation_sweep import VARIANTS
from .cooperation import panel
from .cooperation_report import difference, stats
from .decision_audit import audit
from .evaluate import digest, write_json
from .report import paired
from .stability_report import write_rows
from .sweep_report import assemble
from .wall_sweep import LOSSES, geometry_check, paired_cases


def identities(sources):
    labels = {}
    for label, src in sources.items():
        arm, seed = src["variant"], src["init_seed"]
        if (arm not in VARIANTS or label != f"{arm}-{seed}-selected"
                or "selected" not in src["roles"] or src["state_version"] != 3):
            raise ValueError("Invalid selected policy")
        labels[arm, seed] = label
    seeds = sorted({seed for _, seed in labels})
    if not seeds or len(labels) != len(VARIANTS)*len(seeds):
        raise ValueError("Missing selected policy")
    return labels, seeds


def matrix(cases, sources, records):
    identities(sources)
    half = len(cases)//2
    if cases != paired_cases(cases[:half]):
        raise ValueError("Mismatched attenuation pairs")

    def extra(row):
        src = sources[row["method"]]
        details = audit(row, 3)
        if src["variant"] != "full" and details["crossing"]:
            raise ValueError("Unexpected crossing plan")
        if src["variant"] == "no-support" and (details["support_opportunities"] or details["forced_support"]):
            raise ValueError("Unexpected support option")
        return dict(details, variant=src["variant"], init_seed=src["init_seed"], update=src["update"])

    cells = assemble(cases, records, methods=sources, extra=extra)
    for rows in cells.values():
        for r in rows:
            r["pair"] = r["case"] % half
            r["repeat"] = 1 + r["pair"]//20
            for event in ("capture", "confirmed"):
                time = r["C_"+event]
                r[f"C_{event}_margin_s"] = None if time is None else round(DEADLINE-time, 1)
    return cells


def wall_delta(low, high):
    keys = ("map_seed", "radio_seed", "init_seed", "pair", "variant")
    for a, b in zip(low, high, strict=True):
        if (any(a[k] != b[k] for k in keys) or (a["wall_db"], b["wall_db"]) != LOSSES):
            raise ValueError("Misaligned attenuation comparison")
    result = paired(high, low)
    result.update(left="38 dB", right="12 dB")
    return result


def by_loss(cells, labels, seeds):
    groups = {(v, db): [row for seed in seeds for row in cells[labels[v, seed]] if row["wall_db"] == db]
              for v in VARIANTS for db in LOSSES}
    result = dict(variants={}, comparisons=[])
    layouts = []
    for v in VARIANTS:
        low, high = (groups[v, db] for db in LOSSES)
        result["variants"][v] = dict(low=stats(low), high=stats(high), effect=wall_delta(low, high))
        for seed in sorted({r["map_seed"] for r in low}):
            a, b = ([r for r in g if r["map_seed"] == seed] for g in (low, high))
            delta = wall_delta(a, b)

            def minimum(rows, key):
                return min((r[key] for r in rows if r[key] is not None), default=None)

            layouts.append(dict(variant=v, map_seed=seed, family=a[0]["family"], count=len(a),
                                low_success=delta["both_success"]+len(delta["lost"]),
                                high_success=delta["both_success"]+len(delta["gained"]),
                                gained=len(delta["gained"]), lost=len(delta["lost"]),
                                low_plans=sum(r["crossing"] for r in a),
                                high_plans=sum(r["crossing"] for r in b),
                                **{f"{label}_min_C_{event}_margin_s": minimum(rows, f"C_{event}_margin_s")
                                   for label, rows in (("low", a), ("high", b))
                                   for event in ("capture", "confirmed")},
                                low_on_site=sum(r["on_site"] for r in a),
                                high_on_site=sum(r["on_site"] for r in b)))
    for left, right in combinations(VARIANTS, 2):
        for db in LOSSES:
            result["comparisons"].append(dict(paired(groups[left, db], groups[right, db]),
                                              left=left, right=right, wall_db=db))
    return result, layouts


def report(name, root=ROOT/".dist"):
    folder = root/"sweeps"/safe_name(name)
    cfg = json.loads((folder/"config.json").read_bytes())
    sources, cases = cfg["sources"], cfg["cases"]
    labels, seeds = identities(sources)
    if (cfg["skip"] < 9 or cases != paired_cases(panel(cfg["seed"], cfg["repeats"], cfg["skip"]))
            or geometry_check(cases) != cfg["geometry"]):
        raise ValueError("Geometry or radio conditions changed")
    for source in sources.values():
        checkpoint = root/"training"/safe_name(source["run"])/"checkpoints"/safe_name(source["file"])
        if digest(checkpoint) != source["sha256"]:
            raise ValueError("Checkpoint changed")

    def records():
        for variant in VARIANTS:
            with (folder/f"{variant}.jsonl").open(encoding="utf-8") as file:
                for row in map(json.loads, file):
                    if sources[row["method"]]["variant"] != variant:
                        raise ValueError("Wrong simulation variant")
                    yield row

    def summarize(group):
        pairs = [difference(group[labels[a, s]], group[labels[b, s]])
                 for s in seeds for a, b in combinations(VARIANTS, 2)]
        return dict(methods={k: stats(rows) for k, rows in group.items()}, pairs=pairs)

    cells = matrix(cases, sources, records())
    contrasts, layouts = by_loss(cells, labels, seeds)
    result = dict(version=1, mode="state", seed=cfg["seed"], repeats=cfg["repeats"],
                  wall_losses=list(LOSSES), sources=sources, missions=len(cases)*len(cells),
                  overall=summarize(cells))
    for key in ("repeat", "family", "wall_db"):
        result["by_"+key] = {
            str(v): summarize({n: [r for r in rows if r[key] == v]
                               for n, rows in cells.items()})
            for v in sorted({r[key] for r in next(iter(cells.values()))})}
    out = root/"evaluations"/name
    if out.exists() and not (out/"wall.json").is_file():
        raise FileExistsError(out)
    out.mkdir(parents=True, exist_ok=True)
    write_json(out/"wall.json", cfg)
    write_rows(out/"missions.csv", [row for rows in cells.values() for row in rows])
    write_rows(out/"layouts.csv", layouts)
    write_json(out/"contrasts.json", contrasts)
    write_json(out/"summary.json", result)
    for v, r in contrasts["variants"].items():
        print(v, "12 dB", r["low"]["successes"], "38 dB", r["high"]["successes"])
    return result


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("name")
    report(parser.parse_args().name)
