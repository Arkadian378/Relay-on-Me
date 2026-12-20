# Relay on Me

Two UGV Beast twins inspect a warehouse in a Cyberwave environment. Local MuJoCo runs use RGB frames from the Scout's simulated camera and a synthetic radio model. Learning policies and real Wi-Fi measurements are future work.

## Inspection 02

Start with the [three-panel mission, replay and results](INSPECTION02.md). Compare a direct connection, a Scout that returns to coverage, two fixed relay setups and a reactive relay. Success requires three different photos and their acknowledgements within 180 simulated seconds. The five strategies share the same scene and radio settings.

After installing the local dependencies and setting the Cyberwave key as described below, download the existing scene and run the offline comparison. In a new workspace use `--build` once in place of `--export`.

```powershell
.\.venv\Scripts\python.exe sync_inspection02.py --export
.\.venv\Scripts\python.exe inspection02.py --seed 7
```

## Inspection 01

The inspection scene is separate from the empty Playground used for the initial motion test. Create a Python 3.12 environment as described below, set the Cyberwave key, then install the local simulation dependencies. On a workspace that already contains Inspection 01, run:

```powershell
.\.venv\Scripts\python.exe -m pip install -r requirements-local.txt
.\.venv\Scripts\python.exe warehouse.py --export
.\.venv\Scripts\python.exe mission.py --seed 7
.\.venv\Scripts\python.exe -m unittest -v
```

In a new workspace, replace `--export` with `--build` once. It creates the **Relay on Me - Inspection 01** environment, both twins, walls, racks, base and target, then downloads the model. The setup refuses to add geometry on top of existing primitives. Export needs network access. The mission uses the downloaded model offline, requires OpenGL and does not start a hosted simulation.

Open the printed `inspection.html` path to compare runs, select a strategy and scrub the replay. The report starts at the end of the run. Each method folder under `.dist/inspection/<seed>-<UTC>/` contains the trajectory and link samples at 10 Hz, summary, approach image and captured JPEG. Only a complete transfer produces `base.jpg`. To replay existing logs use `python replay.py <run-folder>`. To run one strategy add `--method reactive` to the mission command.

| Method | Relay placement and policy |
|---|---|
| direct | No relay traffic. The scout tries to send the photo directly to the base. |
| parked | Relay stays on the launch mark. |
| corner | Relay starts at a hand-picked position near the bend. Its setup time is excluded. |
| reactive | Relay advances along the aisle after six missed scout beacons and holds after four consecutive receptions. A missing base beacon immediately inhibits motion. |

The scout follows fixed waypoints, turns, stops at panel A and waits for confirmation. The relay uses local beacon reception and its own position. The radio simulator uses both positions and checks the six wall footprints against the exported model. The synthetic received power starts at −39 dBm at 1 m, with a path-loss exponent of 2.2 and 38 dB per wall. A logistic curve gives 50% delivery at −72 dBm. Each hop takes 100 ms. JPEG fragments of up to 1,150 bytes use stop-and-wait with a reverse ACK, retries and duplicate suppression. The base checks CRC32 before acknowledging the last fragment. Completion requires that ACK at the scout within 65 simulated seconds.

The single bend tests recovery. The fixed corner position can already cover the target. Timing differences do not establish an advantage for mobile relays in general. Rates, delays and wall losses are provisional. The model omits interference, fading, queueing and Wi-Fi rate control. Positions come from local MuJoCo using the wheel approximation below. Browser pose telemetry remains unverified.

## Set up the experiment

Use Python 3.12. On Windows with PowerShell, create a virtual environment and install the pinned SDK dependencies.

```powershell
py -3.12 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
```

Set `CYBERWAVE_API_KEY` in your environment or in a local `.env` file at the project root. Use a key scoped to one workspace. Keep it out of version control.

```powershell
.\.venv\Scripts\python.exe demo_minimal.py --setup
```

This creates missing resources in that workspace and prints a link to the scene. The two parallel starting lanes are 1.5 m apart. Run without flags to inspect the saved configuration without creating resources.

## Check independent motion

Open the printed link in Cyberwave. Choose **Simulate → Playground**, enable physics and keep the tab open. Start with both rovers at rest and clear space ahead. See the [Cyberwave simulation guide](https://docs.cyberwave.com/overview/features/simulation).

```powershell
.\.venv\Scripts\python.exe demo_minimal.py --listen
.\.venv\Scripts\python.exe demo_minimal.py --drive
```

The first command reads pose feedback. The second commands Scout and then Relay at 0.2 m/s for one second each, with a stop between them. The script targets Playground only. It never requests a cloud simulation or live hardware.

Check the console and the local JSONL files under `.dist/runs/`. The saved scene coordinates are separate from the simulation readings. Missing readings leave movement unconfirmed. Reset the scene in Playground before repeating the test.

Use `--inspect` to check the available simulation metrics. MQTT command counts show broker traffic only. A successful automated Playground check requires fresh position readings for both twins.

For an independent check, run `.\.venv\Scripts\python.exe pose_probe.py --seconds 45 --history-hours 4` in a second terminal and start `demo_minimal.py --drive` when the listener is ready. This passive monitor counts MQTT traffic and reports the arrival rate and maximum XY displacement for each simulation position stream. It separates retained packets, old timestamps and commands. The optional history query counts stored events. On the two Beast twins tested with SDK 0.7.8, the browser showed movement with Playground physics active, but neither position stream returned a sample. An empty `sim_positions` means the displacement is unknown.

## Optional cloud check

For the separate **billable** Inspection 02 cloud check, see [cloud_probe.py](cloud_probe.py). Only `python cloud_probe.py --start-billable` requests a new MuJoCo instance. It refuses to reuse an active session, sets a 300 s server limit and requests early shutdown after testing the two simulated rovers and Scout camera. Results go to `.dist/runs/cloud-<UTC>/`. The first run returned v0 positions for both robots. Inspect the saved JPEG before using it for navigation, as the centre of the first frame was obstructed.

## Repeat the experiment locally

The export step needs the Cyberwave key and network access. The local test runs offline once the scene has been downloaded.

```powershell
.\.venv\Scripts\python.exe -m pip install -r requirements-local.txt
.\.venv\Scripts\python.exe demo_minimal.py --export
.\.venv\Scripts\python.exe local_motion.py --camera
```

The scene archive stays in `.dist/scene.zip`. The current Beast export contains wheel joints and a controller manifest for the Cyberwave velocity bridge. The XML alone lacks wheel contact surfaces and drive actuators. The offline test adds cylindrical wheel contacts with a provisional 4 cm radius and velocity servos in memory. It leaves the archive and online scene unchanged.

Each local trial starts from reset, settles for two seconds and applies 0.2 m/s for one second per rover followed by one second of braking. The second trial reverses the order. The test checks the final XY displacement against 20 cm with a 3 cm tolerance and checks the idle rover for drift. Logs record both XY positions at 10 Hz. The optional camera check requires OpenGL. Local results describe the modified MuJoCo model only.
