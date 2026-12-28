# How Scout and Relay choose their next moves

[Guide index](README.md) · [Waiting](#scout) · [Corridor access](#relay-and-handoff) · [Reward](#reward) · [Training commands](#mappo-training-and-ablations)

The State model makes two decisions in parallel. Scout chooses whether to keep inspecting, wait for a receipt or retreat. Relay chooses where to help based on the known layout and the last useful report from Scout. The [navigator](../relay_on_me/inspection02/navigation.py) then steers each rover between waypoints.

| Decision | Learned choice | Programmed constraint |
| --- | --- | --- |
| Inspect | Advance or capture | Follow the panel order and check distance and stopping state |
| Wait | Hold for a pending receipt when allowed | Estimate transfer time and reserve enough time to finish |
| Reposition | Choose a destination or request support | Rank reachable sites and protect Scout’s route |
| Cross a shared corridor | Request support and reach staging | Stay at staging until a fresh grant arrives |

Follow a decision from [observation and mask](../relay_on_me/inspection02/policy.py) to [coordination rules](../relay_on_me/inspection02/state3.py) to [control](../relay_on_me/inspection02/multiagent.py). For the underlying equations see [delivery time and link quality](radio.md) and [training rewards](training.md#reward-and-credit-assignment).

The published State interface uses `--mode state --state-version 3`. The earlier interface appears below for compatibility. The [movement study](cooperation.md) holds trained weights fixed. The [retraining study](stability.md) lets policies adapt when an option disappears.

## Local decisions

| Component | State v2 | State v3 |
|---|---|---|
| Scout actor | 43 inputs, 4 actions | 50 inputs, 4 actions |
| Relay actor | 58 inputs, 7 actions | 70 inputs, 8 actions |
| Central critic | 115 inputs | 135 inputs |
| Decision and control rates | 1 and 10 Hz | 1 and 10 Hz |

The [actors](../relay_on_me/learning/networks.py) retain their separate 256 × 256 MLPs. Only the critic gets both observations, both action masks and the three true link probabilities. Checkpoints include the version and ablation. Original State and Vision checkpoints keep their earlier dimensions. The expanded layers require new weights.

### Scout

The [wait estimator](../relay_on_me/inspection02/wait_budget.py) uses the local image length, outstanding ACKs, the age of the last shutter, the last fresh peer reception and the Relay's reported base beacon. It uses the static map and radio parameters. A missing beacon or a stale packet closes the voluntary wait at A and B. The seven added features encode signal availability, estimated fragment success, expected service time, remaining slack, backlog, shutter age and wait feasibility.

A fragment needs two forward and two reverse transmissions. The [worked example](radio.md#decide-whether-to-wait) shows how link quality changes the wait decision. Assuming independent attempts at the current signal level, the model uses `q = (p_sr × p_rb)²` and estimates `0.4 + 0.5 × (1/q − 1)` seconds per fragment. A fragment contains at most 1,150 bytes. Retries, correlated shadowing and motion can invalidate this approximation. The estimate never inspects the simulator's transfer progress.

The first decision after A or B can choose to wait only with one pending image, predicted full service within eight seconds and enough slack to finish. The shutter second counts toward the eight seconds. Holding commits until ACK or expiry. C retains the original bounded wait option. Remaining drive time uses path lengths, turns, waypoint overhead and a 15% development margin because the original travel estimate was optimistic. The Scout reserves eight seconds for the final ACK. When the reserved grid cannot cover C, it also budgets the drive to the first homebound waypoint with nominal coverage through the preferred C site and one extra service window. If none exists, it skips optional early waits.

### Relay and handoff

The [support action](../relay_on_me/inspection02/state3.py) targets the best reserved site for the oldest unconfirmed panel or the next inspection. The Relay keeps only the highest ACK count received in a fresh Scout message. The extra twelve features are that count, three panel flags, three nominal link margins from the current position, a target displacement and three flags for plan availability, staging and permission.

When B or C lacks a viable reserved site, the [planner](../relay_on_me/inspection02/corridor.py) searches the connected grid for a common B/C site. It ranks candidates by weakest nominal hop and requires the route from the A staging site to clear the B-to-C route by at least 0.90 m in the plan. No map identifier or fixed crossing time enters this rule.

1. The Relay selects support, reaches the A staging point and broadcasts `ready`. It stays there while waiting.
2. On the way to B, the Scout checks a fresh request against the remaining route to B and onward to C. Once clear, it disables return into the corridor and repeatedly broadcasts `released`.
3. Only a fresh grant switches the Relay to the shared path. The permission is irreversible for this episode. The Relay follows that path and remains at the destination. Reset clears both commitments.

The two flags travel on the same lossy 2 Hz PeerState channel as the other fields. Silence never grants access. A lost grant can strand the Relay at staging. A plan that cannot be negotiated may reduce success. The 0.90 m planning check is geometric and does not guarantee a minimum physical separation under tracking error. Collision detection remains active. There is no general two-way traffic planner.

Building all 100 train maps at both wall losses produced a handoff plan on 7 maps at 12 dB and 13 maps at 38 dB, spanning 17 distinct geometries. This checks static eligibility only. In longer runs, count plans, requests, grants and arrivals separately using the per-episode `coordination` field. A low rate of support actions may leave very few completed handoffs for training.

### Reward

The team keeps the 180 s deadline, +100 for completion, +30 per unique confirmed photo and +20 per on-site ACK, along with existing time, backlog, timeout, collision and individual movement terms. A confirmed photo now earns an additional `max(0, 6 − 0.25 × latency_seconds)` once. The extra reward is capped at 18 per mission. Higher signal strength alone earns nothing. Compare mission outcomes, latency and confirmations across objectives.

## Scripted trials

Use the [local setup](../README.md#inspection-02) and training dependencies. Supply a new directory for each command.

```powershell
python -m relay_on_me.diagnostics.state3_trials .dist/runs/state3-all --seed 7 --workers 6 --repeats 3
python -m relay_on_me.diagnostics.state3_trials .dist/runs/state3-recovery --seed 7 --workers 6 --repeats 3 --recovery-pair
```

The [script](../relay_on_me/diagnostics/state3_trials.py) selects support whenever available. The Scout captures when ready, advances when possible and uses the selected wait rule. It can retreat after the final window when permitted. No learned weights are loaded. The original four-way run used 240 episodes. A follow-up used 120 episodes to repeat the selective control and compare the return reserve. The 60 repeated controls matched in actions, image events, outcomes and elapsed times. The current five-way command reproduces the five distinct variants together.

| Rule | Success | ACKs on site A / B / C | Mean finish (s) | Mean ACK latency (s) |
|---|---:|---:|---:|---:|
| Reserved route, immediate departure at A and B | 57/60 | 0 / 0 / 45 | 130.07 | 10.54 |
| Handoff enabled, immediate departure at A and B | 60/60 | 0 / 0 / 54 | 130.14 | 9.54 |
| Handoff and unconditional waits | 51/60 | 55 / 54 / 48 | 133.52 | 8.81 |
| Selective waits without return reserve | 57/60 | 51 / 49 / 54 | 137.25 | 8.72 |
| Selective waits with return reserve | 60/60 | 48 / 46 / 54 | 139.19 | 9.13 |

These are 20 eval geometries with three radio streams each. Finish times include successes only and latency includes confirmed photos only. There were no collisions. Using the handoff recovered Warehouse 600002 on three seeds and saved 2.50 s across the 57 shared successes versus the reserved controller. Three layouts used a shared path. On Warehouse 600002 the Scout granted access at 103.3 s, the Relay received it at 103.6–104.1 s and reached the site at 131.1–132.1 s. The last ACK arrived at 178.7–179.2 s.

The first selective rule lost Warehouse 600003 on three seeds. Adding a 24.85 s recovery allowance there recovered those cases and cost six on-site confirmations across the set. The allowance was designed after observing eval failures. The 60/60 result needs independent testing on held-out layouts. The faster handoff controller is a strong baseline for future training.

Outputs include the exact eval cases and scene digest in `config.json`, decisions and coordination times in `trials.jsonl`, mission metrics in `missions.csv` and paired differences in `summary.json`.

## MAPPO training and ablations

For a fixed step budget, use the same scenario seed with independent initializations. Run sequentially from the repository root in the CPU environment.

```powershell
foreach ($seed in 7, 42, 123, 456, 789) {
    python -m relay_on_me.learning.train --name "state3-500k-$seed" --state-version 3 --seed 7 --init-seed $seed --workers 6 --target-steps 500000 --save-every 50 --eval-episodes 20 --device cpu
    if ($LASTEXITCODE -ne 0) { throw "Training failed for seed $seed" }
}
```

`--target-steps` counts joint training steps across all workers, including steps in a resumed checkpoint. Evaluation contributes zero steps. The trainer finishes the first batch reaching the target and saves and validates its checkpoint, even between scheduled saves. Six episodes of at most 180 steps can overshoot by up to 1,079 steps. The final row of `metrics.jsonl` gives the actual total.

For fresh runs with the same step target, the ablation report pairs only the final validations. It records both checkpoint names, actual steps and episode counts under `validation.target_steps.endpoints`. A faster policy may complete more episodes within the same budget. The separate validation summaries still rank individual checkpoints. For runs using `--updates`, the report pairs every matching checkpoint.

```powershell
foreach ($seed in 7, 42, 123) {
    foreach ($arm in "no-support", "no-crossing") {
        python -m relay_on_me.learning.train --name "state3-$arm-500k-$seed" --state-version 3 --ablation $arm --seed 7 --init-seed $seed --workers 6 --target-steps 500000 --save-every 50 --eval-episodes 20 --device cpu
        if ($LASTEXITCODE -ne 0) { throw "Training failed for $arm and seed $seed" }
        python -m relay_on_me.learning.validation_report ".dist/training/state3-$arm-500k-$seed"
    }
    python -m relay_on_me.learning.ablation_report ".dist/training/state3-500k-$seed" ".dist/training/state3-no-support-500k-$seed" ".dist/training/state3-no-crossing-500k-$seed"
}
```

Use `--state-version 3` explicitly. The default remains State v1. Keep `--seed 7` fixed to preserve the train and validation order and radio conditions. Vary `--init-seed` for Torch initialization, action sampling and PPO minibatch shuffling. Omitting that flag restores the historical behavior of using the scenario seed for Torch as well. Resume inherits both settings, the ablation and the optimizer state.

| Optional flag | One change relative to full v3 |
|---|---|
| `--ablation no-guards` | Remove the v2 idle and reversal limits and their individual penalties. The ACK window and corridor commitment remain active. |
| `--ablation no-bonus` | Remove the 20-point on-site incentive. |
| `--ablation no-speed` | Remove the new early confirmation incentive. |
| `--ablation no-recovery` | Remove the extra return allowance from estimated slack. |
| `--ablation no-gate` | Allow the voluntary wait regardless of predicted service and slack. |
| `--ablation no-crossing` | Keep reserved support targets and disable the staging and handoff plan. |
| `--ablation no-support` | Mask the extra Relay action, including its handoff. Retain the same observation dimensions. |

Run the short CPU check from the repository root with fresh names. Keep the same settings for each arm.

```powershell
foreach ($arm in @("full","no-guards","no-speed","no-bonus")) {
    $options = @()
    if ($arm -ne "full") { $options = @("--ablation",$arm) }
    python -m relay_on_me.learning.train --name "state3-check-$arm-01" --state-version 3 --seed 7 --init-seed 7 --workers 6 --updates 1 --eval-episodes 2 --save-every 1 --device cpu @options
    if ($LASTEXITCODE -ne 0) { throw "Training failed for $arm" }
}
python -m relay_on_me.learning.ablation_report .dist/training/state3-check-full-01 .dist/training/state3-check-no-guards-01 .dist/training/state3-check-no-speed-01 .dist/training/state3-check-no-bonus-01
```

The [audit](../relay_on_me/learning/ablation_report.py) compares runs from scratch with identical settings except for the ablation. It checks matching first training scenarios and validation cases at each checkpoint. For reward-only changes it verifies that the first trajectories have matching episode outcomes, events, coordination and distances and reconstructs the incentive difference from ACKs. It writes `ablations.json` in the full run folder. Paired differences use full minus alternative. Compare success first, then on-site ACKs and latency. Raw rewards have different scales across arms.

Each arm collected 1,080 joint steps in six training episodes before the first PPO update. All six timed out in each arm. Removing only the on-site bonus reduced cumulative team reward by 40 points for the two on-site ACKs. Removing only the speed bonus reduced it by 51.5 points across twelve ACKs. This checks accounting before the first weight change.

After one update the full model and the model without the speed bonus each completed two of two eval episodes. The other two completed one each. **None selected support during these eight evaluation episodes.** This check establishes that training runs, weights change and validation works. It cannot rank the ablations or establish that a neural policy learned the handoff. The next comparison needs longer runs, multiple initializations and a fixed development schedule. Keep test and OOD layouts sealed until policy selection is complete.
