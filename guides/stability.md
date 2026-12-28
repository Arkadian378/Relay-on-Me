# Does coordination survive retraining?

[Experiment guide](experiments.md) · [Inspect the training curves](#original-training-curves) · [Reproduce locally](#reproduce-locally)

A policy trained with a support action may rely on that action. Disabling it during a replay measures dependence. Training another team without it tests whether the team can learn another strategy. Use the [fixed-weight comparison](cooperation.md) for the first question and this experiment for the second.

Compare each variant twice. The validation winner represents the model a user would keep. The last checkpoint compares runs at a similar training budget. If the ranking changes, report both.

| Completed missions out of 180 | Validation winner | Last checkpoint |
| --- | ---: | ---: |
| Full coordination | 174 | 156 |
| Without coordinated crossing | 167 | 160 |
| Without support | 164 | 160 |

The ranking changed with the selection rule. To investigate why, vary [wall loss on the same maps](wall-loss.md), check [when the best model appeared](early-selection.md) or test [a different learning rate](schedules.md). The following results come from development layouts in local MuJoCo.

## What changed

Each variant was trained from scratch with initializations 7, 42 and 123, scenario seed 7 and the same step target. The full model can choose a support target and initiate a negotiated crossing. No crossing retains reserved support targets. No support removes that action and the associated crossing plan. These retrained policies can learn alternative behaviors. The [previous experiment](cooperation.md) instead changed the permitted actions during inference.

The original validation ranking chose each checkpoint before the replay. The final checkpoint ends the first complete rollout batch reaching 500,000 joint steps. Selected checkpoints have different training costs. The final comparison controls for the training budget.

| Variant | Checkpoint | Success / 180 | On-site ACKs | ACK latency (s) | Completion time (s) |
|---|---|---:|---:|---:|---:|
| Full | Selected | 174 | 405 | 10.28 | 139.36 |
| No crossing | Selected | 167 | 365 | 11.60 | 139.82 |
| No support | Selected | 164 | 349 | 11.75 | 136.87 |
| Full | Final | 156 | 362 | 10.96 | 137.46 |
| No crossing | Final | 160 | 360 | 11.73 | 138.07 |
| No support | Final | 160 | 337 | 11.68 | 135.82 |

Completion time averages successes. Latency averages confirmed images and on-site totals include partial missions. The apparent time improvement for the final full model reverses on matched cases. On the 153 missions both completed, selected weights finished 1.45 seconds earlier on average. They recovered 21 missions and lost three relative to final weights.

| Initialization | Full selected → final | No crossing selected → final | No support selected → final |
|---|---:|---:|---:|
| 7 | 58 → 50 | 55 → 55 | 56 → 53 |
| 42 | 57 → 51 | 55 → 51 | 56 → 55 |
| 123 | 59 → 55 | 57 → 54 | 52 → 52 |

Each cell uses 60 cases. No crossing with initialization 7 selected its final checkpoint, so both roles share exactly the same 60 measurements. The 17 distinct checkpoints produced 1,020 physical simulation runs, including 926 successes, 94 timeouts and no collisions.

## How much depends on the map?

On matched selected checkpoints, full gained 11 missions and lost four against no crossing. Against no support it gained 15 and lost five. Warehouse 600002 alone accounted for nine gains in both comparisons. Excluding that layout gives 165/171 for full, 167/171 for no crossing and 164/171 for no support.

At 38 dB wall loss the selected models completed 81, 71 and 69 of 81 cases respectively. At 12 dB they completed 93, 96 and 95 of 99. Attenuation is fixed per layout in this panel. The two subsets differ in geometry, so these numbers cannot isolate the effect of attenuation. Three radio repeats and three training seeds per map yield repeated observations on just 20 layouts. No test or OOD layout was used.

## What deteriorated?

| Full policy | Discretionary support choices / opportunities | Arrivals / plans |
|---|---:|---:|
| 7 selected → final | 1,687/5,462 → 1,878/5,733 | 9/9 → 8/9 |
| 42 selected → final | 2,958/5,116 → 1,052/6,749 | 9/9 → 3/9 |
| 123 selected → final | 2,653/5,224 → 147/7,444 | 9/9 → 0/9 |

Choices count seconds with an alternative legal action, excluding mandatory controller steps. Across all full runs the Relay reached staging 27 times at selection and 16 times at the end. Grants and arrivals both fell from 27 to 11. The frequency of support alone does not explain the result for seed 7.

Warehouse 600002 illustrates two distinct failure modes. All nine selected full runs finished between 178.7 and 179.7 s against a 180 s deadline. Only two final runs succeeded, both with seed 42. The final seed 123 never staged. Final seed 7 still completed the crossing but captured C at 176 s instead of 173 s and missed the last confirmation on all three streams. No retrained ablation completed this layout.

### Original training curves

The nine histories include 110 validation checkpoints. Within each run, compare the last three regularly scheduled validations with the preceding three. Omit an off-cycle final save from these windows to avoid giving extra weight to near-identical training steps. The endpoint comparison above still uses every final save.

| Full seed | Earlier updates | Later updates | Mean validation successes / 20 | Relay arrivals / 9 |
|---|---|---|---:|---:|
| 7 | 300–400 | 450–550 | 19.67 → 19.00 | 9 → 8 |
| 42 | 350–450 | 500–600 | 19.00 → 16.67 | 8 → 2 |
| 123 | 350–450 | 500–600 | 19.33 → 17.67 | 8 → 4 |

Across those windows, full-model validation success fell from 174/180 to 160/180, with arrivals down from 25/27 to 14/27. These counts use the original validation streams. Individual curves oscillate. Seed 42 scored 15, 19 and 16 in its later window. The measurements show instability but do not identify an optimizer or reward term as the cause.

For the next experiment, retain validation-based selection, track the request and arrival rates alongside success, and check remaining time at capture C. Keep new radio evaluation separate from checkpoint selection. Testing both wall losses on each development layout would separate geometry from attenuation.

## Reproduce locally

Use the [CPU setup](cuda.md) and saved [State v3 training runs](state3.md). Choose a new name to preserve prior raw logs. The evaluator reserves the first six 20-case blocks and uses blocks 7–9. The 60 radio seeds share none of the 140 seeds used in original validation and earlier radio comparisons.

```powershell
$python = ".\.venv\Scripts\python.exe"
$name = "state3-stability-01"
$runs = foreach ($seed in 7, 42, 123) {
    "state3-500k-$seed"
    "state3-no-crossing-500k-$seed"
    "state3-no-support-500k-$seed"
}
& $python -m relay_on_me.learning.ablation_sweep $name @runs --skip 6 --repeats 3 --workers 6
if ($LASTEXITCODE -ne 0) { throw "Simulation failed" }
& $python -m relay_on_me.learning.stability_curves $name
if ($LASTEXITCODE -ne 0) { throw "Training history audit failed" }
& $python -m relay_on_me.learning.stability_report $name
if ($LASTEXITCODE -ne 0) { throw "Replay audit failed" }
& $python -m relay_on_me.learning.stability_view $name
```

The local `.dist/sweeps/<name>/` directory holds raw logs, checkpoint identities, `curves.csv` and `trends.json`. The `.dist/evaluations/<name>/` directory contains the offline `stability.html`, one row per simulation in `missions.csv`, matched changes in `contrasts.json`, the simulator manifest and the dashboard summary. Training → Matched missions can filter the replay by family, wall attenuation and radio repeat.
