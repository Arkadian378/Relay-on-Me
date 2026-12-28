# <img src="relay_on_me/dashboard/static/mark.svg" width="32" alt=""> Relay on Me

**Can a second rover get inspection photos back to base when walls block the signal?**

**Scout** photographs the indicator lights on three panels. **Relay** moves to a spot where it can pass the photos to the base and send delivery receipts back to Scout. The team has **180 simulated seconds** to get all three receipts. A human operator reads the lights.

[Run the demo](#set-up-the-experiment) · [Results](#benchmarks) · [Does moving help?](#ablations) · [Map editor](#local-dashboard) · [Training](#train-and-evaluate) · [All guides](guides/)

## How it works

![Scout sends the photo in fragments through the mobile Relay to the base. Once the base verifies the image, its confirmation travels back through Relay to Scout.](guides/photo-delivery.svg)

In a [Cyberwave warehouse run](guides/cloud-mission.md#three-custom-maps-on-27-december-2026), two walls blocked Scout’s direct link to the base. Scout took photo B at 55 seconds and continued to panel C while B waited in the queue. When the rovers came back into range, Relay forwarded the photo. Scout got the receipt at 126 seconds, **71 seconds after taking the photo**.

| Question | Result |
| --- | --- |
| [Did the photos arrive intact?](#cyberwave-demonstrations) | All **9 photos** from three Cyberwave runs matched the originals byte for byte. |
| [How often did the team finish on new maps?](#unseen-maps) | On familiar floor plan types, Vision finished **411/450** missions and State **407/450**. |
| [Did it help to move Relay?](#ablations) | In development trials, the team finished **295/300** missions with Relay moving and **270/300** with it parked. |

Cyberwave simulates the Beast rovers, their movement and their cameras. Local experiments use MuJoCo with simplified wheel contacts. **Both use simulated radio.** Physical Wi-Fi range and performance on real robots remain untested.

## Set up the experiment

Run both trained models on your computer with **Python 3.12**, **PowerShell** and working **OpenGL**. The first run downloads the dependencies and [two trained models](https://github.com/Arkadian378/Relay-on-Me/releases/tag/demo-v1). You can run the demo offline after that, without a Cyberwave account.

```powershell
git clone https://github.com/Arkadian378/Relay-on-Me.git
cd Relay-on-Me
py -3.12 -m venv .venv
$py = ".\.venv\Scripts\python.exe"
& $py -m pip install -r requirements-training.txt
& $py -m relay_on_me.models
& $py -m relay_on_me.inspection02.demo --portable --arm both
```

Open the **`inspection02.html`** file printed on the last line. Select a model, press **Riproduci** (Play) and watch the time between each photo and its delivery receipt. The replay labels a receipt **ACK**. Three receipts mean the team finished the inspection.

| Model | What the rover uses to make decisions |
| --- | --- |
| **State** | Position and heading from the simulator, along with radio and mission data |
| **Vision** | Camera images, position and heading estimated from movement, and the same radio and mission data |

The demo uses simple four-wheel carts in a local warehouse. Its runs are separate from the [benchmark results](#benchmarks). Each run saves the replay, photos and movement logs in a new folder under `.dist/portable/`.

<details>
<summary>Check the downloads or find the original photos</summary>

The downloader verifies both files (19.34 MB total) against the [published checksums](relay_on_me/learning/final_protocol.json). It reuses matching files and leaves conflicting files untouched. From the repository root, verify an existing installation offline with `.\.venv\Scripts\python.exe -m relay_on_me.models --check`.

In each model’s folder next to the replay, compare `scout_B.jpg` with `base_B.jpg` to see what the base received for panel B. See the [demo guide](guides/demo.md) for all file locations and options.

</details>

## How the rovers coordinate

1. **Scout captures the evidence.** The controller visits A, B and C in order. It can take a picture while holding within 10 cm of a target. A pending transfer can continue while Scout moves.
2. **Relay chooses where to help.** The [support action](relay_on_me/inspection02/state3.py) targets a site for the oldest unconfirmed panel or the next stop. When the route overlaps Scout’s path, Relay stages and waits for a fresh release message. The [corridor planner](relay_on_me/inspection02/corridor.py) computes the route and enforces the handoff.
3. **The link can fail in either direction.** [Radio and transfer code](relay_on_me/radio.py) splits JPEGs into fragments of up to 1,150 bytes. Distance, walls and random losses affect the two forward hops and the return ACKs. Lost fragments are retried. The base checks CRC32 after reassembly. A file can be complete at the base while its ACK is still in flight.
4. **Each robot acts locally.** [PeerState](relay_on_me/inspection02/peer.py) sends short messages at 2 Hz on a separate lossy channel. Payloads expire after 1.5 s. Each actor chooses a permitted high-level action at 1 Hz. A programmed navigator follows the waypoint at 10 Hz.

### What the policies learn

[Multi-Agent Proximal Policy Optimization (MAPPO)](guides/training.md) trains a separate actor for each rover. A centralized critic estimates both values during training using both observations, action masks and the three link probabilities. At execution each actor uses its own observation and permitted actions. Rewards favor confirmed images, on-site ACKs and finishing before the deadline. Waiting with an undelivered photo costs time.

Both policies use landmarks, radio signals, messages from the other rover and mission progress. In both, Scout takes inspection photos. **Vision also uses the camera to choose actions.**

| Policy | How each rover tracks its position and heading | How it chooses actions |
| --- | --- | --- |
| [State](guides/state3.md) | Reads both directly from the simulator | Scout has 50 numeric inputs and 4 actions. Relay has 70 inputs and 8 actions. |
| [Vision](guides/vision4.md) | Starts from a known pose and adds [noisy motion estimates](guides/vision3.md) over time | Each rover combines its front camera image with numeric inputs. Scout skips optional waits when it can advance or take a photo and no ACK is pending. |

The policies differ in both sensing and when Scout can wait. The scores alone cannot tell us how much the camera helped.

## Benchmarks

### Unseen maps

We froze [ten checkpoints and the evaluation protocol](relay_on_me/learning/final_protocol.json) before testing. Each policy ran on 30 new layouts from familiar families and 10 out-of-distribution (OOD) layouts. Each layout had three radio draws and five training seeds. That gives **1,200 local MuJoCo missions on 40 distinct maps**. The two policies faced matched cases.

| Split | State | Vision | Both succeeded | Both failed |
| --- | ---: | ---: | ---: | ---: |
| Test | 407/450 (90.4%) | 411/450 (91.3%) | 397 | 29 |
| OOD | 110/150 (73.3%) | 109/150 (72.7%) | 98 | 29 |

![Mission completion by floor plan. Both policies finished every rectangle and square, but only 38 of 75 linked-room missions.](guides/mission-success.svg)

**The most common failure was an incomplete transfer.** In 156 of 163 timeouts, Scout had already taken all three photos and the base was still missing data. Five missions missed a capture and two ran out of time waiting for the last ACK. The simulator recorded zero collisions.

Both policies completed just **38/75** linked-room missions. Neither completed a single run on Warehouse 800001. The four-mission gap on test reversed by one mission on OOD. See the [full breakdown by layout, seed and failure stage](guides/final-evaluation.md).

### Cyberwave demonstrations

The frozen State policy from training seed 7 ran on three custom layouts with 38 dB of simulated loss per wall. The numbers below use the mission clock. These demonstrations are separate from the test set.

| Layout | Finish | Confirmed images | Confirmed at the panel |
| --- | ---: | ---: | ---: |
| Labyrinth | 86.0 s | 3/3 | 2 |
| Industrial L | 82.6 s | 3/3 | 3 |
| Warehouse U | 130.4 s | 3/3 | 1 |

[Cloud run details](guides/cloud-mission.md#three-custom-maps-on-27-december-2026) include wall time, camera placement and shutdown checks.

## Ablations

### Does the trained Relay need to move?

We kept the Scout weights and initial conditions fixed, reset the simulation and changed what Relay could do. Each condition used 20 development layouts × 3 radio draws × 5 training seeds. An on-site ACK means the receipt returned while Scout was still at that panel.

| State at execution | Missions completed | Photos confirmed | On-site ACKs |
| --- | ---: | ---: | ---: |
| Mobile Relay | **295/300** | **895/900** | **659** |
| Parked at launch, radio active | 270/300 | 855/900 | 545 |
| Mobile, optional support disabled | 268/300 | 850/900 | 560 |

Movement recovered 27 missions and lost two relative to parking, a net **+8.33 percentage points**. All gains came from Warehouse 600002 and Office 603003. Both losses came from Labyrinth 601000. On the other 17 layouts the outcomes matched.

The [same study](guides/cooperation.md) ran each scripted reference once on the 60 underlying cases. Scripted recovery completed **60/60**, Return 56, Fixed 42, Deploy 39, Reactive 35 and Direct 30. The results support moving Relay on specific maps. Scripted recovery remains a strong baseline.

### Can retraining compensate?

We trained each variant from scratch with three initializations. Removing crossing keeps reserved support destinations. Removing support also removes the associated crossing plan. Each column below has 180 missions per variant. The attenuation experiment used its own paired draws.

| State variant | Validation-selected | Final checkpoint | 12 dB per wall | 38 dB per wall |
| --- | ---: | ---: | ---: | ---: |
| Full | **174** | 156 | **176** | **168** |
| No crossing | 167 | 160 | 168 | 150 |
| No support | 164 | 160 | 163 | 153 |

The full model led at validation selection. Both ablations finished four more missions than the full model at the last checkpoint. The conclusion depends on **when weights are selected**. See [retraining and stability](guides/stability.md) and [paired wall losses](guides/wall-loss.md).

### Why change the Vision policy?

The original Vision policy sometimes told Scout to wait even when it could move and had no pending photos. [Overriding those waits](guides/vision4.md) raised completions from **220/300 to 284/300** with the same weights. We then retrained Vision with the new rule.

On [300 fresh development cases](guides/vision4-comparison.md), the original Vision policy completed 219 missions, the same policy with the override completed 285, and retrained Vision completed 294. State completed 292 and received more confirmations at the panels than retrained Vision (641 versus 592).

## Map editor and Cyberwave

### Local dashboard

The dashboard also works with just `requirements-local.txt` installed. It can preview maps without model downloads. Start the server separately.

```powershell
.\.venv\Scripts\python.exe -m relay_on_me.dashboard
```

Open the [map editor](http://127.0.0.1:8765/#editor). Select **V2 → Labyrinth → Rectangle**, keep **Custom** and seed **7**, then choose **Generate layout**. In **2D**, move a wall or a starting point. Switch back to **3D** and compare the direct and fixed relay coverage overlays. Stop the loopback server with Ctrl+C.

| What you want to do | Additional requirements |
| --- | --- |
| Preview layouts, edit walls and save favorites | None |
| Drive, capture images and run local missions | Scene export and working OpenGL |
| Train new policies | Scene export and [training dependencies](requirements-training.txt) |
| Publish an editor layout | Cyberwave API key and a workspace with the Relay on Me project |
| Recreate the recorded-start demo | Original scene, verified checkpoints and the [recorded starting pose](guides/demo.md#replay-a-recorded-start) |
| Run a paid cloud mission | Verified scene, API key, training dependencies and original frozen State artifacts |

### Inspection 02

For your first local mission, create a root `.env` file from [.env.example](.env.example) and set `CYBERWAVE_API_KEY` to a key scoped to one workspace. You can also set it in the environment. Keep the key private.

Choose **one** scene command. In a new workspace, the following creates the project, scene geometry and two twins, then downloads and checks the export.

```powershell
.\.venv\Scripts\python.exe -m relay_on_me.inspection02.sync --build
```

If the workspace already contains **Relay on Me - Inspection 02**, use this instead. It replaces `.dist/inspection02.zip`. Preserve the original separately if you need to replay the frozen study.

```powershell
.\.venv\Scripts\python.exe -m relay_on_me.inspection02.sync --export
```

With the archive in place, run the five reference controllers offline.

```powershell
.\.venv\Scripts\python.exe -m relay_on_me.inspection02.mission --seed 7
```

Open the printed `inspection02.html` to compare Direct, Return, Fixed, Deploy and Reactive. Each run stores its 10 Hz trace, summaries and JPEGs in `.dist/inspection02/`. In the dashboard, **Mission control** runs a single strategy, **Runs** opens recordings and **Telemetry** shows radio levels, transfer counters and CSV export. See [Inspection 02](guides/inspection02.md) for camera checks and manual driving.

### Publish a map and run in Cyberwave

1. In the [editor](http://127.0.0.1:8765/#editor), generate a **Custom V2** layout. Choose **Publish to Cyberwave** or enable automatic publication when saving a favorite.
2. Wait for **Verified**, then select **Open in Cyberwave**. The server checks walls, panels and both starting poses against a fresh export. Publishing leaves cloud physics off.
3. **Run AI mission · Paid** starts a billable simulation after confirmation. The runner checks camera mounts, follows MQTT pose feedback and requests shutdown at the end. Use **Stop mission** to end early and check that the instance stopped. Closing the tab leaves the controller running.
4. Open [Mission replays](http://127.0.0.1:8765/pilot.html) on the machine that ran the mission. See [publication](guides/environments.md#publish-a-layout-to-cyberwave) and [cloud controls](guides/cloud-mission.md) for the full procedure.

Scene archives, telemetry and keys stay local. The cloud runner verifies the original archive and seed 7 State update 400 against the [protocol](relay_on_me/learning/final_protocol.json). A new export or freshly trained policy can have a different hash. The full held-out study used ten checkpoints across five seeds. The public demo includes the two seed 7 checkpoints.

## Train and evaluate

With the Inspection 02 archive installed, try two CPU updates and compare the resulting policies. Use fresh experiment names on subsequent runs.

```powershell
$py = ".\.venv\Scripts\python.exe"
& $py -m pip install -r requirements-training.txt
& $py -m relay_on_me.learning.train --name readme-state --mode state --state-version 3 --workers 2 --updates 2 --save-every 1 --eval-episodes 2 --device cpu
& $py -m relay_on_me.learning.validation_report .dist/training/readme-state
& $py -m relay_on_me.learning.evaluate --name readme-eval --workers 2 --count 2 .dist/training/readme-state/checkpoints/update-000001.pt .dist/training/readme-state/checkpoints/update-000002.pt
```

This small check runs 22 evaluation missions across two cases. Open [Training → Matched missions](http://127.0.0.1:8765/#training) or inspect `.dist/evaluations/readme-eval/missions.csv`. The two updates exercise the pipeline. The published policies used a 500,000-step training target.

- [Train or resume](guides/training.md#train-and-resume) · [State campaigns](guides/state3.md) · [Vision](guides/vision4.md) · [Windows CUDA](guides/cuda.md)
- [Reproduce the cooperation study](guides/cooperation.md#reproduce-the-comparison) · [Frozen evaluation requirements](guides/final-evaluation.md#reproduce-the-frozen-comparison)

Use train and eval for development. Keep the final test and OOD cases out of model selection.

## Tests and source

After installing the training dependencies, run the Python suite. The dashboard tests require Node.js 20.15 or later. The dashboard itself runs without Node.

```powershell
.\.venv\Scripts\python.exe -m unittest discover -s tests
node --experimental-default-type=module --test tests/capture.mjs tests/cooperation_dashboard.mjs tests/publications.mjs
```

Some integration tests skip when local artifacts or hardware are unavailable. The tests do not require a paid simulation.

| Directory | Contents |
| --- | --- |
| [inspection02](relay_on_me/inspection02/) | Scene generation, motion, communication, camera capture and Cyberwave control |
| [learning](relay_on_me/learning/) | Actors, critic, MAPPO training, ablation studies and evaluation |
| [dashboard](relay_on_me/dashboard/) | Local HTTP server, map editor, telemetry and replay |
| [diagnostics](relay_on_me/diagnostics/) | [Playground](guides/playground.md), motion checks and position probes |
| [inspection01](relay_on_me/inspection01/) | [Single-panel prototype](guides/inspection01.md) |
| [tests](tests/) · [guides](guides/) | Automated checks, experiments and reproduction notes |
