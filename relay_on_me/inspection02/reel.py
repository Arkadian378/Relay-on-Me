"""Build a two-minute presentation with optional offline film rendering hooks."""
import argparse
import base64
import hashlib
import json
from pathlib import Path

from relay_on_me import ROOT

SCREENS = ("editor", "labyrinth-preview", "labyrinth-upload", "labyrinth-saved", "launch")

# The extended edit describes specific frames, wall crossings and ACK delays.
FILM_CUES = (
    ("472e357937ef88e0", 86.0, ((28, 31.2), (57, 63.4), (82, 86))),
    ("ded2b0ab1396002c", 82.6, ((16, 19.6), (42, 45.2), (79, 82.6))),
    ("4d4ef7c1c0df02a0", 130.4, ((14, 17.2), (55, 126), (92, 130.4))),
)


def film_cues(report):
    events = [report["events"].get(p, {}) for p in "ABC"]
    return (report.get("geometry_id"), report["elapsed_s"],
            tuple((e.get("capture"), e.get("confirmed")) for e in events))


def jpeg(path):
    return "data:image/jpeg;base64," + base64.b64encode(path.read_bytes()).decode()


def recording(folder):
    geometry = json.loads((folder/"layout.json").read_bytes())
    report = json.loads((folder/"report.json").read_bytes())
    if not report["stopped"] or report["policy"] != "state3" or report["backend"] != "mujoco":
        raise ValueError("Expected a stopped State v3 MuJoCo run")
    rows = []
    for i, line in enumerate((folder/"trace.jsonl").read_bytes().splitlines()):
        row = json.loads(line)
        if row["t"] != i/10:
            raise ValueError("Incomplete trajectory")
        rows.append(dict(scout=row["poses"]["Scout"], relay=row["poses"]["Relay"],
                         links=row["links"]))
    if len(rows) != round(report["elapsed_s"]*10) or not rows:
        raise ValueError("Unexpected mission duration")
    rows.append(dict(scout=report["poses"]["Scout"], relay=report["poses"]["Relay"],
                     links=rows[-1]["links"]))
    photos = {}
    for panel, event in report["events"].items():
        if panel not in ("A", "B", "C"):
            raise ValueError("Unknown panel")
        path = folder/f"scout_{panel}.jpg"
        data = path.read_bytes()
        if hashlib.sha256(data).hexdigest() != event["sha256"]:
            raise ValueError("Camera file differs from log")
        if "confirmed" in event and (folder/f"base_{panel}.jpg").read_bytes() != data:
            raise ValueError("Base file differs from camera")
        photos[panel] = jpeg(path)
    if sum("confirmed" in e for e in report["events"].values()) != report["confirmed"]:
        raise ValueError("Inconsistent ACK count")
    return dict(geometry=geometry, report=report, photos=photos, rows=rows)


def build(folders, screens, output, *, director=False):
    missions = list(map(recording, folders))
    if [m["geometry"]["spec"]["family"] for m in missions] != ["labyrinth", "industrial", "warehouse"]:
        raise ValueError("Expected Labyrinth, Industrial and Warehouse in that order")
    data = dict(missions=missions, screens={k: jpeg(screens/f"{k}.jpg") for k in SCREENS})
    payload = json.dumps(data, allow_nan=False, separators=(",", ":")).replace("<", "\\u003c")
    scene = (ROOT/"relay_on_me/dashboard/static/scene.js").read_text(encoding="utf-8")
    script = Path(__file__).with_name("reel.js").read_text(encoding="utf-8")
    if director:
        if tuple(film_cues(m["report"]) for m in missions) != FILM_CUES:
            raise ValueError("Extended captions require the three December 27 demo runs")
        script += "\n" + Path(__file__).with_name("director.js").read_text(encoding="utf-8")
    output.write_text("""<!doctype html><html lang="en"><meta charset="utf-8">
<title>Relay on Me · Cyberwave</title>
<style>body{background:#090c12;margin:0;display:grid;place-items:center;height:100vh;overflow:hidden}
#film{width:min(100vw,177.77778vh);height:auto}#map{position:fixed;left:-2000px;width:1290px;height:754px}</style>
<canvas id="film" width="1920" height="1080" tabindex="0" aria-label="Relay on Me. Space pauses. Arrow keys seek."></canvas>
<canvas id="map"></canvas><div hidden>""" + "".join(
        f'<button id="{key}"></button>' for key in ("plus","minus","home","top","orbit","scale"))
        + "</div><script type=module>\n" + scene + "\nconst reel=" + payload + "\n"
        + script + "\n</script></html>", encoding="utf-8")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("folders", type=Path, nargs=3)
    parser.add_argument("--screens", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--director", action="store_true", help="Include the extended offline frame renderer")
    args = parser.parse_args()
    build(args.folders, args.screens, args.output, director=args.director)
