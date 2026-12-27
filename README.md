# Relay on Me

Two UGV Beast twins inspect a warehouse in a Cyberwave environment. Local MuJoCo runs use simulated cameras and a synthetic radio model. The MAPPO trainer supports State and Vision policies, parallel rollouts and held-out evaluation. Physical Wi-Fi measurements remain future work.

Frozen State v3 drove two UGV Beast twins through [three editor maps in Cyberwave](guides/cloud-mission.md). The base confirmed all nine camera images through the simulated radio relay. On Warehouse U, the second photo waited 71 seconds for confirmation. The separate [offline demo](guides/demo.md) starts both frozen policies from recorded Cyberwave positions.

## Repository layout

| Directory | Contents |
|---|---|
| [relay_on_me/](relay_on_me/) | Shared MuJoCo motion, camera and radio code |
| [inspection01/](relay_on_me/inspection01/) | [Single-panel experiment](guides/inspection01.md), warehouse and replay |
| [inspection02/](relay_on_me/inspection02/) | [Three-panel experiment](guides/inspection02.md), warehouse, Cyberwave sync and replay |
| [dashboard/](relay_on_me/dashboard/) | Local mission viewer, manual driving, camera and telemetry |
| [learning/](relay_on_me/learning/) | PyTorch actors, centralized critic, MAPPO trainer and paired evaluator |
| [diagnostics/](relay_on_me/diagnostics/) | Playground controls, passive pose monitor and optional cloud probe |
| [tests/](tests/) | Offline tests |
| `.dist/` | Local exports, logs, images and generated replays, excluded from Git |

Run all commands from the repository root. Use `python -m` with the module name so Python resolves the shared package without a separate installation. The examples that use `python` assume the virtual environment is active. On Windows you can also use `.\.venv\Scripts\python.exe` directly.

## Inspection 02

Start with the [three-panel mission, replay and results](guides/inspection02.md). Compare a direct connection, a Scout that returns to coverage, two fixed relay setups and a reactive relay. Success requires three different photos and their acknowledgements within 180 simulated seconds. The five strategies share the same scene and radio settings.

After [setting up Python and the Cyberwave key](#set-up-the-experiment), download the existing scene and run the offline comparison. In a new workspace use `--build` once in place of `--export`.

```powershell
.\.venv\Scripts\python.exe -m pip install -r requirements-local.txt
.\.venv\Scripts\python.exe -m relay_on_me.inspection02.sync --export
.\.venv\Scripts\python.exe -m relay_on_me.inspection02.mission --seed 7
.\.venv\Scripts\python.exe -m unittest -v
```

## Multi-agent simulation

Run the [offline Scout and Relay example](guides/training.md#multi-agent-environment) with numeric observations or front-camera RGB and simulated odometry. Both modes support synchronous decisions, masked actions, two-hop photo transfers and individual rewards.

Install the [optional training dependencies](guides/training.md#neural-networks) and follow the [MAPPO training guide](guides/training.md#train-and-resume) for checkpointing and evaluation. With the local scene export, start a short CPU run from the project root.

```powershell
.\.venv\Scripts\python.exe -m relay_on_me.learning.train --mode state --updates 2 --workers 3 --save-every 1
```

Use the [paired evaluator](guides/training.md#matched-mission-evaluation) to compare saved actors, their initial weights and five reference strategies at 1 Hz. Each learned policy also runs with the Relay parked at launch and its radio active. Open **Training → Matched missions** for results and CSV export.

[State v3](guides/state3.md) adds selective waits, a panel support action and a one-way corridor handoff over PeerState. The guide separates scripted control trials from the first PPO integration checks and includes commands for paired ablations.

[Vision v3](guides/vision3.md) combines the same decision interface with local RGB frames and noisy odometry. The guide covers matched sensor trials and a short CUDA integration check.

The [Vision and State comparison](guides/vision-comparison.md) examines 600 matched missions and tests how optional Scout holds affect 100 Vision missions.

On 300 fresh pairs, removing optional holds raised Vision v3 successes from 220 to 284 at fixed weights. The [replication and Vision v4 guide](guides/vision4.md) explains how to train with the new action mask. The [delivery traces](guides/vision-delivery.md) show which radio links and photo queues still failed.

The [four-way comparison](guides/vision4-comparison.md) covers 1,200 missions on the next three radio blocks. Vision v4 completed 294/300 and State v3 completed 292/300. State obtained 49 more on-site confirmations.

The [frozen evaluation](guides/final-evaluation.md) covers 30 unseen test maps and 10 out-of-distribution maps. Vision v4 completed 411/450 test and 109/150 OOD missions. State v3 completed 407/450 and 110/150. Both completed only 38/75 missions in linked rooms.

The development results cover [paired wall losses](guides/wall-loss.md), [early checkpoint selection](guides/early-selection.md) and [learning rate and entropy schedules](guides/schedules.md).

The [three-seed learning rate study](guides/lr-replication.md) reports 540 matched missions and separates the two new initializations from the original pilot.

The [Windows CUDA guide](guides/cuda.md) covers a separate GPU environment, device verification and matched timing of MuJoCo collection and PPO optimization for State v3 and Vision.

## Local dashboard

With the local dependencies and scene export above, run

```powershell
.\.venv\Scripts\python.exe -m relay_on_me.dashboard
```

Open [Mission control](http://127.0.0.1:8765/). The server binds to loopback only. No Node installation, external assets or cloud instance is needed. Stop it with Ctrl+C.

Open [Cloud mission](http://127.0.0.1:8765/pilot.html) to view the latest local State v3 cloud log. The timeline shows measured positions and headings, requested motion, synthetic links and camera frames. Logs and photos stay on the machine that ran the mission.

- **[Environments](http://127.0.0.1:8765/#maps)** groups the Library, Editor and Benchmarks. New selections start on Warehouse V2, U-shaped, seed 7. Choose from seven floor plans with planar Relay navigation or select V1 for the original lanes. The browser remembers the full selection across reloads. See [building and comparing maps](guides/environments.md).
- **[Editor](http://127.0.0.1:8765/#editor)** can [publish a layout to Cyberwave](guides/environments.md#publish-a-layout-to-cyberwave), verify both Beast poses and reopen the same scene. Enable automatic publication on favorite saves if desired. Neither path starts cloud physics.
- **Mission control** opens at the selected site's start positions. Pick a strategy, then **Run mission** to follow a single local simulation. Open a matching recording from the replay menu. Drag to orbit, Shift-drag to pan and scroll to zoom. Click the radio chart or scrub the timeline to inspect a sample. During replay the base shows only photos received by that time.
- **Drive rovers** uses a separate MuJoCo simulation. Choose Scout or Relay, then hold the on-screen arrows, arrow keys or WASD. Release to brake or use Space to stop. Reset both rovers after a collision. Click the camera to enlarge the latest frame.
- **[Runs](http://127.0.0.1:8765/#runs)** groups local recordings by layout. Expand a plan to compare radio settings and replay missions. Filter by family, source, strategy or outcome. Search accepts terms such as `adjusted 7 38 wait`. **View in Runs** under Benchmarks limits the archive to the displayed comparison.
- **[Telemetry](http://127.0.0.1:8765/#telemetry)** follows Mission control. It labels initial positions, manual samples, automatic simulation and replay. It includes the synthetic radio model, transfer statistics for completed recordings and a CSV export.
- **[Training](http://127.0.0.1:8765/#training)** shows recorded baselines, training curves and saved checkpoints when local logs exist. See [coordination and training](guides/training.md) for the peer message format, freshness rules, trainer logging interface and matched evaluation protocol.
- **[Cloud · SDK v0](http://127.0.0.1:8765/#feedback)** shows the selected read-only monitor or a recorded Inspection 02 probe. See [position feedback](guides/inspection02.md#sdk-v0-position-feedback) and [recording two tabs](guides/environments.md#record-the-scene-and-position-monitor-together).

See the [camera checks and controls](guides/inspection02.md#front-camera-and-manual-control) for limitations and the diagnostic command.

## Set up the experiment

Use Python 3.12. On Windows with PowerShell, create a virtual environment and install the pinned SDK dependencies.

```powershell
py -3.12 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
```

Set `CYBERWAVE_API_KEY` in your environment or in a local `.env` file at the project root. Use a key scoped to one workspace. Keep it out of version control.

## Playground setup

This separate scene is only needed for the movement checks below.

```powershell
.\.venv\Scripts\python.exe -m relay_on_me.diagnostics.playground --setup
```

This creates missing resources in that workspace and prints a link to the scene. The two parallel starting lanes are 1.5 m apart. Run without flags to inspect the saved configuration without creating resources.

## Check independent motion

Open the printed link in Cyberwave. Choose **Simulate → Playground**, enable physics and keep the tab open. Start with both rovers at rest and clear space ahead. See the [Cyberwave simulation guide](https://docs.cyberwave.com/overview/features/simulation).

```powershell
.\.venv\Scripts\python.exe -m relay_on_me.diagnostics.playground --listen
.\.venv\Scripts\python.exe -m relay_on_me.diagnostics.playground --drive
```

The first command reads pose feedback. The second commands Scout and then Relay at 0.2 m/s for one second each, with a stop between them. The script targets Playground only. It never requests a cloud simulation or live hardware.

Check the console and the local JSONL files under `.dist/runs/`. The saved scene coordinates are separate from the simulation readings. Missing readings leave movement unconfirmed. Reset the scene in Playground before repeating the test.

Use `--inspect` to check the available simulation metrics. MQTT command counts show broker traffic only. A successful automated Playground check requires fresh position readings for both twins.

For an independent check, run `.\.venv\Scripts\python.exe -m relay_on_me.diagnostics.pose_probe --seconds 45 --history-hours 4` in a second terminal and start `python -m relay_on_me.diagnostics.playground --drive` when the listener is ready. This passive monitor counts MQTT traffic and reports the arrival rate and maximum XY displacement for each simulation position stream. It separates retained packets, old timestamps and commands. The optional history query counts stored events. On the two Beast twins tested with SDK 0.7.8, the browser showed movement with Playground physics active, but neither position stream returned a sample. An empty `sim_positions` means the displacement is unknown.

## Optional cloud check

Install `requirements-local.txt` before running the probe. The [straight motion probe](relay_on_me/diagnostics/cloud_probe.py) and [State v3 mission](guides/cloud-mission.md) each request a new **billable** instance when invoked with `--start-billable`. Both refuse an active session, set a 300 s server limit and request early shutdown. The probe saves its data under `.dist/runs/cloud-<UTC>/`. [Check the camera mounts](guides/cloud-mission.md#front-camera-mounts) before recording a new mission.

## Repeat the experiment locally

The export step needs the Cyberwave key and network access. The local test runs offline once the scene has been downloaded.

```powershell
.\.venv\Scripts\python.exe -m pip install -r requirements-local.txt
.\.venv\Scripts\python.exe -m relay_on_me.diagnostics.playground --export
.\.venv\Scripts\python.exe -m relay_on_me.local_motion --camera
```

The scene archive stays in `.dist/scene.zip`. The current Beast export contains wheel joints and a controller manifest for the Cyberwave velocity bridge. The XML alone lacks wheel contact surfaces and drive actuators. The offline test adds cylindrical wheel contacts with a provisional 4 cm radius and velocity servos in memory. It leaves the archive and online scene unchanged.

Each local trial starts from reset, settles for two seconds and applies 0.2 m/s for one second per rover followed by one second of braking. The second trial reverses the order. The test checks the final XY displacement against 20 cm with a 3 cm tolerance and checks the idle rover for drift. Logs record both XY positions at 10 Hz. The optional camera check requires OpenGL. Local results describe the modified MuJoCo model only.
