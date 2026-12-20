# Coordination and training monitor

## What the two rovers know

The local simulation sends one datagram from each rover every five 10 Hz samples. Manual driving and the fixed, deploy and reactive relay missions use this channel. Direct and Return keep the relay inactive. The existing reactive baseline makes decisions from beacons. The new messages are available to future policies and to the dashboard.

Each packet includes the sender, sequence, sender time, pose and validity, intent, local link summary, last known confirmed file number and mission progress. Unknown fields remain empty. For example, the Relay never reads the Scout's transfer counters directly. The Scout sends its confirmed file number. The local signal summary uses the latest valid peer reception and a received base beacon where available.

The [peer simulator](../relay_on_me/inspection02/peer.py) samples the current Scout–Relay link probability independently in each direction and queues successful messages for 1–7 simulation ticks. The delay range and the 1.5 s freshness limit are provisional. The model assumes a separate coordination channel with no data queue contention. Radio seed, direction and protocol version determine the random streams. Starting a new episode clears both inboxes and the queue.

A receiver accepts increasing sequence numbers. Elapsed time since acceptance uses the local simulation clock. Duplicate and out-of-order datagrams cannot refresh it. The receiver reports missing, invalid, stale or fresh status. Only a fresh message exposes a payload. A policy should use its receiver's decoded view and its own sensors. Delivery statistics, the other inbox and true poses are for diagnostics or centralized training.

[Mission control](http://127.0.0.1:8765/) shows the two receipt ages. [Telemetry](http://127.0.0.1:8765/#telemetry) shows each inbox at the selected sample, plus packet totals for completed recordings. Freshness is the fraction of samples with a usable peer message. Coverage measures time above a signal threshold. They answer different questions. The CSV includes per-receiver sequence number, age, validity and received power. Older traces lack these fields.

## Training logs

[Training](http://127.0.0.1:8765/#training) is a read-only local monitor. It shows the latest benchmark before a policy exists. Training and evaluation are separate processes. The monitor polls every five seconds while visible. Curves and the metrics CSV cover the most recent 2,000 logged updates. Checkpoints remain listed across the full log.

Use one unique experiment directory per run. A single trainer process appends one update with increasing step count. Log reward and success over the same documented episode window. The success rate is a fraction. The future trainer can write its measured values with the following interface.

```python
from relay_on_me import ROOT
from relay_on_me.dashboard.training import TrainingLog

log = TrainingLog(ROOT / ".dist" / "training", experiment_name)
log.update(step=environment_steps, episodes=completed_episodes,
           reward=mean_return, success_rate=success_fraction,
           scout_loss=scout_actor_loss, relay_loss=relay_actor_loss,
           critic_loss=central_critic_loss, checkpoint=checkpoint_name)
```

Omit the optional checkpoint argument on ordinary updates. For a saved policy, finish writing the file to `log.checkpoints / checkpoint_name` first. Use a unique filename for each checkpoint. The server checks availability without deserializing weights or serving model files.

Once a saved policy has completed a real evaluation mission, use `log.evaluate(checkpoint_name, summary)` with its generated-map mission summary. The monitor matches results on the complete layout specification including split, geometry and radio profile, the radio seed, a 180 s deadline and the departure rule. The latest evaluation per checkpoint and configuration replaces earlier duplicates in the comparison. Use the same task, wheel model and camera settings for valid comparisons. Do not select checkpoints on test or OOD data.

The trainer writes `metrics.jsonl` and `evaluations.jsonl` under `.dist/training/<experiment>/`. Existing benchmark reports stay under `.dist/environments/batches/`. The comparison panel distinguishes the full baseline sample from the matched subset, counts timeouts as failures and averages completion time over successes.
