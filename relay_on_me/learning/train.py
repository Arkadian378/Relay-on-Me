"""Launch a finite MAPPO run. Keep Torch imports out of spawned simulation workers."""
import argparse
from datetime import datetime, timezone
from pathlib import Path


def main():
    import torch
    from .trainer import Config, train
    from .schedules import Annealing
    from relay_on_me.inspection02.state3 import ABLATIONS

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--name", help="New experiment name. Defaults to a UTC timestamp.")
    parser.add_argument("--resume", type=Path, help="Start a new run from a saved .pt checkpoint")
    budget = parser.add_mutually_exclusive_group()
    budget.add_argument("--updates", type=int, help="Additional full batches of episodes (default 10)")
    budget.add_argument("--target-steps", type=int,
                        help="Cumulative joint training steps, finishing the batch that reaches the target")
    parser.add_argument("--save-every", type=int, default=5)
    parser.add_argument("--eval-episodes", type=int, default=2, help="Held-out missions per save (0-20)")
    parser.add_argument("--device", choices=("cpu", "cuda"), default="cpu")
    schedule = parser.add_argument_group("Optional linear schedules in cumulative training steps")
    schedule.add_argument("--schedule-start", type=int)
    schedule.add_argument("--schedule-end", type=int)
    schedule.add_argument("--lr-end", type=float)
    schedule.add_argument("--entropy-end", type=float)
    cfg = parser.add_argument_group("Training configuration inherited when resuming")
    cfg.add_argument("--mode", choices=("state", "vision"))
    cfg.add_argument("--state-version", type=int, choices=(1, 2, 3, 4),
                     help="Decision interface. Version 4 requires --mode vision.")
    cfg.add_argument("--ablation", choices=ABLATIONS)
    cfg.add_argument("--init-seed", type=int, help="Override the Torch seed while keeping --seed for scenarios")
    for key in ("seed", "workers", "epochs", "minibatch"):
        cfg.add_argument("--" + key, type=int)
    for key in ("lr", "gamma", "gae-lambda", "clip", "entropy", "max-grad", "value-coef"):
        cfg.add_argument("--" + key, type=float)
    args = vars(parser.parse_args())
    settings = {k: args.pop(k) for k in Config.__annotations__}
    settings = {k: v for k, v in settings.items() if v is not None}
    if args["resume"] and settings:
        parser.error("Resume inherits the saved settings. Use only run and device options.")
    args["name"] = args["name"] or datetime.now(timezone.utc).strftime("mappo-%Y%m%dT%H%M%S%fZ")
    torch.set_num_threads(1)
    try:
        start, end = args.pop("schedule_start"), args.pop("schedule_end")
        lr, entropy = args.pop("lr_end"), args.pop("entropy_end")
        if any(x is not None for x in (start, end, lr, entropy)):
            args["annealing"] = Annealing(0 if start is None else start, end, lr, entropy)
        checkpoint = train(config=None if args["resume"] else Config(**settings), **args)
    except (ValueError, FileExistsError, FileNotFoundError) as exc:
        parser.error(str(exc))
    print(f"Saved {checkpoint}")


if __name__ == "__main__":
    main()
