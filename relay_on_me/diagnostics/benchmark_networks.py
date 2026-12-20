"""Time parallel joint decisions including both actors, the critic and MuJoCo."""
import argparse
import json
from time import perf_counter

from relay_on_me.inspection02.environments import generate
from relay_on_me.inspection02.parallel import ParallelEnv


def main():
    # Keep PyTorch and its device context in the parent on Windows spawn.
    import numpy as np
    import torch
    from relay_on_me.learning.networks import MAPPO

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--workers", type=int, default=6)
    parser.add_argument("--steps", type=int, default=64)
    parser.add_argument("--device", default="cpu")
    args = parser.parse_args()
    if args.workers < 1 or args.steps < 1:
        parser.error("Use positive worker and step counts")
    torch.set_num_threads(1)
    specs = [generate("warehouse", i + 7, version=2, shape="u").spec for i in range(args.workers)]
    for mode in ("state", "vision"):
        torch.manual_seed(7)
        model = MAPPO(mode).to(args.device).eval()
        with ParallelEnv(specs, mode) as pool, torch.inference_mode():
            batch = pool.reset({i: i + 7 for i in range(args.workers)})
            for step in range(args.steps + 2):
                if step == 2:
                    start = perf_counter()
                obs = {i: row[0] for i, row in batch.items()}
                actions, logs = model.act(obs)
                state = torch.as_tensor(np.stack([pool.states[i] for i in obs]), device=args.device)
                values = model(state)
                if not (torch.isfinite(logs).all() and torch.isfinite(values).all()):
                    raise RuntimeError("Non-finite model output")
                batch = pool.step(actions)
                reset = {i: i + 7 for i, row in batch.items() if row[2] or row[3]}
                if reset:
                    batch.update(pool.reset(reset))
            elapsed = perf_counter() - start
            print(json.dumps(dict(mode=mode, device=args.device, workers=args.workers,
                                  seconds=elapsed, steps_per_s=args.steps * args.workers / elapsed,
                                  steps=args.steps * args.workers)), flush=True)


if __name__ == "__main__":
    main()
