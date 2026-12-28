# Test changes to the learning rate and exploration

[Experiment guide](experiments.md) · [Training curves](stability.md#original-training-curves) · [Replication](lr-replication.md) · [Reproduce](#reproduce)

Start several continuations from the same saved model and optimizer state. Keep one schedule unchanged. In a second run reduce the learning rate, which scales optimizer steps. In a third reduce the entropy bonus, which encourages the policy to explore. Compare each continuation with the starting checkpoint as well as the unchanged run.

The pilot deliberately focused on one training run that had deteriorated. Across 60 development missions the lower learning rate gave 57 successes and nine Relay arrivals, while the unchanged continuation gave 42 successes and no arrivals. The starting model already finished 56 missions. The [replication](lr-replication.md) tests how much of that effect survives a different initialization.

## What we held fixed

The [training curves](stability.md) showed a decline from 19 to 15 successes for initialization 42 between updates 450 and 500. We deliberately picked this interval after inspecting the original run. The same run recovered to 19 at update 550. This is a targeted diagnostic on one initialization. It cannot establish an average benefit over random seeds or sustained stability over longer training.

We restored the model, Adam state and Torch RNG from update 450 at 375,994 joint steps. The constant-rate continuation is the original training history. Each new branch changes one coefficient linearly in cumulative joint steps, evaluated after collecting each rollout. Both branches reproduced the first six recorded episodes exactly. All 300 training scenarios matched in order for each of the three continuations. Fifty updates with six workers fix the episode count. The policies can take different numbers of steps.

| Continuation | Learning rate | Entropy coefficient | Last joint step |
|---|---:|---:|---:|
| Original | 0.0003 | 0.01 | 417,403 |
| Lower learning rate | 0.0003 → 0.00006364 | 0.01 | 416,775 |
| Lower entropy coefficient | 0.0003 | 0.01 → 0.002080 | 416,990 |

The configured endpoints were 0.00006 and 0.002 at step 417,403. Both new runs finished update 500 a little before that step. The table shows the last applied values. Schedules are optional, stored with each checkpoint and inherited on resume.

## Original validation streams

| Weights | Success / 20 | On-site ACKs | Ready / 3 | Arrived / 3 | Mean ACK latency |
|---|---:|---:|---:|---:|---:|
| Starting point, update 450 | 19 | 41 | 2 | 2 | 11.50 s |
| Constant, update 500 | 15 | 32 | 1 | 0 | 10.68 s |
| Lower learning rate, update 500 | 19 | 47 | 3 | 3 | 10.70 s |
| Lower entropy coefficient, update 500 | 19 | 38 | 1 | 1 | 13.73 s |

Both new branches still failed Office 603003. Latencies include confirmed photos only, so a failed delivery can make this average look better. The arrival denominator counts plans available on the current map and channel. Choosing support does not guarantee staging, permission or arrival.

## Fresh radio streams

We replayed all four checkpoints on the same 20 eval layouts using three additional radio draws per layout. The 60 seeds in blocks 13–15 do not overlap the previous 260 development draws. These 240 missions reuse layouts and one initialization. No test or OOD maps were used.

| Weights | Success / 60 | On-site ACKs | Voluntary support in missions | Ready → granted → arrived / 9 | ACK latency |
|---|---:|---:|---:|---:|---:|
| Starting point | 56 | 121 | 44 | 7 → 7 → 7 | 11.66 s |
| Constant | 42 | 95 | 53 | 3 → 0 → 0 | 12.54 s |
| Lower learning rate | 57 | 128 | 53 | 9 → 9 → 9 | 10.79 s |
| Lower entropy coefficient | 53 | 114 | 56 | 3 → 3 → 3 | 12.99 s |

The learning rate branch recovered 16 missions and lost one against the original continuation. It finished 4.62 s earlier on average across their 41 shared successes. Both chose support voluntarily in 53 missions. The decisive difference in crossing behavior appears after that choice. With constant coefficients, three staging attempts reached readiness and none received permission. With the lower learning rate, all nine reached the final target. No collisions occurred.

Against the starting checkpoint the same branch gained two missions and lost one, all on Industrial 602003. It failed twice on Office 603003 and once on Industrial 602003. Its four additional successes relative to the entropy branch came without losing any of that branch's successes. A longer matched experiment across multiple initializations should check whether this difference persists. The existing trainer defaults remain unchanged.

## Reproduce

From the repository root, use the original seed 42 training folder. Choose unused names for new branches and the replay output.

```powershell
$resume = '.dist/training/state3-500k-42/checkpoints/update-000450.pt'
foreach ($arm in 'lr','entropy') {
  $opt = if ($arm -eq 'lr') { @('--lr-end','0.00006') } else { @('--entropy-end','0.002') }
  .\.venv\Scripts\python.exe -u -m relay_on_me.learning.train --name "state3-schedule-$arm-42" --resume $resume --updates 50 --save-every 50 --eval-episodes 20 --device cpu --schedule-start 375994 --schedule-end 417403 @opt
  if ($LASTEXITCODE -ne 0) { throw "Training failed" }
}
.\.venv\Scripts\python.exe -m relay_on_me.learning.schedule_report .dist/training/state3-500k-42/checkpoints/update-000450.pt .dist/training/state3-schedule-lr-42 .dist/training/state3-schedule-entropy-42 .dist/runs/selection-01/branches.json
if ($LASTEXITCODE -ne 0) { throw "Branch audit failed" }
.\.venv\Scripts\python.exe -m relay_on_me.learning.schedule_sweep .dist/training/state3-500k-42/checkpoints/update-000450.pt .dist/training/state3-schedule-lr-42 .dist/training/state3-schedule-entropy-42 .dist/runs/state3-schedule-01
```

The [branch audit](../relay_on_me/learning/schedule_report.py) verifies the shared settings, matching training cases, schedule values, recorded step counts and validation cases. The [replay](../relay_on_me/learning/schedule_sweep.py) checks checkpoint identities and action legality and exports the radio configuration, raw decisions, a mission CSV and paired contrasts. See also the [early selection analysis](early-selection.md) across the eleven original runs.
