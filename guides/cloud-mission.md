# Inspection 02 in Cyberwave

On 27 December 2026, two simulated UGV Beast twins completed one autonomous mission in hosted MuJoCo. A local process ran the frozen State v3 actors (seed 7, update 400), read the twins' SDK v0 positions and quaternions, and sent separate motion commands. Scout traveled 18.39 m and Relay traveled 7.34 m, calculated from sampled XY positions.

| Panel | Capture | Base received | Scout got ACK | ACK within 10 cm |
| --- | ---: | ---: | ---: | --- |
| A | 14.0 s | 19.4 s | 19.6 s | Yes |
| B | 53.0 s | 58.0 s | 58.2 s | Yes |
| C | 90.0 s | 95.0 s | 95.2 s | Yes |

These are 10 Hz mission ticks. The full session took 109.56 seconds of wall time including startup, waits for camera frames and shutdown. The service reported the run stopped. The control loop accepted 1,897 position messages per twin, 1,897 Scout rotation messages and 1,896 Relay rotation messages. The publisher recorded zero expired requests. This single run establishes feasibility on Inspection 02. The [held-out comparison](final-evaluation.md) remains a separate local experiment.

Cyberwave provided the physics, positions, rotations and three distinct JPEGs. The base received byte-identical copies through the local fragmentation, loss and ACK model with radio seed 7 and 38 dB walls. The radio values are synthetic. Each frame shows the corresponding panel color around the rover body, which blocks the central view. The camera API returns the latest image without a verified exposure time. State v3 uses pose feedback for navigation. A delivery ACK does not certify visual fault detection.

## Front camera mounts

The first cloud run used the stock lenses. Afterwards, both Inspection 02 twins received a position override for `front_camera` on `camera_link`. The stock coordinates were (−58.3, 0, −10) mm. The new coordinates are (54, 0, 2) mm. Both quaternions and the 124.5° vertical field of view are unchanged. The catalog asset and other environments retain their own settings.

The Cyberwave sensor API and fresh MuJoCo exports agreed on the new positions. We rendered both exports locally at the three recorded XY and yaw pairs, using settled local chassis heights and a 5 mm near plane. The original views included 94,494–94,498 pixels of the camera's own rover at 640 × 480. All six corrected views contained zero such pixels. The three Scout views show the indicator lights. These previews are local renders. A hosted run is needed to verify the next cloud JPEGs.

Run `python -m relay_on_me.inspection02.mount` for a read-only check. Append `--preview .dist/runs/pilot-20261227T114210Z` with a completed mission folder to render both cameras at each recorded capture. The command writes previews to a new `.dist/runs/mount-<UTC>/` directory and keeps the frozen archive intact. Avoid overwriting `.dist/inspection02.zip` with a fresh export when reproducing the frozen evaluation.

On an idle Inspection 02 scene, `--apply` updates camera positions on the two twins. Use `--restore` to set the original coordinates. The two updates are separate API calls. If one fails, check the positions again before retrying. Neither operation starts cloud physics.

## Review a local recording

Run `python -m relay_on_me.dashboard` and open [Cloud mission](http://127.0.0.1:8765/pilot.html). The viewer loads the latest `.dist/runs/pilot-<UTC>/` folder. Use a [recording link](http://127.0.0.1:8765/pilot.html?id=pilot-20261227T114210Z) to select a specific log. Replay from the beginning or select an available photo to seek to its capture. The chart and map use the mission clock. The final position and ACK come from `report.json` after the last drive interval. Motion labels describe controller requests. The viewer can also follow a log while it is being written. Opening it never starts a simulation.

The [two-tab recorder](http://127.0.0.1:8765/capture.html) requires browser permission for each tab. A dashboard replay rendered after the mission is a reconstruction from telemetry. It does not contain a recording of the Cyberwave editor.

## Check the controller offline

Use the local Python setup, pinned Inspection 02 archive and verified State v3 checkpoint described in the [offline demo](demo.md). Run `python -m relay_on_me.inspection02.autonomy` to test the actors with ideal, delay-free planar motion and locally rendered images. This check completed in 86.6 mission seconds. It requires no network connection.

## Run a billable simulation

Only run `python -m relay_on_me.inspection02.cloud --start-billable` with authorization for a new paid run. The controller targets the original Inspection 02 scene in the Relay on Me project. It needs the local files above and a configured Cyberwave key scoped to one workspace. It verifies the exported geometry and starts, refuses a busy scene, requests one MuJoCo instance with a 300 s limit, ends driving by 275 s wall time and requests shutdown in a cleanup block. Check `stopped` in the report. Investigate an unconfirmed stop in Cyberwave before doing anything else.

The actors choose goals once per mission second. The navigator requests one catalog direction per rover every 100 ms. A separate publisher checks commands every 50 ms. Requests expire within 180 ms or when the oldest contributing message reaches 300 ms of local receipt age, whichever comes first. The four source timestamps must span at most 150 ms. Retained packets and repeated timestamps cannot refresh the guard. On missing feedback the controller asks both twins to stop and waits briefly for a fresh pair. MQTT failure can prevent delivery of a stop command. The controller checks planar clearance without access to cloud contact forces. Use it only with simulated twins.
