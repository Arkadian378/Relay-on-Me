# Separate the effect of a waiting rule from retraining

[Experiment guide](experiments.md) · [Waiting rule](vision4.md) · [Protocol](#protocol) · [Reproduce](#reproduce)

Use four runs of each development case to separate the choices made by an existing policy from the behavior learned under a new rule. Match layout, radio seed and training initialization across runs.

| Label in the report | What to compare |
| --- | --- |
| Vision v3 | Original camera policy, including optional pauses |
| Vision v3 + override | Same weights with unnecessary pauses replaced during execution |
| Vision v4 | Camera policy retrained with the wait action removed when progress is required |
| State v3 | Reference policy with simulator pose and its own waiting rules |

The retrained Vision team completed 294/300 missions and State completed 292/300. State received more confirmations at the panels and reached more shared support sites. The two-mission gap is small and the policies differ in sensing as well as action rules.

These **1,200 development missions** compare four variants on 300 cases. The [final evaluation](final-evaluation.md) also contains 1,200 missions, but compares two models on 600 unseen cases. Keep their denominators separate.

## Results

| Method | Successes | Missing a photo | Delivery timeout | Final ACK timeout | Confirmed photos | On-site ACKs | Relay arrivals |
|---|---:|---:|---:|---:|---:|---:|---:|
| Vision v4 | 294/300 | 0 | 6 | 0 | 894/900 | 592 | 32/45 |
| Vision v3 | 219/300 | 54 | 25 | 2 | 801/900 | 491 | 21/45 |
| Vision v3 + override | 285/300 | 0 | 15 | 0 | 876/900 | 539 | 24/45 |
| State v3 | 292/300 | 0 | 7 | 1 | 888/900 | 641 | 42/45 |

No collisions occurred. Vision v4 succeeded in 98 of 100 missions on each of the three radio blocks. It completed every run in Warehouse, Labyrinth and Open Field, 59/60 in Industrial and 55/60 in Office.

| Initialization | V4 update | Vision v4 | Vision v3 | V3 + override | State v3 |
|---|---:|---:|---:|---:|---:|
| 7 | 450 | 58/60 | 52/60 | 59/60 | 59/60 |
| 42 | 550 | 57/60 | 38/60 | 60/60 | 56/60 |
| 123 | 500 | 60/60 | 45/60 | 58/60 | 59/60 |
| 456 | 550 | 59/60 | 44/60 | 54/60 | 60/60 |
| 789 | 600 | 60/60 | 40/60 | 54/60 | 58/60 |

### What changed on the same cases?

| V4 compared with | V4 only | Other only | Both succeeded | Both failed | Mean completion time difference |
|---|---:|---:|---:|---:|---:|
| Vision v3 | 77 | 2 | 217 | 4 | −7.28 s |
| Vision v3 + override | 15 | 6 | 279 | 0 | +0.59 s |
| State v3 | 5 | 3 | 289 | 3 | +1.21 s |

Completion time uses only pairs in which both methods succeeded, with positive values indicating slower V4 completion. Across 885 photos confirmed by both V4 and State, confirmation took 1.25 s longer on average for V4. The Relay traveled 5.02 m per V4 mission and 9.01 m per State mission on average. State reached the staging point in 45/45 planned crossings and the destination in 42. Vision v4 reached staging in 35 and the destination in 32.

Vision v4 and State each completed 160/165 missions on the 12 dB layouts. At 38 dB they completed 134/135 and 132/135 respectively. Different layouts use different attenuation settings here. Use the [paired wall-loss experiment](wall-loss.md) to study the effect of attenuation on a fixed layout.

## How much did the hold rule explain?

The execution override changed 252 of the 300 v3 missions. At fixed weights it recovered 66 original failures and lost no original successes. The gain at fixed weights was 22 percentage points, compared with 25 points for v4 over original v3. The v4 run changed both training and execution, so its remaining nine net successes cannot be attributed solely to retraining.

The two ways to remove holds also fail on different cases. V4 won all 15 missions that defeated the v3 override. The override won all six that defeated v4. On Warehouse 600002, v4 completed all 15 missions, the override 11 and original v3 none. Relative to the v3 override, the additional training and the change to the action mask improved the aggregate score by three percentage points.

**Shutter tolerance.** Three original Vision v3 missions account for all 275 rejected capture attempts. At the first rejection in each, the Scout's estimated distance lay inside the 10 cm shutter radius while the actual distance exceeded it. The [local action rule](../relay_on_me/inspection02/policy.py) reads odometry and the [simulator](../relay_on_me/inspection02/multiagent.py) checks the physical position.

| Layout | Initialization | Radio seed | Estimated / actual distance at first rejection | Rejected attempts |
|---|---:|---:|---:|---:|
| Open field 604002 | 456 | 1440071391 | 9.89 / 10.29 cm | 135 |
| Open field 604001 | 42 | 1161508174 | 8.77 / 11.07 cm | 86 |
| Industrial 602003 | 42 | 1956431059 | 9.63 / 10.31 cm | 54 |

Both v4 and the v3 override completed these three cases without a rejected capture. The shutter tolerance is unchanged. The issue can recur on other trajectories.

## The six Vision v4 timeouts

All six occurred while sending photo C. We replayed those runs and all 14 successes from the same four layout and radio combinations. Recorded action masks, photo events including image hashes, elapsed time, movement distances, handoff history and outcomes matched in all 20 replays.

| Layout | V4 failures | Scout–Relay drops on C | Relay–base drops on C | What reached the base |
|---|---:|---:|---:|---|
| Office 603003 | 5 | 173/215 | 1/63 | Between 0 and 9 of 14 chunks |
| Industrial 602003 | 1 | 1/102 | 101/101 | 0 of 13 chunks |

The denominators count transmissions on the failed runs, including the return acknowledgements. On Office, initialization 42 missed C on every draw and initialization 7 missed it twice. The ten successful controls lost 28/336 transmissions on the Scout–Relay link. On Industrial, initialization 456 had 51 s of service available for C. Every attempt on the Relay–base link failed. The four matched controls had zero drops across 104 transmissions per link. Only this one Industrial radio draw required a replay.

The [earlier v3 diagnostics](vision-delivery.md) also identified these two weak links. A useful next experiment would measure whether the Relay can maintain Scout reception on Office while preserving the link to the base on Industrial. These traces locate the loss. They cannot establish which change to the controller would fix it.

## Protocol

We selected one validation checkpoint per initialization and method before the comparison. The selection rule prioritized mission success, then on-site acknowledgements, then lower latency and earlier updates. Vision v4 used the same training settings as Vision v3, with the [new Scout mask](vision4.md). The five runs took 7 h 13 min 44 s on an RTX 3060, including validation and ranking. They produced 65 checkpoints over 2,501,885 joint steps and 18,210 episodes.

During training the Scout had at least two legal actions on 83,469 steps (3.3%), with at least one choice in each episode. The Relay could choose on 2,366,502 steps (94.6%). The Scout's learned decisions are concentrated around confirmation waits and returns. Its other steps still supply value targets.

On the original 20 validation layouts, selected Vision v4 checkpoints completed 99/100 missions across the five seeds. The final checkpoints completed 87/100. At the 12 common validation checks through update 600, the pooled scores ranged from 82 to 97 out of 100. The following comparison evaluates the selected checkpoints under new radio draws. It does not evaluate the last checkpoints.

| Method | Training and execution |
|---|---|
| Vision v4 | RGB and noisy odometry. Removes unnecessary holds before sampling during training and execution. |
| Vision v3 | Original selected RGB and odometry checkpoints. |
| Vision v3 + override | Same v3 weights. Replaces an optional hold at execution when no ACK is pending and there is a unique legal forward action. |
| State v3 | Selected policies with privileged pose measurements and the original v3 decision rules. |

Each method ran 20 eval layouts × three radio draws × five training initializations. The 60 radio seeds in blocks 25–27 were disjoint from the 500 previously checked across validation and development experiments. Each group of four matched missions used the same initialization number, layout, wall attenuation and radio seed. The simulator used the same scene, 180 s deadline, 1 Hz decisions and 10 Hz control. State inference ran on CPU and Vision on CUDA. Changed motion can change the radio experience even with the same random seed.

The audit checks scenario coverage, action masks, event histories, sensor errors and checkpoint hashes. For the override it checks the trajectory up to the first changed decision, including the Relay action at that point. It also checks that the v4 mask excludes optional holds even if the actor would have moved anyway. All results are development measurements on recurring layouts and weights. Test and OOD remain unused.

## Reproduce

From the repository root, use the [CUDA environment](cuda.md), the archived Vision v3 and State v3 comparison, and all 15 training folders. Choose fresh output names for another run.

```powershell
.\.dist\venv-cuda\Scripts\python.exe -u -m relay_on_me.learning.vision4_sweep .dist/runs/vision3-paired-01 .dist/runs/vision4-paired-01
if ($LASTEXITCODE -ne 0) { throw "Matched evaluation failed" }
.\.venv\Scripts\python.exe -m relay_on_me.learning.vision4_report .dist/runs/vision4-paired-01
if ($LASTEXITCODE -ne 0) { throw "Report audit failed" }
.\.venv\Scripts\python.exe -u -m relay_on_me.diagnostics.vision_delivery .dist/runs/vision4-paired-01 .dist/runs/vision4-delivery-01 --arm vision4
```

The [sweep](../relay_on_me/learning/vision4_sweep.py) saves configuration, checkpoint digests and raw trajectories. The [report](../relay_on_me/learning/vision4_report.py) writes `missions.csv`, `summary.json` and an offline `comparison.html` with filters for initialization, block, wall attenuation, family and layout. The [delivery replay](../relay_on_me/diagnostics/vision_delivery.py) writes `traces.json` and `panels.csv`. Weights and raw files remain local.
