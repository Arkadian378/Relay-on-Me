"""Local environment library and sequential MuJoCo batches."""
import hashlib
import json
import logging
import threading
from datetime import datetime, timezone
from types import SimpleNamespace

from relay_on_me.inspection02.environments import RADIO, build, manifest
from relay_on_me.inspection02.warehouse import ARCHIVE, BASE, WALLS, offline_scene
from relay_on_me.radio import Channel
from relay_on_me import ROOT


def initial(layout=None):
    """Nominal spawn poses and the first seeded measurement, before physics starts."""
    from relay_on_me.inspection02.mission import Radio, calibrate
    from relay_on_me.inspection02.physics import WHEEL_TORQUE_NM
    cfg = layout.spec["radio"] if layout else RADIO
    channel = layout.channel if layout else Channel(tuple(WALLS.values()))
    base = layout.base if layout else BASE
    fixed = calibrate(channel, layout)
    scout = layout.spawns["Scout"] if layout else (0,-.75,0)
    start = layout.spawns["Relay"] if layout else (0,.75,0)
    site = layout.fixed_xy if layout and layout.perimeter else (fixed,.75)
    def row(relay):
        radio = Radio(channel, cfg["seed"], cfg["sigma"], cfg["loss"], base)
        return dict(t=0, scout=scout, relay=relay, state="idle",
                    links=radio.sample(scout[:2], relay[:2]), scout_v=0, relay_v=0)
    return dict(start=row(start), fixed=row((*site,start[2])), radio=cfg, wheel_torque_nm=WHEEL_TORQUE_NM)


def stamp():
    return datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S%fZ")


def write(path, data):
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps(data, allow_nan=False, indent=2), encoding="utf-8")
    tmp.replace(path)


def key(spec):
    # Browser JSON drops the fractional part of whole numbers.
    def canonical(value):
        if isinstance(value, dict):
            return {k:canonical(v) for k,v in value.items()}
        if isinstance(value, list):
            return [canonical(v) for v in value]
        return int(value) if isinstance(value,float) and value.is_integer() else value
    return hashlib.sha256(json.dumps(canonical(spec), sort_keys=True).encode()).hexdigest()[:16]


def metrics(summary):
    events = list(summary["events"].values())
    receivers = summary.get("peer_protocol", {}).get("receivers", {})
    latencies = [e["latency_s"] for e in events if "confirmed" in e]
    return dict(outcome=summary["outcome"], elapsed_s=summary["elapsed_s"],
                scout_peer_fresh=receivers.get("Scout", {}).get("fresh_fraction"),
                relay_peer_fresh=receivers.get("Relay", {}).get("fresh_fraction"),
                acks=len(latencies), on_site=sum(bool(e.get("ack_at_panel")) for e in events),
                latency_s=round(sum(latencies)/len(latencies),3) if latencies else None,
                coverage=summary["coverage"]["above_threshold_fraction"],
                outage_s=summary["coverage"]["longest_below_threshold_s"],
                scout_m=round(summary["distance_m"]["Scout"],3),
                relay_m=round(summary["distance_m"]["Relay"],3))


class MapLibrary:
    def __init__(self, recordings, single=False):
        self.recordings = recordings
        self.root = recordings.parent/"environments"
        self.favorites = self.root/"favorites.json"
        self.single = single
        self.history = self.root/("missions" if single else "batches")
        self.samples, self.events = [], {}
        self._reports = {}
        self.cancel = threading.Event()
        self.lock = threading.Lock()
        self.job = dict(status="idle", rows=[], total=0)
        self.thread = None
        latest = max(self.history.glob("*.json"), default=None)
        if latest:
            try:
                self.job = json.loads(latest.read_text(encoding="utf-8"))
                if self.job["status"] in ("running","stopping"):
                    self.job["status"] = "interrupted"
            except (OSError, ValueError, KeyError):
                self.job = dict(status="idle", rows=[], total=0)

    def saved(self):
        if not self.favorites.exists():
            return {}
        return json.loads(self.favorites.read_text(encoding="utf-8"))

    def catalog(self):
        return dict(manifest=manifest(), manifest_v2=manifest(2), favorites=self.saved(), job=self.status())

    def origins(self):
        """Associate archived recordings with their actual job, including older batches."""
        result = {}
        for path in self.history.glob("*.json"):
            try:
                modified = path.stat().st_mtime_ns
                if self._reports.get(path, (None,))[0] != modified:
                    report = json.loads(path.read_text(encoding="utf-8"))
                    ids = [row["replay"] for row in report["rows"] if isinstance(row.get("replay"), str)]
                    self._reports[path] = modified, ids
                origin = dict(kind="mission" if self.single else "benchmark", job=path.stem)
                result.update(dict.fromkeys(self._reports[path][1], origin))
            except (OSError, ValueError, KeyError, TypeError, AttributeError):
                continue
        return result

    def status(self):
        with self.lock:
            return dict(self.job, rows=list(self.job["rows"]))

    def observe(self, sample, events):
        with self.lock:
            self.samples.append(sample)
            self.events = {name:dict(e) for name,e in events.items()}

    def progress(self, job_id, offset):
        with self.lock:
            if job_id != self.job.get("id") or not 0 <= offset <= len(self.samples):
                raise ValueError("Mission unavailable")
            return dict(self.job, rows=list(self.job["rows"]),
                        samples=self.samples[offset:], events=self.events)

    def action(self, name, data):
        if not isinstance(data, dict):
            raise ValueError("Expected map parameters")
        if name == "preview":
            from relay_on_me.inspection02.publication import geometry_id
            layout = build(data)
            return dict(layout.preview(), initial=initial(layout), geometry_id=geometry_id(layout))
        if name in ("save","remove"):
            saved = self.saved()
            if name == "save":
                spec = build(data["spec"]).spec
                label = data["name"].strip()
                if not 1 <= len(label) <= 60:
                    raise ValueError("Choose a name of 1–60 characters")
                ident = key(spec)
                if any(k != ident and f["name"] == label for k,f in saved.items()):
                    raise ValueError("Choose a different favorite name")
                saved[ident] = dict(name=label, spec=spec)
            else:
                saved.pop(data["id"],None)
            write(self.favorites,saved)
            return saved
        if name == "start":
            return self.start(data)
        if name == "cancel":
            with self.lock:
                if self.job["status"] == "running":
                    self.cancel.set()
                    self.job["status"] = "stopping"
            return self.status()
        raise ValueError("Unknown environment operation")

    def start(self, data):
        from relay_on_me.inspection02.mission import METHODS
        if self.thread and self.thread.is_alive():
            raise ValueError("A mission is already running" if self.single else "A batch is already running")
        if not isinstance(data["maps"],list) or not 1<=len(data["maps"])<=160:
            raise ValueError("Choose 1–160 maps")
        if type(data["depart"]) is not bool or not isinstance(data["methods"],list):
            raise ValueError("Invalid run settings")
        methods = [m for m in METHODS if m in data["methods"]]
        if not methods:
            raise ValueError("Select at least one strategy")
        if data["depart"] and "direct" in methods:
            methods.remove("direct")
            if "return" not in methods:
                methods.insert(0,"return")
        if self.single and (len(data["maps"]) != 1 or len(data["methods"]) != 1):
            raise ValueError("Select one map and strategy")
        maps = [None if self.single and item == {} else build(item) for item in data["maps"]]
        specs = [m.spec if m else {} for m in maps]
        if len({key(s) for s in specs}) != len(maps):
            raise ValueError("Remove duplicate environments")
        job_id = stamp()
        write(self.root/"configs"/(job_id+".json"),dict(maps=specs,
              methods=methods,depart=data["depart"]))
        self.job = dict(id=job_id, status="running", total=len(maps)*len(methods),
                        rows=[], current="", depart=data["depart"], methods=methods)
        self.samples, self.events = [], {}
        write(self.history/(job_id+".json"), self.job)
        self.cancel.clear()
        self.thread = threading.Thread(target=self._run, args=(maps,methods,data["depart"]),
                                       daemon=True, name="map-benchmark")
        self.thread.start()
        return self.status()

    def _run(self, maps, methods, depart):
        # The worker owns a separate model, data and rendering context. Manual
        # control stays on the server thread and never shares an OpenGL context.
        from contextlib import ExitStack
        import mujoco as mj
        from relay_on_me.local_motion import load_scene
        from relay_on_me.inspection02.mission import calibrate, run

        output = self.history/(self.job["id"]+".json")
        try:
            for layout in maps:
                if self.cancel.is_set():
                    break
                spec = layout.spec if layout else dict(family="inspection02", seed=None,
                                                        split="original", radio=RADIO)
                channel = layout.channel if layout else Channel(tuple(WALLS.values()))
                radio = spec["radio"]
                args = SimpleNamespace(seed=radio["seed"], sigma=radio["sigma"], loss=radio["loss"],
                                       depart=depart, from_playground=not layout and not ARCHIVE.exists())
                folder = self.recordings / f"{args.seed}-{stamp()}"
                folder.mkdir(parents=True)
                fixed = calibrate(channel,layout)
                with ExitStack() as stack:
                    renderer = None
                    for method in methods:
                        if self.cancel.is_set():
                            break
                        row = dict(family=spec["family"], map_seed=spec["seed"], split=spec["split"],
                                   config=key(spec), radio_seed=args.seed, wall_db=radio["wall_db"],
                                   method=method, depart=depart or method=="return")
                        if spec.get("version")==2:
                            row.update(version=2,shape=spec["shape"])
                        with self.lock:
                            self.job["current"] = f"{spec['family']} · {spec['seed']} · {method}"
                        try:
                            if renderer is None:
                                source = layout.scene() if layout else ARCHIVE
                                if args.from_playground:
                                    source = offline_scene(ROOT/".dist"/"scene.zip")
                                model, prefixes = load_scene(source)
                                renderer = stack.enter_context(mj.Renderer(model,height=480,width=640))
                            summary = run(model,prefixes,renderer,method,args,channel,
                                          fixed,folder/method,layout,self.observe if self.single else None)
                            if self.single:
                                # Final retry counters are added after the last physics step.
                                with self.lock:
                                    self.events = summary["events"]
                            row.update(metrics(summary), replay=f"{folder.name}/{method}")
                        except Exception as exc:
                            logging.exception("Map run failed")
                            row.update(outcome="error",error=type(exc).__name__)
                        with self.lock:
                            self.job["rows"].append(row)
                        write(output,self.status())
            status = "cancelled" if self.cancel.is_set() else "complete"
        except Exception:
            logging.exception("Batch interrupted")
            status = "failed"
        with self.lock:
            self.job.update(status=status,current="")
        write(output,self.status())

