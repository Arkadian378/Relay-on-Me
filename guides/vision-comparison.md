# Diagnose early stops in the original Vision policy

[Experiment guide](experiments.md) · [Sensor inputs](vision3.md) · [Test a rule change](vision4.md) · [Reproduce](#reproduce)

When a team times out, first check whether Scout reached the last panel. A missing photo and a failed transfer call for different investigations. Count optional pauses only when Scout could legally make progress and had no pending receipt.

This study compares **the original camera policy** (Vision v3) with State on the same development cases. State completed 294/300 and the original Vision policy completed 214/300. All 80 disagreements favored State. The [last-block intervention](#intervention-on-the-last-radio-block) changes Scout’s choice at execution time while keeping both rovers’ weights fixed.

The published Vision policy incorporates a revised waiting rule. See the [comparison after retraining](vision4-comparison.md) for that model and [unseen layouts](final-evaluation.md) for the final test.

## Protocol

Each model had five independent weight initializations and a 500,000 joint step target per run. Training used six simulators, scenario seed 7, a constant learning rate of 0.0003 and entropy coefficient 0.01. State trained on CPU and Vision on CUDA. Vision took 2,503,340 steps over 15,930 episodes. State took 2,501,204 over 18,060. Slower missions use more steps per episode.

We ranked saved weights on the original validation scenarios using successes, on-site ACKs, latency and earlier update. Those winners scored 74/100 for Vision and 99/100 for State. The last weights scored 63/100 and 89/100. The ten winners were fixed before this comparison. Both training histories used the same evaluation schedule. Across the ten common checks from updates 50 through 500, Vision scored between 41 and 64 out of 100, State between 85 and 96. At update 500, Vision missed at least one capture in 28 cases and State in five.

For each selected checkpoint we ran deterministic actions on 20 eval layouts with three radio draws per map. Radio blocks 19–21 share no seeds with the previous 380 development draws. We matched initialization, geometry, attenuation and radio seed. The 300 pairs share layouts and trained weights. Treat these numbers as development measurements. No test or OOD data entered the analysis.

| Initialization | Vision update | State update | Vision wins / 60 | State wins / 60 | Relay arrivals / 9, Vision vs State |
|---|---:|---:|---:|---:|---:|
| 7 | 538 | 400 | 51 | 60 | 6 vs 9 |
| 42 | 500 | 350 | 38 | 57 | 0 vs 9 |
| 123 | 400 | 350 | 47 | 59 | 7 vs 9 |
| 456 | 400 | 500 | 42 | 60 | 2 vs 6 |
| 789 | 100 | 550 | 36 | 58 | 9 vs 9 |

## Where time is lost

| Metric | Vision | State |
|---|---:|---:|
| All three captures | 247 | 300 |
| Confirmed photos | 799 | 890 |
| Confirmed on site | 502 | 680 |
| Missions with voluntary support | 277 | 299 |
| Ready → granted → arrived, out of 45 plans | 30 → 27 → 24 | 45 → 42 → 42 |
| Timeout before all captures | 53 | 0 |
| Timeout before delivery | 32 | 6 |
| Timeout awaiting final confirmation | 1 | 0 |
| Collisions | 0 | 0 |

Comparing raw mean completion times hides the gap because the two models finish different missions. On the 214 cases both completed, Vision was 8.31 s slower on average. Among the 247 where both captured C, Vision took that photo 8.72 s later. ACK latency rose by 0.90 s on jointly confirmed photos.

An optional idle decision means the Scout chose to hold before completing all captures when it could advance or take a photo and had no unconfirmed photo. The policy runs once per second. Vision averaged 8.89 such decisions on successes and 40.13 on timeouts before all captures. State recorded zero. Of the 53 incomplete inspections, 43 reached B, nine reached only A and one captured nothing. Of the 32 delivery timeouts, 13 had five seconds or less left after the last shot. In 28 only C was missing at the base, and in four both B and C were missing.

| Family | Vision wins / 60 | State wins / 60 |
|---|---:|---:|
| Warehouse | 30 | 60 |
| Labyrinth | 45 | 59 |
| Industrial | 42 | 58 |
| Office | 46 | 57 |
| Open field | 51 | 60 |

On Warehouse 600002, Vision never captured C in 15 missions even though the Relay arrived 11 times. State finished all 15. On Industrial 602003, all seven Vision failures reached C with 49–63 seconds left. That layout warrants checking the queue and radio path separately.

**One odometry failure.** On Open field 604002, initialization 456 and radio seed 1782950904, the estimated distance at the first shutter attempt was 9.99 cm. The simulator measured 10.29 cm, just beyond the 10 cm threshold. All 135 rejected attempts occurred in this one mission. No other Vision mission had a rejected shutter. Other effects of odometry on decisions remain possible. Pose errors were measured after action selection using the existing training critic vector.

## Intervention on the last radio block

After seeing optional holds on the first cases, we reserved the last 20 cases per initialization for a targeted replay. This diagnostic uses the same Vision weights, maps and radio streams as the third block. Whenever the Scout chose to hold with no pending ACK and exactly one legal forward action, the evaluator issued that action (advance or capture). The rule uses only local capture and confirmation flags and the original action mask. The Relay still follows its learned policy. The evaluator checks the action and mask prefix up to the first changed decision. Subsequent trajectories and radio conditions can change.

| Initialization | Original Vision | With idle override | State on the same cases |
|---|---:|---:|---:|
| 7 | 17/20 | 19/20 | 20/20 |
| 42 | 13/20 | 20/20 | 19/20 |
| 123 | 16/20 | 19/20 | 19/20 |
| 456 | 14/20 | 17/20 | 20/20 |
| 789 | 12/20 | 18/20 | 20/20 |
| Total | 72/100 | 93/100 | 98/100 |

The override affected 85 missions. It recovered 22 and lost one on Office 603003. The Scout captured C on all 100 missions. Of the 17 original capture timeouts, 14 became successes and three became delivery timeouts. Across the 83 missions where both Vision runs took photo C, the override advanced the shot by 9.45 s on average. Across 71 shared successes, it shortened the mission by 7.84 s on average. On-site confirmations rose from 168 to 186, with State at 231. Relay arrivals stayed at 8/15 and the override caused no collisions.

All seven remaining failures were delivery timeouts, four on Office 603003, two on Industrial 602003 and one on Warehouse 600002. The [delivery diagnosis](vision-delivery.md) traces the queue and both radio links for each timeout and eight successful controls. The override identifies a substantial cost of the learned holds on these cases. It does not explain why the actor learned to wait or isolate the effects of RGB and odometry. Deployment behavior and training defaults stayed unchanged.

The [replication on 300 new pairs](vision4.md) uses the next three radio blocks and the same Vision v3 checkpoints.

## Reproduce

Use the [CUDA environment](cuda.md) at the repository root with the five completed training folders for each sensor mode. Use a fresh output directory for each experiment.

```powershell
.\.dist\venv-cuda\Scripts\python.exe -u -m relay_on_me.learning.vision_sweep .dist/runs/vision3-paired-01
if ($LASTEXITCODE -ne 0) { throw "Matched replay failed" }
.\.venv\Scripts\python.exe -m relay_on_me.learning.vision_report .dist/runs/vision3-paired-01
if ($LASTEXITCODE -ne 0) { throw "Report audit failed" }
.\.dist\venv-cuda\Scripts\python.exe -u -m relay_on_me.learning.vision_idle .dist/runs/vision3-paired-01
```

The [replay](../relay_on_me/learning/vision_sweep.py) records action masks, events, distance estimates and checkpoint digests. The [report](../relay_on_me/learning/vision_report.py) writes `missions.csv` and `summary.json` with contrasts by seed, family, map, wall loss and radio block. The [intervention](../relay_on_me/learning/vision_idle.py) writes its own files under `no-idle/`. Its cases 0–19 correspond to cases 40–59 of the main panel. Raw logs and weights remain local.
