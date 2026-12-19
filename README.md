# Relay on Me

Two UGV Beast twins share a Cyberwave Playground scene. The first experiment checks whether a command addressed to one rover moves only that rover. The wireless relay and learning policies are planned work.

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

## Repeat the experiment locally

The export step needs the Cyberwave key and network access. The local test runs offline once the scene has been downloaded.

```powershell
.\.venv\Scripts\python.exe -m pip install -r requirements-local.txt
.\.venv\Scripts\python.exe demo_minimal.py --export
.\.venv\Scripts\python.exe local_motion.py --camera
```

The scene archive stays in `.dist/scene.zip`. The current Beast export contains wheel joints and a controller manifest for the Cyberwave velocity bridge. The XML alone lacks wheel contact surfaces and drive actuators. The offline test adds cylindrical wheel contacts with a provisional 4 cm radius and velocity servos in memory. It leaves the archive and online scene unchanged.

Each local trial starts from reset, settles for two seconds and applies 0.2 m/s for one second per rover followed by one second of braking. The second trial reverses the order. The test checks the final XY displacement against 20 cm with a 3 cm tolerance and checks the idle rover for drift. Logs record both XY positions at 10 Hz. The optional camera check requires OpenGL. Local results describe the modified MuJoCo model only.
