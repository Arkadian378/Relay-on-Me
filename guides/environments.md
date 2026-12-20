# Local environments

Start the [dashboard](../README.md#local-dashboard) with a local Inspection 02 or Playground export. Generated geometry replaces scene primitives in memory. The original archive and Cyberwave scene stay unchanged.

## Pick or build a map

Open [Environments](http://127.0.0.1:8765/#maps). **Library** shows the selected plan, its dimensions, obstacle count and radio settings. Select a favorite or a starting layout. The five family buttons load custom seed 7. The dashboard starts with Warehouse 7 unless you have a saved selection. Earlier Inspection 02 recordings remain in **Runs** with their original geometry. Replaying them preserves the active layout.

**Editor** starts from the selected generated layout. Choose a family, set a map seed and density, then select **Generate layout**. **Random** draws another seed. In 2D drag a wall or block, erase an obstacle, or click to move the base and inspection points. Keep the start lane clear. Panels face north and the Scout approaches from the north. Invalid placements leave the last accepted geometry in place. Edits to a reserved layout produce a custom copy.

Use **Apply radio** to update the signal model. The coverage overlay shows nominal direct power or the weaker hop through a calibrated fixed relay. Shadowing and independent packet loss affect missions separately. Radio and wheel parameters are simulation assumptions.

In Warehouse · Seed 7, the number is the map generator input. The radio seed drives the random sequence for shadowing and transmission attempts. To compare radio conditions, keep the same map and vary the radio seed. Save a favorite to reproduce hand edits, dimensions and radio settings. A seed alone cannot reproduce hand edits.

## Run one mission

Return to [Mission control](http://127.0.0.1:8765/). The initial view shows the selected map and nominal spawn positions. Choose a strategy and select **Run mission**. Fixed relay starts at its calibrated position. Deploy relay drives there. Direct waits for acknowledgements and Return leaves immediately. The three relay strategies also support immediate departure.

The server sends the simulated poses, signal samples and acknowledgements as the run progresses. The replay opens at the final sample, including after a timeout. Press Play to watch from the start. Photographs are available in replay. **New mission** returns to setup. **Drive rovers** starts a separate simulation from reset. Changing maps during an automatic mission leaves the previous simulation running in the background. Its recording is available under **Runs** after refresh.

## Find a recording

The [archive](http://127.0.0.1:8765/#runs) groups missions by family, split, map seed and layout, including the actual obstacle and panel coordinates. Editing a wall creates a separate layout even when the seed stays the same. Radio changes stay together. The selected layout appears first. Each card summarizes the filtered recordings, including timeouts. Expand **Settings & ID** for the run ID, source job and detailed settings. **Other local runs** includes recordings without a matching dashboard job report.

The benchmark page lists the current or most recent batch. **View in Runs** opens the same recordings in the archive. Failed attempts without a recording stay in the batch report.

## Compare strategies

**Environments → Benchmarks** runs the selected strategies over generated layouts, favorites or a full split. Provide a comma-separated list of distinct radio seeds. The limit is 160 map and radio seed combinations per batch. **Stop after run** finishes the current trial. Single missions have a separate history and leave the batch table intact.

| Split | Per family | Total | Intended use |
| --- | ---: | ---: | --- |
| Train | 20 | 100 | Policy training |
| Eval | 4 | 20 | Development and tuning |
| Test | 6 | 30 | Final evaluation |
| OOD | 2 | 10 | Wider and deeper sites with additional obstacles |

The split manifest covers Warehouse, Labyrinth, Industrial, Office and Open field. Geometry checks verify a route to each panel with 0.37 m clearance in the planner. They cannot guarantee collision-free execution or timely delivery. Keep test and OOD results out of tuning.

Export the split manifest or results CSV in Benchmarks. The local server saves favorites and run settings under `.dist/environments/`, batch reports under `batches/`, and individual mission reports under `missions/`. Images, traces and summaries live under `.dist/inspection02/`. Success requires three confirmed photos within 180 simulated seconds.
