# <img src="relay_on_me/dashboard/static/mark.svg" width="32" alt=""> Relay on Me

**Relay on Me trains two rovers to inspect a building when walls interrupt the radio link.** Scout photographs the indicator lights on three panels. Relay moves to keep a path open to the base. The team must deliver three distinct photos intact and get all three confirmations back to Scout within **180 simulated seconds**. A collision ends the mission.

For the full video: https://youtu.be/9bp1pSFE7LI

[![Scout photographs three panels in Warehouse U and Relay forwards the images to base. In a separate local trial, moving Relay gets all three confirmations while parking it gets only one. Open the interactive tour.](guides/relay-on-me.gif)](https://arkadian378.github.io/Relay-on-Me/#tour)

**[▶ Watch the tour](https://arkadian378.github.io/Relay-on-Me/#tour)** &nbsp; · &nbsp; **[Interactive 3D demo](https://arkadian378.github.io/Relay-on-Me/)** &nbsp; · &nbsp; **[Research results](guides/experiments.md)**

Try [moving vs. parked Relay](https://arkadian378.github.io/Relay-on-Me/#comparison) in your browser. Jump to **B** on the timeline and watch which team gets the last two photos through. Both runs use the same local simulation and radio seed.

[How it works](#how-it-works) · [Run locally](#set-up-the-experiment) · [Training](#what-the-rovers-learn) · [Benchmarks](#benchmarks) · [Dashboard guide](guides/dashboard.md) · [Guides](guides/)

## How it works

The challenge is deciding **where to move and when to wait**. Scout can keep driving while a photo is in transit. Moving may restore contact, but it can also interrupt a transfer that was almost complete. Relay can help by reaching a position with a clear path to both ends.

![A wall blocks the direct link between Scout and the base. Relay moves past the end of the wall to forward the photo to the base and return the receipt to Scout.](guides/photo-delivery.svg)

### How the rovers coordinate

The team starts with a known floor plan, three inspection targets and a fixed base. Each rover has its own learned decision model, called a *policy*. A programmed controller turns its choices into movement.

| Loop | Frequency | What happens |
| --- | ---: | --- |
| [Decisions](relay_on_me/inspection02/policy.py) | 1 Hz | Scout can wait, advance, take a photo or return. Relay can hold, approach the base or Scout, try a candidate site or request a support position. |
| [Coordination](relay_on_me/inspection02/peer.py) | 2 Hz | The rovers exchange position, intent and radio readings. Scout also reports inspection progress. Messages can be lost and expire 1.5 seconds after reception. |
| [Motion and transfer](relay_on_me/inspection02/multiagent.py) | 10 Hz | The navigator steers toward the next waypoint. The radio simulation updates each link and advances the oldest pending photo by one transmission or retry tick. |

The controller rules out unavailable actions before the policy chooses. For example, Scout can take a photo only while stopped within 10 cm of its next target. Relay can follow Scout’s reported position only while that information is fresh.

### Where Relay moves

Moving closer to Scout can put a wall between Relay and the base. For each panel, the [planner](relay_on_me/inspection02/state3.py) scores every reachable site in $G$ by the **weaker of its two links**. It picks the site with the highest score.

$$
x^*=\arg\max_{x\in G}\min\bigl(P(x,\text{panel}),\,P(x,\text{base})\bigr)
$$

Here $P$ is the predicted received power in dBm, based on distance and the walls crossed. A site with links of −67 and −66 dBm beats one with −55 and −81 dBm. The model chooses when to request support. Relay uses Scout’s latest reported confirmation count to identify the first panel still needing support.

Normally, Relay stays clear of Scout’s route. If that leaves a later panel uncovered, the [corridor planner](relay_on_me/inspection02/corridor.py) can prepare a shared route. Relay waits at a staging point and reports that it is ready. Scout releases the corridor only after its remaining path clears the crossing. Relay needs an explicit, fresh grant to proceed.

### Why a photo can be late

Scout splits each JPEG into fragments of up to 1,150 bytes. For each fragment, [the radio simulator](relay_on_me/radio.py) models two transmissions to the base and two back to Scout. A lost acknowledgement triggers a retry even if the base already has the data. The base ignores duplicate fragments and checks the complete file before acknowledging the last one.

For a short interval, assume that each direction has the same reception probability on a given link and the four transmissions are independent. If those probabilities are $p_{SR}$ for Scout–Relay and $p_{RB}$ for Relay–Base, then one attempt succeeds with probability

$$
q=(p_{SR}p_{RB})^2.
$$

Even with a 95% chance on each transmission, only about **81% of fragments** get acknowledged on the first attempt. A successful attempt takes 0.4 seconds. A failed one costs 0.5 seconds including the retry delay. For $N$ fragments, the estimated transfer time in seconds is

$$
\widehat T=N\left[0.4+0.5\left(\frac{1}{q}-1\right)\right],\quad q>0.
$$

For ten fragments, that gives **5.14 seconds** at 95% on both links. If one link drops to 60%, the estimate rises to **14.39 seconds**. That changes Scout’s options. At panels A and B it can choose to wait only if fresh readings predict delivery of its single pending photo within eight seconds and leave enough time to finish the route.

The estimate uses local readings and the full file size. The actual links change as the rovers move. See the [signal model, retry timeline and worked replay](guides/radio.md).

### What the rovers learn

The project uses **Multi-Agent Proximal Policy Optimization (MAPPO)**. Training gives each rover a separate policy and uses a shared evaluator, the *critic*, to estimate future rewards. The critic sees both rovers’ observations, their available actions and all three link probabilities. During a mission, each policy chooses actions from its own inputs.

| Model | Position and heading | Camera use |
| --- | --- | --- |
| [State](guides/state3.md) | Read directly from the simulator | Scout takes inspection photos. |
| [Vision](guides/vision3.md) | Estimated from a known start and noisy movement measurements | Each rover also uses an 84 × 84 front camera image to choose actions. |

Both models use map landmarks, radio measurements and received messages. Vision also [limits optional stops](guides/vision4.md) when Scout can progress and no receipt is pending. The comparison therefore measures both sensing and waiting rules. Both models rely on simulator positions for low-level steering and capture checks.

**The reward favors confirmed deliveries.** The team earns 30 points per confirmed photo, 20 more if Scout is still at the panel and up to six more for a quick receipt. Completing the mission adds 100. Time, pending photos and distance traveled carry costs. See the [reward equation and policy update](guides/training.md#reward-and-credit-assignment).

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

Open **`inspection02.html`** at the path printed on the last line. Choose **State** or **Vision** and press **Play**. Watch how long each photo takes to reach the base and when Scout gets confirmation. The replay calls that confirmation an **ACK** (acknowledgement).

The demo uses simple four-wheel carts in a local warehouse. Its runs are separate from the [benchmark results](#benchmarks). Each run saves the replay, photos and movement logs in a new folder under `.dist/portable/`.

<details>
<summary>Check the downloads or find the original photos</summary>

The downloader verifies both files (19.34 MB total) against the [published checksums](relay_on_me/learning/final_protocol.json). It reuses matching files and leaves conflicting files untouched. From the repository root, verify an existing installation offline with `.\.venv\Scripts\python.exe -m relay_on_me.models --check`.

In each model’s folder next to the replay, compare `scout_B.jpg` with `base_B.jpg` to see what the base received for panel B. See the [demo guide](guides/demo.md) for all file locations and options.

</details>

## Benchmarks

Cyberwave supplies simulated Beast rovers, camera images and positions. The local experiments use MuJoCo with simplified wheel contacts. **Both use synthetic radio.** These results describe simulation. A human operator interprets the photos, and physical radio performance remains unmeasured.

<a name="unseen-maps"></a>
<a name="ablations"></a>
<a name="does-relay-need-to-move"></a>
<a name="cyberwave-demonstrations"></a>

| Experiment | Outcome |
| --- | --- |
| [30 unseen layouts with familiar shapes](guides/experiments.md#unseen-maps) | State **407/450** · Vision **411/450** |
| [10 larger layouts with new shapes](guides/final-evaluation.md#where-the-policies-struggled) | State **110/150** · Vision **109/150** |
| [Moving versus parked Relay](guides/experiments.md#does-relay-need-to-move) | **295/300** versus **270/300** on development cases. Gains came from two maps. |
| [Three Cyberwave demonstrations](guides/experiments.md#cyberwave-demonstrations) | All **9 photos** matched their originals byte for byte. |

The main bottleneck was delivery. In **156 of 163 timeouts** on unseen maps, Scout had already taken all three photos. The base was still missing data. The [experiment guide](guides/experiments.md) includes the floor plan chart, individual mission times, tests of the waiting rule and comparisons after retraining.

## Map editor and Cyberwave

### Local dashboard

Open the **[illustrated dashboard guide](guides/dashboard.md)** to build a map, compare radio coverage and follow a photo through the replay. In the example below, the base already has two photos. [Telemetry shows why Scout has only one receipt](guides/dashboard.md#verify-the-receipt).

[![Inspection 02 replay with two photos at the base and one acknowledgement at Scout. Open the dashboard walkthrough.](guides/dashboard/replay.png)](guides/dashboard.md#replay-a-delivery)

If you ran the demo, you already have the dashboard dependencies. To try the map editor alone, create the Python environment above and install [requirements-local.txt](requirements-local.txt). You can edit maps without downloading models or connecting to Cyberwave.

```powershell
.\.venv\Scripts\python.exe -m relay_on_me.dashboard
```

Open the [map editor](http://127.0.0.1:8765/#editor) and try moving a wall.

1. Choose **Labyrinth** and **Rectangle** in the **Planar** generator. Set the dataset to **Custom**, enter **7** as the map seed and select **Generate layout**.
2. In **2D**, select **Wall** and drag to draw a wall between Scout and the base.
3. Switch to **3D** and compare the direct coverage with the coverage from a fixed relay. See the [editor guide](guides/environments.md) for the controls.

Press **Ctrl+C** in PowerShell to stop the server.

### Inspection 02

The portable demo runs without a scene export. For local driving or training, follow the [scene setup](guides/inspection02.md#reproduce-the-experiment). It explains how to create or export the warehouse, preserve an existing archive and run five reference controllers.

### Publish a map and run in Cyberwave

[Publishing a layout](guides/environments.md#publish-a-layout-to-cyberwave) leaves cloud physics off. **Running a cloud mission costs money** and requires the original scene archive as well as a verified State model. The public release contains only the models. Follow the [cloud checklist](guides/cloud-mission.md#run-from-the-editor) and verify shutdown. Closing the browser tab leaves the controller running.

## Train and evaluate

Start with the [two-update training example](guides/training.md#train-and-resume). Then [compare checkpoints on matched missions](guides/training.md#matched-mission-evaluation). Select models on validation maps and reserve the [final test layouts](guides/final-evaluation.md#protocol-fixed-before-execution) for evaluation.

## Tests and source

[![Tests](https://github.com/Arkadian378/Relay-on-Me/actions/workflows/tests.yml/badge.svg?branch=main)](https://github.com/Arkadian378/Relay-on-Me/actions/workflows/tests.yml)

GitHub Actions runs the Python and JavaScript suites on pull requests and pushes to `main`. The Python job uses a virtual display and CPU rendering. Tests that require a private scene export or a CUDA device skip when those resources are unavailable.

To run the tests locally, install the [training dependencies](requirements-training.txt) and Node.js 20.15 or later. The dashboard itself runs without Node.js.

```powershell
.\.venv\Scripts\python.exe -m unittest discover -s tests
npm test
```

The tests do not require a paid simulation.

| Where to look | What you’ll find |
| --- | --- |
| [Inspection and control](relay_on_me/inspection02/) | Scene generation, movement, radio, camera capture and Cyberwave control |
| [Learning](relay_on_me/learning/) | Model training, evaluation and comparisons |
| [Dashboard](relay_on_me/dashboard/) | Local server, map editor, telemetry and replay |
| [Diagnostics](relay_on_me/diagnostics/) | [Playground](guides/playground.md), motion checks and position measurements |
| [First prototype](relay_on_me/inspection01/) | [Single-panel inspection](guides/inspection01.md) |
| [Tests](tests/) · [Guides](guides/) | Automated checks, experiments and reproduction instructions |

## License

Relay on Me is released under the [MIT License](LICENSE).
