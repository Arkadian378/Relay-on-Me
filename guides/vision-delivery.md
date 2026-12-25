# Why seven Vision deliveries timed out

25 December 2026 · Simulation diagnostics for the [Vision v3 idle intervention](vision-comparison.md)

We replayed all seven delivery timeouts from radio block 21 and all eight successful runs on the same three cases. Each comparison holds the map and radio seed fixed across five trained policies. The diagnostic uses the recorded actions. It checks every action mask, the complete photo event history including image hashes, the terminal time, travel distances, outcome and handoff record. All 15 trajectories matched.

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

## Reproduce

Run from the repository root with the archived pilot and a new output directory.

```powershell
.\.venv\Scripts\python.exe -u -m relay_on_me.diagnostics.vision_delivery .dist/runs/vision3-paired-01/no-idle .dist/runs/vision3-delivery-01
```

The [diagnostic](../relay_on_me/diagnostics/vision_delivery.py) writes `traces.json` and `panels.csv`. The latter contains one row per photo. The `sr_weak` and `rb_weak` columns count 100 ms service ticks below the channel midpoint, including retransmission waits. The chunk counts distinguish reception at the base from a completed return acknowledgement.
