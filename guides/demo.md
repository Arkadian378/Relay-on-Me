# Run the trained rovers and inspect their decisions

[Guide index](README.md) · [Web replay](#explore-the-web-replay) · [Portable demo](#portable-demo) · [Recorded start](#replay-a-recorded-start) · [3D viewer](#view-the-decisions-in-3d)

| What you have | What to run | What you can learn |
| --- | --- | --- |
| A browser | [Interactive replay](https://arkadian378.github.io/Relay-on-Me/) | Follow three recorded Cyberwave missions or compare a mobile and a parked Relay |
| A fresh checkout | Portable demo | How the two policies move and deliver photos in a simplified scene |
| The original scene and a recorded starting position | Recorded start | How changing the start affects a destination |
| A completed cloud recording | [Cloud replay](cloud-mission.md#review-a-local-recording) | What the simulated Beast rovers did in that run |

## Explore the web replay

The [guided tour](https://arkadian378.github.io/Relay-on-Me/#tour) plays three Cyberwave missions and the last 40 seconds of a separate local experiment. Playback runs in your browser without an account. No robot commands are sent. The viewer reconstructs the motion from samples recorded ten times per second. It enlarges the rovers for visibility.

1. Select [Warehouse U](https://arkadian378.github.io/Relay-on-Me/#warehouse) and choose **B** on the timeline. Scout takes the photo at 55 seconds. Amber lines indicate simulated signal strength below −72 dBm.
2. Select **C**. At 92 seconds its photo joins the queue behind B. Open the **Panel B** thumbnail and choose **Confirmed** to see the instant when C can start transmitting. Thumbnails let you preview all three recorded photos at any time. The labels show the delivery state at the current time.
3. Open [Compare relays](https://arkadian378.github.io/Relay-on-Me/#comparison) and jump to **B**. Both Scouts take a photo at 142 seconds. Watch the signal between Scout and Relay on each map. Only the mobile team receives the last two confirmations.

The [exporter](../relay_on_me/inspection02/public_replay.py) checks the cloud JPEGs against the Scout originals and the recorded hashes. The last cloud position comes from the final report and retains the preceding signal reading. The comparison replays saved actions from development case 17 on Warehouse 600002 and checks the resulting photo events against both original records. See the [full comparison](cooperation.md#where-outcomes-changed) for layouts where the outcome was different.

## Portable demo

Follow the [quick start](../README.md#set-up-the-experiment) with Python 3.12, OpenGL and the training dependencies. The following commands assume an active virtual environment. From the repository root run

```powershell
python -m relay_on_me.models
python -m relay_on_me.models --check
python -m relay_on_me.inspection02.demo --portable --arm both
```

Only the first command needs network access on an empty cache. To try just one policy, add `--arm state3` or `--arm vision4` to the downloader and check commands, then use the same arm in the demo. The [GitHub release](https://github.com/Arkadian378/Relay-on-Me/releases/tag/demo-v1) contains the original PyTorch checkpoints, including optimizer and RNG state. Each checkpoint contains both robot actors and the critic.

| Asset | Local destination under `.dist/training/` |
| --- | --- |
| `state3-seed7-update-000400.pt` | `state3-500k-7/checkpoints/update-000400.pt` |
| `vision4-seed7-update-000450.pt` | `vision4-500k-7/checkpoints/update-000450.pt` |

For manual installation, place each asset at the exact destination above and run the offline check. If a local file has a different hash, preserve it in a separate directory before retrying. The expected digests are in [final_protocol.json](../relay_on_me/learning/final_protocol.json).

Open the standalone replay at the printed path under `.dist/portable/`. It opens on the final frame. Choose **State** or **Vision** and press **Play** to watch from the start. Press **Pause** or drag the timeline to inspect a decision. Each run also contains a summary, a 10 Hz trace and the camera and base JPEGs. Use `--wall-db 12` to try lower attenuation. The default is 38 dB.

The [portable rig](../relay_on_me/inspection02/portable.py) builds two carts, cameras and the warehouse from MuJoCo primitives. Both rovers start at nominal coordinates. Different dynamics and image sizes can change trajectories and ACK times. These runs stay outside the recorded-start dashboard archive and the benchmark. The demo does not contact Cyberwave.

### Follow a single photo

1. Open `inspection02.html` and choose State or Vision. Play until the first photo appears. This marks capture.
2. Compare the times in `summary.json` under `events.A`. The base records `received` when the file is complete. Scout records `confirmed` when the last receipt returns. The replay calls that receipt an ACK.
3. Subtract `capture` from `confirmed` for end-to-end delay. Compare `scout_A.jpg` with `base_A.jpg`. A missing base file means the transfer never finished.
4. To investigate a delay, follow [the fragment counters](radio.md#read-a-transfer-in-the-replay) in `trace.jsonl`. Compare both models before changing the wall loss.

## Replay a recorded start

The two Beast twins start at XY coordinates recorded by the Cyberwave SDK v0 during a straight motion probe. The snapshot contains no heading. Both initial yaw angles are assumed to be zero. MuJoCo runs locally on the original Inspection 02 export with approximate wheels, adjusted cameras and synthetic radio. No command goes to a cloud twin. See the [separate Cyberwave mission](cloud-mission.md) for State v3 driving both twins with measured positions and headings.

### Additional files

Use the training environment with `requirements-training.txt` installed. This replay requires local artifacts excluded from Git.

- The original `.dist/inspection02.zip` in addition to the verified checkpoints above. The demo checks the scene hash against the [frozen protocol](../relay_on_me/learning/final_protocol.json).
- A local `motion.jsonl` from the Inspection 02 straight-line probe. The default directory is `.dist/runs/cloud-20261219T235853Z`. Use `--recording DIRECTORY` to specify another recording of the same probe.

```powershell
python -m relay_on_me.inspection02.demo --arm both
python -m relay_on_me.inspection02.demo --phase baseline
```

Open the printed `inspection02.html` in a browser. Select a policy, play the mission or scrub through an ACK. The two commands produce separate folders. Each contains per-policy traces at 10 Hz, summaries, and JPEGs from the Scout and base. The actors choose goals once per second. The local waypoint controller follows them between decisions. Vision uses locally rendered RGB and synthetic odometry.

## View the decisions in 3D

Start `python -m relay_on_me.dashboard` after generating the recordings. Open [State v3](http://127.0.0.1:8765/#demo) or [Vision v4](http://127.0.0.1:8765/#vision4) for the latest replay from the **after Relay** snapshot. The rover cards show the current command. Pause at any time and open **Telemetry** to inspect the recorded start, active waypoint, peer messages and delivery times. For the control run, search **Runs** for `demo baseline`.

## What changes with the recorded start

At 38 dB per wall and radio seed 7, State v3 chose `probe3` first in both runs. The recorded XY coordinates anchor the navigation grid, so the Relay's decoded goal changed from (5.1201, 0.7502) m at baseline to (5.2646, 0.1123) m after both motion probes. Vision v4 chose `support` toward (1.4246, 0.1123) m at the second start. This is a change in the target geometry. It does not establish a change in the State actor's discrete choice.

| Start | Policy | ACK A | ACK B | ACK C |
|---|---|---:|---:|---:|
| Baseline | State v3 | 23.0 s | 68.6 s | 114.6 s |
| After Relay | State v3 | 22.6 s | 68.6 s | 114.6 s |
| After Relay | Vision v4 | 22.6 s | 68.6 s | 114.6 s |

These are simulated times on one demo scene. See the [separate evaluation](final-evaluation.md) for generalization. The sparse snapshots and the position arrivals in `poses.json` have different clocks. The latter lack yaw and do not show the Relay's full motion. They cannot establish closed-loop latency or validate live steering.

## Portable presentation

Run `python -m relay_on_me.inspection02.showcase PATH_TO_STATE3_FOLDER` on a successful default recording. Open the resulting `showcase.html` in Chrome and press **Play**. The file embeds the scene renderer, trajectory, radio levels, and three received images. It plays offline at the 10 Hz recording rate and includes English captions. The closing comparison uses the [300 paired development missions](cooperation.md) and [frozen test and OOD results](final-evaluation.md) separately. It is independent of the single replay shown.

## Check the recorded position stream

```powershell
python -m relay_on_me.diagnostics.state_probe
```

This second experiment reads `poses.json` from the straight probe. It feeds recorded XY into the State v3 observation pipeline with assumed zero heading, a fixed map, synthetic radio and neutral intent. Each continuous segment starts with a fresh peer queue and a new episode clock. State v3 proposes a goal immediately and once per second thereafter. No action is applied. No credentials, broker connection or running cloud instance are needed.

The position guard checks both rovers every 50 ms. Missing data or a local receipt age of at least 300 ms ends the segment. On the December 20 recording there were eight usable segments, 18 joint proposals and 51 blocked samples (four missing Relay positions at startup and 47 stale pairs). These counts measure a replay of local receipt times. They cannot establish sensor latency, executed stops or autonomous cloud motion.
