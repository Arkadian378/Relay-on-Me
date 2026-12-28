# Check rover motion and position feedback

[Guide index](README.md) · [Motion check](#check-independent-motion) · [Local replay](#repeat-the-experiment-locally)

Use the Playground to isolate movement from navigation, cameras and photo delivery. Start with one rover, verify that its partner stays still, then compare the reported displacement with the requested motion. An empty stream means position is unknown.

| Goal | Start here |
| --- | --- |
| Test the local wheel approximation | [Repeat the experiment locally](#repeat-the-experiment-locally) with the exported scene |
| Verify that each twin responds independently | [Check independent motion](#check-independent-motion) in the dedicated Playground |
| Check the hosted position stream | Review the [billable cloud check](#optional-cloud-check) before starting |
| Try an inspection with no account | [Portable demo](demo.md) |

Use the [project Python environment](../README.md#set-up-the-experiment). Creating or exporting a scene requires the Cyberwave key for your workspace.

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

Install `requirements-local.txt` before running the probe. The [straight motion probe](../relay_on_me/diagnostics/cloud_probe.py) and [State v3 mission](cloud-mission.md) each request a new **billable** instance when invoked with `--start-billable`. Both refuse an active session, set a 300 s server limit and request early shutdown. The probe saves its data under `.dist/runs/cloud-<UTC>/`. [Check the camera mounts](cloud-mission.md#front-camera-mounts) before recording a new mission.

## Repeat the experiment locally

The export step needs the Cyberwave key and network access. The local test runs offline once the scene has been downloaded.

```powershell
.\.venv\Scripts\python.exe -m pip install -r requirements-local.txt
.\.venv\Scripts\python.exe -m relay_on_me.diagnostics.playground --export
.\.venv\Scripts\python.exe -m relay_on_me.local_motion --camera
```

The scene archive stays in `.dist/scene.zip`. The current Beast export contains wheel joints and a controller manifest for the Cyberwave velocity bridge. The XML alone lacks wheel contact surfaces and drive actuators. The offline test adds cylindrical wheel contacts with a provisional 4 cm radius and velocity servos in memory. It leaves the archive and online scene unchanged.

Each local trial starts from reset, settles for two seconds and applies 0.2 m/s for one second per rover followed by one second of braking. The second trial reverses the order. The test checks the final XY displacement against 20 cm with a 3 cm tolerance and checks the idle rover for drift. Logs record both XY positions at 10 Hz. The optional camera check requires OpenGL. Local results describe the modified MuJoCo model only.
