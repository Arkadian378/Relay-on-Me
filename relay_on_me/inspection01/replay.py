"""Package recorded simulator samples and camera bytes in an offline replay."""
import base64
import json
from pathlib import Path

from relay_on_me.inspection01.warehouse import BASE, POI, WALLS


def build_replay(folder):
    runs = {}
    for path in sorted(folder.glob("*/summary.json")):
        summary = json.loads(path.read_text(encoding="utf-8"))
        with (path.parent/"trace.jsonl").open(encoding="utf-8") as file:
            samples = [json.loads(line) for line in file]
        summary["samples"] = [
            [row["t"], *[round(v, 4) for v in (*row["scout"], *row["relay"])],
             *[row["links"][k]["dbm"] for k in ("sb", "sr", "rb")],
             row["delivered"], row["acked"]] for row in samples
        ]
        if summary["bytes_at_base"]:
            image = (path.parent/"base.jpg").read_bytes()
            summary["image"] = base64.b64encode(image).decode("ascii")
        runs[summary["method"]] = summary
    if not runs:
        raise ValueError(f"No recorded runs in {folder}")
    data = dict(runs=runs, walls=list(WALLS.values()), base=BASE, poi=POI)
    template = Path(__file__).with_name("replay.html").read_text(encoding="utf-8")
    output = folder / "inspection.html"
    output.write_text(template.replace("/*DATA*/null", json.dumps(data, allow_nan=False)
                                      .replace("<", "\\u003c")), encoding="utf-8")
    print("Replay:", output)


if __name__ == "__main__":
    import sys
    build_replay(Path(sys.argv[1]))
