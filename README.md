# <img src="relay_on_me/dashboard/static/mark.svg" width="32" alt=""> Relay on Me

**Can a second rover get inspection photos back to base when walls block the signal?**

**Scout** photographs the indicator lights on three panels. **Relay** moves to a spot where it can pass the photos to the base and send delivery receipts back to Scout. The team has **180 simulated seconds** to get all three receipts. A human operator reads the lights.

[Run the demo](#set-up-the-experiment) · [Results](#benchmarks) · [Does moving help?](#does-relay-need-to-move) · [Map editor](#local-dashboard) · [Training](#train-and-evaluate) · [All guides](guides/)

## How it works

![Scout sends the photo in fragments through the mobile Relay to the base. Once the base verifies the image, its confirmation travels back through Relay to Scout.](guides/photo-delivery.svg)

In a [Cyberwave warehouse run](guides/cloud-mission.md#three-custom-maps-on-27-december-2026), two walls blocked Scout’s direct link to the base. Scout took photo B at 55 seconds and continued to panel C while B waited in the queue. When the rovers came back into range, Relay forwarded the photo. Scout got the receipt at 126 seconds, **71 seconds after taking the photo**.

| Question | Result |
| --- | --- |
| [Did the photos arrive intact?](#cyberwave-demonstrations) | All **9 photos** from three Cyberwave runs matched the originals byte for byte. |
| [How often did the team finish on new maps?](#unseen-maps) | On familiar floor plan types, Vision finished **411/450** missions and State **407/450**. |
| [Did it help to move Relay?](#does-relay-need-to-move) | In development trials, the team finished **295/300** missions with Relay moving and **270/300** with it parked. |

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

1. **Take a photo.** Scout visits panels A, B and C in order. It stops within 10 cm of each target, takes a photo and can drive on while the transfer continues.
2. **Find a radio link.** Relay can [choose a spot](relay_on_me/inspection02/state3.py) to help deliver the oldest pending photo or prepare for Scout’s next stop. If both rovers need the [same corridor](relay_on_me/inspection02/corridor.py), Relay waits for Scout to signal that it can enter.
3. **Get a receipt.** Scout splits each photo into [small packets](relay_on_me/radio.py). Relay forwards them to the base. The base reassembles and checks the file, then sends a receipt back through Relay. A lost receipt can leave Scout waiting even when the base already has the photo.

### What the rovers learn

The rovers [train together](guides/training.md) and earn a shared reward for confirmed photos. They earn extra credit when the receipt arrives before Scout leaves the panel. During a mission, each rover chooses its own action once a second using local observations and [recent messages from its partner](relay_on_me/inspection02/peer.py). A separate navigator handles steering.

Scout takes inspection photos in both models. **Only Vision uses camera images to choose actions.** Vision also limits when Scout can wait. If no receipt is pending and Scout can move forward or take a photo, it must do so. The [comparison](guides/vision4-comparison.md) measures both changes together.

<details>
<summary>Decision timing and training details</summary>

- The rovers exchange status messages twice a second and ignore messages older than 1.5 seconds. The navigator updates ten times a second.
- The [State model](guides/state3.md) gives Scout 50 numeric inputs and four possible actions. Relay has 70 inputs and eight actions. [Vision](guides/vision3.md) adds a separate camera encoder for each rover and estimates movement from noisy sensor readings.
- Multi-Agent Proximal Policy Optimization trains one decision model per rover. A shared critic uses both rovers’ observations, the actions available to each and the three radio link probabilities during training.
- Each photo packet carries up to 1,150 bytes. The sender retries lost packets. The base verifies a checksum before issuing a receipt.

</details>

## Benchmarks

### Unseen maps

We ran **1,200 local missions on 40 unseen maps**. Each model faced the same layouts and radio conditions. We trained each model five times and ran each trained pair of rovers three times per map with different radio conditions. We [fixed the models and test plan](relay_on_me/learning/final_protocol.json) before the first run.

| Floor plans | State | Vision | Both finished | Both timed out |
| --- | ---: | ---: | ---: | ---: |
| 30 new layouts with familiar shapes | 407/450 (90.4%) | 411/450 (91.3%) | 397 | 29 |
| 10 larger layouts with new shapes | 110/150 (73.3%) | 109/150 (72.7%) | 98 | 29 |

![Mission completion by floor plan. Both models finished every rectangle and square, but only 38 of 75 linked-room missions.](guides/mission-success.svg)

**Linked rooms were the hardest.** Both models finished only 38 of 75 missions there. On one warehouse layout, neither model finished any of its 15 attempts. Vision finished four more missions on familiar shapes. State finished one more on the new shapes.

**Most failures happened after the last photo.** In 156 of 163 timeouts, Scout had taken all three photos but the base was still missing data. Five missions missed a photo and two ran out of time waiting for the last receipt. The simulator recorded zero collisions. See the [breakdown by layout and failure stage](guides/final-evaluation.md).

### Cyberwave demonstrations

We used one trained State model for all three demonstrations, with 38 dB of simulated signal loss per wall. The table shows mission time. A photo counts as confirmed at the panel if Scout received the receipt before driving away. These demonstrations are separate from the local tests.

| Layout | Finish | Confirmed images | Confirmed at the panel |
| --- | ---: | ---: | ---: |
| Labyrinth | 86.0 s | 3/3 | 2 |
| Industrial L | 82.6 s | 3/3 | 3 |
| Warehouse U | 130.4 s | 3/3 | 1 |

[Cloud run details](guides/cloud-mission.md#three-custom-maps-on-27-december-2026) include wall time, camera placement and shutdown checks.

<a name="ablations"></a>

## Does Relay need to move?

**Moving Relay helped on two of the 20 development maps.** The team completed 27 missions that failed with Relay parked, but lost two on a third map. Results matched on the other 17 maps. Overall, movement added **25 completions in 300 trials**.

We replayed the same starting conditions and radio settings with the same trained State models. We changed only what Relay could do. Each row covers 20 layouts, three radio settings per layout and five training runs.

| What Relay could do | Missions finished | Photos confirmed | Confirmed before Scout left the panel |
| --- | ---: | ---: | ---: |
| Move and choose where to help | **295/300** | **895/900** | **659** |
| Stay parked with its radio on | 270/300 | 855/900 | 545 |
| Move without choosing a support position | 268/300 | 850/900 | 560 |

The [same study](guides/cooperation.md) also tested six hand-written strategies once each on the 60 map and radio combinations. A strategy that coordinates corridor crossings and reserves time to return finished **all 60**. It remains a strong alternative on these maps.

<details>
<summary>What happens if we retrain without corridor coordination or support positions?</summary>

We trained each variant from scratch three times. One kept the option to choose a support position but removed the coordinated crossing. Another removed both. Each cell below counts completed missions out of 180. The two rightmost columns come from a separate experiment that varied signal loss through walls.

| State model | Selected during training | End of training | 12 dB per wall | 38 dB per wall |
| --- | ---: | ---: | ---: | ---: |
| Full model | **174** | 156 | **176** | **168** |
| No coordinated crossing | 167 | 160 | 168 | 150 |
| No support positions | 164 | 160 | 163 | 153 |

The full model led when we selected models using validation results. At the end of training, both simpler models finished four more missions than the full model. See [training stability](guides/stability.md) and [signal loss through walls](guides/wall-loss.md).

</details>

<details>
<summary>Why does Vision limit when Scout can wait?</summary>

The original Vision model sometimes told Scout to wait even when it could move and had no pending photos. [Preventing those waits](guides/vision4.md) raised completions from **220/300 to 284/300** without retraining. We then trained Vision again with the new rule.

On [300 fresh development cases](guides/vision4-comparison.md), the original Vision model finished 219 missions. It finished 285 with the rule applied during operation and 294 after retraining. State finished 292 and received more receipts at the panels than retrained Vision (641 versus 592).

</details>

## Map editor and Cyberwave

### Local dashboard

If you ran the demo, you already have the dashboard dependencies. To try the map editor alone, create the Python environment above and install [requirements-local.txt](requirements-local.txt). You can edit maps without downloading models or connecting to Cyberwave.

```powershell
.\.venv\Scripts\python.exe -m relay_on_me.dashboard
```

Open the [map editor](http://127.0.0.1:8765/#editor) and try moving a wall.

1. Choose **Labyrinth** and **Rectangle** in the **Planar** generator. Set the dataset to **Custom**, enter **7** as the map seed and select **Generate layout**.
2. In **2D**, move a wall between Scout and the base.
3. Switch to **3D** and compare the direct coverage with the coverage from a fixed relay. See the [editor guide](guides/environments.md) for the controls.

Press **Ctrl+C** in PowerShell to stop the server.

### Inspection 02

The portable demo above works without a scene export. To drive the Beast rovers locally or train new models, you need a [Cyberwave scene](guides/inspection02.md) and working OpenGL.

<details>
<summary>Create or download the scene and run five reference strategies</summary>

Create a `.env` file in the repository root using [.env.example](.env.example). Set `CYBERWAVE_API_KEY` to a key scoped to one workspace. You can also set it in the environment. Keep the key private.

**Choose one command.** In a new workspace, create the project, build the layout with both rovers and download the scene.

```powershell
.\.venv\Scripts\python.exe -m relay_on_me.inspection02.sync --build
```

If **Relay on Me - Inspection 02** already exists in your workspace, download it with the command below. **This replaces `.dist/inspection02.zip`.** Save a separate copy of the original first if you need to reproduce the published experiments.

```powershell
.\.venv\Scripts\python.exe -m relay_on_me.inspection02.sync --export
```

Once you have the scene, run the five reference strategies offline.

```powershell
.\.venv\Scripts\python.exe -m relay_on_me.inspection02.mission --seed 7
```

Open the printed `inspection02.html` to compare Direct, Return, Fixed, Deploy and Reactive. Each run saves its movement log, summary and photos under `.dist/inspection02/`. In the dashboard, **Mission control** runs a single strategy, **Runs** opens recordings and **Telemetry** shows radio levels and transfer progress.

</details>

### Publish a map and run in Cyberwave

You can [publish a custom layout](guides/environments.md#publish-a-layout-to-cyberwave) with a Cyberwave workspace, the Relay on Me project and an access key. Publishing leaves cloud simulation off.

**Running a cloud mission costs money.** The current runner also requires the training dependencies, the original scene archive and the published State model. It checks both files against the [recorded checksums](relay_on_me/learning/final_protocol.json). The public download includes the models only. A fresh export may have a different checksum.

1. In the [editor](http://127.0.0.1:8765/#editor), generate a custom planar layout and choose **Publish to Cyberwave**. Wait for **Verified**, then select **Open in Cyberwave**.
2. To start a paid run, choose **Run AI mission · Paid** and confirm the map. The controller checks camera placement, follows the rovers’ reported positions and requests shutdown at the end.
3. Use **Stop mission** to finish early. **Closing the tab leaves the controller running.** Verify that the simulation stopped.
4. Open [Mission replays](http://127.0.0.1:8765/pilot.html) on the machine that ran the mission. See [cloud controls](guides/cloud-mission.md) or [replay a recorded start locally](guides/demo.md#replay-a-recorded-start).

## Train and evaluate

To test the training setup, first download the [Inspection 02 scene](#inspection-02). The example below trains State for two updates on your computer, saves each model and compares them in 22 evaluation missions. Choose new run names each time. The published models used a target of 500,000 training steps per run.

<details>
<summary>Run a short training experiment in PowerShell</summary>

```powershell
$py = ".\.venv\Scripts\python.exe"
$train = "readme-state"
$evaluation = "readme-eval"
$checkpoints = ".dist/training/$train/checkpoints"

& $py -m pip install -r requirements-training.txt
& $py -m relay_on_me.learning.train --name $train --mode state --state-version 3 `
    --workers 2 --updates 2 --save-every 1 --eval-episodes 2 --device cpu
& $py -m relay_on_me.learning.validation_report ".dist/training/$train"
& $py -m relay_on_me.learning.evaluate --name $evaluation --workers 2 --count 2 `
    "$checkpoints/update-000001.pt" "$checkpoints/update-000002.pt"
```

Open [Training → Matched missions](http://127.0.0.1:8765/#training) in the running dashboard or read `missions.csv` in the experiment’s folder under `.dist/evaluations/`.

</details>

Use the training and validation maps to develop models. Reserve the unseen test maps and new floor plan shapes for the final comparison.

- [Train or resume](guides/training.md#train-and-resume) · [State](guides/state3.md) · [Vision](guides/vision4.md) · [Graphics acceleration on Windows](guides/cuda.md)
- [Repeat the movement experiment](guides/cooperation.md#reproduce-the-comparison) · [Reproduce the final evaluation](guides/final-evaluation.md#reproduce-the-frozen-comparison)

## Tests and source

Install the [training dependencies](requirements-training.txt) for the Python tests. The dashboard tests require Node.js 20.15 or later. You can run the dashboard itself without Node.js.

```powershell
.\.venv\Scripts\python.exe -m unittest discover -s tests
node --experimental-default-type=module --test tests/capture.mjs tests/cooperation_dashboard.mjs tests/publications.mjs
```

Some integration tests skip when local files or hardware are unavailable. The tests do not require a paid simulation.

| Where to look | What you’ll find |
| --- | --- |
| [Inspection and control](relay_on_me/inspection02/) | Scene generation, movement, radio, camera capture and Cyberwave control |
| [Learning](relay_on_me/learning/) | Model training, evaluation and comparisons |
| [Dashboard](relay_on_me/dashboard/) | Local server, map editor, telemetry and replay |
| [Diagnostics](relay_on_me/diagnostics/) | [Playground](guides/playground.md), motion checks and position measurements |
| [First prototype](relay_on_me/inspection01/) | [Single-panel inspection](guides/inspection01.md) |
| [Tests](tests/) · [Guides](guides/) | Automated checks, experiments and reproduction instructions |
