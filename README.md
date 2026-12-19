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
