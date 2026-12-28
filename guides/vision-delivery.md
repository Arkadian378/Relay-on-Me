# Locate the broken link in a stalled transfer

[Experiment guide](experiments.md) · [Read the fragment counters](radio.md#read-a-transfer-in-the-replay) · [Reproduce](#reproduce)

A missing receipt for panel C can originate at panel B. Scout can take another photo while the first file occupies the transfer queue. To identify where delivery stopped, follow the oldest unfinished file.

1. Find the first capture without a confirmation. Check whether the base already has a verified file.
2. Count attempted and dropped transmissions on each link, including the return path. A hop with no attempts tells you nothing about its reliability.
3. Compare the time the file spent waiting for earlier photos with the time it spent in active service. Look for a successful run on the same map with the same radio seed.

The example below comes from the [original Vision waiting experiment](vision-comparison.md). We replayed seven delivery timeouts and eight successful runs across three matched cases. All 15 trajectories reproduced the action masks, image hashes, event times, distances, outcomes and corridor records.

## Findings

The base acknowledges one chunk at a time. A chunk requires Scout → Relay → base for data and the reverse path for the acknowledgement. Each unsuccessful attempt delays progress. One unconfirmed photo blocks service of the next. The table counts dropped transmissions divided by attempted transmissions on the **first unconfirmed photo**. Each link includes both directions. A dash means no attempts reached that link.

| Layout | Initialization | Blocked photo | Time in service | Scout–Relay drops | Relay–base drops | Chunks received by base | C waiting behind B |
|---|---:|---|---:|---:|---:|---:|---:|
| Office 603003 | 7 | C | 19 s | 32/56 | 0/33 | 8/14 | 0 s |
| Office 603003 | 123 | C | 19 s | 38/38 | — | 0/14 | 0 s |
| Office 603003 | 456 | C | 19 s | 37/46 | 0/14 | 3/14 | 0 s |
| Office 603003 | 789 | C | 20 s | 40/40 | — | 0/14 | 0 s |
| Industrial 602003 | 456 | C | 58 s | 62/116 | 54/54 | 0/13 | 0 s |
| Industrial 602003 | 789 | B | 105 s | 56/210 | 154/154 | 0/13 | 63 s |
| Warehouse 600002 | 456 | B | 38 s | 76/76 | — | 0/13 | 7 s |

**Office.** All four losses involved weak Scout–Relay reception. Seed 42 captured C at 161 s, just like three failed runs, and delivered all 14 chunks without a drop on either link for C. Its Scout–Relay reading at capture was about −62 dBm. The failed cases ranged from approximately −75 to −123 dBm. A useful next test is to secure a better Scout–Relay link before capture C.

**Industrial.** Increasing time at C alone would not address the observed bottleneck. Both failed transmissions lost every Relay–base attempt on the blocked photo. Seed 789 never began sending C. The three successful controls all completed C with 13/13 chunks and no Relay–base drops for C. Test a fallback that checks reception at the base before following the Scout.

**Warehouse.** The failed Relay chose support only once, at 1 s, and never reported ready. It did not receive clearance or cross. All four successful controls reached readiness by 49.1 s, received clearance at 103.3 s and reached the target by 134.9 s. Every Scout took C at 173 s. On the failed run B still owned the queue when time expired. Test whether the Relay should persist with an accepted support target until staging, while retaining explicit clearance and safety checks.

These results explain where service stopped in these seven trajectories. The proposed controller changes have not been tested. The comparisons use different trained policies and three development cases, so they cannot isolate a single action as the cause of each loss.

## Fresh radio draws

The [replication](vision4.md) on blocks 22–24 yielded 16 delivery timeouts after the override. We replayed all 16 and the 34 successes on the same ten layout and radio combinations. All 50 matched the logged trajectories. The counts below cover the first unconfirmed photo of each failed run, using the same definitions as above.

| Layout | Failures / runs replayed | Blocked photos | Scout–Relay drops | Relay–base drops |
|---|---:|---|---:|---:|
| Office 603003 | 8/15 | C × 8 | 276/322 | 2/50 |
| Industrial 602003 | 4/15 | A × 1, B × 3 | 315/925 | 603/611 |
| Warehouse 600002 | 3/15 | B × 3 | 228/228 | — |
| Labyrinth 601000 | 1/5 | C × 1 | 38/43 | 0/8 |

The three pilot layouts account for 15 of 16 failures. Office again showed heavy Scout–Relay losses. On Industrial, the base received zero chunks on each of the three blocked B transfers. In the fourth failure it received only 4 of 15 chunks of A in 151 seconds. On Warehouse, initialization 456 missed staging in all three blocks, choosing support once, once and zero times. The other 12 runs reached the target and succeeded. Labyrinth contributes a new failure with only 2 of 14 chunks of C received. Only one of its three radio draws required replay, so the 1/5 in the table corresponds to 1/15 across all draws.

## Reproduce

Run from the repository root with the archived pilot and a new output directory.

```powershell
.\.venv\Scripts\python.exe -u -m relay_on_me.diagnostics.vision_delivery .dist/runs/vision3-paired-01/no-idle .dist/runs/vision3-delivery-01
```

For the replication, give the replay the same input filenames as the pilot. Use a fresh directory for the two input copies.

```powershell
$run = ".dist/runs/vision3-confirm-01"
$inputDir = "$run/no-idle"
New-Item -ItemType Directory -Path $inputDir -ErrorAction Stop | Out-Null
Copy-Item -LiteralPath "$run/config.json" -Destination $inputDir
Copy-Item -LiteralPath "$run/no-idle.jsonl" -Destination "$inputDir/missions.jsonl"
.\.venv\Scripts\python.exe -u -m relay_on_me.diagnostics.vision_delivery $inputDir .dist/runs/vision3-delivery-02
```

The [diagnostic](../relay_on_me/diagnostics/vision_delivery.py) writes `traces.json` and `panels.csv`. The latter contains one row per photo. The `sr_weak` and `rb_weak` columns count 100 ms service ticks below the channel midpoint, including retransmission waits. The chunk counts distinguish reception at the base from a completed return acknowledgement.
