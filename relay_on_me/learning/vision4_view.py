"""Offline view of the audited four-way Vision comparison."""
from html import escape

from .stability_view import STYLE

LABELS = {"vision4": "Vision v4", "vision3": "Vision v3",
          "corrected": "Vision v3 + override", "state3": "State v3"}
COLORS = ("#08786d", "#8c5c37", "#586eb5", "#203851")
CSS = """
header{display:flex;flex-wrap:wrap;align-items:end;justify-content:space-between;gap:12px}
select{font:inherit;font-weight:600;background:white;color:#142841;border:1px solid #acbac9;
border-radius:8px;display:block;padding:9px 16px;margin-top:3px;max-width:100%}
label{font-size:14px;color:#425973}.bars{padding:16px 20px;font-variant-numeric:tabular-nums}
.line{display:grid;grid-template-columns:162px 1fr 132px;gap:15px;align-items:center;margin:10px 0}
.track{background:#e8edf2;border-radius:4px;overflow:hidden}.track div{height:16px}
.line b{text-align:right}.fail{color:#943b15;font-weight:650}.ok{color:#17665f}
@media(max-width:620px){.line{grid-template-columns:1fr auto;font-size:14px;gap:4px}
.track{grid-area:2/1/3/3}}
"""


def table(headers, rows):
    head = "".join(f"<th scope=col>{escape(h)}</th>" for h in headers)
    return (f'<div class="panel"><table><thead><tr>{head}</tr></thead>'
            f'<tbody>{"".join(rows)}</tbody></table></div>')


def group(data):
    bars, metrics, comparisons = [], [], []
    for (key, label), color in zip(LABELS.items(), COLORS, strict=True):
        if key not in data["methods"]:
            continue
        m = data["methods"][key]
        pct = 100*m["success_rate"]
        bars.append(f'<div class="line"><strong>{label}</strong><div class="track">'
                    f'<div style="width:{pct:.4f}%;background:{color}"></div></div>'
                    f'<b>{m["successes"]}/{m["count"]} · {pct:.1f}%</b></div>')
        stages = m["timeout_stages"]
        arrivals = f'{m["arrived"]}/{m["plans"]}' if m["plans"] else "—"
        metrics.append(f'<tr><td>{label}</td><td>{m["total_acks"]}</td>'
                       f'<td>{m["total_on_site"]}</td><td>{arrivals}</td>'
                       f'<td>{stages["capture"]}</td><td>{stages["delivery"]}</td>'
                       f'<td>{stages["ack"]}</td><td>{m["collisions"]}</td></tr>')
    for key, d in data["pairs"].items():
        a, b = key.split("_vs_")
        time = f'{d["time_s"]:+.2f} s' if d["time_s"] is not None else "—"
        comparisons.append(f'<tr><td>{LABELS[a]} vs {LABELS[b]}</td>'
                           f'<td>{len(d["gained"])}</td><td>{len(d["lost"])}</td>'
                           f'<td>{d["both_success"]}</td><td>{d["both_failed"]}</td>'
                           f'<td>{d["success_pp"]:+.1f}</td><td>{time}</td></tr>')
    counts = table(["Method", "ACKs", "On site", "Relay arrivals", "Missing photo",
                    "Delivery", "Final ACK", "Collision"], metrics)
    pairs = table(["First vs second", "First only", "Second only", "Both won",
                   "Both failed", "Gap (pp)", "Time gap"], comparisons)
    return (f'<h2>Mission success</h2><div class="panel bars">{"".join(bars)}</div>{counts}'
            '<p class="note">Arrivals count completed crossings out of planned crossings. '
            'The last four columns classify unsuccessful missions.</p>'
            f'<h2>Matched outcomes</h2>{pairs}'
            '<p class="note">Differences use first minus second. The mean time gap includes '
            'only shared successes. Negative values mean the first method finished sooner.</p>')


def render(result, rows, skip):
    maps = {str(r["map_seed"]): r["family"].title() for r in rows}
    choices, panels = ['<option value="0">All missions</option>'], [group(result["overall"])]
    for key, title in (("init_seed", "Initialization"), ("repeat", "Radio block"),
                       ("wall_db", "Wall loss (dB)"), ("family", "Family"), ("map_seed", "Map")):
        choices.append(f'<optgroup label="{title}">')
        for value, data in result["by_"+key].items():
            text = str(skip+int(value)) if key == "repeat" else value
            if key == "map_seed":
                text = f"{maps[value]} {value}"
            choices.append(f'<option value="{len(panels)}">{title} · {escape(text)}</option>')
            panels.append(group(data))
        choices.append('</optgroup>')
    sections = "".join(f'<section{" hidden" if i else ""}>{body}</section>'
                       for i, body in enumerate(panels))
    count = result["overall"]["methods"]["vision4"]["count"]
    return f"""<!doctype html>
<html lang="en"><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<title>Relay on Me · Vision comparison</title><style>{STYLE}{CSS}</style>
<main><header><div><div class="tag">Relay on Me · MuJoCo · Development split</div>
<h1>Vision and State</h1></div>
<label>Compare a subset<select id="scope">{''.join(choices)}</select></label></header>
<p>{len(rows):,} missions · {count} matched cases per method. The override replaces optional
Scout holds at execution with the original v3 weights. Vision v4 trained with the new mask.</p>
<div aria-live="polite">{sections}</div>
<p class="note">Maps and model weights recur across cases. Radio blocks change the random
draws on the same layouts. Test and OOD missions are excluded.</p></main>
<script>
const scope = document.querySelector('#scope');
const sections = document.querySelectorAll('section');
function show() {{ sections.forEach((s, i) => s.hidden = i !== Number(scope.value)); }}
scope.addEventListener('change', show);
show();
</script></html>"""
