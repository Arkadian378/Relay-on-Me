# Coordination and training monitor

See [State v3](state3.md) for the expanded policy interface, local corridor protocol, scripted benchmarks and training ablations. The earlier State and Vision settings below remain available.

For GPU setup and end-to-end timings, see [CPU and CUDA training on Windows](cuda.md). The training CLI uses CPU unless you pass `--device cuda` with a CUDA-enabled interpreter.

## What the two rovers know

The local simulation sends one datagram from each rover every five 10 Hz samples. Manual driving and the fixed, deploy and reactive relay missions use this channel. Direct and Return keep the relay inactive. The existing reactive baseline makes decisions from beacons. The new messages are available to future policies and to the dashboard.

Each packet includes the sender, sequence, sender time, pose and validity, intent, local link summary, last known confirmed file number and mission progress. Unknown fields remain empty. For example, the Relay never reads the Scout's transfer counters directly. The Scout sends its confirmed file number. The local signal summary uses the latest valid peer reception and a received base beacon where available.

The [peer simulator](../relay_on_me/inspection02/peer.py) samples the current Scout–Relay link probability independently in each direction and queues successful messages for 1–7 simulation ticks. The delay range and the 1.5 s freshness limit are provisional. The model assumes a separate coordination channel with no data queue contention. Radio seed, direction and protocol version determine the random streams. Starting a new episode clears both inboxes and the queue.

A receiver accepts increasing sequence numbers. Elapsed time since acceptance uses the local simulation clock. Duplicate and out-of-order datagrams cannot refresh it. The receiver reports missing, invalid, stale or fresh status. Only a fresh message exposes a payload. A policy should use its receiver's decoded view and its own sensors. Delivery statistics, the other inbox and true poses are for diagnostics or centralized training.

[Mission control](http://127.0.0.1:8765/) shows the two receipt ages. [Telemetry](http://127.0.0.1:8765/#telemetry) shows each inbox at the selected sample, plus packet totals for completed recordings. Freshness is the fraction of samples with a usable peer message. Coverage measures time above a signal threshold. They answer different questions. The CSV includes per-receiver sequence number, age, validity and received power. Older traces lack these fields.

## MAPPO-State v1

[Policy inputs](../relay_on_me/inspection02/policy.py) and [training rewards](../relay_on_me/inspection02/rewards.py) run in the [multi-agent environment](#multi-agent-environment) for generated V2 maps. The dashboard runs the five baseline controllers and monitors training launched from Python. The networks use separate 256 × 256 Tanh MLPs and a centralized critic with a value per rover.

| Consumer | Float32 inputs | Outputs |
|---|---:|---|
| Scout | 43 | 4 action logits |
| Relay | 58 | 7 action logits |
| Central critic | 115 | 2 values |

Each actor takes its own simulated XY and yaw, local receiver data and known landmarks. Coordinates are normalized by the maximum map side of 16 m. Yaw uses sine and cosine. Received power uses a presence bit and a clipped value centered at −72 dBm with scale 60 dB. The simulator supplies pose directly. RGB remains the inspection payload in State mode.

The first 34 values encode time remaining, pose validity, XY from the map's lower left corner, heading, base offset, received base beacon, peer validity, age availability and normalized age, peer RSSI, relative peer pose, reported base beacon, seven intent flags and three panel offsets. Pass a decoded `Inbox.read()` for the receiving rover. Missing, invalid and stale payloads lose all peer features except age metadata. Only supply base RSSI for a beacon the receiver actually heard.

- Scout adds three shutter flags, three ACK flags, home offset and capture readiness. Its action order is hold, advance to the first uncaptured panel in A–B–C order, capture, return to its spawn. Capture requires the controller to be holding within 10 cm of the target. An outstanding ACK enables return away from home. Advance remains available after a shot even while delivery is pending. Returning only changes the navigation goal. It does not switch the radio path or guarantee coverage.
- Relay adds the reported panel, capture fraction, ACK availability and count, then six goal slots with presence and XY offset. Its actions are hold, go to the sampled site nearest the base, go to the site nearest the last fresh Scout position, and select one of up to four precomputed probe sites. These sites retain the V2 restriction on crossing the Scout route. Distinct actions can lead to the same site. The Relay never reads the Scout's event table.

Apply the boolean `Decision.mask` before sampling logits. Hold is always available and is the only action with an invalid own pose. `decode(index)` rejects masked choices and returns an action name and optional destination. Route following and shutter execution belong to the controller. The critic alone receives both observation vectors, both action masks and the three live delivery probabilities (Scout–Relay, Relay–Base, Scout–Base).

### Rewards and termination

Create one `MissionRewards()` per episode. Pass cumulative mission events and odometers to `advance` through the final physics sample. Use local capture and confirmation IDs for Scout observations. Keep the reward calculator and central data outside both actors.

| Provisional term | Points |
|---|---:|
| First ACK per distinct panel photo | +30 |
| ACK within 10 cm of the corresponding panel | +10 extra |
| Three confirmed photos by 180 s | +100 once |
| Time elapsed | −0.10 per second |
| Outstanding photos, from capture to ACK or episode end | −0.05 per photo per second |
| Timeout | −50 |
| Collision | −70 including failure |
| Scout only | +2 per new photo |
| Each rover individually | −0.02 per metre travelled |

The two actor rewards already include the team term. A collision ends the episode before the success check. Otherwise the final ACK at exactly 180 s counts as success. Terminal episodes reject further updates. Reward weights are starting hypotheses. Compare completion, latency and on-site ACKs separately when evaluating policies.

Run `python -m unittest -v tests.test_policy` to check the contract offline.

## MAPPO-Vision v1

[Vision sensors](../relay_on_me/inspection02/vision.py) provide each actor with its own front camera and local numeric features. The image is a contiguous float32 RGB tensor of shape 3 × 84 × 84, scaled to [0, 1]. A 640 × 480 frame becomes 84 × 63 with black padding. These frames are independent of the full-resolution Scout JPEGs sent over the mission radio.

The known start pose initializes dead reckoning once per episode. At 10 Hz the simulator converts consecutive poses into relative body-frame odometry and yaw increments. Each translation axis receives independent Gaussian noise with standard deviation 1% of the distance travelled. Heading noise has standard deviation 0.2% of the turn angle. These are synthetic assumptions. Both the numeric actor inputs and outgoing peer messages use the integrated estimates. Camera-based localization, real IMU measurements and visual SLAM remain future work.

Action IDs, mask rules, numeric dimensions, rewards, deadline and termination match State. The actor joins a 128-feature CNN with a 128-feature numeric encoder, then applies the 256 × 256 MLP. The centralized critic can use simulator poses during training. This comparison changes both sensing and pose quality. To isolate the effect of RGB, also evaluate the same odometry with RGB disabled.

Run `python -m unittest -v tests.test_vision tests.test_policy` to check the observation and reward interfaces.

## Multi-agent environment

[MultiAgentEnv](../relay_on_me/inspection02/multiagent.py) runs offline on the same local export used by the dashboard. Use the local dependencies and a V2 layout. Keep the environment and rendering on one thread. Use a new instance for a different geometry or sensing mode.

This example runs a scripted inspection in State mode. Change the mode to `"vision"` for RGB observations. The Scout captures as soon as possible and otherwise advances or returns. The Relay moves to the first calibrated probe site. The example uses masks only and does not train a policy.

```python
from relay_on_me.inspection02.environments import generate
from relay_on_me.inspection02.multiagent import MultiAgentEnv

layout = generate("warehouse", 7, version=2, shape="u", radio={"wall_db": 38})
with MultiAgentEnv(layout, mode="state") as env:
    obs, info = env.reset(seed=7)
    while True:
        scout = next(i for i in (2, 1, 3, 0) if obs["Scout"].mask[i])
        relay = 3 if obs["Relay"].mask[3] else 0
        obs, rewards, terminated, truncated, info = env.step({"Scout": scout, "Relay": relay})
        if terminated or truncated:
            print(info, env.events)
            break
```

- `reset(seed=...)` clears the physics state, goals, odometers, inboxes, in-flight packets, images, ACKs and reward history. The seed controls radio, transfers and odometry noise. Omitting it uses the map's radio seed. The map seed stays fixed.
- Each observation dictionary holds a `Decision` per role. Give each actor only its own numeric `observation`, action `mask` and optional `rgb`. Keep `env.state()`, the joint rewards, event log and diagnostic `info` on the training side. The critic sees true poses and live link probabilities in both modes.
- Both action indices are checked against the previous decision before anything moves. One step advances up to ten 100 ms control ticks. The [waypoint controller](../relay_on_me/inspection02/navigation.py) uses simulator poses in both modes. A goal change can retrace or finish the current leg. The Relay stops pursuing a peer whose message expires. Hold pauses travel without cancelling file transfers.
- Capture is explicit. The environment verifies a 10 cm physical tolerance before it queues the Scout JPEG. A missed shot leaves the panel pending. The oldest pending file uses the two-hop path even during return. The base checks image integrity and the Scout waits for the final ACK before the file counts as confirmed.
- `rewards` holds each rover's total for the step. The first terminal tick stops the step. Success, collision and the observed 180 s deadline set `terminated=True`. This interface imposes no external time limit, so `truncated` stays false. Reset before stepping again.

Run `python -m unittest -v tests.test_multiagent` with the local scene export to exercise the loop.

## Reference strategy validation

The [offline validator](../relay_on_me/diagnostics/validate_baselines.py) consumes completed V2 runs from the dashboard. Select a custom, training or evaluation layout and run the five reference methods. Pass the parent of the method directories containing `summary.json` and `trace.jsonl`. Reports go to a new directory under `.dist/runs/validation-*`. Use `--mode vision` to exercise RGB and odometry during the discrete run.

```powershell
python -m relay_on_me.diagnostics.validate_baselines .dist/inspection02/<run-directory>
```

The validator performs two separate checks.

1. Replay wheel commands and shutter times at 10 Hz. MuJoCo recomputes trajectories, radio links, beacon reception, JPEGs, fragment progress, delivery, ACKs and terminal events. A divergence records its first simulation time and causes a failing exit. Early V2 traces used single-render JPEGs. Their hash differences are reported separately. New V2 recordings use the same camera settling pass as the multi-agent environment and require matching hashes.
2. Reset and run the corresponding strategy through `step()`. Check the totals against the full episode reward and verify every confirmed file. The report retains individual actions, events, rewards, distances and the reference metrics. Compare these results separately from motor replay. The 1 Hz strategies choose a discrete shutter action and can resume motion at the next decision. The original controller can react every 100 ms.

| Method | Environment setup | Behavior at 1 Hz |
|---|---|---|
| Direct | direct | One hop, Relay disabled, wait for ACK |
| Return | direct | One hop, leave after capture and return after C if needed |
| Fixed | fixed | Relay starts at the calibrated site and holds |
| Deploy | mobile | Drive to probe 0 and hold |
| Reactive | mobile | Use the last second of beacon samples to select probe or hold |

With waiting enabled the Scout can leave A and B after 16 seconds and stays at C. The immediate-departure option applies to all methods. Direct then coincides with Return and the dashboard runs only Return. Fixed and direct mask all Relay motion. Direct also disables peer messages. The mobile setup remains the training default.

### Development check on 20 December 2026

All layouts used custom geometry seed 7. The table counts matched State runs. Both controllers produced the same number of successes on each row.

| Layout | Radio seed | Wall loss | Departure rule | Successes / runs |
|---|---:|---:|---|---:|
| Warehouse U | 7 | 38 dB | Wait except Return | 1 / 5 |
| Warehouse U | 7 | 38 dB | Immediate | 4 / 4 |
| Warehouse U | 7 | 12 dB | Wait except Return | 1 / 5 |
| Office L | 19 | 38 dB | Wait except Return | 1 / 5 |
| Open field rectangle | 19 | 12 dB | Wait except Return | 5 / 5 |

Across 36,500 replay samples the physical and transfer checks passed. Of 72 historical JPEGs, 50 differed in bytes from the settled renders. Fragment counts and ACK times still matched in replay. In the discrete runs all 24 pairs agreed on outcome, ACK count and on-site ACK count. Completion times differed by −2.0 to +4.2 seconds among successes. The two Warehouse 38 dB rows repeat the same Return configuration. This small, paired check tests the environment and cannot establish learned-policy performance.

After aligning V2 capture, nine new Warehouse U 38 dB checks covered all five methods in Vision with the standard departure rules and four in State with immediate departure. All 27 replayed JPEG hashes matched across 14,490 samples. The discrete runs again matched the reference outcomes, with five successes and four timeouts. Neither check uses trained policies.

## Parallel episode collection

[ParallelEnv](../relay_on_me/inspection02/parallel.py) keeps a separate MuJoCo simulator, random streams and graphics context in each worker process. Start it inside a Python main guard on Windows. The parent owns any neural networks. Workers only run simulations. Each slot can have its own layout and seed.

```python
from relay_on_me.inspection02.environments import generate
from relay_on_me.inspection02.parallel import ParallelEnv

if __name__ == "__main__":
    specs = [generate("warehouse", i, version=2, shape="u").spec for i in (7, 8)]
    with ParallelEnv(specs, mode="state") as pool:
        initial = pool.reset({0: 7, 1: 19})
        results = pool.step({i: {"Scout": 1, "Relay": 0} for i in initial})
        critic_inputs = pool.states
```

Both calls return a dictionary indexed by slot. Each value has the same structure as the corresponding single-environment return. The terminal info also includes the events and distances. Collect terminal observations before resetting individual slots with `pool.reset({slot: next_seed})`. A partial step leaves other slots paused. Keep the pool open over multiple episodes to amortize process startup.

Run `python -m relay_on_me.diagnostics.benchmark_env --workers 1 4 6 --repeats 2` to reproduce the throughput check. Reports under `.dist/runs/speed-*` include setup, cold episode, reset and warm episode timings. Each joint step includes both rover actions, observations and critic input. The scripted controller excludes neural inference and optimizer time.

On the development PC, Warehouse U seed 7 at 38 dB took 158 joint decisions per episode. The first run measured the following aggregate warm throughput across two rounds after warmup.

| Concurrent episodes | State steps/s | Vision steps/s |
|---:|---:|---:|
| 1 | 42.8 | 35.5 |
| 4 | 132.3 | 107.6 |
| 6 | 177.9 | 90.2 |

The six-worker Vision run overlapped other local work. Repeating it separately yielded 140.3 steps/s. Six workers are a starting point for this PC. Measure again with the actual networks and map mix. Simulated time, rewards, distances, ACKs and inspection JPEG hashes were identical for matching seeds across worker counts. Physics integration remains at 2 ms and the controller still runs at 10 Hz.

## Neural networks

The [PyTorch module](../relay_on_me/learning/networks.py) provides two independent masked categorical actors and a two-output critic. PyTorch is optional for dashboard and simulation use. Install the training dependencies in the project virtual environment. For a CPU-only installation, install the CPU wheel first.

```powershell
python -m pip install torch==2.10.0 --index-url https://download.pytorch.org/whl/cpu
python -m pip install -r requirements-training.txt
python -m unittest -v tests.test_networks
python -m relay_on_me.diagnostics.check_networks --device cpu --steps 64
python -m relay_on_me.diagnostics.benchmark_networks --device cpu --workers 6 --steps 64
```

The project also supports `uv pip install` in place of `python -m pip install`. For GPU execution use a matching CUDA build of PyTorch and pass `--device cuda`. Run the multiprocessing benchmark as a module or from a saved script with a main guard. Workers require a Python entry point that can be imported.

| Parameters | Scout | Relay | Critic |
|---|---:|---:|---:|
| State | 78,084 | 82,695 | 96,002 |
| Vision | 615,716 | 618,407 | 96,002 |

Use the following after a single environment reset. The batch keys can also be the integer slots returned by `ParallelEnv`. Log probabilities and values follow batch insertion order, with Scout first and Relay second. Each actor uses its own observation and mask. Calling `act` never requests centralized information.

```python
import torch
from relay_on_me.learning.networks import MAPPO

model = MAPPO(env.mode)
obs, info = env.reset(seed=7)
actions, log_probs = model.act({0: obs})
values = model(torch.from_numpy(env.state()).unsqueeze(0))
obs, rewards, terminated, truncated, info = env.step(actions[0])
```

The [optimizer check](../relay_on_me/diagnostics/check_networks.py) collects a short rollout with random initial weights. It checks sampled log probabilities against batched evaluation, bootstraps incomplete returns and takes two clipped policy and value updates. It verifies finite gradients and parameter changes in all three modules. The check discards its weights. The [inference benchmark](../relay_on_me/diagnostics/benchmark_networks.py) separately times synchronized MuJoCo steps, sampled actor decisions and critic evaluations after two warmup decisions. Both checks use custom development layouts. They do not measure learned mission success.

On 20 December 2026 both CPU networks passed the optimizer check on 64 transitions each. With six workers on custom Warehouse U seeds 7–12 and 160 measured steps per worker, the inference benchmark recorded 117.5 joint steps/s for State and 127.9 for Vision. A shorter 64-step run measured 88.2 and 118.0 respectively. The randomly initialized models choose different actions and the workload varies. Treat these numbers as local throughput estimates. The scripted benchmark above uses the same actions for a controlled comparison.

## Train and resume

Use the local MuJoCo export and [training dependencies](#neural-networks). Launch the [trainer](../relay_on_me/learning/trainer.py) from the project root. Each run gets a new directory in `.dist/training/`. Omit `--name` for a timestamp. An existing name is rejected to protect its logs.

```powershell
python -m relay_on_me.learning.train --name state-demo --mode state --workers 3 --updates 2 --save-every 1 --eval-episodes 2
python -m relay_on_me.learning.train --name state-next --resume .dist/training/state-demo/checkpoints/update-000002.pt --updates 3
python -m relay_on_me.learning.train --name vision-demo --mode vision --workers 2 --minibatch 64 --updates 1
```

Each update collects one complete mission per worker. Finished workers stop while the remaining missions finish. The simulator loads new maps in the same processes at the next reset. The trainer samples masked actions using each rover's local inputs and stores the original masks, log probabilities and centralized states. The [optimizer](../relay_on_me/learning/ppo.py) computes generalized advantage estimates separately for each trajectory and role. A success, collision or 180 s timeout ends the recurrence with zero bootstrap. Advantages are standardized per role over the batch. Returns and old log probabilities stay fixed during all PPO epochs. RGB stays on the CPU until minibatching.

| Default | Value |
|---|---|
| Mode, device and seed | State, CPU, 7 |
| Workers and additional updates | 6 and 10 |
| PPO epochs and minibatch | 4 and 128 joint steps |
| Adam learning rate | 0.0003 |
| Discount and GAE lambda | 0.99 and 0.95 |
| Ratio clip and entropy coefficient | 0.2 and 0.01 |
| Critic MSE coefficient and per-network gradient norm limit | 0.5 and 0.5 |
| Save interval and validation episodes | Every 5 updates and the final update, 2 episodes per save |

Use `--help` to see the options. A checkpoint stores both actors, the critic, Adam state, configuration, completed steps and episodes, update index and PyTorch random states. Resume branches into a new directory. It restores the training configuration and continues the episode schedule. Set the number of additional updates, save frequency, evaluation count and device separately. Use the same software, scene and device when checking exact reproduction.

Training cycles through seeded permutations of the 100 V2 train maps. Radio seeds occupy the lower half of the 31-bit range for training and the upper half for validation. Each mission uses either 12 or 38 dB wall attenuation. At each save the trainer selects the most probable legal action on a fixed set of up to 20 V2 eval layouts. Use `--eval-episodes 0` to disable these evaluations. The test and OOD splits are excluded. The policy controls departure, so the monitor displays these validation results separately from fixed-rule baseline comparisons.

## Comparing validation checkpoints

For a longer State experiment, start a separate run and evaluate the same 20 validation scenarios every ten updates. The following commands use six training episodes per update. Each checkpoint is saved before its evaluation.

```powershell
python -m relay_on_me.learning.train --name state-100-01 --mode state --workers 6 --seed 7 --updates 100 --save-every 10 --eval-episodes 20 --device cpu
python -m relay_on_me.learning.validation_report .dist/training/state-100-01
```

The [validation report](../relay_on_me/learning/validation_report.py) checks checkpoint availability, map and radio assignments and consistency of the logged success and ACK counts. It writes `validation-summary.json` and `validation-summary.csv` in the run folder. It compares all completed validation entries at the time of the command. Rerun after training if you inspected an intermediate snapshot.

Rank by completed missions, then total on-site confirmations, then lower mean capture-to-confirmation latency across confirmed photos. An exact tie favors the earlier update. The report leaves every weight file intact. Use the paired evaluator below for the selected checkpoint and the final one, passing a single path if they coincide. Selection on eval does not establish performance on test or OOD layouts. For older logs that predate coverage tracking, evaluate the saved weights directly.

## Matched mission evaluation

After the `state-demo` run above, use the [offline evaluator](../relay_on_me/learning/evaluate.py) from the project root. With two checkpoints this schedules 220 missions. Use `--count 2` and a different name for a 22-mission check. Omit the name to create a timestamped folder.

```powershell
python -m relay_on_me.learning.evaluate --name state-eval --workers 6 --count 20 .dist/training/state-demo/checkpoints/update-000001.pt .dist/training/state-demo/checkpoints/update-000002.pt
```

Use checkpoints from one experiment. The evaluator checks the format, mode, initialization seed and unique update numbers. CPU inference selects the most probable legal action. The initial weights come from the trainer's seeded model constructor. To reproduce them, use the same code and PyTorch version. The trainer's V2 validation order fixes geometry, radio seed and 12 or 38 dB wall loss. Only the 20 eval maps are available. Each mission runs for at most 180 simulated seconds with 1 Hz decisions and 10 Hz control.

| Comparison | What changes |
|---|---|
| Initial and checkpoint actors | Both actors use their own observations. The critic has no role in action selection. |
| Each policy versus its parked run | Override the Relay action with hold at every decision. Keep the original starting position, PeerState and two-hop transfers. The same Scout actor can change actions in response to its observations. |
| Direct and Return | Both use the direct link. Return leaves immediately and heads back after the last capture. |
| Fixed, Deploy and Reactive | Fixed starts at its calibrated site. Deploy drives there. Reactive responds to beacons. All three use the reference waiting rule. |

The five [reference controllers](../relay_on_me/diagnostics/validate_baselines.py) use simulator pose for their masks even in a Vision campaign. They differ in departure rules, link paths and available information. Use the paired parked runs to isolate the effect of allowing Relay motion. Coverage is the fraction of 0.1 s intervals with the direct link or **both** hops at or above the simulated reception threshold. A weak interval measures signal strength. Actual packet drops also depend on the radio draws.

### Reading the results

Open [Training → Matched missions](http://127.0.0.1:8765/#training) and select the campaign independently of the training log. Filter by family or wall attenuation. **All missions CSV** exports every case in the selected campaign. The files under `.dist/evaluations/<name>/` stay local.

- `config.json` records the scenarios, software versions, scene and checkpoint digests, seed and clock settings.
- `episodes.jsonl` and `references.jsonl` store the joint action sequence in Scout, Relay order, events, image digests, outcomes, team reward, distances and coverage.
- `missions.csv` includes the capture, receipt and confirmation times for A, B and C. Timeout stages identify the first unfinished milestone among capture, delivery and ACK. The final Scout hold count is in decisions.
- `summary.json` contains overall statistics and breakdowns by family and attenuation. Each paired difference is left minus right. Success includes all trials in the denominator. The time difference uses only joint successes. The latency difference uses the same panels confirmed in both runs. Missing observations remain null. Gained and lost maps are identified by geometry seed.

Regenerate both reports without running physics with `python -m relay_on_me.learning.report .dist/evaluations/state-eval`. The report rejects missing, duplicate and mismatched missions. If all policy runs finished and the reference file has yet to be created, use `python -m relay_on_me.learning.references .dist/evaluations/state-eval` first. Use a fresh name for a new campaign.

### State development run on 21 December 2026

Seed 7, two training updates, six training episodes and 1,057 joint steps. The table covers four eval maps per family with one radio seed per map. Eleven maps used 12 dB and nine used 38 dB. All 220 trials used simulated wheel contacts and synthetic radio. There were no collisions. All failures were timeouts.

| Controller | Successes / 20 | ACKs / 60 | On site / 60 |
|---|---:|---:|---:|
| Initial, mobile or parked (each) | 0 | 0 | 0 |
| Update 1, mobile | 10 | 44 | 9 |
| Update 1, parked | 9 | 43 | 7 |
| Update 2, mobile | 16 | 53 | 1 |
| Update 2, parked | 16 | 53 | 3 |
| Direct | 10 | 49 | 42 |
| Return | 19 | 58 | 0 |
| Fixed | 14 | 53 | 47 |
| Deploy | 13 | 52 | 46 |
| Reactive | 12 | 51 | 45 |

Update 2 gained map 604001 and lost map 604000 with motion enabled. It finished 1.83 s earlier on average across the 15 joint successes. Mean capture-to-ACK latency fell by 0.69 s across 51 shared confirmations. With a single training seed and one channel draw per map, these data do not establish a general advantage. A repeat on the first two layouts reproduced all 22 records.

### Extended State run on 21 December 2026

The [100-update command](#comparing-validation-checkpoints) started from the seeded initialization with six workers. The two-update experiment used three workers, so its checkpoint numbers belong to a different training trajectory. The extended run kept the original reward, masks and controller. Training covered each of the 100 V2 training maps six times, using 600 distinct radio seeds. It recorded 91,582 joint decisions, 404 successes and 196 timeouts. All ten checkpoints were evaluated on the same 20 validation scenarios.

| Update | Successes / 20 | ACKs / 60 | On site / 60 | Mean latency per ACK (s) | Mean Relay travel (m) |
|---:|---:|---:|---:|---:|---:|
| 10 | 14 | 52 | 3 | 12.93 | 6.95 |
| 20 | 15 | 54 | 3 | 13.51 | 8.63 |
| 30 | 18 | 55 | 0 | 12.22 | 5.75 |
| **40** | **19** | **58** | **0** | **12.43** | **9.32** |
| 50 | 18 | 57 | 0 | 11.81 | 10.05 |
| 60 | 15 | 51 | 0 | 13.06 | 10.22 |
| 70 | 15 | 53 | 0 | 10.77 | 10.56 |
| 80 | 17 | 57 | 0 | 11.62 | 9.98 |
| 90 | 13 | 49 | 0 | 11.47 | 10.57 |
| 100 | 15 | 53 | 0 | 11.50 | 10.35 |

All ten checkpoints finished Open field 604000 and Industrial 602002. Stalls still occurred elsewhere. At update 60 on Office 603000, the Scout held for 153 consecutive decisions before its first capture. Substituting one advance at the start of this sequence led to another 142 holds and a timeout. On Industrial 602000 the same checkpoint selected advance 104 times, return 75 times and capture once. Track both long waits and repeated reversals when investigating failures.

To compare the selected checkpoint against the final one, run

```powershell
python -m relay_on_me.learning.evaluate --name state-100-eval-01 --workers 6 --count 20 .dist/training/state-100-01/checkpoints/update-000040.pt .dist/training/state-100-01/checkpoints/update-000100.pt
```

The 220-mission comparison reproduced all 40 mobile validation episodes, 40 initial-weight trials and 100 earlier reference records. Both trained actors were also evaluated with the Relay parked at launch.

| Policy | Mobile successes | Parked successes | Mobile ACKs | Parked ACKs | Maps gained / lost |
|---|---:|---:|---:|---:|---:|
| Update 40 | 19/20 | 16/20 | 58 | 52 | 3 / 0 |
| Update 100 | 15/20 | 13/20 | 53 | 48 | 3 / 1 |

With motion enabled, update 40 gained Office 603000, Office 603003 and Labyrinth 601000. It finished 0.625 s earlier on average across the 16 joint successes and confirmed photos 0.175 s earlier across 52 shared ACKs. The Scout can change behavior as the Relay moves. On Office 603000, for example, the parked run had 179 Scout hold decisions and no photos despite uninterrupted above-threshold signal. The paired difference measures the whole closed-loop response.

Return completed the same 19 maps as update 40, averaging 129.57 s versus 133.47 s. Its 58 shared confirmations took 4.26 s less on average. Neither controller confirmed any photo on site. Both timed out on Warehouse 600002 after taking photo C at 173 s. Reactive achieved 45 on-site confirmations but completed only 12 missions. The selected checkpoint has a mobility advantage over its parked version on this validation set. A general advantage over Return or on unseen layouts remains unproven.

## State v2 and repeated radio evaluation

State v2 is opt-in. The trainer saves `state_version` in the checkpoint configuration. Checkpoints without that field use v1. The State network dimensions stay at 43 Scout inputs, 58 Relay inputs and 115 critic inputs. The following changes combine local action constraints and training incentives. The experiment measures their combined effect.

- A Scout hold costs 0.75 individual reward points when no image is awaiting confirmation and advance or capture is available. After two such holds the next decision must make progress. Invalid pose or a forced stop incurs no idle cost.
- On leaving a panel, the Scout can retreat while waiting for an ACK. After committing to advance it cannot turn back before the next capture. Resuming advance while retreat is still legal and an ACK is outstanding costs one Scout point. An ACK or reaching home can end a retreat without that cost.
- The first decision after capture offers a bounded wait. The last Scout feature is −1 for this window, +1 when ready to capture and zero otherwise. Choosing hold keeps the Scout at the panel until the ACK arrives or eight seconds from capture, whichever comes first. After departure or expiry with photos pending, the Scout must move or capture when possible. The mask is applied before sampling and stored with each PPO transition.
- A new on-site ACK earns both actors 20 bonus points, up from 10. Off-site ACKs, deadlines, collisions, latency charges and completion rewards are unchanged. Compare physical mission metrics across versions. Team return excludes the individual Scout costs and uses a different bonus in v2.

Use the v1 run above as the baseline. Choose v2 on the original validation schedule before evaluating the new radio streams. The following commands reproduce the experiment in a clean output directory. Use new run names for later experiments.

```powershell
python -m relay_on_me.learning.radio_sweep state-radio-01 .dist/training/state-100-01/checkpoints/update-000040.pt --repeats 3 --workers 6
python -m relay_on_me.learning.train --name state-v2-100-01 --mode state --state-version 2 --seed 7 --workers 6 --updates 100 --save-every 10 --eval-episodes 20 --device cpu
python -m relay_on_me.learning.validation_report .dist/training/state-v2-100-01
python -m relay_on_me.learning.radio_sweep state-radio-01 .dist/training/state-v2-100-01/checkpoints/update-000030.pt --candidate --repeats 3 --workers 6
python -m relay_on_me.learning.sweep_report state-radio-01
```

The [radio sweep](../relay_on_me/learning/radio_sweep.py) preserves the 20 eval layouts and wall losses. Each repeat draws a distinct radio seed per layout from the validation range and excludes the original validation streams. All five methods share these same 60 cases. The raw records and checkpoint digests are in `.dist/sweeps/state-radio-01/`. The [report](../relay_on_me/learning/sweep_report.py) writes `missions.csv` and `summary.json` in `.dist/evaluations/state-radio-01/`. Training shows the aggregate and per-repeat comparisons. Each repeat reuses the same layouts, so 60 cases represent 20 geometries.

Idle steps count holds before the last capture with no ACK outstanding at decision time. Switches count advance ↔ return transitions ignoring intervening holds. A capture starts a new leg. Repeated switches count changes beyond the first on that leg. These are behavioral metrics. A switch may be appropriate when a transfer completes.

### State v2 validation

The 100 updates used the same six-worker schedule as v1. Across 600 training episodes, v2 completed 494 missions in 87,452 joint decisions. On the original 20 validation scenarios, updates 20 and 30 both achieved 19 successes and 12 on-site confirmations. Update 30 ranked first with 13.18 s per confirmed photo versus 13.43 s. All 12 on-site confirmations were at C. Update 100 achieved 43 on-site confirmations but completed only 17 missions. Selection prioritized successful missions.

### Three fresh radio streams per map

The 300 trials used the same 20 eval layouts as checkpoint selection with three new radio seeds per layout. Time averages successful missions. Latency averages confirmed photos. No collisions occurred.

| Method | Successes | ACKs | On site | Time (s) | Latency (s) | Mean idle steps | Total switches |
|---|---:|---:|---:|---:|---:|---:|---:|
| State v1 update 40 | 57/60 | 174 | 0 | 133.44 | 12.05 | 1.63 | 4 |
| State v1 parked | 52/60 | 162 | 0 | 132.75 | 12.79 | 11.40 | 0 |
| State v2 update 30 | 57/60 | 174 | 38 | 132.15 | 12.67 | 0 | 0 |
| State v2 parked | 54/60 | 171 | 37 | 130.07 | 12.88 | 0 | 0 |
| Return | 57/60 | 174 | 0 | 129.99 | 8.12 | 0 | 0 |

Both mobile policies and Return timed out only on Warehouse 600002 in all three repetitions. With the Relay mobile, v2 completed those 57 shared successes 1.30 s faster on average than v1. Capture-to-ACK latency increased by 0.62 s. Return finished 2.16 s faster than v2 and reduced mean latency by 4.56 s.

All 38 on-site ACKs for mobile v2 came at C. The parked version already had 37. The three extra successes with Relay motion came from Office 603003 under all three radio seeds. This result is sensitive to layout. It does not show generalization to unseen geometry or establish which component of v2 caused each improvement.

## Diagnosing radio coverage and Scout waits

The 22 December study used the State v2 update 30 checkpoint, the 20 eval layouts and the same three radio streams per layout as `state-radio-01`. Each intervention replaces the first eligible Scout action after capture with a legal hold. The existing eight-second window includes the shutter second and ends early on confirmation. Both actors continue making decisions. A separate privileged crossing probe scripts the Relay on one layout. Keep all intervention results separate from policy scores.

After completing the State v2 sweep above, run these commands with an unused output folder. Omit `--sweep` to skip archive verification for a subset selected with `--maps`. The crossing probe requires Warehouse 600002.

```powershell
$checkpoint = ".dist/training/state-v2-100-01/checkpoints/update-000030.pt"
$folder = ".dist/runs/radio-wait-01"
python -m relay_on_me.diagnostics.radio_wait $checkpoint $folder --repeats 3 --workers 6
python -m relay_on_me.diagnostics.radio_report $folder --sweep .dist/sweeps/state-radio-01
python -m relay_on_me.diagnostics.radio_crossing $checkpoint $folder
```

### Cost of waiting

All 60 controls reproduced archived actions, image events, outcomes and elapsed times. The probe checks the trajectory through the first intervention. Each row covers 60 missions, including timeouts. The last column compares only missions completed by both methods. No collisions occurred.

| Wait intervention | Successes | On site A | On site B | On site C | Shared successes | Extra time |
|---|---:|---:|---:|---:|---:|---:|
| Unchanged policy | 57 | 0 | 0 | 38 | 57 | 0 s |
| A | 54 | 51 | 0 | 39 | 54 | 5.41 s |
| B | 54 | 0 | 39 | 39 | 54 | 5.29 s |
| A and B | 51 | 51 | 41 | 38 | 51 | 11.07 s |

Waiting at either panel lost Warehouse 600003 on all three seeds. Waiting at both also lost Industrial 602000 on all three seeds. No intervention rescued a failed mission. Waiting at A yielded 51 on-site ACKs in the 51 cases with both simulated links at or above −72 dBm at capture, and zero in the other nine. At B alone the counts were 39 of 43 and zero of 17. These simulator readings are privileged. A local policy would need to estimate the likelihood of timely delivery from its own signals and fresh peer messages.

### Where coverage is lost

The [site comparison](../relay_on_me/diagnostics/radio_sites.py) uses a common 0.64 m sampling lattice, obstacle clearance and at least 0.82 m separation from the inspection point. It scores the weaker nominal hop. The first three columns count maps with at least one viable point. The last two count unchanged policy trials at capture. Nominal power uses the ideal Scout point and actual Relay position. Sampled power includes both measured poses and synthetic shadowing.

| Panel | Free space | Connected from launch | Scout route reserved | Nominal at capture | Sampled at capture |
|---|---:|---:|---:|---:|---:|
| A | 20/20 | 20/20 | 19/20 | 52/60 | 51/60 |
| B | 20/20 | 20/20 | 17/20 | 42/60 | 43/60 |
| C | 20/20 | 20/20 | 15/20 | 42/60 | 45/60 |

The median distance from the Relay to the best reserved site was 1.30 m at A, 2.05 m at B and 0.64 m at C. Across the 60 controls, the Scout–Relay hop lost 2,307 of 7,444 attempted transmissions and the Relay–base hop lost 111 of 5,355, including reverse ACK traffic. Attempts depend on earlier failures and retries. The rates describe this workload.

Only six control photos waited behind another transfer. Industrial 602000 B queued for 45.6–46.6 s. Replaying B alone on the recorded channel with the same random stream advanced its ACK by 4.6–6.6 s. Warehouse 600002 C spent its entire remaining seven seconds behind B. Even served alone, C still timed out on all three recorded trajectories. The replay holds motion, sample times and the original stopping time fixed.

### Warehouse 600002 crossing

Both [scripted trials](../relay_on_me/diagnostics/radio_crossing.py) sent the Relay to the best reserved A site and kept the learned Scout active. Staying there timed out three times. The crossing used the Scout's true position to release the Relay once the Scout had passed the shared B/C site by 0.82 m eastward. The Relay departed at 103.2 s and reached within 0.10 m of (7.378, −6.25) at 130.3 s. Minimum sampled separation was 1.74 m. The three missions finished in 178.7, 178.7 and 179.2 s without collisions. This demonstrates feasibility on one known layout with privileged control and very little time to spare. Decentralized coordination remains untested.

### Local output

- `config.json` identifies scenarios, scene digest and checkpoint. Numbered gzip files contain decisions at 1 Hz and sampled positions, queue and link measurements at 10 Hz.
- `summary.json` gives paired outcomes. `sites.json` lists best positions and both nominal links. `panels.csv` contains one row per captured photo, including censored transfers. A missing confirmation means no ACK by episode end. A missing first service time means no transmission was attempted. The weak counters count below-threshold ticks while the file is first in the queue. Arrival time measures first entry within 0.10 m of the best reserved site since launch or the preceding capture. Blank means the Relay never entered during that leg.
- `crossing/results.json` records the six additional trials. Numbered gzip files in that directory preserve their sampled trajectories.

## Diagnosing Scout holds

The [Scout diagnostic](../relay_on_me/diagnostics/scout_holds.py) reruns deterministic State decisions using the checkpoint's original V2 eval schedule. Supply geometry seeds from that split. The following example uses update 2 from the short run above.

```powershell
python -m relay_on_me.diagnostics.scout_holds .dist/training/state-demo/checkpoints/update-000002.pt 604000 602002 --probe
```

Inspect `.dist/runs/holds-*/<seed>.json` for the legal actions, masked probabilities, local observations, peer freshness and joint decisions. Distance to the next panel is simulator telemetry for analysis. The actor only receives its usual input.

With `--probe`, a timeout ending in hold triggers a second rollout if capture or advance was legal at the start of the final hold sequence. It substitutes that single decision and lets both actors continue. The diagnostic checks the history before the intervention and the current Scout input. Keep these exploratory results separate from policy scores.

Use `--probe-longest` instead to test the first decision of the longest uninterrupted hold, including a stall followed by renewed motion. The first sequence wins a tie. Both `final_hold` and `longest_hold` are saved for each run. A long wait may be intentional while an ACK is outstanding, so also check the panel, legal actions and confirmed count.

On the two example maps the Scout could advance throughout the last 137 and 116 decisions. At 43 and 64 seconds respectively it assigned hold probabilities of 50.72% and 50.73%. Both original runs timed out. Changing one hold to advance yielded three ACKs in 99.6 and 132.1 seconds. These measurements describe the short run's second checkpoint.

## Training logs

[Training](http://127.0.0.1:8765/#training) is a read-only local monitor. It polls every five seconds while visible. Curves and the metrics CSV cover the most recent 2,000 logged updates. Checkpoints remain listed across the full log. The checkpoint table includes validation success and mean ACK count when available.

`metrics.jsonl` contains cumulative joint steps and episodes, mean team return and success over the current update, plus sample-weighted losses. These rollout metrics describe the policy before the update. Validation evaluates the saved weights after the update. `config.json` records settings and checkpoint ancestry. `episodes.jsonl` stores training scenarios, events, failures, distances and throughput excluding checkpoint and validation time. `validation.jsonl` holds the corresponding held-out missions.

Each new training episode also records `choice_steps` for `Scout` and `Relay`. Each count includes steps with at least two legal actions for that rover, counted once regardless of PPO epochs. Divide the sum for a rover by the sum of episode `steps` to measure how often it could choose. A forced step still supplies a value target. A choice gives the actor an opportunity to learn but does not guarantee a nonzero gradient. Older logs omit this field.

A single trainer writes each run using the following interface.

```python
from relay_on_me import ROOT
from relay_on_me.dashboard.training import TrainingLog

log = TrainingLog(ROOT / ".dist" / "training", experiment_name)
log.update(step=environment_steps, episodes=completed_episodes,
           reward=mean_return, success_rate=success_fraction,
           scout_loss=scout_actor_loss, relay_loss=relay_actor_loss,
           critic_loss=central_critic_loss, checkpoint=checkpoint_name)
```

Omit the optional checkpoint argument on ordinary updates. For a saved policy, finish writing the file to `log.checkpoints / checkpoint_name` first. Use a unique filename for each checkpoint. The server checks availability without deserializing weights or serving model files.

Once a saved policy has completed a real evaluation mission, use `log.evaluate(checkpoint_name, summary)` with its generated-map mission summary. The monitor matches results on the complete layout specification including split, geometry and radio profile, the radio seed, a 180 s deadline and the departure rule. The latest evaluation per checkpoint and configuration replaces earlier duplicates in the comparison. Use the same task, wheel model and camera settings for valid comparisons. Do not select checkpoints on test or OOD data.

The optional paired evaluation interface writes `evaluations.jsonl` under `.dist/training/<experiment>/`. Existing benchmark reports stay under `.dist/environments/batches/`. The comparison panel distinguishes the full baseline sample from the matched subset, counts timeouts as failures and averages completion time over successes.
