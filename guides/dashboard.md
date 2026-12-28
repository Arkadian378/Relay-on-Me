# Local dashboard guide

[Project overview](../README.md) · [All guides](README.md) · [Watch the public replay](https://arkadian378.github.io/Relay-on-Me/#tour)

**Did the photo reach the base?** The map shows where the rovers are. The **Confirmed** counter shows how many receipts have reached Scout. [Jump to the moment](#replay-a-delivery) when the base has two photos but Scout has only one receipt.

| Explore | Jump to |
| --- | --- |
| Set up a run | [Start](#start-the-dashboard) · [Mission control](#read-mission-control) · [Library](#choose-a-floor-plan) |
| Build an environment | [3D generator](#generate-a-map-in-3d) · [2D tools](#edit-walls-in-2d) · [Radio coverage](#compare-radio-coverage) |
| Inspect a mission | [Run or drive](#run-a-mission-or-drive-manually) · [Archive](#find-a-recording) · [Replay](#replay-a-delivery) · [Telemetry](#inspect-telemetry) |
| Compare results | [Benchmarks](#compare-strategies-in-benchmarks) · [Training](#monitor-training) · [Checkpoints](#read-a-checkpoint) · [Matched missions](#compare-matched-missions) |
| Work with Cyberwave | [Editor controls](#connect-to-cyberwave) · [Positions](#read-position-feedback) · [Cloud replay](#review-a-cloud-mission) · [Troubleshooting](#troubleshooting) |

## Start the dashboard

From the [cloned repository](../README.md#set-up-the-experiment), open PowerShell in the project root. With Python 3.12 installed, these commands set up the map editor and start the dashboard. If you already ran the portable demo, use just the last line.

```powershell
py -3.12 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements-local.txt
.\.venv\Scripts\python.exe -m relay_on_me.dashboard
```

Open [Mission control](http://127.0.0.1:8765/). Keep the terminal open while you work. Press **Ctrl+C** there to stop the server. Links to `127.0.0.1` throughout this guide open your own server.

| What you can try | What you need |
| --- | --- |
| Choose a map, edit walls and compare radio coverage | Local dependencies only |
| Drive, run a local mission or start a benchmark | A [compatible scene export](inspection02.md#reproduce-the-experiment) |
| Inspect a replay or training chart | The corresponding local recordings or logs |
| Watch the three recorded Cyberwave missions in a browser | [Public viewer](https://arkadian378.github.io/Relay-on-Me/), no setup |

These screenshots use a workspace with saved experiments. An empty archive is normal on a fresh install. The [portable demo](demo.md#portable-demo) creates a standalone HTML replay outside the dashboard archive.

## Read Mission control

![Mission control before launch. The red Scout and blue Relay start near the base in Warehouse U. The three capture slots are empty.](dashboard/mission.png)

1. **Check the header.** Here the map seed and radio seed are both 7. Each wall costs 38 dB in the simulated radio model.
2. **Find the route.** Scout visits A, B and C. Relay can move to keep a radio path open to the base. Drag to orbit, scroll to zoom or select **2D** for a floor plan.
3. **Read the right column.** At the start, all three panels are pending. A thumbnail means the base has an image. The counter advances when the acknowledgement (ACK) gets back to Scout.
4. **Watch the signal chart.** A relayed transfer needs both links. A strong Scout → Relay signal alone cannot tell you whether the image reached the base.

## Choose a floor plan

Open [Environments → Library](http://127.0.0.1:8765/#maps). Select **Warehouse** to load the example below. The five cards select environment families. The small plan at the top shows which layout will open in **Mission control**.

![The Library shows Warehouse U selected above the five family cards and an empty Favorites list.](dashboard/maps.png)

Choose **Edit layout** for a closer look. The browser remembers the last selection. To repeat an experiment after moving a wall, save the edited layout as a favorite. The map seed alone only reproduces the generated geometry.

## Generate a map in 3D

In the [Editor](http://127.0.0.1:8765/#editor), choose **Warehouse**. Under **Layout**, select **V2 · Planar**, **U-shape** and **Custom**. Enter map seed `7` and choose **Generate layout**. To match the example, use a width of 13.64 m, a depth of 9.6 m and density 3.

![Warehouse U in the 3D editor. The preview and editing tools are on the left. Layout and radio settings are on the right.](dashboard/editor.png)

Follow the white route from Scout to the panels and the blue route from Relay to its deployment site. Toggle **Cutaway** to inspect the walls. **Route** and **Labels** control the overlays. Shift-drag to pan.

The Cyberwave controls above this preview reflect a previously published scene. For an offline exercise leave automatic publishing off. Generating a layout and applying radio settings both work locally.

## Edit walls in 2D

Select **2D** and choose a tool below the plan.

![Map editor toolbar with Wall selected, placement tools for both rover starts, the base and three panels, and Undo.](dashboard/tools.png)

1. Choose **Wall** and drag across an open area. Leave room for Scout to approach each panel. Use **Block** to draw a rectangular obstacle.
2. To move an existing wall, select **Erase**, click the wall, then draw its replacement. Use **Base**, **Scout start**, **Relay start** or a panel letter to place that object with a click.
3. Check the route after each edit. If placement fails, the last valid layout stays visible. Use **Undo** to step back through accepted edits.
4. Save a version with **☆ Save** and a descriptive name. To follow the comparison below, return to the original Warehouse U layout first.

## Compare radio coverage

In **Radio model**, set **Wall loss** to 38 dB, **Threshold** to −72 dBm and **Radio seed** to 7. Select **Apply radio**. Use **Coverage** under the map to switch between the two views.

| Direct | Fixed relay |
| --- | --- |
| ![Direct coverage. Green surrounds the base, while the left wing containing B and C is below the threshold.](dashboard/direct.png) | ![Fixed relay coverage. The blue rover marks the calibrated site. B and C still lie in the red area.](dashboard/fixed.png) |
| The map predicts signal strength to the base from each point. | Each point shows the weaker of its two links through the fixed site. |

**Look at B and C.** Both stay below threshold in this example. The **Relay positions above threshold** card checks more than one possible site. At A, 40 of 62 sampled sites meet the threshold on both hops. At B and C, none do. A photo can still reach the base later as Scout drives back into coverage.

Try changing only wall loss to 12 dB and applying the radio settings again. Compare the site counts. The overlay excludes shadowing and packet loss. Use a recorded mission to check actual delivery times in the [radio simulation](radio.md).

## Run a mission or drive manually

With the [scene export](inspection02.md#reproduce-the-experiment) installed, return to **Mission control**. Pick a strategy, check the departure rule and select **Run mission**. For a first run, leave **Depart immediately** unchecked and choose **Reactive relay**.

| Strategy | What to watch |
| --- | --- |
| Direct | Scout waits for receipts over the direct link. |
| Return to coverage | Scout leaves each panel immediately and can deliver while moving. |
| Fixed relay | Relay starts at the calibrated site and stays there. |
| Deploy relay | Relay first drives to that site. |
| Reactive relay | Relay can change sites when it misses repeated beacons. |

At the end, press **Play** to review the recording. A timeout is also available for inspection. Select **New mission** to return to setup. For the trained State and Vision policies, see [recorded demos](demo.md).

### Manual driving

Choose **Drive rovers** to start a separate local simulation from the initial positions. Pick **Scout** or **Relay** under the map. The camera follows that choice.

![Manual drive with Scout selected, the front camera facing the orange panel, arrow controls and a red Stop button.](dashboard/manual.png)

Hold **W/A/S/D** or the arrow keys to drive and turn. Use **Space** or **Stop** to brake. A collision freezes the simulation. The reset button beside **Stop** resets both rovers. **Back to setup** exits manual mode.

Use this mode to inspect sight lines and radio levels. It shares one simulation across tabs on the same server and saves no photo mission.

## Find a recording

Open [Runs](http://127.0.0.1:8765/#runs) and select **Refresh**. Search by seed or date. Set **Outcome** to **Timeout** to investigate failures, or clear the filters and enter `demo` to find the Inspection 02 examples shown here.

![Run archive filtered by demo. The expanded Inspection 02 group contains five recordings, their radio settings, coverage, receipt counts and replay buttons.](dashboard/runs.png)

Expand a layout, check **Settings & ID**, then choose **Replay** on the row you want. Two runs can share a seed and have different wall positions. The archive groups them by actual layout. Radio changes stay in the same group.

For the next example, choose **State** with the recorded start **after Relay**. The [State shortcut](http://127.0.0.1:8765/#demo) opens the latest matching local recording. The [Vision shortcut](http://127.0.0.1:8765/#vision4) opens its counterpart. Both require the [recorded-start files](demo.md#additional-files).

## Replay a delivery

The next four screenshots follow a single **Inspection 02** run. The starting coordinates came from a Cyberwave recording. Local MuJoCo simulated movement and camera frames with initial headings set to zero. The radio model simulated the transfers.

![State replay at 68.4 seconds. Scout is at B, two base thumbnails are visible, and the mission counter still reads one confirmation.](dashboard/replay.png)

1. Press **Play** or **Space**, then pause around **01:08**. Drag the timeline or click the radio chart to seek. The marks indicate when Scout took each photo.
2. Compare **Base captures** with **Confirmed**. At 68.4 seconds the base has photos A and B. Scout has only received the ACK for A.
3. Switch to **Telemetry**. The **Rover positions** heading gives the exact sample time. Return to Mission control to adjust the playhead if needed.

## Inspect telemetry

![Telemetry at 68.4 seconds. Scout holds, Relay supports, both active hops have clear paths and the direct reference crosses one wall.](dashboard/telemetry.png)

Read **Rover positions** for the current coordinates. The **Recorded start** column under **Policy decisions** stays fixed as you seek. In this example Scout chooses `hold` and Relay chooses `support`.

In **Simulated radio**, read the **Route** column first. The two **Active** hops measure −54.1 and −56.6 dBm, both above the −72 dBm threshold. The **Reference** path straight to base crosses a wall and measures −99.1 dBm. The relay gives the photo a usable route around that wall.

Use **Export CSV** to examine the time series outside the dashboard.

### Check what each rover knows

![Peer messages at the same sample. The latest message from Relay is 0.1 seconds old and the message from Scout is 0.7 seconds old.](dashboard/peers.png)

Scroll to **Peer messages**. The upper table shows the last message available to each receiver at the playhead. **Age** starts at receipt. Both messages are fresh under the 1.5 s limit here. A fresh message can describe an earlier pose.

The lower table covers the whole mission. Each rover had fresh data for 99.4% of samples. That percentage measures message freshness. **Coverage** measures how often the required radio links met the signal threshold.

### Verify the receipt

![Full mission table for A, B and C. All three acknowledgements arrived on site, with a latency of 5.6 seconds each.](dashboard/receipts.png)

The **Full mission** table includes events after the playhead. Read across row **B**.

| Event | Mission time | Meaning |
| --- | ---: | --- |
| Captured | 63.0 s | Scout took the photo. |
| Received | 68.4 s | The base finished receiving the JPEG. |
| ACK | 68.6 s | Scout learned that the transfer succeeded. |

The full delay was **68.6 − 63.0 = 5.6 seconds**. The last 0.2 seconds explain the difference between the two counters in the replay. **ACK on site** says whether Scout was still at that panel when the receipt arrived. The third ACK completed this mission at 114.6 s.

## Compare strategies in Benchmarks

Go to **Environments → Benchmarks**. For a small local comparison choose **Current map**, radio seed `7`, **Fixed relay** and **Reactive relay**. Keep the same departure rule. Check that the summary says **2 missions** before selecting **Start batch**. This requires a scene export. **Stop after run** lets the current trial finish.

![Benchmarks with the current batch controls above a completed comparison of five strategies across 25 missions.](dashboard/benchmarks.png)

The controls at the top describe the next batch. **Strategy results** shows the current or most recent batch. The saved example above has 25 missions. Both Return and Reactive completed five of five, but only Reactive averaged three confirmations at the panels. The two strategies use different departure rules.

Use **View in Runs** to check individual failures. **Export CSV** saves the results. For hand-edited geometry, select **Current map** or **All favorites**. See [batch scopes and limits](environments.md#compare-strategies).

## Monitor training

Start an experiment from [the training instructions](training.md#train-and-resume). The [Training tab](http://127.0.0.1:8765/#training) reads local logs. You can open or close it while the trainer runs.

![Vision v4 training monitor for seed 789. Four charts show mean reward, training success, losses for the two actors and loss for the shared critic.](dashboard/training.png)

1. Select the experiment at the top. Here `vision4-500k-789` reached 500,406 environment steps over 3,612 episodes.
2. Drag the step slider to inspect an earlier update. The top charts track reward and training success. The lower charts track optimization of the two rover policies and their shared critic.
3. Use **Refresh** to reload the log and **Metrics CSV** to export it. The displayed 100% success describes the latest training window. Check validation results before choosing weights.

### Read a checkpoint

Scroll down to **Checkpoints**. Each row represents a saved model. Choose **Compare** on a row to change the selection in the dashboard.

![Checkpoint table for Vision v4 seed 789. Updates 602 and 600 both show 95% validation success across 20 runs.](dashboard/checkpoints.png)

Look at the first two rows. Training success changed from 83.3% at update 600 to 100% at update 602, yet both completed 19 of 20 validation missions. Check **Mean ACKs** alongside success to see how far incomplete runs got. Keep final test maps out of [checkpoint selection](training.md#comparing-validation-checkpoints).

### Compare matched missions

The **Matched missions** panel has its own campaign selector. Select a saved evaluation, then a subset such as a map family or radio repeat. **All missions CSV** exports the entire campaign.

![First three rows of state3-paired-01, showing the same State v3 checkpoint with mobile, parked and restricted Relay behavior.](dashboard/matched.png)

In `state3-paired-01`, the first two rows use the same State v3 checkpoint, seed 7 at update 400. Mobile Relay completed **59/60** missions and parked Relay completed **54/60**. Compare successes before comparing time, since the time column averages only successful missions. These are development results for one checkpoint. See [all five seeds](cooperation.md) and the separate [final evaluation](final-evaluation.md).

## Connect to Cyberwave

For a recorded mission, open [Mission replays](http://127.0.0.1:8765/pilot.html). To work with a remote scene, follow the [workspace setup and publication steps](environments.md#publish-a-layout-to-cyberwave). The editor below recognizes a previously verified layout.

![Cyberwave card showing a reused layout, Verify again, Monitor positions, Run AI mission · Paid and Mission replays. Automatic publication is off.](dashboard/publish.png)

| Control | Effect |
| --- | --- |
| **Publish to Cyberwave** | Creates or reuses a remote environment and verifies the layout. Radio settings stay local. |
| **Verify again** | Checks the remote scene against the current layout. |
| **Monitor positions** | Subscribes to position updates from an existing scene. |
| **Run AI mission · Paid** | Starts a billable simulation after confirmation on a verified custom V2 map. |
| **Mission replays** | Opens the viewer for recorded missions. |

The [cloud controller](cloud-mission.md#run-from-the-editor) requires the original frozen scene archive and the trained State model. The public model download alone is insufficient. During a paid run, use **Stop mission** for early shutdown and check the instance status. Closing the browser tab leaves the controller running.

### Read position feedback

Open [Cloud · SDK v0](http://127.0.0.1:8765/#feedback). **Recording** replays a saved Inspection 02 position stream independently of the current editor layout. To inspect an existing live stream, use **Monitor positions** on its verified layout. Choose **Disconnect** when finished.

![Cloud diagnostics with separate Scout and Relay position cards and a chart of time since the last position update.](dashboard/feedback.png)

Press **Play** in the recording. Watch **Arrival age** rise between position messages and fall when a new one arrives. Red bands flag missing or stale positions. The orange threshold is 300 ms here. A **STOP** indication reports a local watchdog decision. This monitor sends no drive commands.

### Review a cloud mission

Open [Mission replays](http://127.0.0.1:8765/pilot.html) with the original mission folders installed, or try [Warehouse U in the public viewer](https://arkadian378.github.io/Relay-on-Me/#warehouse) without any local files.

![Warehouse U cloud replay at 130.4 seconds. The map shows both routes, all three camera photos have receipts, and the footer confirms the instance stopped.](dashboard/cloud.png)

1. In the local viewer, select the Warehouse U recording ending in `122105Z`. The top counter shows **3 / 3 ACK** at the end.
2. Select the **Panel B** photo to jump to capture. Follow the Scout and Relay paths until the receipt at **126.0 s**. Change playback speed to shorten the wait.
3. Check the footer. The mission clock ends at **130.4 s**. The footer reports **150.62 s** of wall time and confirms shutdown.

Cyberwave supplied the rover motion and camera JPEGs. The radio links and ACKs were simulated locally. The map reconstructs movement from telemetry. For all three recordings and their timings, see [Cyberwave missions](cloud-mission.md).

## Troubleshooting

| What you see | What to check |
| --- | --- |
| The local link will not open | Start the dashboard in the repository root and use the address printed in the terminal. If you changed the port, use that port in the links above. |
| The editor works but driving is disabled | Check for a compatible [Inspection 02](inspection02.md#reproduce-the-experiment) or [Playground](playground.md) export, then reload the dashboard. |
| Runs is empty after the portable demo | Open the printed `inspection02.html` directly. Only the [recorded-start workflow](demo.md#replay-a-recorded-start) puts those policy demos in Runs. |
| Training has no charts | Check for `.dist/training/<experiment>/metrics.jsonl` and select **Refresh**. Downloading model weights alone does not provide training logs. |
| No cloud recordings appear | The local viewer needs saved mission folders. Open the [public tour](https://arkadian378.github.io/Relay-on-Me/#tour) to review the published missions. |

[Back to the start](#local-dashboard-guide) · [Guide index](README.md)
