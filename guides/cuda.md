# Choose a training device on Windows

[Guide index](README.md) · [Install](#create-the-cuda-environment) · [Benchmark](#verify-and-benchmark) · [Train](training.md#train-and-resume)

The [portable demo](demo.md) runs on a CPU. Use this guide if you want to measure whether a graphics processor speeds up training. Collecting episodes runs the simulator, while updating the networks runs PyTorch. A faster update may make little difference when simulation takes most of the time.

Keep your working CPU environment in `.venv`. Install the GPU build separately under `.dist/venv-cuda` so you can switch interpreters without replacing packages. Use Python 3.12 and the same [local scene export](inspection02.md#reproduce-the-experiment) in both environments. These checks do not start cloud physics.

When comparing devices, keep the worker count, training mode, batch size and seed fixed. Compare **joint steps per second** over full updates. Use the collection and optimization timings to locate the bottleneck. The [example measurements](#results-on-22-december-2026) describe one machine and an earlier Vision model.

## Create the CUDA environment

Check that `nvidia-smi` sees the intended GPU. The commands below assume a fresh CUDA directory, the original project interpreter and uv. Use `uv` in place of `.\.dist\setup\uv.exe` if installed on the PATH. The [official PyTorch wheel list](https://pytorch.org/get-started/previous-versions/) includes a Windows CUDA 12.8 build of the project's pinned PyTorch 2.10.0.

```powershell
$uv = ".\.dist\setup\uv.exe"
$cpu = ".\.venv\Scripts\python.exe"
$gpu = ".\.dist\venv-cuda\Scripts\python.exe"
& $uv venv --python $cpu .dist\venv-cuda
& $uv pip install --python $gpu --no-deps "torch==2.10.0+cu128" --index-url https://download.pytorch.org/whl/cu128
& $uv pip install --python $gpu -r requirements-training.txt
& $uv pip check --python $gpu
```

The first install selects the GPU wheel only. The second resolves the project and Torch dependencies. To keep all other package versions aligned with an existing CPU installation, use a constraint file with the second command.

```powershell
& $uv pip freeze --python $cpu | Where-Object { $_ -notmatch '^torch==' } | Set-Content -Encoding ascii .dist\common.txt
& $uv pip install --python $gpu -r requirements-training.txt -c .dist\common.txt
```

## Verify and benchmark

The device check includes State v3, Vision v1 and [Vision v3](vision3.md). To time the new Vision interface, pass `--vision-version 3` to the benchmark. The benchmark defaults to Vision v1 for compatibility.

Run from the root with a distinct output directory each time. The checks fail when CUDA is unavailable. The trainer still defaults to CPU. Select the CUDA interpreter and pass `--device cuda` to use the GPU with [State v3](state3.md) or Vision.

```powershell
& $gpu -m relay_on_me.diagnostics.check_cuda --steps 32 --output .dist/runs/cuda-check-01.json
& $gpu -m unittest tests.test_cuda tests.test_benchmark_training
& $gpu -m relay_on_me.diagnostics.benchmark_training .dist/runs/training-paired-01 --workers 6 --repeats 4
```

The [device check](../relay_on_me/diagnostics/check_cuda.py) copies the initial CPU model to CUDA for each mode and compares actor probabilities and critic outputs on identical MuJoCo observations. It then performs disposable gradient updates on CUDA. A separate short test uses a synthetic rollout to compare checkpoint resume against a continuous run including both RNG states, the model and Adam.

The [training benchmark](../relay_on_me/diagnostics/benchmark_training.py) uses the real parallel rollout and PPO implementation. Each mode starts with a warmup on each selected device. The measured pairs alternate CPU and CUDA order. Each pair starts from identical weights and the same train maps and radio streams. Episodes finish naturally. Native CPU and GPU action sampling can yield different paths and step counts. The total rate counts one step for both rovers and divides by collection plus optimization time. Map construction, process startup, checkpointing and evaluation are excluded. Timing boundaries synchronize CUDA.

The additional PPO replay feeds the exact CPU trajectories to a fresh CUDA model with the same initial weights and minibatch order. This measures the optimizer separately from rollout differences. Its time is excluded from total training throughput. A CUDA memory peak refers to tensors allocated by PyTorch in the trainer. The display, simulator rendering, driver and reserved allocator memory also use VRAM.

`config.json` records versions, devices and scene digest. `timings.jsonl` contains raw times, step counts, losses and cases. `summary.json` contains per-mode medians excluding warmup and the ratio of CUDA to CPU throughput. Use `--devices cpu` or `--devices cuda` for a single backend, or `--modes state` or `--modes vision` for one model. Single-device runs omit the extra replay.

## Results on 22 December 2026

Use the original CPU environment for State v3 and the CUDA environment for Vision on this machine at the measured batch size. The paired run used a Ryzen 5 5600X, RTX 3060 12 GB, driver 617.42, Python 3.12.16, MuJoCo 3.17.0 and PyTorch 2.10.0+cu128 for both devices. The separate CPU installation had the same 32 other packages and PyTorch 2.10.0+cpu.

The check used 32 transitions per mode. The largest initial absolute discrepancy across both actors and the critic was 4.18 × 10⁻⁷ or less. All six networks changed weights on CUDA. The short synthetic checkpoint test restored the model, Adam state and CPU and CUDA random states exactly.

Medians across four updates after warmup, with six workers, one Torch CPU thread, four PPO epochs, minibatches of 128 and scenario seed 7. Each update starts from fresh weights. Each column has its own median.

| Model | Device | Joint steps/s | Collect (s) | PPO (s) | Total (s) |
|---|---|---:|---:|---:|---:|
| State v3 | CPU | 146.27 | 7.01 | 0.31 | 7.35 |
| State v3 | CUDA | 128.20 | 7.79 | 0.57 | 8.36 |
| Vision v1 | CPU | 78.71 | 8.66 | 5.08 | 13.72 |
| Vision v1 | CUDA | 108.98 | 8.96 | 1.00 | 9.91 |

CUDA reduced median State throughput by 12.4% and increased Vision throughput by 38.5%. On identical CPU trajectories the median PPO speedup from CUDA was 0.61× for State and 5.16× for Vision. Vision still spent about nine seconds per update in collection. The separate CPU-only build measured 146.91 and 84.65 steps/s respectively. These short trials exclude layout reconstruction and saves. They measure performance for this configuration and cannot establish learning quality or predict exact campaign duration.
