"""Build a portable, real-time presentation from the recorded State v3 demo."""
import json
from pathlib import Path
import sys

from .replay import recorded_run
from .warehouse import BASE, PANELS, boxes


def build_showcase(folder):
    run = recorded_run(folder)
    if (run["method"] != "state3" or run["outcome"] != "success"
            or run["demo"]["live"] is not False or run["hz"] != 10
            or run["demo"]["physics"] != "local MuJoCo" or run["demo"]["radio"] != "synthetic"
            or run["demo"]["assumed_yaw_rad"] != 0 or run["deadline_s"] != 180
            or run["demo"]["phase"] != "after Relay" or run["radio"]["wall_db"] != 38
            or list(run["events"]) != list(PANELS)
            or len(run["samples"]) != 1 + round(run["elapsed_s"]*run["hz"])
            or any(row[0] != i/10 for i, row in enumerate(run["samples"]))):
        raise ValueError("Expected the complete State v3 demo after the Relay probe")
    for panel, event in run["events"].items():
        if not event.get("image") or event.get("confirmed") is None:
            raise ValueError(f"Missing received photo or confirmation for {panel}")
    data = dict(run=run, geometry=dict(base=BASE, panels=PANELS, boxes=list(boxes())))
    here = Path(__file__).parent
    scene = (here.parent/"dashboard/static/scene.js").read_text(encoding="utf-8")
    template = (here/"showcase.html").read_text(encoding="utf-8")
    page = template.replace("/*SCENE*/", scene).replace(
        "/*RECORDING*/null", json.dumps(data, allow_nan=False).replace("<", "\\u003c"))
    output = folder/"showcase.html"
    output.write_text(page, encoding="utf-8")
    return output


if __name__ == "__main__":
    print(build_showcase(Path(sys.argv[1])))
