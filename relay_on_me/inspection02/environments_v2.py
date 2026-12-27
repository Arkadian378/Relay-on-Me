"""Versioned floor plans. All coordinates and clearances are in metres."""
import heapq
import math
import random
from collections import deque
from itertools import pairwise

from .environments import Layout, SHAPES, X0, Y1, manifest, number
from .warehouse import boxes
from relay_on_me.radio import Channel, crosses

# Clockwise outlines in local coordinates, with the origin at the north-west corner.
OUTLINES = {
    "rectangle": [(0,0),(1,0),(1,1),(0,1)],
    "l": [(0,0),(.52,0),(.52,.46),(1,.46),(1,1),(0,1)],
    "u": [(0,0),(.34,0),(.34,.55),(.66,.55),(.66,0),(1,0),(1,1),(0,1)],
    "t": [(0,0),(1,0),(1,.45),(.7,.45),(.7,1),(.3,1),(.3,.45),(0,.45)],
    "irregular": [(0,0),(.38,0),(.38,.24),(.64,.24),(.64,0),(1,0),
                  (1,.56),(.83,.56),(.83,1),(.25,1),(.25,.78),(0,.78)],
}
STEP = .32
CLEAR = .405


def overlaps(a, b, margin=0):
    return abs(a[0]-b[0]) < (a[2]+b[2])/2+margin and abs(a[1]-b[1]) < (a[3]+b[3])/2+margin


def panel_box(point):
    x, y = point
    return x, y-.685, .85, .39


def point_distance(p, a, b):
    dx, dy = b[0]-a[0], b[1]-a[1]
    t = ((p[0]-a[0])*dx+(p[1]-a[1])*dy)/(dx*dx+dy*dy or 1)
    t = min(1, max(0, t))
    return math.hypot(p[0]-a[0]-t*dx, p[1]-a[1]-t*dy)


def expand(blocks):
    return [(x,y,w+2*CLEAR,d+2*CLEAR) for x,y,w,d,*_ in blocks]


class Site:
    def __init__(self, spec):
        w, d = spec["width"], spec["depth"]
        self.bounds = (X0, Y1-d, X0+w, Y1)
        outline = OUTLINES.get(spec["shape"], OUTLINES["rectangle"])
        self.perimeter = [(round(X0+x*w,4), round(Y1-y*d,4)) for x,y in outline]
        self.edges = list(pairwise(self.perimeter+[self.perimeter[0]]))
        self.walls = {f"Boundary {i}": ((a+x)/2,(b+y)/2,abs(x-a)+.16,abs(y-b)+.16,1.3)
                      for i, ((a,b),(x,y)) in enumerate(self.edges, 1)}
        if spec["shape"] == "rooms":
            for i, ratio in enumerate((.33,.67)):
                x = X0+w*ratio
                door = Y1-d*(.33 if i==0 else .67)
                for j,(lo,hi) in enumerate(((Y1-d,door-.82),(door+.82,Y1))):
                    self.walls[f"Divider {2*i+j+1}"] = (x,(lo+hi)/2,.16,hi-lo,1.8)

    def inside(self, point):
        x,y = point[:2]
        return sum(a>x and (b>y)!=(d>y) for (a,b),(_,d) in self.edges)%2 == 1

    def fits(self, box, blocks, margin=.01):
        return self.inside(box) and not any(overlaps(box,b,margin) for b in blocks)


class Navigation:
    """Visibility paths around inflated boxes, including the edges of concave sites."""
    def __init__(self, site, blocks):
        self.site = site
        self.blocks = expand(blocks)
        self.corners = [(a,b) for x,y,w,d in self.blocks
                        for a in (x-w/2-.025,x+w/2+.025) for b in (y-d/2-.025,y+d/2+.025)
                        if self.free((a,b))]

    def free(self, p):
        return self.site.fits((*p,0,0),self.blocks,0)

    def clear(self, a, b):
        return not any(crosses(a,b,box) for box in self.blocks)

    def path(self, start, end):
        if not self.free(start) or not self.free(end):
            raise ValueError("Blocked start or inspection approach")
        queue, best = [(0,0,start,[start])], {start:0}
        while queue:
            _, cost, here, path = heapq.heappop(queue)
            if cost > best[here]:
                continue
            if self.clear(here,end):
                return path+[end]
            for p in self.corners:
                dist = cost+math.dist(here,p)
                if dist < best.get(p,math.inf) and self.clear(here,p):
                    best[p] = dist
                    heapq.heappush(queue,(dist+math.dist(p,end),dist,p,path+[p]))
        raise ValueError("No accessible route. Leave space around the Relay and panel approaches.")


class RelayGrid:
    """Connected component of the Relay spawn, keeping clear of the entire Scout route."""
    def __init__(self, start, blocks, segments):
        padded = expand(blocks)
        self.segments = segments
        self.parent = {start:None}
        self.sites = [start]
        queue = deque([(0,0,start)])
        seen = {(0,0)}
        while queue:
            i,j,here = queue.popleft()
            for u,v in ((i+1,j),(i-1,j),(i,j+1),(i,j-1)):
                if (u,v) in seen:
                    continue
                seen.add((u,v))
                p = (round(start[0]+u*STEP,4), round(start[1]+v*STEP,4))
                # Padded obstacles are thicker than STEP in both axes.
                if any(abs(p[0]-x)<=w/2 and abs(p[1]-y)<=d/2 for x,y,w,d in padded):
                    continue
                if any(point_distance(p,a,b)<.82 for a,b in segments):
                    continue
                self.parent[p] = here
                queue.append((u,v,p))
                if u%2==0 and v%2==0:
                    self.sites.append(p)
        if len(self.sites)<3:
            raise ValueError("Leave more space for the Relay to manoeuvre")
        self.padded = padded

    def clear(self, a, b):
        if any(crosses(a,b,box) for box in self.padded):
            return False
        for c,d in self.segments:
            if min(point_distance(c,a,b),point_distance(d,a,b),
                   point_distance(a,c,d),point_distance(b,c,d)) < .78:
                return False
            if crosses_segments(a,b,c,d):
                return False
        return True

    def path(self, start, goal):
        def branch(p):
            result = []
            while p is not None:
                result.append(p)
                p = self.parent[p]
            return result
        points = branch(start)+branch(goal)[::-1]
        path = [start]
        while path[-1]!=goal:
            i = len(points)-1
            while i>1 and not self.clear(path[-1],points[i]):
                i -= 1
            path.append(points[i])
            points = points[i:]
        return path


def crosses_segments(a,b,c,d):
    def side(p,q,r):
        return (q[0]-p[0])*(r[1]-p[1])-(q[1]-p[1])*(r[0]-p[0])
    return side(a,b,c)*side(a,b,d)<0 and side(c,d,a)*side(c,d,b)<0


class LayoutV2(Site, Layout):
    def __init__(self, spec):
        super().__init__(spec)
        self.spec = spec
        self.base = tuple(spec["base"])
        self.spawns = {k:tuple(v) for k,v in spec["spawns"].items()}
        self.panels = {k:tuple(spec["panels"][k]) for k in "ABC"}
        self._add_obstacles(spec["obstacles"])
        blocks = list(self.walls.values())
        for box in [(*self.base,.38,.42), *map(panel_box,self.panels.values())]:
            if not self.fits(box, blocks):
                raise ValueError("Base or panel overlaps a wall or another object")
            blocks.append(box)
        scout,relay = (self.spawns[r][:2] for r in ("Scout","Relay"))
        if not self.fits((*relay,2*CLEAR,2*CLEAR),blocks):
            raise ValueError("Blocked Relay spawn")
        nav = Navigation(self,blocks+[(*relay,.88,.88)])
        self.routes = {}
        here = scout
        for key,(x,y) in self.panels.items():
            stage = (x,y+.62)
            if not nav.free((x,y)) or not nav.clear(stage,(x,y)):
                raise ValueError("Keep panel faces and approaches clear")
            self.routes[key] = nav.path(here,stage)+[(x,y)]
            here = stage
        self.home = nav.path(here,scout)
        segments = [seg for path in [*self.routes.values(),self.home] for seg in pairwise(path)]
        self.grid = RelayGrid(relay,blocks,segments)
        self.boxes = list(boxes(self.walls,self.base,self.panels))
        cfg = spec["radio"]
        self.channel = Channel(tuple(self.walls.values()), **{k:cfg[k] for k in
            ("wall_db","reference_dbm","exponent","midpoint_dbm")})
        self.calibrate()

    def _add_obstacles(self, obstacles):
        for i,box in enumerate(obstacles,1):
            if not self.fits(box, self.walls.values()):
                raise ValueError("Keep obstacles separate and inside the perimeter")
            self.walls[f"Obstacle {i}"] = tuple(box)

    def calibrate(self):
        # Offline nominal scores. The probe never sees the live position of the Scout.
        def score(p):
            back = self.channel.link(p,self.base)["dbm"]
            return [min(back,self.channel.link(p,q)["dbm"]) for q in self.panels.values()]
        scores = {p:score(p) for p in self.grid.sites}
        self.coverage = {
            name: dict(total=len(scores), viable=sum(v>=self.channel.midpoint_dbm for v in levels),
                       best_dbm=max(levels))
            for name,levels in zip(self.panels,zip(*scores.values()))
        }
        self.fixed_xy = max(scores,key=lambda p:(min(scores[p]),sum(scores[p])))
        self.probes = list(dict.fromkeys([self.fixed_xy]+[
            max(scores,key=lambda p:scores[p][i]) for i in range(3)]))
        if len(self.probes)==1:
            self.probes.append(max(scores,key=lambda p:math.dist(self.fixed_xy,p)))
        self.deploy = self.grid.path(self.spawns["Relay"][:2],self.fixed_xy)

    def place(self, data, prefixes, fixed=False):
        for role,(x,y,yaw) in self.spawns.items():
            q = data.joint(prefixes[role]+"spawn").qpos
            q[:2] = self.fixed_xy if fixed and role=="Relay" else (x,y)
            q[3:7] = (math.cos(yaw/2),0,0,math.sin(yaw/2))

    def preview(self):
        return dict(**super().preview(), relay_coverage=self.coverage)

    def geometry(self):
        return dict(**super().geometry(), perimeter=self.perimeter, deploy=self.deploy,
                    home=self.home, spawns=self.spawns)


def populate(spec, rng):
    site = Site(spec)
    left,bottom,right,top = site.bounds
    blocks = list(site.walls.values())

    def pick(w,d,rank=None,allow=None):
        options = []
        for _ in range(90):
            p = [round(rng.uniform(left,right),3),round(rng.uniform(bottom,top),3)]
            box = (*p,w,d)
            if site.fits(box,blocks,.08) and (allow is None or allow(box)):
                if rank is None:
                    return p
                options.append(p)
                if len(options)>=12:
                    break
        if not options:
            raise ValueError("No free placement")
        return max(options,key=rank)

    base = pick(.65,.65)
    blocks.append((*base,.5,.5))
    spawns = {}
    for role in ("Relay","Scout"):
        p = pick(1.3,1.3,lambda q:-abs(math.dist(q,base)-1.9))
        if any(crosses(p,base,wall) for wall in site.walls.values()):
            raise ValueError("Obstructed initial link to base")
        yaw = round(rng.uniform(-math.pi,math.pi),4)
        spawns[role] = [*p,max(-3.1415,min(3.1415,yaw))]
        blocks.append((*p,1.6,1.6))
    positions = []
    for _ in range(3):
        x,y = pick(1.34,2.38,lambda q:min(math.dist(q,r) for r in [base,*positions]))
        blocks.append((x,y,1.34,2.38))
        positions.append([x,round(y-.08,3)])
    panels = {}
    here = spawns["Scout"][:2]
    for name in "ABC":
        here = min(positions,key=lambda p:math.dist(p,here))
        panels[name] = here
        positions.remove(here)

    walls = []
    n = spec["density"]
    family = spec["family"]
    horizontal = rng.choice((True,False))
    def visible_start(box):
        return not any(crosses(spawn[:2],base,box) for spawn in spawns.values())

    for i in range((max(1,n-1) if family=="open_field" else n+2)+int(spec["split"]=="ood")):
        if family=="warehouse":
            w,d,h = .48,rng.uniform(1.55,3.2),1.85
        elif family=="labyrinth":
            w,d,h = .16,rng.uniform(2.1,3.8),1.8
            horizontal = not horizontal
        elif family=="industrial":
            w,d,h = rng.uniform(.72,1.55),rng.uniform(.68,1.44),rng.uniform(.85,2.5)
        elif family=="office":
            w,d,h = (.68,1.25,.78) if i%2 else (.14,2.3,1.9)
            horizontal = rng.choice((True,False))
        else:
            w,d,h = .43,.48,.7
        if horizontal:
            w,d = d,w
        for scale in (1,.72,.48):
            try:
                w1,d1 = max(.1,round(w*scale,3)),max(.1,round(d*scale,3))
                box = [*pick(w1,d1,allow=visible_start),w1,d1,round(h,3)]
                walls.append(box)
                blocks.append(box)
                break
            except ValueError:
                continue
        else:
            raise ValueError("Insufficient space for this density")
    return dict(spec,base=base,spawns=spawns,panels=panels,obstacles=walls)


def build_v2(raw, family, seed, split, radio):
    if split!="custom":
        raw = next((r for r in manifest(2) if (r["family"],r["seed"],r["split"])==
                    (family,seed,split)),None)
        if raw is None:
            raise ValueError("Select a seed from the v2 split manifest")
    shape = raw.get("shape","rectangle")
    if shape not in SHAPES:
        raise ValueError("Unknown perimeter")
    rng = random.Random(f"relay-map-v2/{split}/{family}/{shape}/{seed}")
    ood = split=="ood"
    width = round(rng.uniform(14,16) if ood else rng.uniform(10.5,13.8),2)
    depth = round(rng.uniform(11,13) if ood else rng.uniform(8.5,10.5),2)
    w = number(width if raw.get("width") is None else raw["width"],10,16,"Width")
    if shape=="square":
        depth = w
    d = number(depth if raw.get("depth") is None else raw["depth"],8,16,"Depth")
    if shape=="square" and w!=d:
        raise ValueError("A square must have equal sides")
    spec = dict(version=2,family=family,seed=seed,split=split,shape=shape,width=w,depth=d,
                density=number(raw.get("density",3),1,5,"Density",True),radio=radio)
    if "obstacles" not in raw:
        for _ in range(240):
            try:
                return LayoutV2(populate(spec,rng))
            except ValueError:
                continue
        raise ValueError("Cannot fit this layout. Increase dimensions or reduce density.")
    if not isinstance(raw["obstacles"],list) or len(raw["obstacles"])>40:
        raise ValueError("Maximum 40 obstacles")

    def point(x,y):
        return [number(x,X0,X0+w,"X"),number(y,Y1-d,Y1,"Y")]

    def spawn(x,y,yaw):
        return [*point(x,y),number(yaw,-3.1416,3.1416,"Heading")]

    return LayoutV2(dict(spec,base=point(*raw["base"]),
        panels={k:point(*raw["panels"][k]) for k in "ABC"},
        spawns={k:spawn(*raw["spawns"][k]) for k in ("Scout","Relay")},
        obstacles=[[*point(x,y),number(a,.08,16,"Width"),number(b,.08,16,"Depth"),
                    number(h,.2,3,"Height")] for x,y,a,b,h in raw["obstacles"]]))

