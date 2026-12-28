# Evaluate a trained team on unseen maps

[Experiment guide](experiments.md) · [Failure stages](#failure-stage-and-radio-performance) · [Protocol](#protocol-fixed-before-execution) · [Reproduction](#reproduce-the-frozen-comparison)

Use two sets of unseen layouts to distinguish a new arrangement of familiar shapes from a change in building geometry. Fix the model files, evaluation rules and radio assignments before running either set. Score a mission only when Scout receives all three confirmations within the deadline without a collision.

- **Test** uses 30 new layouts with familiar shapes. Each model gets 450 missions.
- **Unfamiliar geometry** uses 10 larger sites with irregular boundaries or linked rooms. The reports call this out-of-distribution (OOD). Each model gets 150 missions.

Each case pairs one layout, one radio assignment and one training initialization. The first two score columns give each model's total. The next four divide the same cases by who succeeded. The table retains the stored model identifiers so each result can be traced to the [published protocol](../relay_on_me/learning/final_protocol.json).

Both models finished roughly 91% of missions on familiar shapes and 73% on unfamiliar ones. Vision finished four more missions in the first group. State finished one more in the second. The largest common difficulty was moving between linked rooms.

| Split | Layouts | Vision v4 | State v3 | Vision only | State only | Both succeeded | Both failed |
|---|---:|---:|---:|---:|---:|---:|---:|
| Test | 30 | 411/450 (91.3%) | 407/450 (90.4%) | 14 | 10 | 397 | 29 |
| OOD | 10 | 109/150 (72.7%) | 110/150 (73.3%) | 11 | 12 | 98 | 29 |

On the earlier [development panel](vision4-comparison.md) the corresponding rates were 98.0% and 97.3%. The test results give a more realistic estimate for unseen maps drawn from familiar geometry types. The larger OOD shift warrants a separate score.

## Where the policies struggled

![Successes and attempts by floor plan for State v3 and Vision v4](mission-success.svg)

| Geometry | Split | Vision v4 | State v3 |
|---|---|---:|---:|
| Rectangle | Test | 90/90 | 90/90 |
| Square | Test | 90/90 | 90/90 |
| T | Test | 89/90 | 88/90 |
| L | Test | 79/90 | 78/90 |
| U | Test | 63/90 | 61/90 |
| Irregular | OOD | 71/75 | 72/75 |
| Linked rooms | OOD | 38/75 | 38/75 |

On test, both policies completed every mission on 21 of the 30 layouts. Two Warehouse maps, 700001 and 700005, accounted for 18 of 29 shared failures. On OOD, all 29 shared failures occurred in linked rooms. Warehouse 800001 alone accounted for 15. Both policies failed every run there, including at the lower wall attenuation.

| Family | Test Vision | Test State | OOD Vision | OOD State |
|---|---:|---:|---:|---:|
| Warehouse | 70/90 | 71/90 | 15/30 | 15/30 |
| Labyrinth | 82/90 | 78/90 | 22/30 | 25/30 |
| Industrial | 82/90 | 83/90 | 20/30 | 19/30 |
| Office | 87/90 | 85/90 | 22/30 | 21/30 |
| Open field | 90/90 | 90/90 | 30/30 | 30/30 |

## Failure stage and radio performance

The simulator recorded zero collisions and zero rejected capture attempts across the 1,200 missions. Most timeouts occurred after all three photos had been taken, with the base still missing data. The stage identifies the unfinished milestone. It does not identify a particular faulty hop.

| Split | Policy | Incomplete capture | Incomplete delivery | Awaiting final ACK | Confirmed photos | On-site ACKs |
|---|---|---:|---:|---:|---:|---:|
| Test | Vision v4 | 1 | 37 | 1 | 1,284/1,350 | 931 |
| Test | State v3 | 0 | 43 | 0 | 1,275/1,350 | 953 |
| OOD | Vision v4 | 3 | 37 | 1 | 391/450 | 235 |
| OOD | State v3 | 1 | 39 | 0 | 395/450 | 263 |

On Warehouse 800001, Vision timed out twice before capturing C. In the other 13 failures its first unconfirmed photo was B nine times and C four times. State took all three photos every time, with B still pending ten times and C five times. A stalled earlier photo can prevent a later photo from entering service. A useful follow-up would study queue progress and coverage through doorways on new development maps. Reusing these final layouts for tuning would invalidate an independent follow-up test.

| Split | Policy | Mean coverage | Mean weak link time | Mean Relay travel | Relay arrivals / planned |
|---|---|---:|---:|---:|---:|
| Test | Vision v4 | 80.8% | 30.5 s | 4.75 m | 27/45 |
| Test | State v3 | 80.9% | 30.3 s | 9.48 m | 36/45 |
| OOD | Vision v4 | 75.1% | 43.0 s | 5.87 m | 17/25 |
| OOD | State v3 | 77.5% | 38.5 s | 10.88 m | 21/25 |

Coverage is the fraction of time both links met the radio threshold. The means include all outcomes. The State Relay traveled farther and arrived more often. Among shared successes, State finished 0.54 s sooner on test and 1.19 s sooner on OOD on average. Its mean capture-to-confirmation delay was 0.23 s shorter on the 1,256 shared test confirmations and 1.09 s shorter on the 377 shared OOD confirmations.

## Variation across training seeds

| Initialization | Test Vision | Test State | OOD Vision | OOD State |
|---|---:|---:|---:|---:|
| 7 | 82/90 | 83/90 | 23/30 | 22/30 |
| 42 | 80/90 | 79/90 | 20/30 | 21/30 |
| 123 | 81/90 | 82/90 | 22/30 | 23/30 |
| 456 | 84/90 | 83/90 | 18/30 | 23/30 |
| 789 | 84/90 | 80/90 | 26/30 | 21/30 |

## Protocol fixed before execution

The [frozen manifest](../relay_on_me/learning/final_protocol.json) and [runner](../relay_on_me/learning/final_sweep.py) were committed at `2de2b56` before evaluating the first held-out mission. The ten checkpoint hashes match the models used in the [development comparison](vision4-comparison.md). We kept all five initialization seeds per policy and verified each model before loading it. The trainer remains limited to train and eval. Neither controller received any post-selection override.

| Initialization | Vision v4 update | State v3 update |
|---|---:|---:|
| 7 | 450 | 400 |
| 42 | 550 | 350 |
| 123 | 500 | 350 |
| 456 | 550 | 500 |
| 789 | 600 | 550 |

We used the complete V2 split manifest. Each family contributes six test layouts and two OOD layouts. Test uses new instances of the five familiar floor plans. OOD uses larger sites with irregular boundaries or linked rooms. Size, geometry and obstacle placement can change together. The results describe these shifts jointly.

Each layout has three fresh radio draws and five paired initializations. The 120 radio seeds are distinct from the 560 checked development and validation seeds. Each draw uses 12 or 38 dB of wall attenuation. Both settings occur on each layout and their counts balance within each family, split and draw. The attenuation changes with the radio seed, so these runs cannot isolate the effect of attenuation. Both methods used the same map, attenuation, radio seed and initialization number in each pair. The resulting link conditions can differ as the policies move.

Six local MuJoCo workers executed deterministic decisions at 1 Hz with 10 Hz control. Vision used CUDA, local RGB and noisy odometry with the v4 Scout action mask. State used CPU and simulator pose measurements. The primary outcome was receipt of all three unique photo acknowledgements by 180 simulated seconds. We scored test and OOD separately and retained unsuccessful missions. There was no held-out checkpoint selection.

Each layout recurs 15 times and each trained model recurs across layouts. Counts describe the frozen policies on this panel. They do not represent hundreds of independent maps. These results concern simulation with synthetic radio. They do not establish physical radio range or real-world robot performance.

## Reproduce the frozen comparison

Run from the repository root with the archived ten checkpoints, the original scene and the [CUDA environment](cuda.md). The evaluator requires a new output directory. To regenerate reports from recorded trajectories, use only the last command.

```powershell
.\.dist\venv-cuda\Scripts\python.exe -u -m relay_on_me.learning.final_sweep .dist/runs/final-01
if ($LASTEXITCODE -ne 0) { throw "Held-out run failed" }
.\.venv\Scripts\python.exe -m relay_on_me.learning.final_report .dist/runs/final-01
```

The [report](../relay_on_me/learning/final_report.py) verifies the frozen configuration, weights, cases, recorded decisions, action masks, pose traces and photo events. It emits `missions.csv`, `summary.json` and an offline `final.html`. Use the selector to inspect either split by layout, family, shape, initialization, wall attenuation or draw. The training files, scene and raw mission logs stay local.
