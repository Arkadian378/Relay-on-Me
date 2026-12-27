import json
import tempfile
import unittest
from http.client import HTTPConnection
from pathlib import Path
from threading import Event, Thread
from unittest.mock import Mock, patch

from relay_on_me.dashboard.__main__ import Dashboard
from relay_on_me import ROOT
from relay_on_me.inspection02.warehouse import ARCHIVE


class DashboardTest(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.root = Path(directory.name)/"recordings"
        self.root.mkdir()
        self.server = Dashboard(0, self.root)
        self.addCleanup(self.server.server_close)
        self.control = self.server.control = Mock()
        self.thread = Thread(target=self.server.serve_forever, args=(.01,), daemon=True)
        self.thread.start()
        self.addCleanup(self.thread.join)
        self.addCleanup(self.server.shutdown)
        self.origin = f"http://127.0.0.1:{self.server.server_port}"

    def request(self, path, status=200, body=None, **headers):
        client = HTTPConnection(*self.server.server_address, timeout=3)
        try:
            if body is None:
                client.request("GET", path, headers=headers)
            else:
                headers.setdefault("Content-Type", "application/json")
                client.request("POST", path, json.dumps(body), headers)
            response = client.getresponse()
            payload = response.read()
            self.assertEqual(response.status, status, payload[:200])
            if response.getheader("Content-Type") == "application/json":
                return json.loads(payload)
            return payload
        finally:
            client.close()

    def test_pilot_reads_only_complete_rows_and_indexed_frames(self):
        self.request("/api/pilot", 404)
        folder = self.root.parent/"runs"/"pilot-20261227T114210Z"
        folder.mkdir(parents=True)
        (folder/"trace.jsonl").write_bytes(b'{"t":0}\n{"t":0.1}\n{"t":')
        (folder/"scout_A.jpg").write_bytes(b"jpeg")
        view = self.request("/api/pilot?offset=1")
        self.assertEqual(view["rows"], [{"t":.1}])
        self.assertIsNone(view["report"])
        self.assertEqual(self.request("/api/pilot/image?panel=A"), b"jpeg")
        self.request("/api/pilot/image?panel=../A", 400)
        self.request("/api/pilot?id=..", 404)
        self.request("/api/pilot?offset=-1", 400)
        (folder/"report.json").write_text('{"stopped":true}')
        self.assertTrue(self.request("/api/pilot")["report"]["stopped"])
        (folder/"layout.json").write_text('{"spec":{"family":"industrial"},"boxes":[]}')
        data = self.request("/api/pilot?id="+folder.name)
        self.assertEqual(data["spec"]["family"], "industrial")
        self.assertEqual(data["recordings"], [folder.name])

    def test_paid_mission_requires_confirmation_verified_map_and_exclusive_slot(self):
        spec = dict(version=2, family="industrial", shape="l", seed=7)
        def post(path, status, data):
            return self.request(path, status, data, Origin=self.origin)
        key = post("/api/maps/preview", 200, spec)["geometry_id"]
        data = dict(spec=spec, geometry_id=key)
        endpoint = "/api/maps/pilot"
        post(endpoint, 400, data)
        data["billable"] = True
        self.request(endpoint, 403, data, Origin="https://example.org")
        post(endpoint, 400, data)
        self.server.publications.status = Mock(return_value=dict(status="verified"))
        post(endpoint, 400, data | {"geometry_id": "wrong"})
        self.server.pilots._run = lambda *args: self.server.pilots.cancel.wait(5)
        job = post(endpoint, 202, data)
        self.assertEqual(job, self.request("/api/pilot/status"))
        post(endpoint, 400, data)
        post(endpoint+"-stop", 400, {"id":"unknown"})
        result = post(endpoint+"-stop", 200, {"id":job["id"]})
        self.assertEqual(result["status"], "stopping")
        self.assertTrue(self.server.pilots.cancel.is_set())

    def test_evaluation_summary_and_mission_export(self):
        root = self.root.parent/"evaluations"/"state-01"
        root.mkdir(parents=True)
        (root/"missions.csv").write_bytes(b"method,acks\ninitial,0\n")
        (root/"model.pt").write_bytes(b"unrelated file")
        self.assertEqual(self.request("/api/training")["campaigns"], [])
        summary = root/"summary.json"
        summary.write_text("{")
        self.assertIsNone(self.request("/api/training")["evaluation"])
        report = dict(version=1, mode="state", seed=7, missions=1, by_family={}, by_wall_db={},
                      overall=dict(methods=dict(initial=dict(count=1, successes=0)), pairs=[]))
        summary.write_text(json.dumps(report))
        self.assertEqual(self.request("/api/training?campaign=state-01")["evaluation"], report)
        url = "/api/training/missions.csv?campaign="
        self.assertEqual(self.request(url+"state-01"), (root/"missions.csv").read_bytes())
        self.request(url+"../state-01", 400)
        self.request(url+"state-01/model.pt", 400)
        self.request("/api/training?campaign=missing", 400)

    def test_planar_preview(self):
        catalog = self.request("/api/maps")
        self.assertEqual(len(catalog["manifest_v2"]),160)
        body = dict(version=2,family="office",shape="l",seed=3)
        geo = self.request("/api/maps/preview",body=body,Origin=self.origin)
        self.assertEqual(len(geo["perimeter"]),6)
        self.assertEqual(geo["initial"]["start"]["relay"],geo["spec"]["spawns"]["Relay"])
        self.assertEqual(geo["initial"]["fixed"]["relay"][:2],geo["fixed_xy"])
        self.assertIn(None,geo["heat"]["grid"])
        self.request("/api/maps/preview",400,body=dict(geo["spec"],base=[7,0]),Origin=self.origin)

    def test_selected_environment(self):
        body = {"family": "labyrinth", "seed": 7, "radio": {"wall_db": 14, "seed": 17}}
        self.request("/api/maps/preview", 403, body=body)
        geo = self.request("/api/maps/preview", body=body, Origin=self.origin)
        self.assertEqual(geo["initial"]["radio"], geo["spec"]["radio"])
        self.assertEqual(geo["initial"]["fixed"]["relay"][0], geo["fixed_x"])
        self.assertEqual(geo["initial"]["start"]["relay"][0], 0)
        self.assertEqual(self.request("/api/maps/original")["radio"]["seed"], 7)
        self.request("/api/maps/mission", 400, body={"method":"typo", "spec":{}, "depart":False},
                     Origin=self.origin)
        self.request("/api/maps/mission?id=unknown", 400)

    @unittest.skipUnless(ARCHIVE.is_file() or (ROOT/".dist"/"scene.zip").is_file(), "Local export required")
    def test_mission_control(self):
        for spec in ({"family":"industrial","seed":7,"radio":{"seed":11,"wall_db":12}}, {},
                     {"family":"warehouse","version":2,"shape":"u","seed":7}):
            job = self.request("/api/maps/mission", body=dict(spec=spec,method="reactive",depart=False),
                               Origin=self.origin)
            path = "/api/maps/mission?id=" + job["id"]
            self.server.mission.thread.join(60)
            result = self.request(path)
            self.assertEqual(result["status"], "complete")
            run, = result["rows"]
            if spec.get("version")==2:
                self.assertEqual(run["shape"],"u")
                samples = result["samples"]
                self.assertTrue(any(s["relay_differential"] for s in samples))
                for axis in (0,1):
                    coords = [s["relay"][axis] for s in samples]
                    self.assertGreater(max(coords)-min(coords),.5)
            # A radio timeout is a complete, replayable mission too.
            self.assertIn(run["outcome"], ("success", "timeout"))
            if run["outcome"] == "timeout":
                self.assertEqual(run["elapsed_s"], 180)
                self.assertLess(run["acks"], 3)
            else:
                self.assertEqual(run["acks"], 3)
            self.assertEqual(self.request("/api/maps/batch")["status"], "idle")
            catalog = self.request("/api/runs")
            self.assertEqual(catalog["origins"][run["replay"]], {"kind":"mission", "job":job["id"]})
            record = next(r for r in catalog["runs"] if r["id"] == run["replay"])
            self.assertEqual(record["outcome"], run["outcome"])
            self.assertEqual(record["events"], result["events"])
            protocol = record["peer_protocol"]
            self.assertEqual(protocol["hz"], 2)
            for role, counts in protocol["receivers"].items():
                views = [s["peers"][role] for s in result["samples"]]
                self.assertEqual(views[0]["status"], "missing")
                self.assertTrue(any(v["valid"] for v in views))
                self.assertEqual(counts["fresh_fraction"], sum(v["valid"] for v in views)/len(views))
                self.assertTrue(all(v["valid"] == (v["message"] is not None) for v in views))
            self.assertEqual(record["seed"],spec.get("radio",{}).get("seed",7))
            self.assertEqual(record.get("environment", {}).get("spec", {}).get("family"), spec.get("family"))
            self.assertEqual(self.request("/api/trace?id="+run["replay"]), result["samples"])
            self.assertEqual(self.request(path+"&offset=100")["samples"], result["samples"][100:])

    def test_recordings(self):
        key = "7-20261220T000000Z/reactive"
        folder = self.root / key
        folder.mkdir(parents=True)
        summary = dict(method="reactive", seed=7, outcome="timeout", depart_immediately=False,
                       events={"A": {"capture": 0, "received": .1}}, elapsed_s=.1,
                       deadline_s=.1, hz=10, distance_m={"Scout": 0, "Relay": 0},
                       coverage=dict(above_threshold_fraction=1, below_threshold_s=0,
                                     longest_below_threshold_s=0),
                       radio=dict(wall_db=38, midpoint_dbm=-72))
        rows = [dict(t=t, scout=[1, 0, 0], relay=[2, 0, 0], scout_v=0, relay_v=0,
                     state="hold", panel="A", progress={},
                     links={k: {"dbm": -42} for k in ("sr", "rb", "sb")}) for t in (0, .1)]
        (folder / "summary.json").write_text(json.dumps(summary))
        (folder / "scout_A.jpg").write_bytes(b"scout")
        (folder / "base_A.jpg").write_bytes(b"base")
        trace = folder / "trace.jsonl"
        trace.write_text(json.dumps(rows[0]))
        self.assertEqual(self.request("/api/runs")["runs"], [])
        trace.write_text("\n".join(map(json.dumps, rows)))
        catalog = self.request("/api/runs")
        self.assertEqual(catalog["runs"], [dict(summary, id=key)])
        self.assertEqual(len(catalog["boxes"]), 25)
        self.assertEqual(self.request(f"/api/trace?id={key}"), rows)
        image = f"/api/image?id={key}&panel=A&source="
        self.assertEqual(self.request(image + "scout"), b"scout")
        self.assertEqual(self.request(image + "base"), b"base")
        self.request(image + "..", 400)
        (folder / "base_A.jpg").unlink()
        self.assertEqual(self.request("/api/runs")["runs"], [])

    def test_frozen_demo_must_identify_local_replay(self):
        key = "7-20261227T000000Z/state3"
        folder = self.root / key
        folder.mkdir(parents=True)
        summary = dict(method="state3", seed=7, outcome="timeout", events={}, elapsed_s=0,
                       deadline_s=180, hz=10, distance_m={"Scout": 0, "Relay": 0},
                       coverage=dict(above_threshold_fraction=1, below_threshold_s=0,
                                     longest_below_threshold_s=0),
                       radio=dict(wall_db=38, midpoint_dbm=-72))
        row = dict(t=0, scout=[1, 0, 0], relay=[2, 0, 0], scout_v=0, relay_v=0,
                   state="hold", panel="A", progress={}, policy={},
                   links={k: {"dbm": -42} for k in ("sr", "rb", "sb")})
        (folder/"trace.jsonl").write_text(json.dumps(row))
        path = folder/"summary.json"
        path.write_text(json.dumps(summary))
        self.assertEqual(self.request("/api/runs")["runs"], [])
        summary["demo"] = dict(phase="baseline", start_xy=dict(Scout=[1, 0], Relay=[2, 0]),
                               physics="local MuJoCo", radio="synthetic", live=False)
        path.write_text(json.dumps(summary))
        self.assertEqual(self.request("/api/runs")["runs"], [dict(summary, id=key)])
        self.assertEqual(self.request(f"/api/trace?id={key}"), [row])
        summary["demo"]["live"] = True
        path.write_text(json.dumps(summary))
        self.assertEqual(self.request("/api/runs")["runs"], [])

    def test_publish_preview_only_and_persist_verified_link(self):
        from relay_on_me.dashboard.publications import Publications
        spec = dict(version=2, family="warehouse", seed=7, shape="u")
        def post(data, status=202):
            return self.request("/api/maps/publish", status, data, Origin=self.origin)
        finish = Event()
        def send(layout, progress):
            progress("Uploading")
            finish.wait(3)
            return dict(geometry_id=ident, url="https://cyberwave.com/test/envs/map", objects=27)
        with patch("relay_on_me.dashboard.publications.publish", side_effect=send) as publish:
            preview = self.request("/api/maps/preview", 200, spec, Origin=self.origin)
            ident = preview["geometry_id"]
            status = "/api/maps/publication?id="+ident
            data = dict(spec=preview["spec"], geometry_id=ident)
            self.request("/api/maps/publish", 403, data, Origin="https://example.org")
            self.request("/api/maps/publication?id=../x", 400)
            post(dict(data, geometry_id="wrong"), 400)
            self.assertEqual(self.request(status)["status"], "local")
            publish.assert_not_called()
            self.assertEqual(post(data)["status"], "publishing")
            self.assertEqual(post(data)["status"], "publishing")
            self.assertEqual(self.request(status)["status"], "publishing")
            finish.set()
            self.server.publications.close()
            publish.assert_called_once()
            self.assertEqual(self.request(status)["status"], "verified")
            self.server.publications = Publications(self.server.maps.root)
            self.assertEqual(self.request(status)["url"], "https://cyberwave.com/test/envs/map")

    def test_remote_errors_are_sanitized(self):
        spec = dict(family="office", seed=7)
        with patch("relay_on_me.dashboard.publications.publish", side_effect=RuntimeError("secret")):
            ident = self.request("/api/maps/preview", 200, spec, Origin=self.origin)["geometry_id"]
            self.request("/api/maps/publish", 202, dict(spec=spec, geometry_id=ident), Origin=self.origin)
            self.server.publications.close()
            job = self.request("/api/maps/publication?id="+ident)
            self.assertEqual(job["status"], "failed")
            self.assertNotIn("secret", str(job))

    def test_loopback_only(self):
        self.assertIn(b"Relay on Me", self.request("/"))
        for path in ("/.env", "/../.env", "/%2E%2E/%2Eenv", "/api/trace?id=../x"):
            self.request(path, 404)
        self.request("/api/runs", 403, Host="example.org")
        move = dict(role="Scout", action="forward")
        self.request("/api/control", 403, move)
        self.request("/api/control", 403, move, Origin="http://example.org")
        self.request("/api/control", 400, move, Origin=self.origin, **{"Content-Type": "text/plain"})
        self.request("/api/control", 400, dict(move, action="unknown"), Origin=self.origin)
        self.request("/api/control", 400, dict(move, role="both"), Origin=self.origin)
        self.request("/api/frame?role=both", 400)
        self.assertEqual(self.control.mock_calls, [])

    def test_control_and_camera(self):
        self.control.step.return_value = {"t": .1}
        self.control.reset.return_value = self.control.state.return_value = {"t": 0}
        self.control.frame.return_value = b"jpeg"
        for action, t in (("state", 0), ("right", .1), ("reset", 0)):
            body = dict(role="Relay", action=action)
            self.assertEqual(self.request("/api/control", body=body, Origin=self.origin), {"t": t})
        self.control.step.assert_called_once_with("Relay", "right")
        self.assertEqual(self.request("/api/frame?role=Relay"), b"jpeg")
        self.control.frame.assert_called_once_with("Relay")

    def test_passive_monitor_is_opt_in(self):
        self.assertEqual(self.request("/api/training")["runs"], [])
        self.request("/api/training?batch=../x",400)
        self.assertFalse(self.request("/api/v0")["live"])
        self.request("/api/v0/live", 404)
        self.server.monitor = Mock()
        self.server.monitor.sample.return_value = {"stop": True}
        self.assertTrue(self.request("/api/v0/live")["stop"])
        self.assertEqual(self.control.mock_calls, [])

    @patch("relay_on_me.dashboard.__main__.LiveMonitor.connect")
    def test_monitor_uses_only_verified_scenes_and_disconnects(self, connect):
        ident = "1234567890abcdef"
        def watch(key, code=200):
            return self.request("/api/maps/monitor", code, dict(geometry_id=key), Origin=self.origin)
        watch(ident, 503)
        connect.assert_not_called()
        publication = dict(geometry_id=ident, status="verified", url="https://cyberwave.com/a/envs/b")
        self.server.publications.jobs[ident] = publication
        connect.return_value.sample.return_value = {"stop": True}
        self.assertTrue(watch(ident)["live"])
        self.assertTrue(watch(ident)["live"])
        connect.assert_called_once_with(publication)
        self.assertEqual(self.request("/api/v0")["publication"], publication)
        self.assertEqual(self.request("/api/v0/live")["geometry_id"], ident)
        self.assertFalse(watch(None)["live"])
        connect.return_value.client.disconnect.assert_called_once()
        self.request("/api/v0/live",404)
