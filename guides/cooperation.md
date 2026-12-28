# Does moving Relay help?

[Experiment guide](experiments.md) · [Reproduce the comparison](#reproduce-the-comparison) · [Interpret the controls](#read-the-interventions)

A mobile relay changes what Scout hears. To isolate the effect of movement, reset both rovers and run the same trained team under three conditions. Keep the map, starting positions, radio seed, wall loss and deadline fixed. Let Scout respond to the observations it actually receives.

| Condition | What changes | What stays available |
| --- | --- | --- |
| Mobile | The learned Relay selects legal actions | Movement, support sites and corridor handoff |
| Parked | Force Relay to hold at launch | Radio forwarding and status messages |
| Restricted | Remove voluntary requests for support | Other moves and any mandatory handoff action |

Compare mission outcomes in pairs. Ask which layouts account for the difference and how often Scout received a receipt before leaving the panel. Among runs where both teams succeeded, compare elapsed time. The [retraining study](stability.md) asks a different question about how teams learn to compensate.

In the State development runs, movement helped on two layouts and hurt on one. The other 17 had identical completion outcomes. The detailed tables use the recorded experiment identifiers for reproducibility.

## Results on 23 December 2026

Campaign `state3-paired-01` completed all 1,380 missions with 1,209 successes, 171 timeouts and zero collisions. The 23 methods used the same 60 cases. All 600 intervention comparisons passed the action-prefix checks. All seven checkpoint hashes matched the files used for inference.

The mobile Relay improved mission completion on **two of the 20 layouts**. Across five separately trained policies and three radio repetitions per layout, it recovered 27 missions that timed out with the Relay parked. Two other missions succeeded only with the Relay parked. The net gain was 25 completions out of 300 paired comparisons, or 8.33 percentage points. The mobile policy finished a mean 0.35 s earlier on the 268 joint successes.

| Initialization | Mobile successes / 60 | Parked / 60 | Restricted / 60 | Mobile on-site ACKs | Mobile mean ACK latency (s) | Mobile mean success time (s) |
|---|---:|---:|---:|---:|---:|---:|
| 7 | 59 | 54 | 54 | 134 | 10.14 | 140.73 |
| 42 | 57 | 54 | 51 | 134 | 10.35 | 138.48 |
| 123 | 60 | 54 | 56 | 129 | 10.73 | 140.30 |
| 456 | 60 | 54 | 53 | 132 | 9.53 | 138.35 |
| 789 | 59 | 54 | 54 | 130 | 12.10 | 137.20 |

| Paired v3 condition | Successes / 300 | Confirmed photos / 900 | Confirmed on site |
|---|---:|---:|---:|
| Mobile | 295 | 895 | 659 |
| Parked | 270 | 855 | 545 |
| Restricted | 268 | 850 | 560 |

### What the Relay chose

Across 300 mobile missions, the Relay chose support in 11,882 of 25,660 decisions where another action was legal. It made at least one such choice in 299 missions. The controller required support in another 3,575 decisions. These correlated steps include repeated commands to the same target. The request counts below use one staging event per mission.

Of 45 missions with a planned shared path, the Relay staged in 44, the Scout granted access in 42 and the Relay accepted and arrived in all 42. The three incomplete handoffs occurred on Office 603002 with initialization 456. All three missions still succeeded. A handoff is one mechanism for completing the inspection.

Disabling discretionary support while retaining other movement options cost 29 successes and recovered two. Enabling it again reduced completion time by 2.85 s on the 266 joint successes. This measures the effect of access to the action for these trained policies. The target selection, route planner, permission exchange and mandatory commands are programmed. A separately trained policy without support could adapt differently.

### Where outcomes changed

Open the [synchronized Warehouse replay](https://arkadian378.github.io/Relay-on-Me/#comparison) for the first radio repetition with training seed 7. Select **B** to compare the two links at 142 seconds, then play through the deadline. The replay shows one of the 300 paired comparisons.

* **Warehouse 600002** accounted for 15 of the 27 gains over parking. Each mobile policy returned three ACKs in 179.2, 178.2 and 178.7 s in the three repetitions. All 15 parked and all 15 restricted runs received only one ACK. The smallest margin to the deadline was 0.8 s.
* **Office 603003** accounted for the other 12 gains. Initialization 42 timed out in all three repetitions after taking the third photo. The base never received it. All 15 parked missions timed out.
* **Labyrinth 601000** accounted for both losses. Initializations 7 and 789 failed to deliver C on the second radio repetition. Both completed that case with the Relay parked. For initialization 789, B was confirmed at 176.7 s, leaving just 3.3 s for the remaining transfer.
* On the other 17 layouts, mobile and parked mission outcomes always matched. Other metrics can still differ. The aggregate success gain depends heavily on the frequency of these three geometries.

### Earlier policies and reference controllers

| Method | Successes / 60 | Confirmed photos | On site | Mean success time (s) |
|---|---:|---:|---:|---:|
| State v1, update 40 | 57 | 174 | 0 | 132.21 |
| State v2, update 30 | 57 | 174 | 39 | 132.03 |
| Scripted recovery | 60 | 180 | 148 | 138.98 |
| Return | 56 | 173 | 0 | 128.85 |
| Fixed | 42 | 159 | 141 | 135.09 |
| Deploy | 39 | 156 | 138 | 137.02 |
| Reactive | 35 | 152 | 134 | 130.17 |
| Direct | 30 | 147 | 128 | 123.79 |

Both earlier policies timed out on all three Warehouse 600002 cases. Initialization 456 finished 4.20 s later than v2 on the 57 joint successes, with a 2.99 s reduction in mean latency on the 174 shared confirmations. Differences between generations also include training budget, rewards and controller changes.

Initialization 456 matched scripted recovery on completion and finished 0.63 s earlier on average across all 60 cases. Scripted recovery confirmed 16 more photos at the panels with lower mean latency (9.16 versus 9.53 s). Keep the scripted controller as a reference. These development results support a contribution from the learned Relay decisions within a programmed coordination protocol. They do not establish an overall advantage over the scripted policy.

## Reproduce the comparison

Use the [local CPU environment](cuda.md) with the Inspection 02 archive. Each training directory must contain its selected weights and a `validation-summary.json` from `relay_on_me.learning.validation_report`. Run these phases in sequence from PowerShell. Use a fresh campaign name for a new simulation.

```powershell
$python = ".\.venv\Scripts\python.exe"
$campaign = "state3-paired-01"
$runs = @("state3-500k-7", "state3-500k-42", "state3-500k-123", "state3-500k-456", "state3-500k-789", "state-100-01", "state-v2-100-01")
& $python -m relay_on_me.learning.cooperation $campaign --seed 7 --skip 3 --repeats 3 --workers 6
if ($LASTEXITCODE -ne 0) { throw "Reference phase failed" }
& $python -m relay_on_me.learning.cooperation_policies $campaign @runs --workers 6
if ($LASTEXITCODE -ne 0) { throw "Policy phase failed" }
& $python -m relay_on_me.learning.cooperation_report $campaign
```

The [panel](../relay_on_me/learning/cooperation.py) keeps the 20 V2 development layouts and their 12 or 38 dB wall losses. It excludes the original validation radio seeds and skips the first three repetitions used in previous diagnostics. Blocks four through six yield 60 distinct radio seeds. The three repetitions share geometries. All policies see the same 60 cases. Test and OOD remain sealed.

Checkpoint selection uses the original validation records. The ranking prioritizes mission success, then confirmations at the panels, then lower latency and earlier updates. Scenario seed 7 stays fixed. The five v3 initializations use different seeds for the weights, action sampling and PPO batches.

| Version | Initialization | Selected update | Evaluation conditions |
|---|---|---|---|
| v3 | 7, 42, 123, 456, 789 | 400, 350, 350, 500, 550 respectively | Mobile, parked and restricted |
| v2 | 7 | 30 | Mobile |
| v1 | 7 | 40 | Mobile |

Five policies × three conditions × 60 cases give 900 v3 missions. The earlier versions add 120 missions. The direct, return, fixed, deploy, reactive and scripted recovery controllers add 360. The [scripted recovery controller](../relay_on_me/diagnostics/state3_trials.py) uses the same State v3 planner and safety rules with explicit high-level decisions. All controllers decide at 1 Hz with 10 Hz control.

## Read the interventions

| Condition | Relay decision | Interpretation |
|---|---|---|
| Mobile | Highest-probability legal action | The deployed policy with all its controller rules |
| Parked | Hold at spawn throughout, keeping both radio hops and PeerState | Effect of allowing all Relay movement |
| Restricted | Exclude support only when another legal action exists, then choose the best remaining action | Effect of making discretionary support available to the trained policy |

The restricted intervention runs the original trained network without retraining. It preserves the planner, observations, other actions, and any mandatory support command. The controller can force hold while the Relay waits for authorization and force support after the grant. These steps must be counted separately. The [decision audit](../relay_on_me/learning/decision_audit.py) checks legality against the original masks, agreement with the simulator's support counter and event order. It also checks that actions and legal choices agree until the first intervention and that the Scout takes the same simultaneous action at that point.

## Inspect the evidence

* `.dist/sweeps/<campaign>/` contains the scene hash, cases, software versions, checkpoint hashes and raw JSONL logs. For learned policies, each pair of masks encodes Scout and Relay availability before intervention. Bit i indicates that action i is legal.
* `.dist/evaluations/<campaign>/missions.csv` groups one row per method and case. Join by case, map and radio seed. Blank intervention times mean no command changed or no intervention applied. An empty handoff time indicates that the event did not occur or does not apply.
* `layouts.csv` pairs each v3 initialization with its two controls, scripted recovery and return within each map. Gained and lost count radio repetitions. The on-site difference sums confirmations over those repetitions. Empty time or latency differences indicate no jointly observed endpoints. Each row repeats the mobile result for a different control, so filter by control before summing.
* `summary.json` includes paired differences, changed cases and separate breakdowns by radio repetition, family and attenuation. Training → Matched missions displays those breakdowns and exports the CSV.

The [report](../relay_on_me/learning/cooperation_report.py) rejects missing, duplicated or mismatched missions. Differences use the first method minus the second. Elapsed time uses only joint successes. Latency uses only panels acknowledged by both methods. On-site confirmations include partial missions. Aggregate reward is omitted because training objectives differ. Treat the results as repeated measurements on 20 development layouts with synthetic radio and approximate wheel contacts. The comparison cannot establish performance on new layouts or a physical robot.
