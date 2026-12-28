# Test delivery around a single bend

[Guide index](README.md) · [Radio model](radio.md) · [Three-panel inspection](inspection02.md)

This small scene isolates one question. When a corner blocks the direct link, can a stationary or moving relay get one picture back to base? Scout waits at the panel, so the trial removes the choice of whether to drive on with a pending photo. The deadline here is **65 seconds**, specific to the single-panel prototype.

## Run the prototype

Create the [Python environment](../README.md#set-up-the-experiment) and configure `CYBERWAVE_API_KEY` for the export. Use an existing **Inspection 01** scene or substitute `--build` for `--export` once in a new workspace. Run from the repository root.

```powershell
.\.venv\Scripts\python.exe -m pip install -r requirements-local.txt
.\.venv\Scripts\python.exe -m relay_on_me.inspection01.warehouse --export
.\.venv\Scripts\python.exe -m relay_on_me.inspection01.mission --seed 7
.\.venv\Scripts\python.exe -m unittest -v
```

The `--build` command creates the **Relay on Me - Inspection 01** environment, both twins, walls, racks, base and target, then downloads the model. The setup refuses to add geometry on top of existing primitives. Export needs network access. The mission uses the downloaded model offline, requires OpenGL and does not start a hosted simulation.

## Inspect the replay

Open the printed `inspection.html` path to compare runs, select a strategy and scrub the replay. The report starts at the end of the run. Each method folder under `.dist/inspection/<seed>-<UTC>/` contains the trajectory and link samples at 10 Hz, summary, approach image and captured JPEG. Only a complete transfer produces `base.jpg`. To replay existing logs use `python -m relay_on_me.inspection01.replay <run-folder>`. To run one strategy add `--method reactive` to the mission command.

## Compare the strategies

| Method | Relay placement and policy |
|---|---|
| direct | No relay traffic. The scout tries to send the photo directly to the base. |
| parked | Relay stays on the launch mark. |
| corner | Relay starts at a hand-picked position near the bend. Its setup time is excluded. |
| reactive | Relay advances along the aisle after six missed scout beacons and holds after four consecutive receptions. A missing base beacon immediately inhibits motion. |

The scout follows fixed waypoints, turns, stops at panel A and waits for confirmation. The relay uses local beacon reception and its own position. The radio simulator uses both positions and checks the six wall footprints against the exported model. The synthetic received power starts at −39 dBm at 1 m, with a path-loss exponent of 2.2 and 38 dB per wall. A logistic curve gives 50% delivery at −72 dBm. Each hop takes 100 ms. JPEG fragments of up to 1,150 bytes use stop-and-wait with a reverse ACK, retries and duplicate suppression. The base checks CRC32 before acknowledging the last fragment. Completion requires that ACK at the scout within 65 simulated seconds.

The single bend tests recovery. The fixed corner position can already cover the target. Timing differences do not establish an advantage for mobile relays in general. Rates, delays and wall losses are provisional. The model omits interference, fading, queueing and Wi-Fi rate control. Positions come from local MuJoCo using the [wheel approximation](playground.md#repeat-the-experiment-locally). For position checks on a separate scene, see [Playground diagnostics](playground.md).
