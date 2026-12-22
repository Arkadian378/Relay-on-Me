"""Privileged timing probe for Warehouse eval 600002. Never used for training."""
import argparse
import gzip
import json
import math
from pathlib import Path

from relay_on_me.inspection02.environments import build
from relay_on_me.learning.evaluate import policies, write_json
from .radio_sites import best, shared_grid
from .radio_trace import RadioTrace


class CrossingTrace(RadioTrace):
    def reset(self, *, cross=False, **kwargs):
        obs, info = super().reset(**kwargs)
        self.cross = cross
        self.release = None
        self.arrival = None
        self.goal = best(self.layout, "A", self.layout.grid.sites)["xy"]
        self.first = self.goal
        self.shared = shared_grid(self.layout)
        b,c = (best(self.layout, p, self.shared.sites) for p in "BC")
        if (self.layout.spec["seed"] != 600002 or self.layout.spec["split"] != "eval"
                or not b["viable"] or not c["viable"] or b["xy"] != c["xy"]):
            raise ValueError("This crossing needs Warehouse eval 600002 and a common B/C site")
        self.target = b["xy"]
        return obs, info

    def _tick(self, commands):
        # The Scout passes the narrow eastbound lane before the Relay enters.
        # Deliberately use simulator pose as an oracle, not the actor's PeerState.
        if self.cross and self.release is None and self.poses["Scout"][0] > self.target[0]+.82:
            if math.dist(self.poses["Relay"][:2], self.first) > .10:
                raise RuntimeError("Relay has not reached the staging site")
            self.release = self.time
            self.nav["Relay"].network = self.shared
            self.goal = self.target
        commands["Relay"] = ("diagnostic", self.goal)
        reward = super()._tick(commands)
        if (self.release is not None and self.arrival is None
                and math.dist(self.poses["Relay"][:2], self.target) <= .10):
            self.arrival = self.time
        return reward


def trial(env, model, cross):
    obs, _ = env.reset(cross=cross)
    actions = []
    while env.active:
        pair = model.act({0:obs}, deterministic=True)[0][0]
        pair["Relay"] = 0  # Replaced at control rate by the scripted navigator.
        actions.append(pair["Scout"])
        obs, _, _, _, info = env.step(pair)
    return dict(cross=cross, scout_actions=actions, outcome=info["outcome"], elapsed_s=env.time,
                panels=env.panel_report(), staging=env.first, target=env.target,
                release_s=env.release, arrival_s=env.arrival, distance_m=env.distance,
                min_separation_m=min(math.dist(r["scout"],r["relay"]) for r in env.samples))


def main():
    import torch

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("checkpoint", type=Path)
    parser.add_argument("folder", type=Path, help="Existing radio_wait output")
    args = parser.parse_args()
    torch.set_num_threads(1)
    cfg = json.loads((args.folder/"config.json").read_bytes())
    models, sources = policies([args.checkpoint])
    actor = models[next(reversed(models))]
    if sources != cfg["sources"] or (actor.mode, actor.state_version) != ("state",2):
        parser.error("Expected the same State v2 checkpoint")
    specs = [s for s in cfg["cases"] if s["seed"]==600002 and s["split"]=="eval"]
    if not specs:
        parser.error("No Warehouse 600002 runs")
    out = args.folder / "crossing"
    out.mkdir()
    results = []
    for spec in specs:
        with CrossingTrace(build(spec), state_version=2) as env:
            for cross in (False,True):
                row = trial(env, actor, cross)
                results.append(dict(spec=spec, **row))
                with gzip.open(out/f"{len(results):03d}.json.gz", "xt", encoding="utf-8") as file:
                    json.dump(env.samples, file, allow_nan=False)
                print(spec["radio"]["seed"], cross, row["outcome"], row["elapsed_s"],
                      row["release_s"], row["arrival_s"], row["min_separation_m"],
                      [(a["capture"],a.get("confirmed")) for a in row["panels"].values()], flush=True)
    write_json(out/"results.json", results)


if __name__ == "__main__":
    main()
