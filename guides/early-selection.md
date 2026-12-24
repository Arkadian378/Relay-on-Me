# Early selection on the State v3 training histories

24 December 2026 · Retrospective validation analysis

**Keep the validation winner for each run.** With three non-improving checks after warmup, an early stop would have retained the same weights in all five full runs and saved 204,287 of 2,501,204 joint training steps (8.2%). The six retrained ablations show a cost to that shortcut. Keep training budgets equal for comparisons between variants.

## What the rule sees

At each save, rank the policies seen so far by completed missions, then on-site confirmations, lower mean ACK latency and finally earlier update. Keep the winner. Count a miss only at or after 250,000 joint steps. Reset the miss count on any improvement, including a tie broken by ACK count or latency. Stop on the third consecutive miss, or at the original training limit if it comes first. The winner may be older than the stopping checkpoint.

The [implementation](../relay_on_me/learning/early_selection.py) replays the original validations in order. It verifies the complete history separately for comparison. Each run evaluated the same 20 maps every 50 updates and once at the final save if needed. The rule sees neither subsequent scores nor the new radio replays. The trainer still runs to the requested budget by default.

| Runs | Same checkpoint | Steps saved | Early wins | Best over all saves | Last weights | Early / best on-site ACKs |
|---|---:|---:|---:|---:|---:|---:|
| Full, 5 seeds | 5/5 | 204,287 | 99/100 | 99/100 | 89/100 | 229 / 229 |
| No crossing, 3 seeds | 1/3 | 401,945 | 57/60 | 57/60 | 54/60 | 123 / 127 |
| No support, 3 seeds | 2/3 | 408,899 | 54/60 | 55/60 | 53/60 | 120 / 121 |

The full runs with initializations 7, 42 and 123 stop at updates 550, 500 and 500 and keep updates 400, 350 and 350. Seeds 456 and 789 still need the full budget. For no support, seed 42, the rule stops at update 400 and keeps update 150 with 18 successes. Update 600 eventually achieves 19.

## Sensitivity to patience

| Misses allowed before stopping | Same weights / 11 | Steps saved / 5,503,630 | Successes / 220 | On-site ACKs |
|---|---:|---:|---:|---:|
| 2 | 6 | 1,761,884 | 207 | 464 |
| 3 | 8 | 1,015,131 | 210 | 472 |
| 4 | 9 | 529,324 | 210 | 475 |
| 5 | 10 | 245,322 | 210 | 476 |
| Full budget with selection | 11 | 0 | 211 | 477 |

These are simulated savings on completed training histories. The same small validation set guided checkpoint choice and scored the rule. This analysis does not measure test performance or prove that a new run would save the same amount. The full model contributes five seeds to this resource estimate. Use the three shared seeds for [comparisons between variants](stability.md).

## Reproduce from completed training folders

```powershell
$runs = Get-ChildItem .dist/training -Directory |
    Where-Object { $_.Name -match '^state3-(no-support-|no-crossing-)?500k-\d+$' } |
    Select-Object -ExpandProperty FullName
foreach ($p in 2, 3, 4, 5) {
    .\.venv\Scripts\python.exe -m relay_on_me.learning.early_selection @runs --warmup-steps 250000 --patience $p --out ".dist/runs/selection-01/early-$p.csv"
    if ($LASTEXITCODE -ne 0) { throw "History audit failed" }
}
```

The CSV separates stopping time, retained checkpoint, original validation winner and final checkpoint. Training logs and weights remain unchanged.
