# Run a three-panel inspection with scripted controllers

[Guide index](README.md) · [Choose a strategy](#strategies-and-assumptions) · [Compare waiting rules](#controlling-for-the-scouts-waiting-time)

Use this workflow to measure the effect of a fixed relay, a moving relay or a direct link on the same warehouse. These reference controllers use programmed rules. The [trained models](demo.md) use a different decision loop.

Scout visits three aisles in sequence. It must take three distinct photos, deliver each file intact and receive all three acknowledgements (ACKs) within 180 simulated seconds. Each trial starts from a fresh MuJoCo state.

## Reproduce the experiment

Start with the [Python 3.12 environment](../README.md#set-up-the-experiment) and working OpenGL. For export, create a local `.env` from [the example](../.env.example) in the repository root or set `CYBERWAVE_API_KEY` in your environment. Use a key scoped to one workspace and keep it private.

Install the dependencies from the repository root.

```powershell
.\.venv\Scripts\python.exe -m pip install -r requirements-local.txt
```

**Choose one scene command.** Both need network access. The export goes to `.dist/inspection02.zip`. Preserve any original archive before exporting again. The [published experiments](final-evaluation.md#reproduce-the-frozen-comparison) require the original file and check its contents.

| Workspace | PowerShell command |
| --- | --- |
| New scene. Create the warehouse and both rovers once. | `.\.venv\Scripts\python.exe -m relay_on_me.inspection02.sync --build` |
| Existing **Relay on Me - Inspection 02**. Replace the local export. | `.\.venv\Scripts\python.exe -m relay_on_me.inspection02.sync --export` |

Run the five controllers offline at two wall losses. Keep the scene and random seed fixed.

```powershell
.\.venv\Scripts\python.exe -m relay_on_me.inspection02.mission --seed 7
.\.venv\Scripts\python.exe -m relay_on_me.inspection02.mission --seed 7 --wall-db 12
.\.venv\Scripts\python.exe -m unittest -v tests.test_inspection02
```

The mission and replay run offline. Rendering requires OpenGL. If only the original two-rover Playground export is available at `.dist/scene.zip`, add `--from-playground` to the mission command. This reconstructs the 25 boxes in memory from [the warehouse geometry](../relay_on_me/inspection02/warehouse.py), using the same centres and dimensions as the Cyberwave primitives. The source is recorded in each summary. The renderer and exported materials can change JPEG sizes across sources, so keep the source constant when comparing trials.

Open the printed `inspection02.html` to select a strategy, play back at 4× speed or scrub through recorded samples. The initial view shows the final state. The map shows the links in use and marks signal levels below −72 dBm in red. Each strategy has its own directory under `.dist/inspection02/<seed>-<UTC>/` with a summary, a 10 Hz trace and JPEGs. A file named `base_A.jpg` exists only after the base has reassembled and verified the image. An ACK may still be in flight. To regenerate the replay, run `python -m relay_on_me.inspection02.replay <run-folder>` with the directory containing the strategy directories.

## Front camera and manual control

Run `python -m relay_on_me.inspection02.camera` with the Inspection 02 archive. It saves the original, adjusted and moving views of both Beast cameras plus a segmentation report under `.dist/runs/camera-<UTC>/`.

The original lens sits inside the turret. The default local near plane of about 172 mm hid this issue. With a 5 mm near plane, the original mount showed 94,496 pixels belonging to the camera's own rover at 640 × 480. Moving the lens to (54, 0, 2) mm in the camera link frame put it just in front of the turret. Both rovers then showed zero self pixels at rest and after driving for 0.5 s. The exported orientation and 124.5° vertical field of view are unchanged. After settling, the chassis origin is 39.7 mm above the floor and the lens is 229.7 mm high. The footprint reference lies below ground. The local adjustment runs in memory. The [cloud mount check](cloud-mission.md#front-camera-mounts) separately verifies the stored twin configuration and the exported geometry.

The [dashboard](../README.md#local-dashboard) projects the shared box geometry and measured poses in an orthographic 3D view. It uses enlarged rover symbols and cutaway walls by default. Camera JPEGs come from the MuJoCo renderer. The timeline marks capture times. A base image may be visible before the Scout receives its ACK. The dashed radio threshold and amber links indicate weak signal. Coverage requires all active hops to meet the threshold.

Manual driving shares one simulation per server. Each request advances at most 100 ms of simulated time. Between requests physics pauses. Stale or future pose timestamps on the simulation clock trigger a brake pulse. A detected collision freezes the simulation until reset. The feed updates with each command. The manual radio monitor uses seed 7 and 38 dB walls. Its coverage and outage counters use samples since entering manual mode or resetting. Manual driving does not run a photo transfer or save a mission. Replay and manual CSVs include time, poses, link levels and cumulative time under threshold.

The rover cards show signed yaw rate in degrees per second, computed from consecutive headings with angle wrapping. A stationary turn can show almost zero linear speed. In the approximate four-wheel model, opposite wheel speeds require lateral slip. [Inspection 02 physics](../relay_on_me/inspection02/physics.py) sets a **0.16 N·m per-wheel limit** for both rovers in manual and autonomous driving. This is a simulation setting without hardware calibration. The dashboard shows the limit recorded in each summary. Earlier recordings without this field used 0.10 N·m.

At manual wheel targets of ±0.30 m/s, the first sample past 90° arrived at 4.2 s left and 4.3 s right, down from 11.3 and 11.2 s. The right turn reached 93.46° before the stop command at 10 Hz. Braking added less than 0.4° on either side. The autonomous controller limits the differential wheel target to 0.18 m/s and slows near alignment. Its three turns into the aisles took 7.2, 7.2 and 7.5 s on the reactive run with seed 7 and 38 dB walls.

## SDK v0 position feedback

The dashboard defaults to offline playback. **SDK v0** reads the latest compatible `.dist/runs/cloud-<UTC>/poses.json`. Its player samples the two recorded position streams every 50 ms, holding only the last position already received. The timeline starts at the first arrival. The table below reads the four independent `motion.jsonl` snapshots on the SDK probe's own clock. Snapshot counts also include rotation updates and cannot establish the age of a position. The recordings do not establish synchronized headings or radio measurements.

The watchdog checks local receipt age. A missing position, an age outside [0, 300) ms for either rover or a lost MQTT connection gives STOP. This provisional threshold is independent of the simulator's timestep. Arrival age excludes transit time before reception. Identical recorded arrival timestamps can represent different packets. The recorder already filters repeated source timestamps. During live monitoring only non-retained simulation positions with valid XYZ coordinates and increasing source timestamps refresh each rover.

To passively observe an already running Inspection 02 simulation, launch the server with `python -m relay_on_me.dashboard --sdk-v0` and your configured Cyberwave key. This optional mode subscribes to the SDK v0 position topics over MQTT/TLS. It never starts physics, changes the scene or publishes motion commands. STOP on the dashboard reports the watchdog decision. Manual driving remains attached to the local MuJoCo scene. The separate [cloud mission](cloud-mission.md) checks both position and rotation before issuing simulated commands.

## Strategies and assumptions

Use `--method reactive` to run a single strategy. The default runs all five. At panels A and B the Scout normally waits for the ACK for up to 16 seconds. It keeps retrying outstanding transfers while driving and serves queued images in capture order. At C it waits for the final ACK until the deadline. The return strategy changes this stopping rule.

| Method | Behaviour |
|---|---|
| `direct` | Send directly from Scout to base. The idle Relay carries no traffic. |
| `return` | Send directly and reverse out of every aisle immediately after capture, including at C. The mission ends as soon as the last ACK arrives. |
| `fixed` | Start the Relay in a calibrated static position. The initial placement takes no time. |
| `deploy` | Drive the Relay from the start to the same static position while the Scout begins its route. |
| `reactive` | Move east on the relay lane after five consecutive missed Scout beacons. Stop after four consecutive receptions. A missing base beacon inhibits motion. The Relay sees only its own X and beacon reception. |

The calibration searches 86 positions at 10 cm intervals from x = 0 to 8.5 m on the relay lane at y = 0.75 m. For each panel it estimates the expected service time of a 15-fragment JPEG using the two nominal link probabilities, including both ACK hops. It caps the estimated wait at A and B at 16 seconds and minimizes the summed waits. This deterministic approximation ignores shadowing, extra losses and transfers during motion. The selected position is a candidate for this lane. Other feasible locations and richer control policies could improve it.

The simulation uses approximate wheel contacts from [local_motion.py](../relay_on_me/local_motion.py) and the channel and transfer model from [radio.py](../relay_on_me/radio.py). Default wall attenuation is 38 dB. Each link has independent Gaussian shadowing with a 2 second correlation time and 2 dB standard deviation. Extra independent loss is 2% per hop. Change these with `--wall-db`, `--sigma` and `--loss` (fraction). Match seeds and channel settings across strategies. The simulator draws the same shadowing sequence for each link at each tick for a given seed. Actual packet timings differ across strategies. The radio model is synthetic and uncalibrated.

Each summary includes the time of capture, arrival and final ACK when available, payload hash, attempts, drops and whether the Scout was still within 10 cm of the inspection point at ACK. Coverage measures time above or at the nominal threshold on every required hop. Packet loss can occur even during nominal coverage. Collision checks sample contacts at the 10 Hz control rate. The tests include an offline end-to-end mission when either export is present. The experiment uses no hosted physics or trained policy.

## Local results with the adjusted camera and 0.16 N·m wheel limit

The following times in simulated seconds come from the Inspection 02 export run in MuJoCo 3.17.0, with default shadowing and extra losses. Reproduce the four comparisons with seeds 7 and 19 and wall losses of 38 and 12 dB. Filter the dashboard archive by `0.16` to isolate these runs. Different torque limits change the paths, capture times and JPEG sizes, so compare strategies within one setup.

| Wall loss | Seed | Direct | Return | Fixed | Deploy | Reactive |
|---|---:|---|---:|---:|---:|---:|
| 38 dB | 7 | 2/3 at 180 s | 98.3 | 117.3 | 117.3 | 113.0 |
| 38 dB | 19 | 2/3 at 180 s | 98.6 | 118.3 | 118.3 | 115.0 |
| 12 dB | 7 | 2/3 at 180 s | 98.0 | 113.5 | 113.5 | 123.0 |
| 12 dB | 19 | 2/3 at 180 s | 98.6 | 112.5 | 112.5 | 117.5 |

Returning from each panel finished fastest in these four trials and required the Scout to travel 26.1 m compared with 23.0 m for the other strategies. With the reactive relay, the Scout received each confirmation before leaving the corresponding inspection point. With 38 dB walls this strategy reduced the longest interval below the signal threshold from 20.5 s for either fixed approach to 8.6 s. At 12 dB both fixed approaches finished ahead of the reactive one. The deployed Relay reached its static position before the first capture. Two seeds on one map are an initial comparison only.

## Controlling for the Scout's waiting time

Add `--depart` to each mission command to have the Scout leave every panel immediately after capture. The direct link is then identical to the return strategy and appears only once. The fixed relay keeps the same calibrated location as in the original comparison. The Scout captures A, B and C at 18.0, 54.4 and 90.9 s in every run. Each photo takes 13 fragments. The experiment ends on the last ACK, so the distance travelled after C can still vary.

| Wall loss | Seed | Direct return | Fixed | Deploy | Reactive |
|---|---:|---:|---:|---:|---:|
| 38 dB | 7 | 98.3 | 96.1 | 96.1 | 98.6 |
| 38 dB | 19 | 98.6 | 96.6 | 96.6 | 99.1 |
| 12 dB | 7 | 98.0 | 96.1 | 96.1 | 98.6 |
| 12 dB | 19 | 98.6 | 96.6 | 96.6 | 98.1 |

Both fixed strategies were fastest in all four comparisons. The return trials are repeated controls using the same seeds.
