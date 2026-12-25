"""An offline, split-specific view of the frozen evaluation."""
from html import escape

from .stability_view import STYLE
from .vision4_view import CSS, LABELS, group, table


def measurements(data):
    rows = []
    for key, m in data["methods"].items():
        latency = f'{m["latency_s"]:.2f} s' if m["latency_s"] is not None else "—"
        rows.append(f'<tr><td>{LABELS[key]}</td><td>{latency}</td>'
                    f'<td>{m["coverage"]:.1%}</td><td>{m["weak_s"]:.1f} s</td>'
                    f'<td>{m["worst_weak_s"]:.1f} s</td><td>{m["scout_m"]:.2f} m</td>'
                    f'<td>{m["relay_m"]:.2f} m</td></tr>')
    d = data["pairs"]["vision4_vs_state3"]
    latency = f'{d["latency_s"]:+.2f} s' if d["latency_s"] is not None else "—"
    metrics = table(["Method", "ACK delay", "Coverage", "Weak link", "Longest outage",
                     "Scout travel", "Relay travel"], rows)
    return ('<h2>Radio and movement</h2>' + metrics
            + '<p class="note">ACK delay averages confirmed photos. Coverage, time below '
              'threshold and travel average all missions. Longest outage is the maximum '
              'continuous time below threshold. '
            + f'On {d["shared_acks"]} photos confirmed by both policies, '
              f'the mean delay difference was {latency} (Vision minus State).</p>')


def render(result, rows):
    choices, panels, overview = [], [], []
    maps = {str(r["map_seed"]): f'{r["family"]} · {r["shape"]}' for r in rows}
    for split, label in (("test", "Test"), ("ood", "OOD")):
        data = result[split]
        summary = data["overall"]["methods"]
        cells = "".join(f'<td>{m["successes"]}/{m["count"]} · <b>{m["success_rate"]:.1%}</b></td>'
                        for m in (summary["vision4"], summary["state3"]))
        overview.append(f'<tr><td>{label}</td><td>{len(data["by_map_seed"])}</td>{cells}</tr>')
        choices.append(f'<optgroup label="{label}">')
        slices = [("All layouts", data["overall"])]
        for field, name in (("family", "Family"), ("shape", "Shape"), ("wall_db", "Wall loss (dB)"),
                            ("init_seed", "Initialization"), ("repeat", "Draw"), ("map_seed", "Map")):
            for key, subset in data["by_"+field].items():
                title = f"{name} · {key}"
                if field == "map_seed":
                    title += " · " + maps[key]
                slices.append((title.replace("_", " "), subset))
        for title, subset in slices:
            title = escape(f"{label} / {title}")
            choices.append(f'<option value="{len(panels)}">{title}</option>')
            panels.append(f'<section{" hidden" if panels else ""}><div class="tag">{title}</div>'
                          f'{group(subset)}{measurements(subset)}</section>')
        choices.append("</optgroup>")
    top = table(["Split", "Layouts", "Vision v4", "State v3"], overview)
    return f"""<!doctype html>
<html lang="en"><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<title>Relay on Me · Final evaluation</title><style>{STYLE}{CSS}
section{{margin-top:22px}}select{{width:min(100%,450px)}}h2{{margin:14px 0 6px}}
@media print{{select,label{{display:none}}}}</style>
<main><div class="tag">Relay on Me · Local MuJoCo · Synthetic radio</div>
<h1>Generalization on unseen maps</h1>
<p>{len(rows):,} missions. Each map has five frozen initializations and three matched radio draws
per controller. Success requires all three photos confirmed within 180 seconds.</p>{top}
<p class="note">Test uses familiar types of geometry. OOD uses irregular layouts and linked rooms.
The same maps and weights recur across draws. The two splits are scored separately.</p>
<label>Inspect matched cases<select id="scope">{''.join(choices)}</select></label>
<div aria-live="polite">{''.join(panels)}</div></main>
<script>
const scope = document.querySelector('#scope');
const sections = document.querySelectorAll('section');
function show() {{ sections.forEach((s, i) => s.hidden = i !== Number(scope.value)); }}
scope.addEventListener('change', show);
show();
</script></html>"""
