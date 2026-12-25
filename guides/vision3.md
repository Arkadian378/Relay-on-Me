# MAPPO-Vision v3

The [25 December evaluation](vision-comparison.md) covers the completed five-seed campaign, 600 matched missions and 100 additional replays testing optional Scout holds.

24 December 2026 · Local MuJoCo · Development split

Use `--mode vision --state-version 3` together. The version selects the shared decision interface. Vision v1 remains the default for older Vision commands. The v3 network needs a fresh initialization because its input and action dimensions changed. The transfer from [State v3](state3.md) covers the decision rules, features and rewards. The checks below use no pretrained State weights.

## Local decisions and privileged simulation

| Component | Input | Output |
|---|---|---|
| Scout | Front RGB, 50 numeric features and its own mask | 4 actions |
| Relay | Front RGB, 70 numeric features and its own mask | 8 actions including support |
| Critic | 135 numeric values including both masks and the three link probabilities | 2 value estimates |

Each actor has its own convolutional encoder for an 84 × 84 RGB frame and a separate numeric encoder. Each branch produces 128 features. Every second the actor samples from the allowed actions. The Relay can request a support target. The controller handles staging, the permission exchange and movement to the goal. The Scout uses the ACK wait budget and recovery reserve. The v3 ablation options apply to both sensor modes.

The known starting pose initializes synthetic odometry. Each rover integrates noisy increments from the simulator. The estimate feeds its local decision features and its outgoing PeerState packets. The actor can use map-derived features and received messages. It receives no direct simulator pose or critic input. The simulator still supplies poses to the waypoint controller and the inspection checks. During training, the critic uses privileged base features plus the v3 features observed by the actors. Reading the critic does not repeat the handoff logic. These assumptions limit claims about deployment on real robots.

## Sensor check

A scripted controller ran on 20 eval layouts with one matched radio draw per layout. Both modes completed 20/20, confirmed 48/60 photos on site and finished all three planned crossings. All paired completion and ACK latency averages matched. At decision boundaries, the largest observed planar odometry errors were 3.08 cm for the Scout and 1.99 cm for the Relay. The local script uses numeric observations and masks. This checks integration and handoff behavior. A learned advantage from pixels remains untested.

## GPU check

On an RTX 3060 with PyTorch 2.10.0 and CUDA 12.8, the largest absolute discrepancy between the CPU and CUDA outputs of Vision v3 was 8.35 × 10⁻⁷ or less for the two actors and the critic on the initial observation. All three modules updated in the 12-transition diagnostic.

A separate real PPO update collected two training episodes (360 joint steps) with two workers. Reloading the saved CUDA checkpoint on CPU confirmed changes in both convolutional encoders and the critic. Both validation missions timed out, with two and one confirmed photos respectively. These weights are for integration checks only.

## Reproduce both checks

Use the [Windows CUDA setup](cuda.md) and fresh output names on a repeat run.

```powershell
.\.venv\Scripts\python.exe -m relay_on_me.diagnostics.state3_trials .dist/runs/vision3-sensors-01 --sensor-pair --workers 2 --repeats 1
$gpu = ".\.dist\venv-cuda\Scripts\python.exe"
& $gpu -m unittest tests.test_cuda tests.test_networks
& $gpu -m relay_on_me.diagnostics.check_cuda --steps 12 --output .dist/runs/vision3-sensors-01/cuda.json
& $gpu -u -m relay_on_me.learning.train --name vision3-check-01 --mode vision --state-version 3 --device cuda --seed 7 --init-seed 7 --workers 2 --updates 1 --save-every 1 --eval-episodes 2
```

The sensor report includes raw trials and a CSV with the largest position error per rover per mission. The CUDA check compares CPU and GPU action probabilities and values, then verifies parameter updates. The training command saves a checkpoint and validation logs in `.dist/training/vision3-check-01/`. For a separate throughput measurement, use `--modes vision --vision-version 3` with `relay_on_me.diagnostics.benchmark_training`. The original December 22 Vision benchmark measured v1.
