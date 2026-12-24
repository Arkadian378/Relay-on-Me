"""Local MAPPO log contract and read-only comparison with recorded benchmarks."""
import hashlib
import json
import math
import re
from collections import defaultdict, deque
from pathlib import Path
from statistics import mean

from relay_on_me.dashboard.maps import key, metrics

NAME = re.compile(r"[A-Za-z0-9][A-Za-z0-9_.-]{0,95}")
JOB = re.compile(r"\d{8}T\d+Z")
FIELDS = ("step", "episodes", "reward", "success_rate", "scout_loss", "relay_loss", "critic_loss")


def safe_name(name):
    if not isinstance(name, str) or not NAME.fullmatch(name):
        raise ValueError("Invalid training identifier")
    return name


def measured(value):
    if type(value) not in (int, float) or not math.isfinite(value):
        raise ValueError("Expected a finite metric")
    return value


def point(row):
    values = {k:measured(row[k]) for k in FIELDS}
    if any(type(values[k]) is not int or values[k]<0 for k in ("episodes","step")):
        raise ValueError("Steps and episodes must be non-negative integers")
    if not 0 <= values["success_rate"] <= 1:
        raise ValueError("Use a success fraction between 0 and 1")
    if row.get("checkpoint") is not None:
        values["checkpoint"] = safe_name(row["checkpoint"])
    return values


def result(row):
    data = {k:measured(row[k]) for k in ("coverage","on_site","elapsed_s","acks")}
    if not (0 <= data["coverage"] <= 1 and 0 <= data["on_site"] <= data["acks"] <= 3
            and 0 <= data["elapsed_s"] <= 180 and type(row["depart"]) is bool
            and row["outcome"] in ("success","timeout","collision")
            and (row["outcome"] != "success" or data["acks"] == 3)):
        raise ValueError("Invalid mission metrics")
    return dict(data, outcome=row["outcome"], depart=row["depart"],
                config=safe_name(row["config"]))


class TrainingLog:
    """Append one completed update or evaluation at a time from the trainer."""
    def __init__(self, root, name):
        self.folder = Path(root)/safe_name(name)
        self.checkpoints = self.folder/"checkpoints"
        self.checkpoints.mkdir(parents=True, exist_ok=True)

    def _append(self, file, row):
        with (self.folder/file).open("a", encoding="utf-8") as out:
            out.write(json.dumps(row, allow_nan=False)+"\n")

    def update(self, **values):
        sample = point(values)
        if "checkpoint" in sample and not (self.checkpoints/sample["checkpoint"]).is_file():
            raise ValueError("Write the checkpoint before logging it")
        self._append("metrics.jsonl", sample)

    def evaluate(self, checkpoint, summary):
        if summary["deadline_s"] != 180:
            raise ValueError("Expected the 180 s inspection task")
        checkpoint = safe_name(checkpoint)
        if not (self.checkpoints/checkpoint).is_file():
            raise ValueError("Unknown checkpoint")
        data = result(dict(metrics(summary), depart=summary["depart_immediately"],
                           config=key(summary["environment"]["spec"])))
        self._append("evaluations.jsonl", dict(data, checkpoint=checkpoint))


def regular(path):
    return path.is_file() and path.resolve() == path


def rows(path):
    if not regular(path):
        return
    with path.open("rb") as stream:
        for line in stream:
            try:
                value = json.loads(line)
                if isinstance(value, dict):
                    yield value
            except (ValueError, UnicodeError):
                continue  # The writer may still be appending the last line.


def aggregate(entries):
    if not entries:
        return None
    won = [r for r in entries if r["outcome"] == "success"]
    return dict(count=len(entries), won=len(won), coverage=mean(r["coverage"] for r in entries),
                on_site=mean(r["on_site"] for r in entries), acks=mean(r["acks"] for r in entries),
                time_s=mean(r["elapsed_s"] for r in won) if won else None)


def comparison(root, batch, evaluations):
    report = json.loads((root/"batches"/(batch+".json")).read_bytes())
    # Initial reports hashed JSON before whole-number normalization. Use their
    # actual saved layout and radio settings to make old and new IDs comparable.
    aliases = {}
    config = root/"configs"/(batch+".json")
    if regular(config):
        for spec in json.loads(config.read_bytes())["maps"]:
            legacy = hashlib.sha256(json.dumps(spec,sort_keys=True).encode()).hexdigest()[:16]
            aliases[legacy] = key(spec)
    groups = defaultdict(list)
    errors = 0
    families = set()
    for row in report["rows"]:
        try:
            if row["method"] not in ("direct","return","fixed","deploy","reactive"):
                raise ValueError
            item = result(row)
            item["config"] = aliases.get(item["config"],item["config"])
            families.add(safe_name(row["family"]))
            groups[row["method"]].append(item)
        except (ValueError, KeyError, TypeError, OverflowError):
            errors += 1
    summary = []
    for method,items in groups.items():
        pairs = [(r, evaluations[(r["config"],r["depart"])]) for r in items
                 if (r["config"],r["depart"]) in evaluations]
        summary.append(dict(method=method, baseline=aggregate(items),
                            paired=aggregate([r for r,_ in pairs]),
                            policy=aggregate([p for _,p in pairs])))
    return dict(methods=summary, errors=errors, families=sorted(families),
                status=safe_name(report["status"]))


def evaluation_file(root, name, filename):
    path = root / "evaluations" / safe_name(name) / filename
    if not regular(path):
        raise ValueError("Unknown evaluation file")
    return path


def evaluation_summary(root, name):
    if not name:
        return None
    path = evaluation_file(root, name, "summary.json")
    try:
        data = json.loads(path.read_bytes())
        if data["version"] != 1 or data["mode"] not in ("state", "vision"):
            return None
        repeats = data.get("repeats", 1)
        if type(repeats) is not int or not 1 <= repeats <= 100:
            return None
        by_repeat = data.get("by_repeat", {})
        losses = data.get("wall_losses")
        if losses is not None and (losses != [12, 38] or set(data["by_wall_db"]) != {"12", "38"}):
            return None
        capacity = 20 * repeats * (2 if losses else 1)
        if "repeats" in data and set(by_repeat) != {str(i+1) for i in range(repeats)}:
            return None
        groups = [data["overall"], *data["by_family"].values(), *data["by_wall_db"].values(),
                  *by_repeat.values()]
        for group in groups:
            for method, row in group["methods"].items():
                safe_name(method)
                if not 0 <= row["successes"] <= row["count"] <= capacity:
                    return None
            for pair in group["pairs"]:
                if not all(isinstance(pair[k], list) for k in ("gained", "lost")):
                    return None
        json.dumps(data, allow_nan=False)
        return data
    except (OSError, KeyError, ValueError, TypeError, AttributeError, OverflowError):
        return None


def monitor(root, params):
    """Only enumerate local reports. Never open, load or serve model weights."""
    training = root/"training"
    experiments = sorted((p for p in training.glob("*/metrics.jsonl")
                          if NAME.fullmatch(p.parent.name) and regular(p)),
                         key=lambda p:p.stat().st_mtime_ns,reverse=True)
    names = [p.parent.name for p in experiments]
    jobs = sorted((p.stem for p in (root/"environments"/"batches").glob("*.json")
                   if JOB.fullmatch(p.stem) and regular(p)), reverse=True)
    def choose(k, allowed):
        value = params.get(k)
        if value and value not in allowed:
            raise ValueError("Unknown selection")
        return value or (allowed[0] if allowed else None)

    name, batch = choose("run",names), choose("batch",jobs)
    reports = sorted((p for p in (root/"evaluations").glob("*/summary.json")
                      if NAME.fullmatch(p.parent.name) and regular(p)),
                     key=lambda p:p.stat().st_mtime_ns, reverse=True)
    campaigns = [p.parent.name for p in reports]
    campaign = choose("campaign", campaigns)
    history, checkpoints, evaluations = deque(maxlen=2000), {}, {}
    skipped, updates = 0, 0
    if name:
        folder = training/name
        for row in rows(folder/"metrics.jsonl"):
            try:
                item = point(row)
                if history and item["step"] <= history[-1]["step"]:
                    raise ValueError
                history.append(item)
                updates += 1
                if "checkpoint" in item:
                    file = folder/"checkpoints"/item["checkpoint"]
                    checkpoints[file.name] = dict(name=file.name, step=item["step"],
                        success_rate=item["success_rate"], available=regular(file))
            except (KeyError, ValueError, TypeError, OverflowError):
                skipped += 1
    checkpoint = choose("checkpoint", list(reversed(checkpoints)))
    if name:
        # Adaptive departure on held-out maps is separate from fixed-rule comparisons.
        for row in rows(folder/"validation.jsonl"):
            try:
                target = checkpoints[safe_name(row["checkpoint"])]
                count, success, acks = row["count"], measured(row["success_rate"]), measured(row["acks"])
                if type(count) is not int or count < 1 or not 0 <= success <= 1 or not 0 <= acks <= 3:
                    raise ValueError("Invalid validation summary")
                target["validation"] = dict(count=count, success_rate=success, acks=acks)
            except (KeyError, ValueError, TypeError, OverflowError):
                skipped += 1
    if checkpoint:
        for row in rows(folder/"evaluations.jsonl"):
            if row.get("checkpoint") != checkpoint:
                continue
            try:
                item = result(row)
                evaluations[item["config"],item["depart"]] = item
            except (KeyError, ValueError, TypeError, OverflowError):
                skipped += 1
    report = comparison(root/"environments",batch,evaluations) if batch else None
    return dict(runs=names, run=name, history=list(history), updates=updates, skipped=skipped,
                checkpoints=list(reversed(checkpoints.values())), checkpoint=checkpoint,
                batches=jobs,batch=batch,comparison=report, campaigns=campaigns,
                campaign=campaign, evaluation=evaluation_summary(root, campaign))

