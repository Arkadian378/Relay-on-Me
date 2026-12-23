# Evaluating cooperation in State v3

The experiment measures the effect of letting a trained Relay move and, separately, letting it select the support action. Each Relay intervention keeps the Scout weights, geometry, wall loss, radio seed, initial poses and mission deadline fixed. It runs each mission from reset. The Scout can respond to changes in the Relay and radio feedback. Subsequent trajectories can diverge.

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
