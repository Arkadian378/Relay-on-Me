"""Measure real MAPPO collection and optimization on paired train scenarios."""
import argparse
from dataclasses import asdict, replace
import json
from pathlib import Path
from statistics import median
from time import perf_counter

from relay_on_me.inspection02.parallel import ParallelEnv
from relay_on_me.inspection02.warehouse import ARCHIVE
from relay_on_me.learning.evaluate import digest, write_json


def order(devices, index):
    return devices if index%2==0 else devices[::-1]


def summarize(records, devices):
    groups = {}
    for row in records:
        if not row["warmup"]:
            key = row["mode"],row["repeat"]
            group = groups.setdefault(key,{})
            if row["device"] in group:
                raise ValueError("Duplicate timing")
            group[row["device"]] = row
    if not groups:
        raise ValueError("No measured updates")
    for group in groups.values():
        if set(group)!=set(devices) or any(row["cases"]!=group[devices[0]]["cases"] or
                row["config"]!=group[devices[0]]["config"] for row in group.values()):
            raise ValueError("Missing or mismatched timing pair")
    result = {}
    for mode in sorted({key[0] for key in groups}):
        stats = result[mode] = {}
        for device in devices:
            rows = [g[device] for (m,_),g in groups.items() if m==mode]
            stats[device] = dict(repeats=len(rows),steps=sum(r["steps"] for r in rows),
                median_steps_per_s=median(r["steps_per_s"] for r in rows),
                median_collect_s=median(r["collect_s"] for r in rows),
                median_ppo_s=median(r["ppo_s"] for r in rows),
                median_update_s=median(r["collect_s"]+r["ppo_s"] for r in rows),
                peak_allocated_mib=max(r["peak_allocated_mib"] for r in rows))
        if "cpu" in stats and "cuda" in stats:
            stats["cuda_over_cpu"] = stats["cuda"]["median_steps_per_s"]/stats["cpu"]["median_steps_per_s"]
            pairs = [g["cpu"] for (m,_),g in groups.items() if m==mode]
            if all("replay" in r for r in pairs):
                stats["same_batch_ppo"] = dict(
                    median_cuda_s=median(r["replay"]["seconds"] for r in pairs),
                    median_speedup=median(r["ppo_s"]/r["replay"]["seconds"] for r in pairs))
    return result


def initialize(cfg, device):
    import torch
    from relay_on_me.learning.networks import MAPPO

    torch.manual_seed(cfg.weight_seed)
    model = MAPPO(cfg.mode,state_version=cfg.state_version).to(device)
    return model,torch.optim.Adam(model.parameters(),lr=cfg.lr)


def replay_on_cuda(cfg, episodes):
    """Time the exact CPU batch and permutation again, including normal PPO input transfers."""
    import torch
    from relay_on_me.learning.ppo import optimize

    model,optimizer = initialize(cfg,"cuda")
    # Native CUDA collection already returns GPU log probabilities.
    logs = torch.stack([t.log_probs for e in episodes for t in e]).cuda()
    stream = iter(logs.unbind())
    batch = [[replace(t,log_probs=next(stream)) for t in e] for e in episodes]
    torch.cuda.synchronize()
    start = perf_counter()
    torch.manual_seed(cfg.weight_seed+1)
    losses = optimize(model,optimizer,batch,cfg)
    torch.cuda.synchronize()
    return dict(seconds=perf_counter()-start,losses=losses)


def measure(pool, cfg, specs, device, repeat):
    import torch
    from relay_on_me.learning.ppo import optimize
    from relay_on_me.learning.trainer import collect

    model,optimizer = initialize(cfg,device)
    if device=="cuda":
        torch.cuda.synchronize()
        torch.cuda.reset_peak_memory_stats()
    start = perf_counter()
    trajectories,reports = collect(pool,model,specs)
    if device=="cuda":
        torch.cuda.synchronize()
    middle = perf_counter()
    # Match the sequence of minibatch permutations for equal rollout lengths.
    torch.manual_seed(cfg.weight_seed+1)
    losses = optimize(model,optimizer,trajectories,cfg)
    if device=="cuda":
        torch.cuda.synchronize()
    end = perf_counter()
    steps = sum(map(len,trajectories))
    peak = torch.cuda.max_memory_allocated()/2**20 if device=="cuda" else 0.
    return dict(mode=cfg.mode,config=asdict(cfg),cases=specs,device=device,
                repeat=repeat,warmup=repeat<0,steps=steps,steps_per_s=steps/(end-start),
                collect_s=middle-start,ppo_s=end-middle,losses=losses,
                peak_allocated_mib=peak,episode_steps=[r["steps"] for r in reports],
                outcomes=[r["outcome"] for r in reports]),trajectories


def main():
    # Keep Torch out of the spawned MuJoCo processes.
    import platform
    import torch
    import mujoco
    from relay_on_me.diagnostics.check_cuda import cuda_info
    from relay_on_me.learning.trainer import Config, schedule

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("folder",type=Path)
    parser.add_argument("--devices",choices=("cpu","cuda"),nargs="+",default=["cpu","cuda"])
    parser.add_argument("--modes",choices=("state","vision"),nargs="+",default=["state","vision"])
    parser.add_argument("--vision-version",type=int,choices=(1,3,4),default=1)
    parser.add_argument("--repeats",type=int,default=4)
    parser.add_argument("--workers",type=int,default=6)
    parser.add_argument("--threads",type=int,default=1)
    parser.add_argument("--seed",type=int,default=7)
    args = parser.parse_args()
    if args.repeats<1 or args.threads<1 or any(len(set(xs))!=len(xs) for xs in (args.devices,args.modes)):
        parser.error("Use positive counts and unique modes and devices")
    torch.set_num_threads(args.threads)
    base = Config(workers=args.workers,seed=args.seed)
    gpu = cuda_info() if "cuda" in args.devices else None
    args.folder.mkdir(parents=True,exist_ok=False)
    write_json(args.folder/"config.json",dict(python=platform.python_version(),torch=str(torch.__version__),
        mujoco=mujoco.__version__,threads=args.threads,workers=args.workers,seed=args.seed,
        modes=args.modes,vision_version=args.vision_version,devices=args.devices,
        repeats=args.repeats,gpu=gpu,scene_sha256=digest(ARCHIVE)))
    records = []
    with (args.folder/"timings.jsonl").open("x",encoding="utf-8") as file:
        for mode in args.modes:
            version = 3 if mode=="state" else args.vision_version
            first = schedule("train",base.seed,0,base.workers)
            with ParallelEnv(first,mode,state_version=version) as pool:
                for repeat in range(-1,args.repeats):
                    cfg = replace(base,mode=mode,state_version=version,init_seed=(base.seed+repeat)%(2**31))
                    offset = (args.repeats if repeat<0 else repeat)*cfg.workers
                    specs = schedule("train",cfg.seed,offset,cfg.workers)
                    # Load each batch outside the timer so the first device pays no extra map cost.
                    pool.reset({i:s["radio"]["seed"] for i,s in enumerate(specs)},specs=dict(enumerate(specs)))
                    paired = {}
                    for device in order(args.devices,repeat):
                        row,episodes = measure(pool,cfg,specs,device,repeat)
                        paired[device] = row
                        if device=="cpu" and "cuda" in args.devices:
                            cpu_batch = episodes
                        del episodes
                    if len(paired)==2:
                        paired["cpu"]["replay"] = replay_on_cuda(cfg,cpu_batch)
                        del cpu_batch
                    for device,row in paired.items():
                        records.append(row)
                        print(json.dumps(row,allow_nan=False),file=file,flush=True)
                        print(f"{mode} {repeat} {device} | {row['steps']} steps | "
                              f"{row['collect_s']:.3f}s collect | {row['ppo_s']:.3f}s PPO | "
                              f"{row['steps_per_s']:.2f} steps/s",flush=True)
    stats = summarize(records,args.devices)
    write_json(args.folder/"summary.json",stats)
    print(json.dumps(stats,indent=2))


if __name__ == "__main__":
    main()
