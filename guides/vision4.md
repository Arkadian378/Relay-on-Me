# When should Scout keep moving?

[Guide index](README.md) · [Vision inputs](vision3.md) · [Training rule](#what-changes-during-learning) · [Comparison after retraining](vision4-comparison.md)

A rover that pauses after taking a photo may be waiting for confirmation. A rover that pauses before taking any photo can spend the same time without helping delivery. The current Vision controller distinguishes these cases before sampling its action.

| Situation | What happens to the wait action |
| --- | --- |
| No receipt pending and Scout can advance or take the photo | Remove the optional wait |
| A photo is pending | Apply the [transfer and route budget](radio.md#decide-whether-to-wait) |
| The controller requires a stop | Keep the stop available |

The [first comparison](vision-comparison.md) suggested unnecessary pauses explained many timeouts. We tested the rule first by replacing individual decisions with the weights held fixed, then by [retraining under the rule](#what-changes-during-learning). The two tests answer different questions. One measures the immediate effect of changing a decision. The other lets both rovers adapt.

## Replication with frozen Vision v3 weights

Removing optional Scout holds improved success from **220/300 (73.3%) to 284/300 (94.7%)**, a gain of 21.3 percentage points on fresh radio draws. This measures a change in execution with the same five Vision v3 checkpoints. The subsequent [four-way comparison](vision4-comparison.md) reports results after training v4.

We repeated the [100-pair pilot](vision-comparison.md) on radio blocks 22–24. The 300 pairs share 20 development layouts × 3 radio draws × 5 training initializations. These are 60 map and radio combinations shared across the five policies. The 60 radio seeds were disjoint from the 440 checked in earlier development panels and validation. All cases came from `eval`. No test or OOD mission was used.

For each pair we ran the original policy and then applied the pilot rule. If the Scout chose to hold with no pending confirmation and had exactly one legal forward action, the evaluator issued that action. The Relay still used its learned policy. The audit checked the masks and actions before the first change, the Relay action at that change and agreement on untouched missions. The intervention changed 254 missions.

| Initialization | Original | With override | Recovered | Lost |
|---|---:|---:|---:|---:|
| 7 | 50/60 | 59/60 | 9 | 0 |
| 42 | 38/60 | 58/60 | 21 | 1 |
| 123 | 49/60 | 59/60 | 11 | 1 |
| 456 | 44/60 | 53/60 | 10 | 1 |
| 789 | 39/60 | 55/60 | 16 | 0 |
| Total | 220/300 | 284/300 | 67 | 3 |

All three blocks improved, from 74 to 95, 75 to 94 and 71 to 95 successes out of 100 respectively. Three original successes became delivery timeouts on Industrial 602003 (42), Office 603003 (123) and Labyrinth 601000 (456). The repeated use of layouts and training seeds limits generalization to unseen environments.

| End state | Original | With override |
|---|---:|---:|
| Complete | 220 | 284 |
| Missing at least one photo | 54 | 0 |
| All photos taken, base missing data | 23 | 16 |
| All data received, final acknowledgement pending | 3 | 0 |
| Collision | 0 | 0 |

Of the 54 missions that ran out of time before taking all three photos, 45 succeeded and nine timed out during delivery. The override recovered 19 of 23 delivery failures and all three final acknowledgement failures. Both arms had zero rejected captures. The shutter issue previously seen on 604002 remains unresolved.

The Scout took C an average of 9.17 s earlier across the 246 pairs that both captured C. The 217 shared successes finished 8.08 s earlier on average. On-site confirmations increased from 504 to 549, and Relay arrivals from 22 to 24 across 45 planned crossings per arm. See the [delivery traces](vision-delivery.md) for what still failed.

## What changes during learning

Select `--mode vision --state-version 4` to use the new [Scout rule](../relay_on_me/inspection02/scout_rules.py). When no captured photo is awaiting confirmation and the Scout can advance or take a photo, the environment removes `hold` from its action mask. This happens before the actor samples a move. PPO uses the stored mask to recompute the likelihood of that move. The centralized critic also sees the updated mask. Constraints that require a stop and the bounded wait option after capture remain in place. The existing `no-guards` ablation disables this rule together with the other Scout guards.

The [Vision v3](vision3.md) architecture, rewards, RGB frames, noisy odometry, Relay decisions, radio and handoff rules stay the same. V4 is opt-in. Existing checkpoints retain their original version on resume. Start a fresh v4 run to train under the new rule.

When only one action is legal, it has probability one and gives no policy gradient. The transition still contributes to the critic. The training log now counts each rover's [steps with more than one legal action](training.md) in `train[].choice_steps` in `episodes.jsonl`. Check this number alongside the losses. The Scout can still learn choices around confirmations and returns.

## CUDA integration check

We ran two PPO updates with two workers on an RTX 3060, using scenario and initialization seed 7. The four complete training missions supplied 564 joint steps. The Scout had multiple legal actions on 15 steps (2.7%), and the Relay had a choice on all 564. After loading the saved model on CPU, we verified parameter changes in both visual encoders and the critic. Both checkpoints passed the same two validation missions. These checks cover training and serialization only. They are too small to estimate the policy's success rate.

Starting from the first checkpoint reproduced the second update's training episodes, RNG states and validation records. The default CUDA run showed numerical differences in actor weights after the update. The largest absolute difference was 0.0004743 in the Relay encoder. The critic weights matched exactly.

We repeated the two updates and the resume with deterministic PyTorch algorithms and a fixed cuBLAS workspace setting in both processes. On this machine the resumed model, optimizer tensors, CPU and GPU RNG states, training episodes, losses and validation records then matched exactly. This is a local reproducibility check. The trainer keeps its existing defaults.

## Reproduce

Use the [CUDA environment](cuda.md) at the repository root and fresh output names. The [replication](../relay_on_me/learning/vision_confirm.py) requires the archived v3 comparison and its selected checkpoints. It writes the two raw logs, a CSV of the intervention and a paired summary. The remaining commands run the short v4 integration check and repeat the second update from the first checkpoint.

```powershell
.\.dist\venv-cuda\Scripts\python.exe -u -m relay_on_me.learning.vision_confirm .dist/runs/vision3-paired-01 .dist/runs/vision3-confirm-01
if ($LASTEXITCODE -ne 0) { throw "Vision v3 replication failed" }
.\.dist\venv-cuda\Scripts\python.exe -u -m relay_on_me.learning.train --name vision4-check-01 --mode vision --state-version 4 --device cuda --seed 7 --init-seed 7 --workers 2 --updates 2 --save-every 1 --eval-episodes 2
if ($LASTEXITCODE -ne 0) { throw "Vision v4 training failed" }
.\.dist\venv-cuda\Scripts\python.exe -u -m relay_on_me.learning.train --name vision4-resume-01 --resume .dist/training/vision4-check-01/checkpoints/update-000001.pt --device cuda --updates 1 --save-every 1 --eval-episodes 2
```

To repeat the deterministic check, use the same settings for the initial and resumed processes. The following PowerShell commands configure only the child processes.

```powershell
$det = "import os; os.environ['CUBLAS_WORKSPACE_CONFIG']=':4096:8'; import torch; torch.use_deterministic_algorithms(True); from relay_on_me.learning.train import main; main()"
.\.dist\venv-cuda\Scripts\python.exe -u -c $det --name vision4-deterministic-01 --mode vision --state-version 4 --device cuda --seed 7 --init-seed 7 --workers 2 --updates 2 --save-every 1 --eval-episodes 2
if ($LASTEXITCODE -ne 0) { throw "Vision v4 training failed" }
.\.dist\venv-cuda\Scripts\python.exe -u -c $det --name vision4-det-resume-01 --resume .dist/training/vision4-deterministic-01/checkpoints/update-000001.pt --device cuda --updates 1 --save-every 1 --eval-episodes 2
```
