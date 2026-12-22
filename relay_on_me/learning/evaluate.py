"""Run matched local MAPPO evaluations on the V2 development split."""
import argparse
from datetime import datetime, timezone
import hashlib
import io
import json
from pathlib import Path
import platform

from relay_on_me import ROOT


def digest(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def policies(paths):
    """Use exactly the trainer's initialization. The first checkpoint sets mode and seed."""
    import torch
    from .networks import MAPPO
    from .trainer import Config

    models, sources = {}, {}
    if not paths:
        raise ValueError("Supply at least one checkpoint")
    for path in paths:
        payload = path.read_bytes()
        checkpoint = torch.load(io.BytesIO(payload), map_location="cpu", weights_only=True)
        if checkpoint["version"] != 1:
            raise ValueError("Unsupported checkpoint format")
        cfg = Config(**checkpoint["config"])
        if not models:
            seed, mode, version = cfg.seed, cfg.mode, cfg.state_version
            weight_seed = cfg.weight_seed
            torch.manual_seed(weight_seed)
            models["initial"] = MAPPO(mode,state_version=version,ablation=cfg.ablation).eval()
            sources["initial"] = dict(seed=seed, mode=mode)
            if cfg.init_seed is not None:
                sources["initial"]["init_seed"] = weight_seed
        elif (seed, mode, weight_seed) != (cfg.seed, cfg.mode, cfg.weight_seed):
            raise ValueError("Compare checkpoints with the same mode and training seed")
        elif version != cfg.state_version or cfg.ablation != models["initial"].ablation:
            raise ValueError("Use radio_sweep to compare different State versions")
        name = f"update-{checkpoint['update']:06d}"
        if name in models:
            raise ValueError(f"Duplicate update {name}")
        model = MAPPO(mode,state_version=version,ablation=cfg.ablation)
        model.load_state_dict(checkpoint["model"], strict=True)
        models[name] = model.eval()
        sources[name] = dict(file=path.name, update=checkpoint["update"],
                             steps=checkpoint["steps"], episodes=checkpoint["episodes"],
                             sha256=hashlib.sha256(payload).hexdigest())
    return models, sources


def policy_episodes(models, specs, workers):
    from relay_on_me.inspection02.parallel import ParallelEnv
    from .trainer import collect

    first = next(iter(models.values()))
    options = dict(ablation=first.ablation) if first.ablation else {}
    with ParallelEnv(specs[:workers], first.mode, state_version=first.state_version, **options) as pool:
        for start in range(0, len(specs), workers):
            batch = specs[start:start+workers]
            for name, model in models.items():
                for parked in (False, True):
                    variant = name + ("-parked" if parked else "")
                    _, rows = collect(pool, model, batch, evaluation=True,
                                      park_relay=parked, record_actions=True)
                    for index, row in enumerate(rows, start):
                        yield dict(case=index, method=variant, **row)


def write_json(path, value):
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps(value, indent=2, allow_nan=False) + "\n", encoding="utf-8")
    tmp.replace(path)


def eval_cases(seed, count):
    from relay_on_me.inspection02.environments import radio_config
    from .trainer import schedule

    specs = schedule("eval", seed, 0, count)
    for spec in specs:
        spec["radio"] = radio_config(spec["radio"])
    return specs


def evaluate(paths, *, name, workers=6, count=20, root=ROOT / ".dist" / "evaluations"):
    import mujoco
    import torch
    from relay_on_me.dashboard.training import safe_name
    from relay_on_me.inspection02.mission import DEADLINE
    from relay_on_me.inspection02.physics import WHEEL_TORQUE_NM
    from relay_on_me.inspection02.warehouse import ARCHIVE
    from relay_on_me.local_motion import HZ
    from .trainer import append
    from .references import references
    from .report import report

    if not 1 <= workers <= 20 or not 1 <= count <= 20:
        raise ValueError("Expected 1 to 20 workers and 1 to 20 eval maps")
    torch.set_num_threads(1)
    models, sources = policies(paths)
    seed, mode = sources["initial"]["seed"], sources["initial"]["mode"]
    specs = eval_cases(seed, count)
    methods = [n + suffix for n in models for suffix in ("", "-parked")]
    scene = ARCHIVE if ARCHIVE.exists() else ROOT / ".dist" / "scene.zip"
    config = dict(version=1, mode=mode, state_version=models["initial"].state_version,
                  seed=seed, sources=sources, cases=specs, methods=methods, ablation=models["initial"].ablation,
                  decision_hz=1, control_hz=HZ, deadline_s=DEADLINE, wheel_torque_nm=WHEEL_TORQUE_NM,
                  scene=scene.name, scene_sha256=digest(scene), workers=workers, device="cpu",
                  torch=str(torch.__version__), mujoco=mujoco.__version__, python=platform.python_version())
    folder = Path(root) / safe_name(name)
    folder.mkdir(parents=True, exist_ok=False)
    write_json(folder / "config.json", config)
    print(folder, flush=True)
    total = len(methods) * count
    for i, row in enumerate(policy_episodes(models, specs, workers), 1):
        append(folder / "episodes.jsonl", row)
        print(f"{i}/{total} | {row['method']} | map {row['spec']['seed']} | "
              f"{row['outcome']} | {row['acks']} ACKs | {row['elapsed_s']} s", flush=True)
    references(folder, workers)
    report(folder)
    return folder


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("paths", type=Path, nargs="+", help="Trainer checkpoints from one experiment")
    parser.add_argument("--name", default=datetime.now(timezone.utc).strftime("eval-%Y%m%dT%H%M%S%fZ"))
    parser.add_argument("--workers", type=int, default=6)
    parser.add_argument("--count", type=int, default=20, help="First N maps in the trainer's eval order")
    args = parser.parse_args()
    try:
        evaluate(**vars(args))
    except (ValueError, KeyError, OSError) as exc:
        parser.error(str(exc))


if __name__ == "__main__":
    main()
