"""Serve Inspection 02 recordings and manual control on loopback only."""
import argparse
import json
import re
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path
from urllib.parse import parse_qsl, urlsplit
from zipfile import BadZipFile

from relay_on_me import ROOT
from relay_on_me.dashboard.feedback import LiveMonitor, latest_recording
from relay_on_me.dashboard.maps import MapLibrary, initial
from relay_on_me.dashboard.publications import Publications
from relay_on_me.dashboard.pilots import Pilots
from relay_on_me.dashboard.training import evaluation_file, monitor
from relay_on_me.inspection02.environments import Layout, build
from relay_on_me.inspection02.warehouse import ARCHIVE, BASE, PANELS, boxes

STATIC = Path(__file__).with_name("static")
RECORDINGS = ROOT / ".dist" / "inspection02"
TYPES = {".html": "text/html; charset=utf-8", ".css": "text/css", ".js": "text/javascript",
         ".svg": "image/svg+xml", ".ico": "image/x-icon", ".png": "image/png", ".woff2": "font/woff2"}
ROLES = ("Scout", "Relay")
ACTIONS = ("state", "reset", "stop", "forward", "backward", "left", "right")


def validate_trace(folder, summary):
    """Ignore incomplete runs without retaining the entire history in memory."""
    hz = summary["hz"]
    lines = (folder / "trace.jsonl").read_bytes().splitlines()
    if hz <= 0 or not lines or len(lines) != 1 + round(summary["elapsed_s"] * hz):
        raise ValueError("Incomplete recording")
    for i, line in enumerate(lines):
        row = json.loads(line)
        if (row["t"] != i / hz or len(row["scout"]) != 3 or len(row["relay"]) != 3
                or not {"state", "panel", "progress", "scout_v", "relay_v"} <= row.keys()
                or not all("dbm" in row["links"][k] for k in ("sr", "rb", "sb"))):
            raise ValueError("Incompatible trace")


def recordings(root, checked=None):
    """Only serve recorded paths from this index. Never resolve request IDs as paths."""
    runs = {}
    for path in sorted(root.glob("*/*/summary.json"),
                       key=lambda p: p.parent.parent.name.rsplit("-", 1)[-1], reverse=True):
        folder = path.parent
        try:
            if folder.resolve() != folder or any(p.is_symlink() for p in folder.iterdir()):
                continue
            summary = json.loads(path.read_text(encoding="utf-8"))
            if folder.name in ("state3", "vision4"):
                demo = summary["demo"]
                if (demo["live"] is not False or demo["physics"] != "local MuJoCo"
                        or demo["radio"] != "synthetic"
                        or demo["phase"] not in ("baseline", "after Scout", "after Relay")
                        or any(len(demo["start_xy"][r]) != 2 for r in ROLES)):
                    continue
            elif (folder.name not in ("direct", "return", "fixed", "deploy", "reactive")
                  or not isinstance(summary["depart_immediately"], bool) or "demo" in summary):
                continue
            if (not re.fullmatch(r"-?\d+-\d{8}T\d+Z", folder.parent.name)
                    or summary["method"] != folder.name
                    or not {"seed", "deadline_s", "outcome"} <= summary.keys()
                    or not {"wall_db", "midpoint_dbm"} <= summary["radio"].keys()
                    or not set(ROLES) <= summary["distance_m"].keys()
                    or not {"above_threshold_fraction", "below_threshold_s",
                            "longest_below_threshold_s"} <= summary["coverage"].keys()):
                continue
            for panel, event in summary["events"].items():
                if (panel not in PANELS or "capture" not in event
                        or not (folder / f"scout_{panel}.jpg").is_file()
                        or ("received" in event and not (folder / f"base_{panel}.jpg").is_file())):
                    raise ValueError("Missing or invalid inspection image")
            trace = (folder/"trace.jsonl").stat()
            signature = (trace.st_mtime_ns, trace.st_size, path.stat().st_mtime_ns)
            if checked is None or checked.get(folder) != signature:
                validate_trace(folder, summary)
                if checked is not None:
                    checked[folder] = signature
            key = folder.relative_to(root).as_posix()
            runs[key] = (dict(summary, id=key), folder)
        except (OSError, KeyError, TypeError, ValueError, AttributeError, ArithmeticError):
            # A local experiment may still be writing its files.
            continue
    return runs


class Dashboard(HTTPServer):
    """One thread owns both the MuJoCo state and its OpenGL context."""
    allow_reuse_address = False

    def __init__(self, port, root=RECORDINGS):
        super().__init__(("127.0.0.1", port), Handler)
        self.root = root.resolve()
        self.runs = None
        self.control = None
        self.monitor = None
        self.monitored_scene = None
        self.maps = MapLibrary(self.root)
        self.publications = Publications(self.maps.root)
        self.pilots = Pilots(self.root.parent/"runs", self.publications)
        self.mission = MapLibrary(self.root, single=True)
        self.checked = {}

    def controller(self):
        if self.control is None:
            from relay_on_me.inspection02.control import LocalControl
            self.control = LocalControl()
        return self.control

    def attach(self, ident):
        publication = self.publications.status(ident) if ident else None
        if publication and publication["status"] != "verified":
            raise ValueError("Publish and verify this environment first.")
        if self.monitor is not None and publication == self.monitored_scene:
            return
        monitor = LiveMonitor.connect(publication) if ident else None
        old = self.monitor
        self.monitor, self.monitored_scene = monitor, publication
        if old is not None:
            old.client.disconnect()

    def server_close(self):
        super().server_close()
        if hasattr(self, "pilots"):
            self.pilots.close()
        if hasattr(self, "publications"):
            self.publications.close()
        for worker in (getattr(self, "maps", None), getattr(self, "mission", None)):
            if worker and worker.thread:
                worker.cancel.set()
                worker.thread.join(timeout=15)
        if getattr(self, "monitor", None) is not None:
            self.monitor.client.disconnect()
            self.monitor = None
        if getattr(self, "control", None) is not None:
            self.control.close()
            self.control = None


class Handler(BaseHTTPRequestHandler):
    timeout = 1  # Discard idle browser preconnections on this single-threaded server.

    def send(self, data, kind="application/json", status=200):
        self.send_response(status)
        self.send_header("Content-Type", kind)
        self.send_header("Content-Length", str(len(data)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Cross-Origin-Resource-Policy", "same-origin")
        self.send_header("Content-Security-Policy",
                         "default-src 'self'; style-src 'self' 'unsafe-inline'; "
                         "img-src 'self' data: blob:; frame-ancestors 'none'; base-uri 'none'")
        self.end_headers()
        self.wfile.write(data)

    def json(self, data, status=200):
        self.send(json.dumps(data, allow_nan=False).encode(), status=status)

    def dispatch(self):
        host = self.headers.get("Host")
        port = self.server.server_port
        if host not in (f"127.0.0.1:{port}", f"localhost:{port}"):
            return self.json({"error": "Invalid local host"}, 403)
        try:
            url = urlsplit(self.path)
            params = dict(parse_qsl(url.query, max_num_fields=8))
            if self.command == "POST":
                if self.headers.get("Origin") != "http://" + host:
                    return self.json({"error": "Same-origin requests only"}, 403)
                if url.path == "/api/control":
                    return self.command_rover()
                if url.path.startswith("/api/maps/"):
                    return self.map_operation(url.path.removeprefix("/api/maps/"))
            elif url.path.startswith("/api/"):
                return self.api(url.path, params)
            else:
                name = url.path[1:] or "index.html"
                if re.fullmatch(r"[\w-]+\.[a-z0-9]+", name):
                    path = STATIC / name
                    if path.suffix in TYPES and not path.is_symlink() and path.is_file():
                        return self.send(path.read_bytes(), TYPES[path.suffix])
            self.json({"error": "Not found"}, 404)
        except (KeyError, ValueError, TypeError, AttributeError, OverflowError):
            self.json({"error": "Invalid request"}, 400)
        except (ConnectionError, TimeoutError):
            pass
        except (OSError, RuntimeError, ImportError, BadZipFile) as exc:
            self.log_error("%s", exc)
            self.json({"error": "Local simulation or recording unavailable"}, 503)

    do_GET = do_POST = dispatch

    def api(self, path, params):
        server = self.server
        if path == "/api/pilot/status":
            return self.json(server.pilots.status())
        if path in ("/api/pilot", "/api/pilot/image"):
            return self.pilot(path, params)
        if path == "/api/training":
            return self.json(monitor(server.root.parent, params))
        if path == "/api/training/missions.csv":
            csv = evaluation_file(server.root.parent, params["campaign"], "missions.csv")
            return self.send(csv.read_bytes(), "text/csv; charset=utf-8")
        if path == "/api/maps":
            return self.json(server.maps.catalog())
        if path == "/api/maps/publication":
            return self.json(server.publications.status(params["id"]))
        if path == "/api/maps/batch":
            return self.json(server.maps.status())
        if path == "/api/maps/mission":
            return self.json(server.mission.progress(params["id"], int(params.get("offset",0))))
        if path == "/api/maps/original":
            return self.json(initial())
        if path == "/api/v0":
            return self.json(dict(recording=latest_recording(server.root.parent/"runs"),
                                  live=server.monitor is not None, publication=server.monitored_scene))
        if path == "/api/v0/live":
            if server.monitor is None:
                return self.json({"error": "Passive monitor disabled"}, 404)
            sample = server.monitor.sample()
            return self.json(dict(sample, geometry_id=(server.monitored_scene or {}).get("geometry_id")))
        if path == "/api/frame":
            role = params["role"]
            if role not in ROLES:
                raise ValueError
            return self.send(server.controller().frame(role), "image/jpeg")
        if path == "/api/runs" or server.runs is None:
            server.runs = recordings(server.root,server.checked)
        if path == "/api/runs":
            control = ARCHIVE.is_file() or (ROOT / ".dist" / "scene.zip").is_file()
            return self.json(dict(runs=[r[0] for r in server.runs.values()], control=control,
                                  origins={**server.maps.origins(), **server.mission.origins()},
                                  boxes=list(boxes()), base=BASE, panels=PANELS))
        run = server.runs.get(params.get("id"))
        if run and path == "/api/trace":
            trace = run[1] / "trace.jsonl"
            if trace.resolve() == trace and trace.is_file():
                return self.send(b"[" + b",".join(trace.read_bytes().splitlines()) + b"]")
        if run and path == "/api/image":
            panel, source = params["panel"], params["source"]
            if panel not in PANELS or source not in ("base", "scout"):
                raise ValueError
            image = run[1] / f"{source}_{panel}.jpg"
            if image.resolve() == image and image.is_file():
                return self.send(image.read_bytes(), "image/jpeg")
        self.json({"error": "Recording not found"}, 404)

    def pilot(self, path, params):
        root = self.server.root.parent/"runs"
        runs = {f.name: f for f in sorted(root.glob("pilot-*"), reverse=True)
                if re.fullmatch(r"pilot-\d{8}T\d{6}Z", f.name) and f.resolve() == f
                and f.is_dir() and not any(p.is_symlink() for p in f.iterdir())}
        folder = runs.get(params.get("id", next(iter(runs), "")))
        if not folder:
            return self.json({"error": "No cloud mission recorded"}, 404)
        if path.endswith("/image"):
            panel = params["panel"]
            if panel not in PANELS:
                raise ValueError
            image = folder/f"scout_{panel}.jpg"
            if image.resolve() == image and image.is_file():
                return self.send(image.read_bytes(), "image/jpeg")
            return self.json({"error": "No cloud frame"}, 404)
        report = folder/"report.json"
        trace = folder/"trace.jsonl"
        offset = int(params.get("offset", 0))
        if offset < 0:
            raise ValueError
        # A concurrent writer may still be flushing the final line.
        lines = trace.read_bytes().split(b"\n")[:-1] if trace.is_file() else []
        rows = [json.loads(line) for line in lines[offset:]]
        layout = folder/"layout.json"
        geometry = (json.loads(layout.read_bytes()) if layout.is_file()
                    else dict(boxes=list(boxes()), base=BASE, panels=PANELS))
        return self.json(dict(id=folder.name, rows=rows, **geometry,
                              recordings=list(runs), report=json.loads(report.read_bytes())
                              if report.is_file() else None))

    def body_json(self, limit):
        size = int(self.headers["Content-Length"])
        if (not 0 < size <= limit or self.headers.get_content_type() != "application/json"
                or self.headers.get("Transfer-Encoding")):
            raise ValueError
        return json.loads(self.rfile.read(size))

    def map_operation(self, name):
        data = self.body_json(512*1024)
        try:
            if name == "pilot":
                return self.json(self.server.pilots.start(data), 202)
            if name == "pilot-stop":
                return self.json(self.server.pilots.stop(data["id"]))
            if name == "monitor":
                ident = data["geometry_id"]
                if ident is not None and (not isinstance(ident, str) or not ident):
                    raise ValueError("Invalid environment")
                try:
                    self.server.attach(ident)
                except (Exception, SystemExit):
                    return self.json({"error":"Could not connect. Verify the scene and SDK access."},503)
                return self.json(dict(live=self.server.monitor is not None))
            if name == "publish":
                return self.json(self.server.publications.submit(data), 202)
            if name == "mission":
                return self.json(self.server.mission.start(dict(maps=[data["spec"]],
                                 methods=[data["method"]], depart=data["depart"])))
            if name == "drive":
                from relay_on_me.inspection02.control import LocalControl
                layout = None if data == {} else build(data)
                new = LocalControl(layout)
                if self.server.control:
                    self.server.control.close()
                self.server.control = new
                return self.json(dict(**new.state(),environment=layout.geometry() if layout else None))
            return self.json(self.server.maps.action(name,data))
        except ValueError as exc:
            return self.json({"error": str(exc)[:160]},400)

    def command_rover(self):
        data = self.body_json(1024)
        role, action = data["role"], data["action"]
        if role not in ROLES or action not in ACTIONS:
            raise ValueError
        controller = self.server.controller()
        if action == "state":
            result = controller.state()
            if isinstance(getattr(controller,"layout",None), Layout):
                result = dict(result,environment=controller.layout.geometry())
            return self.json(result)
        if action == "reset":
            return self.json(controller.reset())
        self.json(controller.step(role, action))

    def log_request(self, code="-", size="-"):
        if code != 200:
            super().log_request(code, size)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--port", type=int, default=8765)
    parser.add_argument("--sdk-v0", action="store_true",
                        help="Listen to existing Inspection 02 position messages in read-only mode")
    args = parser.parse_args()
    with Dashboard(args.port) as server:
        if args.sdk_v0:
            try:
                server.monitor = LiveMonitor.connect()
            except Exception as exc:
                raise SystemExit(f"Cannot attach SDK monitor ({type(exc).__name__})") from None
        print(f"Relay on Me · http://127.0.0.1:{server.server_port}/  (Ctrl+C to stop)", flush=True)
        try:
            server.serve_forever()
        except KeyboardInterrupt:
            pass


if __name__ == "__main__":
    main()
