"""Package only recorded poses, link levels, progress and images received at base."""
import base64
import json
from pathlib import Path

from relay_on_me.inspection02.warehouse import BASE, PANELS, WALLS


def recorded_run(folder):
    run = json.loads((folder/"summary.json").read_text(encoding="utf-8"))
    rows = []
    with (folder/"trace.jsonl").open(encoding="utf-8") as file:
        for line in file:
            row = json.loads(line)
            rows.append([row["t"], *[round(v, 4) for v in (*row["scout"], *row["relay"])],
                         *[row["links"][k]["dbm"] for k in ("sb", "sr", "rb")],
                         row["progress"]])
            if run.get("demo"):
                rows[-1].append(row["policy"])
    run["samples"] = rows
    for key, event in run["events"].items():
        if "received" in event:
            image = (folder/f"base_{key}.jpg").read_bytes()
            event["image"] = base64.b64encode(image).decode("ascii")
    return run


def build_replay(folder):
    runs = {}
    for path in sorted(folder.glob("*/summary.json")):
        run = recorded_run(path.parent)
        runs[run["method"]] = run
    if not runs:
        raise ValueError(f"No recorded runs in {folder}")
    data = dict(runs=runs, walls=list(WALLS.values()), base=BASE, panels=PANELS)
    template = Path(__file__).with_name("replay.html").read_text(encoding="utf-8")
    output = folder / "inspection02.html"
    output.write_text(template.replace("/*DATA*/null", json.dumps(data, allow_nan=False)
                                      .replace("<", "\\u003c")), encoding="utf-8")
    print("Replay:", output)


if __name__ == "__main__":
    import sys
    build_replay(Path(sys.argv[1]))
