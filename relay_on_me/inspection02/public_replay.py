"""Export just the scene, positions, signal readings and verified photos for the public viewer."""
import argparse
import hashlib
import json
from pathlib import Path

from relay_on_me import ROOT

CLOUD = {"warehouse": "122105", "industrial": "121858", "labyrinth": "121637"}
TIMES = ("capture", "received", "confirmed")
DATA = ROOT / ".dist"


def geometry(layout):
    return {key: layout[key] for key in ("bounds", "perimeter", "boxes", "base", "panels")}


def sample(poses, links):
    return [*(round(x, 4) for role in ("Scout", "Relay") for x in poses[role]),
            *(round(links[k]["dbm"], 2) for k in ("sr", "rb", "sb"))]


def pack(rows, events, elapsed):
    if len(rows) != round(elapsed * 10) + 1 or any(len(row) != 9 for row in rows):
        raise ValueError("Expected complete poses and signal samples at 10 Hz")
    return dict(samples=rows, events={p: {k: events[p].get(k) for k in TIMES} for p in "ABC"})


def write(target, name, data):
    text = json.dumps(data, separators=(",", ":"), allow_nan=False)
    (target / f"{name}.json").write_text(text + "\n", encoding="utf-8")
    print(name, len(text), "bytes")


def cloud(target):
    from PIL import Image

    for name, stamp in CLOUD.items():
        folder = DATA / "runs" / f"pilot-20261227T{stamp}Z"
        layout = json.loads((folder / "layout.json").read_bytes())
        report = json.loads((folder / "report.json").read_bytes())
        events = report["events"]
        rows = []
        with (folder / "trace.jsonl").open(encoding="utf-8") as trace:
            for i, line in enumerate(trace):
                row = json.loads(line)
                if row["t"] != i / 10:
                    raise ValueError("Missing or repeated sample")
                rows.append(sample(row["poses"], row["links"]))
        # The final report has a pose but no new signal sample.
        rows.append(sample(report["poses"], row["links"]))
        record = pack(rows, events, report["elapsed_s"])
        for panel in "ABC":
            photo = folder / f"base_{panel}.jpg"
            original = photo.read_bytes()
            if (original != (folder / f"scout_{panel}.jpg").read_bytes()
                    or hashlib.sha256(original).hexdigest() != events[panel]["sha256"]
                    or events[panel].get("confirmed") is None):
                raise ValueError("Missing or unverified delivery")
            with Image.open(photo) as image:
                if (image.format != "JPEG" or image.getexif()
                        or image.info.get("comment") not in (None, b"Lavc59.37.100\x00")):
                    raise ValueError("Unexpected camera file or metadata")
                image.verify()
            (target / f"{name}-{panel}.jpg").write_bytes(original)
        write(target, name, dict(geometry=geometry(layout), **record))


def comparison(target):
    """Reconstruct development case 17 by replaying the two saved action sequences."""
    from .environments import build
    from .multiagent import MultiAgentEnv

    class Recorder(MultiAgentEnv):
        def _drives(self, commands):
            self.samples.append(sample(self.poses, self.links))
            return super()._drives(commands)

    folder = DATA / "sweeps" / "state3-paired-01"
    result = {}
    methods = {"v3-7": "mobile", "v3-7-parked": "parked"}
    with (folder / "v3.jsonl").open(encoding="utf-8") as log:
        for line in log:
            trial = json.loads(line)
            if trial["case"] != 17 or trial["method"] not in methods:
                continue
            spec = trial["spec"]
            if (spec["seed"], spec["split"], spec["radio"]["seed"]) != (600002, "eval", 1583025013):
                raise ValueError("Unexpected development case")
            layout = build(spec)
            geo = geometry(layout.geometry())
            if geo != result.setdefault("geometry", geo):
                raise ValueError("The pair must use the same scene")
            with Recorder(layout, "state", state_version=3) as env:
                env.samples = []
                env.reset(seed=spec["radio"]["seed"])
                for scout, relay in trial["actions"]:
                    env.step(dict(Scout=scout, Relay=relay))
                env.samples.append(sample(env.poses, env.links))
                if (env.active or env.time != trial["elapsed_s"] or env.score.outcome != trial["outcome"]
                        or env.events != trial["events"]):
                    raise ValueError("Replayed timing or camera output differs from the original run")
                result[methods[trial["method"]]] = pack(env.samples, env.events, env.time)
    if not all(key in result for key in methods.values()):
        raise ValueError("Missing paired run")
    write(target, "comparison", result)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("target", type=Path)
    parser.add_argument("--only", choices=["cloud", "comparison"])
    args = parser.parse_args()
    args.target.mkdir(parents=True, exist_ok=True)
    if args.only != "comparison":
        cloud(args.target)
    if args.only != "cloud":
        comparison(args.target)
