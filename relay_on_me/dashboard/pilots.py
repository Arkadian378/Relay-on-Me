"""Single-flight, explicitly confirmed MuJoCo jobs for published editor maps."""
from datetime import datetime, timezone
import json
from threading import Event, Lock, Thread

from relay_on_me.inspection02.environments import build
from relay_on_me.inspection02.publication import geometry_id, playground_client


class Pilots:
    def __init__(self, root, publications):
        self.root = root
        self.publications = publications
        self.lock = Lock()
        self.thread = None
        self.job = dict(status="idle")
        self.cancel = Event()

    def close(self):
        self.cancel.set()
        if self.thread:
            self.thread.join()

    def status(self):
        with self.lock:
            return self.job.copy()

    def stop(self, ident):
        with self.lock:
            if self.job.get("id") != ident or not self.thread:
                raise ValueError("No matching dashboard mission")
            if self.thread.is_alive() and self.job["status"] == "running":
                self.job["status"] = "stopping"
                self.cancel.set()
            return self.job.copy()

    def start(self, data):
        if data.get("billable") is not True:
            raise ValueError("Confirm one paid MuJoCo mission first.")
        layout = build(data["spec"])
        key = geometry_id(layout)
        if (key != data["geometry_id"] or layout.spec.get("version") != 2
                or layout.spec["split"] != "custom"):
            raise ValueError("Choose a custom V2 map and refresh the preview.")
        publication = self.publications.status(key)
        if publication["status"] != "verified":
            raise ValueError("Publish and verify this environment first.")
        with self.lock:
            if self.thread and self.thread.is_alive():
                raise ValueError("A cloud mission is already running.")
            if self.job.get("stopped") is False:
                raise ValueError("Check the previous instance in Cyberwave before restarting.")
            ident = datetime.now(timezone.utc).strftime("pilot-%Y%m%dT%H%M%SZ")
            self.cancel.clear()
            self.job = dict(id=ident, geometry_id=key, status="running")
            self.thread = Thread(target=self._run, args=(self.root/ident, layout, publication))
            self.thread.start()
            return self.job.copy()

    def _run(self, folder, layout, publication):
        result = dict(status="failed", message="Check SDK access, saved weights and scene settings.")
        try:
            from relay_on_me.inspection02.cloud import frozen_actor, run
            import torch
            torch.set_num_threads(1)
            actor, _ = frozen_actor("state3")
            cw = playground_client()
            try:
                run(cw, actor, folder, layout=layout, publication=publication, cancel=self.cancel)
            finally:
                cw.disconnect()
        except (Exception, SystemExit):
            # Never expose SDK errors or credentials to a browser.
            if self.cancel.is_set():
                result = dict(status="cancelled", message="Mission cancelled")
        finally:
            if folder.exists():
                try:
                    report = json.loads((folder/"report.json").read_bytes())
                    result = dict(status="finished", outcome=report["outcome"],
                                  stopped=report["stopped"])
                except (OSError, KeyError, ValueError):
                    result = dict(status="failed", stopped=False,
                                  message="No report. Check instance status in Cyberwave.")
            with self.lock:
                self.job.update(result)
