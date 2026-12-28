# Run and review a Cyberwave inspection

[Guide index](README.md) · [Review a recording](#review-a-local-recording) · [Check offline](#check-the-controller-offline) · [Run from the editor](#run-from-the-editor)

Cyberwave supplies simulated movement, position and heading updates, and camera images. The local process selects actions, sends steering commands and simulates [radio delivery](radio.md). Compare requested motion with the next reported position to see whether a command moved a rover.

| Task | Required material | Starts a billable simulation? |
| --- | --- | --- |
| Review a recording | Saved mission folder and dashboard | No |
| Publish a layout | Workspace, access key and project | No |
| Run a mission | Verified layout, original archive, trained State model, training dependencies and access key | **Yes, after confirmation** |

The [public models](demo.md#portable-demo) come without the original scene. The controller checks that archive and the State weights against the [evaluation protocol](../relay_on_me/learning/final_protocol.json). A new export can have a different checksum. Use the portable demo if the original archive is unavailable.

## Run from the editor

1. Check the [required local files](demo.md#additional-files) for the original archive and State model. The recorded starting position is only for offline replay. Set `CYBERWAVE_API_KEY` for one workspace. Start `python -m relay_on_me.dashboard`.
2. Select a custom V2 layout in the [editor](http://127.0.0.1:8765/#editor) and [publish it](environments.md#publish-a-layout-to-cyberwave). Publication and passive monitoring leave cloud physics off.
3. With authorization for one paid simulation, select **Run AI mission · Paid** and check the map in the confirmation. The server verifies the project, tagged scene, twin starts, geometry and camera mounts. It moves stock lenses to the corrected position before starting MuJoCo. The 300 s server limit and shutdown checks also apply here.
4. Follow the trajectory, link readings, JPEGs and acknowledgements in the mission tab. Use **Stop mission** for early shutdown. Closing a tab leaves the local controller running. Check the final instance status before starting another run.
5. Open [Mission replays](http://127.0.0.1:8765/pilot.html) and select the recording. The speed selector supports 1×, 2×, 5× and 10× during playback only. Each run stores its own map, threshold, telemetry and photos. The separate two-tab recorder requires permission to share both tabs.

## Three custom maps on 27 December 2026

Watch [Labyrinth](https://arkadian378.github.io/Relay-on-Me/#labyrinth), [Industrial L](https://arkadian378.github.io/Relay-on-Me/#industrial) or [Warehouse U](https://arkadian378.github.io/Relay-on-Me/#warehouse) in the public viewer. The links in the table below open the same recordings on a local dashboard with the original mission folders installed.

All three used map seed 7, radio seed 7, 38 dB wall loss and the same frozen State v3 policy. These are demonstration runs on custom maps. The final held-out comparison is unchanged.

| Map and local replay | Mission clock | Wall time | Confirmed | ACKs at panel |
| --- | ---: | ---: | ---: | ---: |
| [Labyrinth](http://127.0.0.1:8765/pilot.html?id=pilot-20261227T121637Z) | 86.0 s | 100.41 s | 3/3 | 2 |
| [Industrial L](http://127.0.0.1:8765/pilot.html?id=pilot-20261227T121858Z) | 82.6 s | 96.73 s | 3/3 | 3 |
| [Warehouse U](http://127.0.0.1:8765/pilot.html?id=pilot-20261227T122105Z) | 130.4 s | 150.62 s | 3/3 | 1 |

The service confirmed all three stops. The corrected Scout camera showed the lights in all nine cloud JPEGs. Every file received by the simulated base matched its original. In Warehouse U, Scout captured B at 55 s and C at 92 s. The acknowledgements arrived at 126 s and 130.4 s after the rovers moved back into range.

## Two-minute presentation

`python -m relay_on_me.inspection02.reel LABYRINTH_DIR INDUSTRIAL_DIR WAREHOUSE_DIR --screens SCREEN_DIR --output trailer.html` builds an offline HTML presentation. Supply the three recorded pilot directories in the order above. Each needs its report, layout, telemetry and original images. The builder checks confirmed files against the Scout copies and their recorded hashes. The setup section uses five 1920 × 1080 editor screenshots named `editor.jpg`, `labyrinth-preview.jpg`, `labyrinth-upload.jpg`, `labyrinth-saved.jpg` and `launch.jpg`. The presentation reconstructs rover motion from telemetry, shows the actual cloud photos and distinguishes local benchmarks. Space pauses and the arrow keys seek five seconds.

### Extended film

The film follows one photograph from the Scout camera to the base. Warehouse U panel B took 71 mission seconds to confirm. The editor recording shows the published Labyrinth layout before simulation. Close-ups use the exported MuJoCo model with colored bodies to identify the roles. The three accelerated replays use recorded positions, simulated radio and original camera images. The final score bars refer to the separate [local evaluation](final-evaluation.md).

For offline video production, append `--director` to the build command and open the HTML with `#render`. The builder checks map IDs and all capture and confirmation times against the three December runs before enabling the extended captions. The normal HTML player retains the two-minute edit.

1. Call `await window.sources({a, b, c})` with three image data URLs in Labyrinth, Industrial, Warehouse order.
2. Call `await window.director(t, level, raw, screen)` once per frame. The return value is a base64 JPEG at 1920 × 1080. Use seconds in the interval [0, 152.64) and an audio amplitude between zero and one.
3. Supply a bare base64 JPEG as `raw` for the Scout close-up (9.08–14.98 s), panel approach (14.98–20.76 s), Relay close-up (20.76–26.53 s) and Labyrinth view (43.31–50.06 s). Use an empty string elsewhere. Set `screen` to true only for an actual recording of the Cyberwave editor in the last interval. The default caption identifies a 3D reconstruction.
4. Encode the frames and add the soundtrack separately. Keep workspace recordings, scene assets, photos and music local.

## Original Inspection 02 run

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

The Cyberwave sensor API and fresh MuJoCo exports agreed on the new positions. We rendered both exports locally at the three recorded XY and yaw pairs, using settled local chassis heights and a 5 mm near plane. The original views included 94,494–94,498 pixels of the camera's own rover at 640 × 480. All six corrected views contained zero such pixels. The three Scout views show the indicator lights. The three subsequent cloud missions on custom maps also used this mount.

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
