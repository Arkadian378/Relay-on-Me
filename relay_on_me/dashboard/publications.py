"""Serialized Cyberwave jobs. Only local preview geometry can select a target."""
from concurrent.futures import ThreadPoolExecutor
import json
import re
from threading import Lock

from relay_on_me.inspection02.environments import build
from relay_on_me.inspection02.publication import geometry_id, publish, PublicationError
from .maps import write


class Publications:
    def __init__(self, root):
        self.root = root / "cyberwave"
        self.pool = ThreadPoolExecutor(max_workers=1, thread_name_prefix="publish")
        self.lock = Lock()
        self.jobs = {}

    def close(self):
        self.pool.shutdown(wait=True, cancel_futures=True)

    def status(self, ident):
        if not re.fullmatch("[0-9a-f]{16}", ident):
            raise ValueError("Invalid geometry ID")
        with self.lock:
            if ident in self.jobs:
                return self.jobs[ident]
        try:
            cached = json.loads((self.root/f"{ident}.json").read_bytes())
            if (cached["geometry_id"] == ident and cached["status"] == "verified"
                    and re.fullmatch(r"https://cyberwave\.com/[-a-zA-Z0-9_/]+", cached["url"])):
                return cached
        except (OSError, ValueError, KeyError, TypeError):
            pass
        return dict(status="local", geometry_id=ident)

    def submit(self, data):
        layout = build(data["spec"])
        ident = geometry_id(layout)
        if ident != data["geometry_id"]:
            raise ValueError("The preview changed. Refresh the layout before publishing.")
        with self.lock:
            pending = {key for key, job in self.jobs.items() if job["status"] == "publishing"}
            if ident in pending:
                return self.jobs[ident]
            if len(pending) >= 8:
                raise ValueError("Publication queue full. Retry after another upload finishes.")
            job = dict(status="publishing", geometry_id=ident, message="Queued for Cyberwave")
            self.jobs[ident] = job
            self.pool.submit(self._run, ident, layout)
            return job

    def _run(self, ident, layout):
        def progress(message):
            with self.lock:
                self.jobs[ident] = dict(status="publishing", geometry_id=ident, message=message)

        try:
            result = dict(status="verified", **publish(layout, progress))
            write(self.root/f"{ident}.json", result)
        except PublicationError as exc:
            result = dict(status="failed", geometry_id=ident, message=str(exc))
        except (Exception, SystemExit) as exc:
            # SDK exception strings can include request details. Keep them out of HTTP responses.
            code = getattr(exc, "status", None)
            message = {401: "Check the Cyberwave API key.", 403: "Check project permissions.",
                       429: "Cyberwave rate limit reached. Retry later."}.get(
                           code, "Could not verify the scene. Check connectivity and retry.")
            result = dict(status="failed", geometry_id=ident, message=message)
        with self.lock:
            self.jobs[ident] = result
