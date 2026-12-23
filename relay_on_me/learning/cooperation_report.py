"""Compare matched State policies, interventions and references without pooling seeds."""
import argparse
import csv
import json
from statistics import mean

from relay_on_me import ROOT
from relay_on_me.dashboard.training import safe_name
from .cooperation import REFERENCES, panel
from .cooperation_policies import ARMS
from .decision_audit import audit, first_intervention, TIMES
from .evaluate import write_json
from .report import aggregate, paired
from .sweep_report import assemble, METRICS


def matrix(cases, sources, records):
    versions = {}
    for label, src in sources.items():
        version = src["state_version"]
        if label != f"v{version}-{src['init_seed']}" or version not in (1, 2, 3):
            raise ValueError("Invalid policy identity")
        for arm in ARMS if version == 3 else ("",):
            versions[label+arm] = version
    if set(versions.values()) != {1, 2, 3}:
        raise ValueError("Missing State generation")

    def extra(row):
        if row["method"] in versions:
            return audit(row, versions[row["method"]])
        if row["method"] == "recovery":
            c = row["coordination"]
            return {k: c[k] for k in ("crossing", *TIMES)}
        return {}

    records = list(records)
    cells = assemble(cases, records, methods=(*versions, *REFERENCES), extra=extra)
    raw = {(r["method"], r["case"]): r for r in records}
    for name in versions:
        if name.endswith(("-parked", "-restricted")):
            mobile = name.rsplit("-", 1)[0]
            for i, row in enumerate(cells[name]):
                row["intervention_s"] = first_intervention(raw[mobile, i], raw[name, i])
    return cells


def stats(rows):
    result = aggregate(rows)
    result.pop("reward")
    result.update({k: mean(r[k] for r in rows) for k in METRICS})
    for key in ("support_opportunities", "optional_support", "forced_support",
                "scout_choices", "scout_optional_holds"):
        if key in rows[0]:
            result[key] = sum(r[key] for r in rows)
    if "optional_support" in result:
        result["missions_with_choice"] = sum(r["optional_support"] > 0 for r in rows)
    if "intervention_s" in rows[0]:
        result["changed_trajectories"] = sum(r["intervention_s"] is not None for r in rows)
    if "crossing" in rows[0]:
        result["plans"] = sum(r["crossing"] for r in rows)
        for key in TIMES:
            result[key.removesuffix("_s")] = sum(r[key] is not None for r in rows)
    return result


def difference(left, right):
    delta = paired(left, right)
    delta["changed_cases"] = [
        dict(case=a["case"], repeat=a["repeat"], map_seed=a["map_seed"],
             radio_seed=a["radio_seed"], gained=a["outcome"] == "success")
        for a, b in zip(left, right) if (a["outcome"] == "success") != (b["outcome"] == "success")]
    return delta


def summarize(cells, sources):
    previous = [k for k, s in sources.items() if s["state_version"] < 3]
    pairs = []
    for name, src in sources.items():
        if src["state_version"] == 3:
            for other in (name+"-parked", name+"-restricted", *previous, *REFERENCES):
                pairs.append(difference(cells[name], cells[other]))
    return dict(methods={k: stats(v) for k, v in cells.items()}, pairs=pairs)


def layout_effects(cells, sources):
    """Keep radio repeats paired within one geometry and one initialization."""
    for name, src in sources.items():
        if src["state_version"] != 3:
            continue
        indices = {}
        for i, row in enumerate(cells[name]):
            indices.setdefault(row["map_seed"], []).append(i)
        for seed, slots in indices.items():
            mobile = [cells[name][i] for i in slots]
            head = mobile[0]
            if len({r["crossing"] for r in mobile}) != 1:
                raise ValueError("Handoff eligibility changed across radio repeats")
            for other in (name+"-parked", name+"-restricted", "recovery", "return"):
                control = [cells[other][i] for i in slots]
                delta = paired(mobile, control)
                yield dict(map_seed=seed, family=head["family"], shape=head["shape"],
                           wall_db=head["wall_db"], crossing=head["crossing"], policy=name,
                           control=other, repeats=len(slots),
                           mobile_success=delta["both_success"]+len(delta["gained"]),
                           control_success=delta["both_success"]+len(delta["lost"]),
                           gained=len(delta["gained"]), lost=len(delta["lost"]),
                           both_success=delta["both_success"], both_failed=delta["both_failed"],
                           mean_time_delta_s=delta["time_s"], shared_acks=delta["shared_acks"],
                           mean_latency_delta_s=delta["latency_s"],
                           on_site_delta=sum(a["on_site"]-b["on_site"] for a,b in zip(mobile,control)),
                           mobile_arrivals=sum(r["arrived_s"] is not None for r in mobile))


def report(name, root=ROOT/".dist"):
    folder = root/"sweeps"/safe_name(name)
    config = json.loads((folder/"config.json").read_bytes())
    policies = json.loads((folder/"policies.json").read_bytes())
    cases, sources = config["cases"], policies["sources"]
    if (cases != panel(config["seed"], config["repeats"], config["skip"])
            or config["references"] != list(REFERENCES) or policies["arms"] != list(ARMS)):
        raise ValueError("Unexpected scenarios or controls")

    def records():
        for phase in ("references", "v1", "v2", "v3"):
            with (folder/f"{phase}.jsonl").open(encoding="utf-8") as file:
                for row in map(json.loads, file):
                    if not (row["method"] in REFERENCES if phase == "references"
                            else row["method"].startswith(phase+"-")):
                        raise ValueError("Unexpected method in phase")
                    yield row

    cells = matrix(cases, sources, records())
    layouts = list(layout_effects(cells, sources))
    result = dict(version=1, mode="state", seed=config["seed"], repeats=config["repeats"],
                  sources=sources, missions=len(cases)*len(cells), overall=summarize(cells, sources))
    for key in ("repeat", "family", "wall_db"):
        result["by_"+key] = {
            str(v): summarize({n: [r for r in rows if r[key] == v]
                               for n, rows in cells.items()}, sources)
            for v in sorted({r[key] for r in cells["return"]})}
    out = root/"evaluations"/name
    if out.exists() and not (out/"cooperation.json").is_file():
        raise FileExistsError(out)
    out.mkdir(parents=True, exist_ok=True)
    write_json(out/"cooperation.json", dict(config, **policies))
    with (out/"missions.csv").open("w", newline="", encoding="utf-8") as file:
        fields = dict.fromkeys(k for rows in cells.values() for k in rows[0])
        writer = csv.DictWriter(file, fieldnames=list(fields))
        writer.writeheader()
        for rows in cells.values():
            writer.writerows(rows)
    with (out/"layouts.csv").open("w", newline="", encoding="utf-8") as file:
        writer = csv.DictWriter(file, fieldnames=list(layouts[0]))
        writer.writeheader()
        writer.writerows(layouts)
    write_json(out/"summary.json", result)
    for label, row in result["overall"]["methods"].items():
        print(f"{label:20} {row['successes']}/{row['count']} | {row['total_on_site']} on site")
    return result


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("name")
    report(parser.parse_args().name)
