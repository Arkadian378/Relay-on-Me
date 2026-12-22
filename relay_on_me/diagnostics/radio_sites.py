"""Panel-level nominal coverage for fixed V2 eval geometry, independent of fading."""
from itertools import product
import math

from relay_on_me.inspection02.environments_v2 import STEP, RelayGrid, expand, panel_box


def blocks(layout):
    return [*layout.walls.values(), (*layout.base,.38,.42),
            *map(panel_box,layout.panels.values())]


def shared_grid(layout):
    """Diagnostic upper bound only. Removes the static Scout corridor reservation."""
    return RelayGrid(layout.spawns["Relay"][:2], blocks(layout), [])


def free_sites(layout):
    """Same 0.64 m sampling lattice, including disconnected free components."""
    x,y = layout.spawns["Relay"][:2]
    left,bottom,right,top = layout.bounds
    boxes = expand(blocks(layout))
    stride = 2*STEP
    for i,j in product(range(math.ceil((left-x)/stride), math.floor((right-x)/stride)+1),
                       range(math.ceil((bottom-y)/stride), math.floor((top-y)/stride)+1)):
        p = round(x+i*stride,4), round(y+j*stride,4)
        if layout.inside(p) and not any((abs(p[0]-b[0]) <= b[2]/2 and abs(p[1]-b[1]) <= b[3]/2) for b in boxes):
            yield p


def nominal(layout, panel, xy):
    sr = layout.channel.link(layout.panels[panel], xy)["dbm"]
    rb = layout.channel.link(xy, layout.base)["dbm"]
    return dict(xy=xy, sr_dbm=sr, rb_dbm=rb, bottleneck_dbm=min(sr,rb))


def best(layout, panel, sites):
    scores = [nominal(layout,panel,p) for p in sites
              if math.dist(p,layout.panels[panel]) >= .82]
    top = max(scores, key=lambda a:a["bottleneck_dbm"])
    return dict(**top, total=len(scores),
                viable=sum(a["bottleneck_dbm"] >= layout.channel.midpoint_dbm for a in scores))


def compare(layout):
    full = list(free_sites(layout))
    shared = shared_grid(layout)
    if not set(layout.grid.sites) <= set(shared.sites) <= set(full):
        raise ValueError("Inconsistent site lattices")
    result = {}
    for p in layout.panels:
        current = best(layout,p,layout.grid.sites)
        if current["viable"] != layout.coverage[p]["viable"]:
            raise ValueError("Coverage does not match map preview")
        result[p] = dict(free=best(layout,p,full), shared=best(layout,p,shared.sites),
                         reserved=current)
    return result
