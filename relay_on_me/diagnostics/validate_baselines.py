"""Verify V2 reference traces, then run comparable 1 Hz strategies via reset/step."""
import argparse
import json
import math
from datetime import datetime, timezone
from pathlib import Path

from relay_on_me import ROOT
from relay_on_me.inspection02.environments import build
from relay_on_me.inspection02.mission import DEADLINE, DWELL, METHODS
from relay_on_me.inspection02.multiagent import MultiAgentEnv
from relay_on_me.inspection02.rewards import MissionRewards
from relay_on_me.local_motion import HZ, ROLES, steer


def setup(method):
    if method not in METHODS:
        raise ValueError(f"Unknown strategy {method}")
    if method in ("direct", "return"):
        return "direct"
    return "fixed" if method == "fixed" else "mobile"


class ReferencePolicy:
    """Discrete adaptation of the dwell rules and the beacon-driven RelayFollower."""
    def __init__(self, method, depart, probes):
        self.method = method
        self.depart = depart or method == "return"
        self.probes = probes
        self.hits = self.misses = self.site = 0
        self.moving = False

    def scout(self, mask, now, events):
        if mask[2]:
            return 2
        if events and not self.depart:
            latest = events[next(reversed(events))]
            if len(events) == 3 or ("confirmed" not in latest and now - latest["capture"] < DWELL):
                return 0
        if mask[1]:
            return 1
        return 3 if self.depart and mask[3] else 0

    def relay(self, mask, beacons):
        if self.method == "deploy":
            return 3 if mask[3] else 0
        if self.method != "reactive":
            return 0
        for heard in beacons:
            self.hits = self.hits + 1 if all(heard) else 0
            self.misses = 0 if all(heard) else self.misses + 1
            if self.hits >= 4:
                self.moving = False
            if self.misses >= 5:
                self.moving = True
        if not self.moving:
            return 0
        if mask[3 + self.site]:
            return 3 + self.site
        self.site = (self.site + 1) % self.probes
        self.moving = False
        self.misses = 0
        return 0


def metrics(outcome, elapsed, events):
    confirmed = [e for e in events.values() if "confirmed" in e]
    return dict(outcome=outcome, elapsed_s=elapsed, captured=len(events), acks=len(confirmed),
                on_site=sum(e["ack_at_panel"] for e in confirmed),
                latency_s=round(sum(e["latency_s"] for e in confirmed) / len(confirmed), 3)
                if confirmed else None)


def exercise(env, reference):
    """Use only the public decision cadence. Check reward accounting independently."""
    obs, _ = env.reset(seed=reference["seed"])
    policy = ReferencePolicy(reference["method"], reference["depart_immediately"],
                             len(env.layout.probes))
    actions = []
    team = 0.
    totals = dict.fromkeys(ROLES, 0.)
    for _ in range(DEADLINE):
        a = policy.scout(obs["Scout"].mask, env.time, env.events)
        b = policy.relay(obs["Relay"].mask, env.relay_beacons)
        actions.append([a, b])
        obs, rewards, done, truncated, info = env.step(dict(Scout=a, Relay=b))
        team += info["team_reward"]
        for role in ROLES:
            totals[role] += rewards[role]
        if done or truncated:
            break
    expected = MissionRewards().advance(env.time, env.events, env.distance,
                                        collision=info["outcome"] == "collision")
    if not done or truncated or info["outcome"] != expected.outcome:
        raise ValueError("Inconsistent terminal state")
    for value, target in zip((team, totals["Scout"], totals["Relay"]),
                             (expected.team, expected.scout, expected.relay)):
        if not math.isclose(value, target, abs_tol=1e-8):
            raise ValueError("Inconsistent accumulated reward")
    for name in env.score.acks:
        if env.transfers[name].received != env.photos[name]:
            raise ValueError("Confirmed file differs from Scout payload")
    return dict(**metrics(info["outcome"], env.time, env.events), events=env.events,
                actions=actions, team_reward=team, rewards=totals, distance_m=env.distance)


def replay(env, reference, trace):
    """Feed recorded wheel commands and shutter times, never recorded poses or ACKs."""
    env.reset(seed=reference["seed"])
    shutter = {event["capture"]: p for p, event in reference["events"].items()}
    mismatches = {}
    samples = 0

    def check(field, ok):
        if not ok:
            mismatches.setdefault(field, env.time)

    with trace.open(encoding="utf-8") as stream:
        for line in stream:
            row = json.loads(line)
            if samples:
                if env.score.outcome:
                    check("early_stop", False)
                    break
                env._advance_physics()
            samples += 1
            check("clock", env.time == row["t"])
            for role in ROLES:
                check(role, math.dist(env.poses[role], row[role.lower()]) < 1e-8)
            check("radio", env.links == row["links"])
            check("beacons", list(env.relay_beacons[-1]) == row["heard"])
            if env.time in shutter:
                env._capture()
                check("shutter", shutter[env.time] in env.photos)
            progress = {p: [len(tr.base), tr.seq, len(tr.chunks)] for p, tr in env.transfers.items()}
            check("transfer", progress == row["progress"])
            steer(env.data, "Scout", row["scout_v"], row["differential"])
            steer(env.data, "Relay", row["relay_v"], row["relay_differential"])
    env.data.ctrl[:] = 0
    check("outcome", env.score.outcome == reference["outcome"])
    check("elapsed_s", env.time == reference["elapsed_s"])
    check("panels", env.events.keys() == reference["events"].keys())
    different = []
    for p, event in env.events.items():
        original = reference["events"].get(p, {})
        for field in ("capture", "received", "confirmed", "ack_at_panel", "latency_s"):
            check(field, event.get(field) == original.get(field))
        if event["sha256"] != original.get("sha256"):
            different.append(p)
    if reference.get("camera", {}).get("settled"):
        check("jpeg", not different)
    return dict(samples=samples, first_mismatch_s=mismatches, different_jpegs=different)


def validate(folder, mode):
    reference = json.loads((folder / "summary.json").read_text(encoding="utf-8"))
    spec = reference["environment"]["spec"]
    if spec.get("version") != 2 or spec["split"] not in ("custom", "train", "eval"):
        raise ValueError("Expected a V2 development layout")
    if reference["hz"] != HZ or reference["deadline_s"] != DEADLINE:
        raise ValueError("Incompatible clock or deadline")
    method = reference["method"]
    with MultiAgentEnv(build(spec), mode, setup=setup(method)) as env:
        audit = replay(env, reference, folder / "trace.jsonl")
        discrete = exercise(env, reference)
    baseline = metrics(reference["outcome"], reference["elapsed_s"], reference["events"])
    return dict(source=str(folder), method=method, depart=reference["depart_immediately"],
                spec=spec, mode=mode, reference=baseline, replay=audit, discrete=discrete)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("folders", type=Path, nargs="+", help="Run directories containing method folders")
    parser.add_argument("--mode", choices=("state", "vision"), default="state")
    args = parser.parse_args()
    stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S%fZ")
    output = ROOT / ".dist" / "runs" / f"validation-{stamp}"
    output.mkdir(parents=True)
    print(output, flush=True)
    failed = False
    for folder in args.folders:
        methods = [m for m in METHODS if (folder / m / "summary.json").is_file()]
        if not methods:
            parser.error(f"No reference methods under {folder}")
        for method in methods:
            row = validate(folder / method, args.mode)
            report = output / f"{folder.name}-{method}.json"
            with report.open("x", encoding="utf-8") as stream:
                json.dump(row, stream, indent=2, allow_nan=False)
            failed |= bool(row["replay"]["first_mismatch_s"])
            result = row["discrete"]
            print(folder.name, method, row["replay"], row["reference"]["outcome"],
                  "->", result["outcome"], result["acks"], result["elapsed_s"], flush=True)
    if failed:
        raise SystemExit("Reference replay mismatch. Inspect the reported fields and times.")


if __name__ == "__main__":
    main()
