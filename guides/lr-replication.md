# Repeat a learning-rate experiment across starting models

[Experiment guide](experiments.md) · [Original experiment](schedules.md) · [Matched evaluation](#matched-evaluation-on-new-radio-streams) · [Reproduce](#reproduce)

The pilot selected a training run after its validation score fell. To check for selection bias, repeat the same intervention on independently initialized runs and report those new comparisons separately. Each comparison uses the same initial checkpoint for the constant and decreasing learning rates.

Count both completed missions and receipts that return while Scout is still at the panel. On the two additional initializations, reducing the learning rate gained one mission in 120 and lost five such receipts. The pilot alone accounted for 12 of the 13 net gains in the pooled comparison. The evidence supports keeping the schedule optional.

## Experiment

The [pilot](schedules.md) used initialization 42 because its original success count had dropped from 19 to 15 at update 500. We kept that run and repeated the same intervention on initializations 7 and 123. We report the two additional initializations separately to show how much of the pooled effect depends on the pilot.

For each initialization we compared three policies. The first is the saved policy at update 450. The second is the original policy at update 500 with a constant learning rate of 0.0003. The third resumes update 450 with its optimizer and RNG state, then decreases the learning rate linearly from 0.0003 toward 0.00006. The schedule spans the joint step counts of the original updates 450 and 500 for that initialization. The entropy coefficient stays at 0.01 throughout.

Each continuation covers 50 updates with six workers, for 300 training episodes. In every pair the first six recorded episodes matched exactly. The full sequence matched the expected 300 training scenarios for scenario seed 7. Episode lengths can diverge after the first optimizer update, so the last applied rate depends on the realized step count.

| Initialization | Start steps | Constant end | Decay end | Last rate applied |
|---|---:|---:|---:|---:|
| 7 | 380,179 | 421,408 | 421,449 | 0.00006000 |
| 42, pilot | 375,994 | 417,403 | 416,775 | 0.00006364 |
| 123 | 376,066 | 416,809 | 416,697 | 0.00006066 |

## Original validation streams

| Seed | Start wins / 20 | Constant wins / 20 | Decay wins / 20 | On-site ACKs, constant → decay | Relay arrivals, constant → decay |
|---|---:|---:|---:|---:|---:|
| 7 | 19 | 20 | 19 | 44 → 45 | 2 → 3 |
| 42 | 19 | 15 | 19 | 32 → 47 | 0 → 3 |
| 123 | 19 | 19 | 19 | 41 → 40 | 3 → 1 |

The two additional runs finished 38/40 with decay and 39/40 with a constant rate. Including the pilot changes the result to 57/60 and 54/60. The new comparison below keeps all nine checkpoints fixed.

## Matched evaluation on new radio streams

We ran each checkpoint on 20 eval layouts with three radio draws per layout. The 60 radio seeds in blocks 16–18 share none of the 320 previously used development seeds. Each comparison matches initialization, map, radio seed and wall loss. The 540 missions reuse 20 layouts. No test or OOD data entered this experiment.

| Initialization | Start wins | Constant wins | Decay wins | On-site ACKs, constant → decay | Relay arrivals, constant → decay |
|---|---:|---:|---:|---:|---:|
| 7 | 56/60 | 60/60 | 59/60 | 135 → 129 | 7/9 → 9/9 |
| 42, pilot | 58/60 | 45/60 | 57/60 | 105 → 137 | 0/9 → 9/9 |
| 123 | 60/60 | 57/60 | 59/60 | 119 → 120 | 6/9 → 3/9 |
| Replications, 7 and 123 | 116/120 | 117/120 | 118/120 | 254 → 249 | 13/18 → 12/18 |
| All three | 174/180 | 162/180 | 175/180 | 359 → 386 | 13/27 → 21/27 |

For the two additional seeds, only three outcomes changed between the two continuations. Decay recovered two Office 603003 missions on seed 123 and lost one Labyrinth 601000 mission on seed 7. On the 116 shared successes, decay finished 0.52 s earlier on average. For photos confirmed by both policies, mean ACK latency rose by 0.35 s. No collisions occurred in the 540 missions.

The pilot reproduced a large gap between the two continuations. Decay regained twelve missions and lost none against constant training, yet its 57 successes still fell one short of the starting policy. Across all three seeds, decay gained just one net success over stopping at update 450 and recorded three fewer Relay arrivals. With only two additional initializations, the results do not establish that decay consistently improves the policy. They cover one late training interval in State v3. They leave the effect on Vision v3 open.

## Reproduce

From the repository root, use the three original training folders and the existing [pilot branch](schedules.md) for seed 42. The first command creates only the two new training folders. Skip that loop if they already exist. Use an unused output path for the evaluation.

```powershell
foreach ($seed in 7, 123) {
    $base = ".dist/training/state3-500k-$seed"
    $history = Get-Content "$base/metrics.jsonl"
    $start = ($history[449] | ConvertFrom-Json).step
    $end = ($history[499] | ConvertFrom-Json).step
    .\.venv\Scripts\python.exe -u -m relay_on_me.learning.train --name "state3-schedule-lr-$seed" --resume "$base/checkpoints/update-000450.pt" --updates 50 --save-every 50 --eval-episodes 20 --device cpu --schedule-start $start --schedule-end $end --lr-end 0.00006
    if ($LASTEXITCODE -ne 0) { throw "Training failed for seed $seed" }
}
.\.venv\Scripts\python.exe -u -m relay_on_me.learning.lr_sweep .dist/runs/state3-lr-01 --workers 6 --repeats 3 --skip 15
```

The [evaluator](../relay_on_me/learning/lr_sweep.py) checks checkpoint hashes, training settings, rollout history and action masks. The output folder contains the protocol and validation scores in `config.json`, decisions in `missions.jsonl`, one row per mission in `missions.csv` and paired statistics in `summary.json`. The latter reports each seed individually, the two additional seeds under `replication` and all three under `pooled`.
