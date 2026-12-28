# How walls change delivery

[Experiment guide](experiments.md) · [Signal equation](radio.md#estimate-the-signal-on-one-link) · [Reproduce](#reproduce)

A higher loss per wall can weaken a radio link or change which support sites the planner considers viable. To measure that combined effect, replay each map twice. Keep the walls, starting poses, model and random seed fixed. Change only the penalty per wall.

An increase from 12 to 38 dB removes another 26 dB on a link crossing one wall. A clear link has no such penalty. Inspect the first unfinished photo and the time left at the last panel before drawing conclusions from average coverage.

The full State model finished **176/180** missions at 12 dB per wall and **168/180** at 38 dB. Nine losses came from one warehouse, while one labyrinth mission improved. The [earlier comparison](stability.md) assigned each map just one loss setting and missed that warehouse failure.

## Design

The nine validation-selected checkpoints were frozen before the replay. Each of three variants uses initializations 7, 42 and 123. We ran each checkpoint on 20 eval layouts, three radio seeds per layout and two wall losses, giving 1,080 missions. Radio blocks 10–12 follow the previous experiments. Each pair shares its physical layout, initialization, checkpoint and radio seed. The evaluator checks the generated layout specification outside the radio field and the checkpoint digest.

The wall loss changes the simulated channel and the channel estimates used to plan movements. A different route or wait can therefore improve a mission at higher loss. These are paired outcomes for the whole system. The nine observations on each layout share geometry, and the 180 cases per setting do not represent 180 independent layouts. No test or OOD data entered the comparison.

| Retrained variant | Successes at 12 dB | At 38 dB | Gained / lost at 38 dB | On-site ACKs at 12 / 38 dB | Paired ACK latency change |
|---|---:|---:|---:|---:|---:|
| Full | 176 | 168 | 1 / 9 | 416 / 386 | +1.74 s |
| No crossing | 168 | 150 | 1 / 19 | 396 / 327 | +3.63 s |
| No support | 163 | 153 | 3 / 13 | 364 / 318 | +2.74 s |

Latency compares the same confirmed photos. For the 167 missions the full model finished at both settings, the mean time difference was +0.09 s at 38 dB. No collisions occurred. On-site ACKs include partial missions. The full Relay voluntarily chose support at least once in 178/180 and 179/180 missions respectively. It reached the requested position on all 18 and 36 planned crossings.

## Two different warehouse failures

**Warehouse 600003** went from 9/9 to 0/9 for each variant. With the full policy, the Scout took photo C at 143 s in all 18 cases. At 12 dB the last confirmation arrived between 166.2 and 178.7 s. At 38 dB the base never received C by the 180 s deadline. Neither setting offered a crossing plan. The strongest nominal bottleneck among seven reserved sites at C fell from −80.23 to −132.23 dBm, below the −72 dBm midpoint. The calculated recovery reserve grew from 24.85 s to 47.03 s against only 37 s left. This suggests checking earlier recovery or an alternative Relay site. These estimates do not prove that the layout is unsolvable.

**Warehouse 600002** finished 9/9 with the full model at both losses. Neither retrained ablation finished any of those cases. The full Scout captured C at 173 s with a minimum final ACK margin of 0.3 s. This case is sensitive to small timing changes.

At 38 dB the full model gained 18 missions over no crossing with no losses. Nine gains came from 600002, five from Office 603003, three from Labyrinth 601000 and one from Labyrinth 601001. The full model also gained 15 over no support with no losses. These comparisons include all behavior learned during retraining. A gain on a layout without a crossing plan cannot be attributed directly to a crossing action.

## Reproduce

Use the [State training artifacts](state3.md) and a fresh experiment name.

```powershell
$python = ".\.venv\Scripts\python.exe"
$name = "state3-wall-01"
$runs = foreach ($seed in 7, 42, 123) {
    "state3-500k-$seed"
    "state3-no-crossing-500k-$seed"
    "state3-no-support-500k-$seed"
}
& $python -m relay_on_me.learning.wall_sweep $name @runs --skip 9 --repeats 3 --workers 6
if ($LASTEXITCODE -ne 0) { throw "Simulation failed" }
& $python -m relay_on_me.learning.wall_report $name
```

The raw cases, actions and masks stay in `.dist/sweeps/<name>/`. The report in `.dist/evaluations/<name>/` contains `layouts.csv`, `missions.csv`, `contrasts.json`, `wall.json` and the dashboard summary. Missing capture or confirmation margins are blank. Use the dashboard wall-loss filter to inspect individual checkpoints.
