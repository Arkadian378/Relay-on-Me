"""Reproducible, editable local maps shared by MuJoCo, radio and the viewer."""
import heapq
import math
import random

from relay_on_me import ROOT
from relay_on_me.inspection02.warehouse import ARCHIVE, boxes, offline_scene
from relay_on_me.radio import Channel, crosses

FAMILIES = ("warehouse", "labyrinth", "industrial", "office", "open_field")
SPLITS = {"train": 20, "eval": 4, "test": 6, "ood": 2}  # per family
RADIO = {"seed": 7, "wall_db": 38, "sigma": 2, "loss": .02,
         "reference_dbm": -39, "exponent": 2.2, "midpoint_dbm": -72}
X0, Y1 = -1.5, 1.5
LANE = -.75
CLEARANCE = .37


def number(v, low, high, label, integer=False):
    if (type(v) not in (int, float) or not low <= v <= high
            or (integer and int(v) != v)):
        raise ValueError(f"{label} must be between {low} and {high}")
    return int(v) if integer else round(float(v), 4)


def radio_config(raw):
    if not isinstance(raw, dict):
        raise ValueError("Invalid radio configuration")
    cfg = {**RADIO, **raw}
    return dict(seed=number(cfg["seed"], 0, 2147483647, "Radio seed", True),
                wall_db=number(cfg["wall_db"], 0, 100, "Wall attenuation"),
                sigma=number(cfg["sigma"], 0, 20, "Shadowing"),
                loss=number(cfg["loss"], 0, 1, "Loss"),
                reference_dbm=number(cfg["reference_dbm"], -90, -10, "Power at 1 m"),
                exponent=number(cfg["exponent"], 1, 5, "Path loss exponent"),
                midpoint_dbm=number(cfg["midpoint_dbm"], -110, -30, "Threshold"))


SHAPES = ("rectangle", "square", "l", "u", "t", "irregular", "rooms")


def manifest(version=1):
    if version == 2:
        return [dict(version=2, family=family, split=split, seed=500000+100000*s+1000*f+i,
                     shape=SHAPES[5+i] if split=="ood" else SHAPES[(i+f+s)%5])
                for s, (split,count) in enumerate(SPLITS.items())
                for f, family in enumerate(FAMILIES) for i in range(count)]
    if version != 1:
        raise ValueError("Unsupported generator")
    return [dict(family=family, split=split, seed=100000*(s+1)+1000*f+i)
            for s, (split, count) in enumerate(SPLITS.items())
            for f, family in enumerate(FAMILIES) for i in range(count)]


def generate(family, seed, split="custom", radio=None, width=None, depth=None, density=3,
             *, version=1, shape="rectangle"):
    """Official split membership fixes geometry. Custom seeds are a separate namespace."""
    if version != 1:
        return build(dict(version=version, family=family, seed=seed, split=split, radio=radio or {},
                          width=width, depth=depth, density=density, shape=shape))
    if family not in FAMILIES:
        raise ValueError("Unknown environment family")
    seed = number(seed, 0, 2147483647, "Map seed", True)
    if split != "custom":
        if dict(family=family, seed=seed, split=split) not in manifest():
            raise ValueError("Select a seed from the split manifest")
        width = depth = None
        density = 3
    rng = random.Random(f"relay-map-v1/{split}/{family}/{seed}")
    ood = split == "ood"
    default_w = rng.uniform(12.6, 14) if ood else rng.uniform(10.3, 12.1)
    default_d = rng.uniform(8.1, 9.2) if ood else rng.uniform(6.6, 7.7)
    w = number(round(default_w, 2) if width is None else width, 10, 14, "Width")
    d = number(round(default_d, 2) if depth is None else depth, 6.4, 9.5, "Depth")
    density = number(density, 1, 5, "Density", True)
    right, bottom = X0+w, Y1-d
    base = [-1.0, round(rng.uniform(-.22, .97), 2)]
    radio = radio_config(radio or {})
    for _ in range(60):
        walls, panels = [], {}
        span = right/3
        edges = [0, span+rng.uniform(-.22, .22), 2*span+rng.uniform(-.22, .22), right]
        def add(x, y, b, length, h=1.6):
            walls.append([round(n, 3) for n in (x, y, b, length, h)])
        for i, key in enumerate("ABC"):
            l, r = edges[i:i+2]
            mid = (l+r)/2
            px = round(mid+rng.uniform(-.31, .31), 2)
            py = round(bottom+rng.uniform(1.02, 1.25 if family=="labyrinth" else 1.42), 2)
            panels[key] = [px, py]
            top = -rng.uniform(1.23, 1.66)
            if family in ("warehouse", "office", "labyrinth"):
                thick = .12+.045*density if family == "warehouse" else .15
                add(l, (bottom+top)/2, thick, top-bottom, 1.8)
            if family == "warehouse":
                if density >= 4:
                    add(l+.37, (top+py)/2, .26, .78, 1.05)
            elif family == "labyrinth":
                side = rng.choice((-1, 1))
                n = (3 if ood else 2) if density >= 3 else 1
                for j in range(n):
                    y = -1.41+(py+2.55)*(j/max(1,n-1))
                    length = (r-l)*rng.uniform(.37,.45)+.04*(density-3)
                    start = l+.08 if side < 0 else r-length-(.08 if i<2 else .09)
                    add(start+length/2,y,length,.13)
                    side *= -1
            elif family == "industrial":
                side = rng.choice((-1,1))
                for j in range(1+density//2+int(ood)):
                    x = mid+side*(-1)**j*rng.uniform(.52,(r-l)/2-.5)
                    y = rng.uniform(-2.04,-1.74) if j<2 else py+.92
                    add(x,y,rng.uniform(.44,.88),rng.uniform(.46,.72),rng.uniform(.72,1.9))
            elif family == "office":
                gap = 1.56-.105*density
                door = mid+rng.uniform(-.43,.43)
                for a,b in [(l+.08,door-gap/2),(door+gap/2,r-.09)]:
                    add((a+b)/2,top,b-a,.16,1.9)
                if density>=3:
                    add(l+.43,py+.44,.48,.64,.78)
        if family=="open_field":
            for j in range(max(1,density-1)+int(ood)):
                add(rng.uniform(.25,right-.65),rng.uniform(bottom+1.9,-1.7),
                    rng.uniform(.26,.65),rng.uniform(.26,.7),rng.uniform(.6,1.35))
        if ood:
            # Wider, deeper sites with an extra obstruction in the west service area.
            add(-.87,bottom+1,.48,1.52,1.95)
        spec = dict(version=1, family=family, seed=seed, split=split, width=w, depth=d,
                    density=density, base=base, panels=panels, obstacles=walls, radio=radio)
        try:
            return Layout(spec)
        except ValueError:
            continue
    raise ValueError("No accessible layout for these parameters. Try another seed.")


def route(start, goal, obstacles, right, bottom):
    """Shortest visible polyline via corners of clearance-expanded obstacles."""
    padded = [(x,y,w+2*CLEARANCE,d+2*CLEARANCE) for x,y,w,d,*_ in obstacles]
    def valid(p):
        x,y = p
        return (-1.02 <= x <= right-.48 and bottom+.48 <= y <= LANE and
                not any(abs(x-a)<w/2 and abs(y-b)<d/2 for a,b,w,d in padded))
    if not valid(start) or not valid(goal):
        raise ValueError("A panel approach is blocked")
    def visible(a,b):
        return not any(crosses(a,b,wall) for wall in padded)
    if visible(start,goal):
        return [start,goal]
    corners = [(x+i*(w/2+.015),y+j*(d/2+.015)) for x,y,w,d in padded
               for i in (-1,1) for j in (-1,1)]
    points = [goal]+[p for p in corners if valid(p)]
    queue, best = [(0,start,[start])], {start:0}
    while queue:
        cost, here, path = heapq.heappop(queue)
        if cost>best[here]:
            continue
        if here==goal:
            return path
        for p in points:
            dist = cost+math.dist(here,p)
            if dist<best.get(p,math.inf) and visible(here,p):
                best[p] = dist
                heapq.heappush(queue,(dist,p,path+[p]))
    raise ValueError("No safe route to a panel. Leave at least 0.8 m of passage.")


class Layout:
    spawns = {"Scout": (0, LANE, 0), "Relay": (0, .75, 0)}
    perimeter = None

    def __init__(self, spec):
        self.spec = spec
        self.base = tuple(spec["base"])
        self.panels = {k:tuple(spec["panels"][k]) for k in "ABC"}
        w,d = spec["width"],spec["depth"]
        right,bottom = X0+w,Y1-d
        self.max_x = round(right-.5,3)
        self.bounds = (X0,bottom,right,Y1)
        self.walls = {
            "North":(X0+w/2,Y1,w+.16,.16,1.3), "South":(X0+w/2,bottom,w+.16,.16,1.3),
            "West":(X0,Y1-d/2,.16,d-.16,1.3), "East":(right,Y1-d/2,.16,d-.16,1.3),
        }
        obs = spec["obstacles"]
        blocks = []
        for i,(x,y,b,length,h) in enumerate(obs):
            if (x-b/2<X0+.075 or x+b/2>right-.075 or y-length/2<bottom-.003
                    or y+length/2>-1.16):
                raise ValueError("Keep obstacles inside the site and below the departure lane")
            if any(abs(x-a)<(b+u)/2-.005 and abs(y-c)<(length+v)/2-.005
                   for a,c,u,v,*_ in blocks):
                raise ValueError("Obstacles overlap")
            blocks.append((x,y,b,length,h))
            self.walls[f"Obstacle {i+1}"] = blocks[-1]
        for x,y in self.panels.values():
            if not (.5<=x<=right-.6 and bottom+1<=y<=-2.0):
                raise ValueError("Panels need room for the camera and a south-facing approach")
            if any(abs(x-a)<.49+b/2 and y-.9<c+length/2 and y+.55>c-length/2
                   for a,c,b,length,*_ in blocks):
                raise ValueError("Keep panel faces and approaches clear")
            blocks.append((x,y-.68,.85,.39,1.15))
        self.routes = {}
        for k,(x,y) in self.panels.items():
            path = route((x,LANE),(x,y+.53),blocks,right,bottom)
            self.routes[k] = path+[(x,y)]
        self.boxes = list(boxes(self.walls,self.base,self.panels))
        cfg = spec["radio"]
        self.channel = Channel(tuple(self.walls.values()), **{k:cfg[k] for k in
            ("wall_db","reference_dbm","exponent","midpoint_dbm")})

    def scene(self):
        return offline_scene(ARCHIVE if ARCHIVE.exists() else ROOT/".dist"/"scene.zip",self.boxes)

    def geometry(self):
        return dict(bounds=self.bounds,base=self.base,panels=self.panels,boxes=self.boxes,
                    routes=self.routes,spec=self.spec)

    def preview(self):
        from relay_on_me.inspection02.mission import calibrate
        fx = calibrate(self.channel,self)
        relay = self.fixed_xy if self.perimeter else (fx,.75)
        rb = self.channel.link(relay,self.base)
        left,bottom,right,top = self.bounds
        nx,ny = 64,40
        grid = []
        for j in range(ny):
            for i in range(nx):
                point = (left+(i+.5)*(right-left)/nx, bottom+(j+.5)*(top-bottom)/ny)
                if self.perimeter and not self.inside(point):
                    grid.append(None)
                    continue
                direct = self.channel.link(point,self.base)["dbm"]
                via = min(self.channel.link(point,relay)["dbm"],rb["dbm"])
                grid.append([round(direct,1),round(via,1)])
        return dict(**self.geometry(), fixed_x=fx, fixed_xy=relay, heat=dict(nx=nx,ny=ny,grid=grid))


def build(raw):
    """Validate all browser input. Reserved split layouts can only be regenerated."""
    if not isinstance(raw,dict) or raw.get("version",1) not in (1,2):
        raise ValueError("Unsupported environment configuration")
    family,seed = raw["family"],number(raw["seed"],0,2147483647,"Map seed",True)
    if family not in FAMILIES:
        raise ValueError("Unknown environment family")
    split = raw.get("split","custom")
    cfg = radio_config(raw.get("radio",{}))
    if raw.get("version")==2:
        from .environments_v2 import build_v2
        return build_v2(raw, family, seed, split, cfg)
    if split!="custom" or "obstacles" not in raw:
        return generate(family,seed,split,cfg,raw.get("width"),raw.get("depth"),raw.get("density",3))
    if not isinstance(raw["obstacles"],list) or len(raw["obstacles"])>40:
        raise ValueError("Maximum 40 obstacles")
    def pair(values):
        x,y = values
        return [number(x,-2,14,"X"),number(y,-10,2,"Y")]
    bx,by = pair(raw["base"])
    if not (-1.14<=bx<=-.65 and -.95<=by<=1.12):
        raise ValueError("Base must be inside the west service strip")
    blocks = [[*pair([x,y]),number(w,.08,14,"Width"),number(d,.08,10,"Depth"),
               number(h,.2,3,"Height")] for x,y,w,d,h in raw["obstacles"]]
    return Layout(dict(family=family,seed=seed,split="custom",version=1,
                       width=number(raw["width"],10,14,"Width"),depth=number(raw["depth"],6.4,9.5,"Depth"),
                       density=number(raw.get("density",3),1,5,"Density",True),base=[bx,by],
                       panels={k:pair(raw["panels"][k]) for k in "ABC"},obstacles=blocks,radio=cfg))
