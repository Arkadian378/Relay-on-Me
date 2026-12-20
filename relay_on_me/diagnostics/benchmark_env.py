"""Time repeatable full episodes, including observation transport and critic inputs."""
import argparse
import json
from datetime import datetime, timezone
from time import perf_counter

from relay_on_me import ROOT
from relay_on_me.inspection02.environments import generate
from relay_on_me.inspection02.multiagent import MultiAgentEnv
from relay_on_me.inspection02.parallel import ParallelEnv


def action(obs):
    return dict(Scout=next(i for i in (2, 1, 3, 0) if obs["Scout"].mask[i]),
                Relay=3 if obs["Relay"].mask[3] else 0)


def episode(env, workers):
    t0 = perf_counter()
    if workers == 1:
        batch = {0: env.reset()}
        env.state()
    else:
        batch = env.reset()
    reset_s = perf_counter() - t0
    steps = 0
    totals = [dict(Scout=0., Relay=0.) for _ in range(workers)]
    finals = []
    while batch:
        actions = {i: action(row[0]) for i, row in batch.items()}
        steps += len(actions)
        if workers == 1:
            batch = {0: env.step(actions[0])}
            env.state()
        else:
            batch = env.step(actions)
        for i, (_, rewards, done, truncated, info) in list(batch.items()):
            for role, value in rewards.items():
                totals[i][role] += value
            if done or truncated:
                if workers == 1:
                    info.update(events=env.events, distance_m=env.distance)
                finals.append(dict(**info, rewards=totals[i]))
                del batch[i]
    elapsed = perf_counter() - t0
    if any(final != finals[0] for final in finals):
        raise RuntimeError("Equivalent parallel episodes diverged")
    return dict(elapsed_s=elapsed, reset_s=reset_s, steps=steps,
                steps_per_s=steps / elapsed, result=finals[0])


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--workers", type=int, nargs="+", default=[1, 2, 4])
    parser.add_argument("--modes", choices=("state", "vision"), nargs="+", default=["state", "vision"])
    parser.add_argument("--repeats", type=int, default=2)
    args = parser.parse_args()
    if min(args.workers) < 1 or args.repeats < 1:
        parser.error("Worker and repeat counts must be positive")
    layout = generate("warehouse", 7, version=2, shape="u")
    stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S%fZ")
    folder = ROOT / ".dist" / "runs" / f"speed-{stamp}"
    folder.mkdir(parents=True)
    print(folder, flush=True)
    for mode in args.modes:
        reference = None
        for n in args.workers:
            start = perf_counter()
            simulator = (MultiAgentEnv(layout, mode) if n == 1 else
                         ParallelEnv([layout.spec] * n, mode))
            setup_s = perf_counter() - start
            with simulator:
                cold = episode(simulator, n)
                rows = [episode(simulator, n) for _ in range(args.repeats)]
            reference = reference or cold["result"]
            if any(row["result"] != reference for row in [cold, *rows]):
                raise RuntimeError("Episode changed across resets or worker counts")
            rate = sum(r["steps"] for r in rows) / sum(r["elapsed_s"] for r in rows)
            report = dict(mode=mode, workers=n, spec=layout.spec, setup_s=setup_s,
                          cold=cold, warm=rows, steps_per_s=rate)
            (folder / f"{mode}-{n}.json").write_text(json.dumps(report, indent=2), encoding="utf-8")
            print(mode, n, round(rate, 2), "joint steps/s", reference["outcome"], flush=True)


if __name__ == "__main__":
    main()
