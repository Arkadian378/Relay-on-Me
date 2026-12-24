"""Build a self-contained, offline view of the paired replay and training histories."""
import argparse
import csv
import json
from html import escape

from relay_on_me import ROOT
from relay_on_me.dashboard.training import safe_name
from .ablation_sweep import STAGES, VARIANTS, validate_sources

NAMES = {"full": "Full", "no-crossing": "No crossing", "no-support": "No support"}
STYLE = """
*{box-sizing:border-box}body{margin:0;background:#f3f5f8;color:#142841;font:16px/1.5 system-ui,sans-serif}
main{max-width:1180px;margin:auto;padding:38px 4% 64px}h1{font-size:clamp(29px,4.2vw,48px);letter-spacing:-.045em;
margin:6px 0 4px;line-height:1.12}h2{font-size:23px;margin:30px 0 4px;letter-spacing:-.02em}
p{color:#425973;margin:6px 0 17px;max-width:85ch}.tag{color:#08665d;font-size:12px;letter-spacing:.13em;
font-weight:750;text-transform:uppercase}.panel,details{background:white;border:1px solid #d6dfe8;border-radius:12px;
overflow:auto;margin:12px 0}table{border-collapse:collapse;font-variant-numeric:tabular-nums;width:100%;font-size:14px}
th,td{text-align:right;border-bottom:1px solid #e8edf2;padding:10px 14px;white-space:nowrap}th:first-child,td:first-child{text-align:left}
th{color:#466078;background:#f8fafc;font-size:13px}tr:last-child td{border-bottom:0}tr:hover td{background:#edf4fc}
summary{cursor:pointer;font-weight:650;padding:13px 18px}summary:hover{color:#145ac4}
.charts{display:grid;grid-template-columns:repeat(auto-fit,minmax(min(100%,272px),1fr));gap:16px;padding:12px 18px}
svg{display:block;width:100%;font-size:11px;fill:#536c85;font-variant-numeric:tabular-nums}
.selected{color:#175ab8}.final{color:#aa4612}.success{font-weight:700}
.note{font-size:14px}details[open] summary{border-bottom:1px solid #d6dfe8}
@media print{body{background:white}main{padding:0}details,.panel{break-inside:avoid}th,td{padding:5px}}
"""


def chart(rows, target, low):
    """Same scales in every panel. The plotted quantity is original eval success."""
    parts = ['<svg viewBox="0 0 326 192" role="img" aria-label="Validation successes by training steps">']
    for score in (20, (20+low)//2, low):
        y = 18 + (20-score)*135/(20-low)
        parts.append(f'<path d="M29 {y}H313" stroke="#d7e0eb"/><text x="5" y="{y+4}">{score}</text>')
    for f in (0, .5, 1):
        x = 29 + 280*f
        parts.append(f'<text x="{x}" text-anchor="middle" y="175">{target*f/1000:g}k</text>')
    points, marks = [], []
    for row in rows:
        x = 29 + 280*int(row["steps"])/target
        y = 18 + (20-int(row["successes"]))*135/(20-low)
        points.append(f"{x:.2f},{y:.2f}")
        title = f'Update {int(row["update"])} · {int(row["steps"]):,} steps · {int(row["successes"])}/20'
        if row["selected"] == "True":
            marks.append(f'<circle cx="{x}" cy="{y}" r="6" fill="white" stroke="#175ab8" stroke-width="2"/>')
        color = "#c45312" if row["final"] == "True" else "#175ab8"
        size = 4 if row["final"] == "True" else 2.8
        marks.append(f'<circle cx="{x}" cy="{y}" r="{size}" fill="{color}"><title>{title}</title></circle>')
    parts.append(f'<polyline points="{" ".join(points)}" fill="none" stroke="#175ab8" stroke-width="2"/>')
    return "".join(parts+marks)+"</svg>"


def table(rows):
    out = ["<table><thead><tr><th>Variant</th><th>Weights</th><th>Success</th>",
           "<th>On-site ACKs</th><th>ACK latency</th><th>Finish time</th><th>Relay arrivals / plans</th></tr></thead><tbody>"]
    for arm, stage, row in rows:
        def seconds(key):
            return "—" if row[key] is None else f'{row[key]:.2f} s'
        arrivals = f'{row["arrived"]} / {row["plans"]}' if row["plans"] else "—"
        out.append(f'<tr><td>{NAMES[arm]}</td><td class="{stage}">{stage.title()}</td>'
                   f'<td class="success">{row["successes"]} / {row["count"]}</td>'
                   f'<td>{row["total_on_site"]}</td><td>{seconds("latency_s")}</td>'
                   f'<td>{seconds("time_s")}</td><td>{arrivals}</td></tr>')
    return "".join(out)+"</tbody></table>"


def build(name, root=ROOT/".dist"):
    out = root/"evaluations"/safe_name(name)
    report = json.loads((out/"summary.json").read_bytes())
    comparisons = json.loads((out/"contrasts.json").read_bytes())
    cfg = json.loads((out/"stability.json").read_bytes())
    labels, seeds = validate_sources(cfg["sources"])
    with (root/"sweeps"/name/"curves.csv").open(newline="", encoding="utf-8") as file:
        points = list(csv.DictReader(file))
    low = min(10, min(int(r["successes"]) for r in points))
    totals = {(r["variant"], r["stage"]): r for r in comparisons["totals"]}
    order = [(v, s) for v in VARIANTS for s in STAGES]
    parts = [f"""<!doctype html><html lang="en"><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>Relay on Me · State v3 stability</title><style>{STYLE}</style><main>
<div class="tag">Relay on Me &nbsp; / &nbsp; MAPPO · State v3</div>
<h1>Does cooperation persist?</h1>
<p>{report['missions']:,} missions · {len(cfg['sources'])} distinct checkpoints ·
20 development layouts · {cfg['repeats']} new radio streams per layout</p>
<h2>Fresh radio evaluation</h2>
<p>Each row combines the same {len(seeds)} initializations. Selected weights were chosen using the original
validation set. Final weights use the full step budget. A shared checkpoint is simulated once and contributes to both rows.</p>
<div class="panel">""", table([(v,s,totals[v,s]) for v,s in order]), """</div>
<p class="note">Finish time averages successful missions. Latency averages confirmed photos. On-site counts include partial missions.
The layouts recur across seeds and repeats.</p>
<h2>Training history by initialization</h2>
<p>Expand a seed to see the original validation curves and its fresh radio results. Each plot shows successes out of 20
against training steps. <b class="selected">Blue ring</b> marks selection and <b class="final">orange dot</b> marks the end.</p>"""]
    for seed in seeds:
        parts.append(f'<details open><summary>Initialization {int(seed)}</summary><div class="charts">')
        for variant in VARIANTS:
            series = [r for r in points if int(r["init_seed"]) == seed and r["variant"] == variant]
            selected = cfg["sources"][labels[variant, seed, "selected"]]
            final = cfg["sources"][labels[variant, seed, "final"]]
            parts.append(f'<div><b>{NAMES[variant]}</b>'
                         + chart(series, cfg["training"]["target_steps"], low)
                         + f'<small>Selected at update {int(selected["update"])} · final {int(final["update"])}</small></div>')
        parts.append('</div>'+table([(v,s,report["overall"]["methods"][labels[v,seed,s]])
                                     for v,s in order])+'</details>')
    parts.append(f'<p class="note">Local MuJoCo · Simulated radio · {escape(name)} · Development data only</p></main></html>')
    (out/"stability.html").write_text("".join(parts), encoding="utf-8")
    print(out/"stability.html")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("name")
    build(parser.parse_args().name)
