# Build maps and compare radio coverage

[Guide index](README.md) · [Edit a map](#pick-or-build-a-map) · [Run a mission](#run-one-mission) · [Compare strategies](#compare-strategies) · [Publish](#publish-a-layout-to-cyberwave)

Start the [dashboard](../README.md#local-dashboard) to preview and edit maps offline. Driving requires an [Inspection 02 export](inspection02.md) or a [Playground export](playground.md). Publishing creates a separate Cyberwave environment and preserves the local archive.

## Pick or build a map

Open [Environments](http://127.0.0.1:8765/#maps). **Library** shows the selected plan, its dimensions, obstacle count and radio settings. The five family buttons load V2 U-shaped layouts with custom seed 7. The dashboard starts with Warehouse unless you have a saved selection. Earlier Inspection 02 recordings remain in **Runs** with their original geometry. Replaying them preserves the active layout.

**Editor** starts from the selected layout. Choose the generator, family and floor plan. Set dimensions, seed and density, then select **Generate layout**. **Random** draws another seed with generated dimensions. In [2D](dashboard.md#edit-walls-in-2d), drag to draw a wall or block. To move a wall, erase it and draw its replacement. Click with the corresponding tool to move the base or an inspection point. Panels face north and the Scout approaches from the north. Invalid placements leave the last accepted geometry in place. Edits to a reserved layout produce a custom copy.

**V2** supports rectangles, squares, L, U, T, irregular footprints and three rooms with staggered doors. Width ranges from 10 to 16 m and depth from 8 to 16 m. A square uses the same value for both. The seed varies the base, starting positions and headings. Generated starts have line of sight to the base. Manual edits can block these links. **Scout start** and **Relay start** move the rovers while preserving their headings. The white line shows the Scout route and blue shows Relay deployment. **V1** keeps the original lane, fixed starts, split IDs and radio calibration.

Use **Apply radio** to update the signal model. The coverage overlay shows nominal direct power or the weaker hop through a calibrated fixed relay. Shadowing and independent packet loss affect missions separately. Radio and wheel parameters are simulation assumptions.

The V2 radio card counts sampled Relay positions where both hops meet the threshold for each panel. The dBm value is the best weaker-hop power across samples. Zero means no sampled position met the threshold. Another route, a later transmission while driving or a different radio configuration may still allow delivery.

In Warehouse · Seed 7, the number is the map generator input. The radio seed drives the random sequence for shadowing and transmission attempts. To compare radio conditions, keep the same map and vary the radio seed. Save a favorite to reproduce hand edits, dimensions and radio settings. A seed alone cannot reproduce hand edits.

### Test the effect of a wall

1. Save a custom layout as a favorite. Record the starting positions, radio seed and wall loss.
2. Select the direct coverage overlay. Find a panel where a wall interrupts the line to the base.
3. Switch to fixed relay coverage. Check the weaker of the two links at that panel. The fixed site is chosen across all panels. A mobile rover can use a different site for each one.
4. Keep the geometry fixed and change only wall loss. Compare the count of viable sites again, then run a mission if you have the scene export.

A clear overlay predicts where the signal should be usable. The [radio model](radio.md) also simulates changing signal strength, dropped fragments and return receipts. To measure delivery, check the event times in the replay.

## Publish a layout to Cyberwave

The server uses the local `CYBERWAVE_API_KEY` and expects a single workspace containing the **Relay on Me** project. The browser does not need the key. Generating maps, changing settings, starting benchmarks and opening the library do not publish anything.

1. Open the [Editor](http://127.0.0.1:8765/#editor) and check the preview. Use **Generate layout** to apply changed generator fields first.
2. Select **Publish to Cyberwave**. The server sends walls, obstacles, base, three panels, indicators and both Beast starts, including their headings. Radio conditions stay local.
3. Wait for **Verified**. The server checks the two rover poses and the visual and collision geometry in a fresh MuJoCo export. **Open in Cyberwave** opens the verified scene. The link persists under `.dist/environments/cyberwave/`. **Verify again** checks the current remote state.
4. To automate this, enable **Publish automatically when I save a favorite**. The checkbox defaults to off and the browser remembers the choice. Saving the favorite happens first. A failed upload leaves the local favorite intact. Removing a favorite never deletes an online scene.

The geometry identifier depends on the physical objects and starting poses. Another radio seed or favorite label reuses the same scene. Moving a rover or editing walls creates a separate scene. The publisher can resume missing steps after a connection failure. It refuses to modify a running scene, overwrite a conflicting rover or guess between duplicate scenes. If verification fails, inspect the remote environment before retrying.

## Record the scene and position monitor together

Select **Monitor positions** on a verified layout. The [Cloud panel](http://127.0.0.1:8765/#feedback) subscribes to this scene's two position topics and displays their arrival ages. **Disconnect** releases the subscription. The separate **Recording** view always refers to the Inspection 02 probe. With no position stream, expect missing data and a STOP indication. The guard reports a local decision and sends no commands.

Open the corresponding Cyberwave scene in another tab. **Monitor positions** is passive. To drive the twins with State v3, use **Run AI mission · Paid** on a verified custom V2 map. This requires the frozen archive and checkpoint. The confirmation starts one [billable cloud mission](cloud-mission.md#run-from-the-editor) with a 300 s server limit. The dashboard opens the matching mission and records its trajectory automatically.

In Chrome, use [Record two tabs](http://127.0.0.1:8765/capture.html) and select the Cyberwave tab, then the matching live dashboard tab. Verify the scene and both previews before starting. Arrange the three tabs in separate visible windows. Near-square source windows make better use of the side-by-side frame. Only share content suitable for the video.

Choose **Start recording**, then **Stop & finish** and **Download WebM** before closing the recorder. The browser combines both tabs locally on a 1920 × 1080 canvas, with no audio or upload. The capture clock measures wall time. Rendering and telemetry can have different delays. The recorder cannot align two independent runs or prove frame-level synchronization.

## Run one mission

Return to [Mission control](http://127.0.0.1:8765/). The initial view shows the selected map and nominal spawn positions. Choose a strategy and select **Run mission**. Fixed relay starts at its calibrated position. Deploy relay drives there. Direct waits for acknowledgements and Return leaves immediately. The three relay strategies also support immediate departure.

In V2 the Scout visits A, B and C in sequence, backing up to the approach point after each departure. If still awaiting delivery after leaving C, it heads back to its start. The Relay searches a connected 32 cm grid, excluding the full planned Scout route and return path to avoid conflicts. This conservative rule can limit the Relay to one side of a bottleneck. Fixed and Deploy use a site that maximizes the weakest nominal hop across all panels among sampled positions. Reactive cycles through that site and panel-specific candidates after five consecutive missed beacon pairs, stopping on four consecutive successful pairs. This baseline uses the known map, its own pose and beacon reception. It has no access to the live Scout pose.

The server sends the simulated poses, signal samples and acknowledgements as the run progresses. The replay opens at the final sample, including after a timeout. Press Play to watch from the start. Photographs are available in replay. **New mission** returns to setup. **Drive rovers** starts a separate simulation from reset. Changing maps during an automatic mission leaves the previous simulation running in the background. Its recording is available under **Runs** after refresh.

## Find a recording

The [archive](http://127.0.0.1:8765/#runs) groups missions by family, split, map seed and layout, including the actual obstacle and panel coordinates. Editing a wall creates a separate layout even when the seed stays the same. Radio changes stay together. The selected layout appears first. Each card summarizes the filtered recordings, including timeouts. Expand **Settings & ID** for the run ID, source job and detailed settings. **Other local runs** includes recordings without a matching dashboard job report.

The benchmark page lists the current or most recent batch. **View in Runs** opens the same recordings in the archive. Failed attempts without a recording stay in the batch report.

## Compare strategies

**Environments → Benchmarks** runs the selected strategies over generated layouts, favorites or a full split. Provide a comma-separated list of distinct radio seeds. The limit is 160 map and radio seed combinations per batch. **Stop after run** finishes the current trial. Single missions have a separate history and leave the batch table intact.

**Seven floor plans · V2** regenerates one custom map per shape with the selected family, seed, density and radio settings. Each has generated dimensions and obstacles. Use **Current map** or **All favorites** to include manual edits. The split selector and JSON export follow the active generator version. Each version has a separate manifest with the counts below.

| Split | Per family | Total | Intended use |
| --- | ---: | ---: | --- |
| Train | 20 | 100 | Policy training |
| Eval | 4 | 20 | Development and tuning |
| Test | 6 | 30 | Final evaluation |
| OOD | 2 | 10 | Wider and deeper sites with additional obstacles |

The split manifest covers Warehouse, Labyrinth, Industrial, Office and Open field. V2 reserves irregular and linked-room layouts for OOD. They are also available as custom maps. Keep test and OOD results out of tuning. The planner uses 0.37 m clearance in V1 and 0.405 m in V2. Geometry checks cannot guarantee collision-free execution or timely delivery.

Export the split manifest or results CSV in Benchmarks. The local server saves favorites and run settings under `.dist/environments/`, batch reports under `batches/`, and individual mission reports under `missions/`. Images, traces and summaries live under `.dist/inspection02/`. Success requires three confirmed photos within 180 simulated seconds.
