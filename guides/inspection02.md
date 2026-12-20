# Inspection 02

The Scout visits three warehouse aisles in sequence. A mission succeeds when all three different JPEGs arrive intact and all three final ACKs return to the Scout within 180 simulated seconds. We compare elapsed time, delay from capture to ACK, coverage and distance travelled. Each trial starts from a fresh MuJoCo state.

## Reproduce the experiment

Follow the Python 3.12 and Cyberwave setup in the [README](../README.md). From the repository root, install the local dependencies, then export the existing **Relay on Me - Inspection 02** scene. The export needs a Cyberwave key and network access. In a workspace without this scene, use `--build` once in place of `--export` to create the scene and both twins. These commands leave the Playground and Inspection 01 intact.

```powershell
.\.venv\Scripts\python.exe -m pip install -r requirements-local.txt
.\.venv\Scripts\python.exe -m relay_on_me.inspection02.sync --export
.\.venv\Scripts\python.exe -m relay_on_me.inspection02.mission --seed 7
.\.venv\Scripts\python.exe -m relay_on_me.inspection02.mission --seed 7 --wall-db 12
.\.venv\Scripts\python.exe -m unittest -v tests.test_inspection02
```

The mission and replay run offline. Rendering requires OpenGL. If only the original two-rover Playground export is available at `.dist/scene.zip`, add `--from-playground` to the mission command. This reconstructs the 25 boxes in memory from [the warehouse geometry](../relay_on_me/inspection02/warehouse.py), using the same centres and dimensions as the Cyberwave primitives. The source is recorded in each summary. The renderer and exported materials can change JPEG sizes across sources, so keep the source constant when comparing trials.

Open the printed `inspection02.html` to select a strategy, play back at 4× speed or scrub through recorded samples. The initial view shows the final state. The map shows the links in use and marks signal levels below −72 dBm in red. Each strategy has its own directory under `.dist/inspection02/<seed>-<UTC>/` with a summary, a 10 Hz trace and JPEGs. A file named `base_A.jpg` exists only after the base has reassembled and verified the image. An ACK may still be in flight. To regenerate the replay, run `python -m relay_on_me.inspection02.replay <run-folder>` with the directory containing the strategy directories.

## Strategies and assumptions

Use `--method reactive` to run a single strategy. The default runs all five. At panels A and B the Scout normally waits for the ACK for up to 16 seconds. It keeps retrying outstanding transfers while driving and serves queued images in capture order. At C it waits for the final ACK until the deadline. The return strategy changes this stopping rule.

| Method | Behaviour |
|---|---|
| `direct` | Send directly from Scout to base. The idle Relay carries no traffic. |
| `return` | Send directly and reverse out of every aisle immediately after capture, including at C. The mission ends as soon as the last ACK arrives. |
| `fixed` | Start the Relay in a calibrated static position. The initial placement takes no time. |
| `deploy` | Drive the Relay from the start to the same static position while the Scout begins its route. |
| `reactive` | Move east on the relay lane after five consecutive missed Scout beacons. Stop after four consecutive receptions. A missing base beacon inhibits motion. The Relay sees only its own X and beacon reception. |

The calibration searches 86 positions at 10 cm intervals from x = 0 to 8.5 m on the relay lane at y = 0.75 m. For each panel it estimates the expected service time of a 15-fragment JPEG using the two nominal link probabilities, including both ACK hops. It caps the estimated wait at A and B at 16 seconds and minimizes the summed waits. This deterministic approximation ignores shadowing, extra losses and transfers during motion. The selected position is a candidate for this lane. Other feasible locations and richer control policies could improve it.

The simulation uses approximate wheel contacts from [local_motion.py](../relay_on_me/local_motion.py) and the channel and transfer model from [radio.py](../relay_on_me/radio.py). Default wall attenuation is 38 dB. Each link has independent Gaussian shadowing with a 2 second correlation time and 2 dB standard deviation. Extra independent loss is 2% per hop. Change these with `--wall-db`, `--sigma` and `--loss` (fraction). Match seeds and channel settings across strategies. The simulator draws the same shadowing sequence for each link at each tick for a given seed. Actual packet timings differ across strategies. The radio model is synthetic and uncalibrated.

Each summary includes the time of capture, arrival and final ACK when available, payload hash, attempts, drops and whether the Scout was still within 10 cm of the inspection point at ACK. Coverage measures time above or at the nominal threshold on every required hop. Packet loss can occur even during nominal coverage. Collision checks sample contacts at the 10 Hz control rate. The tests include an offline end-to-end mission when either export is present. The experiment uses no hosted physics or trained policy.

## Initial local results

The following times in simulated seconds come from the Inspection 02 export run in MuJoCo 3.17.0, with default shadowing and extra losses. Reproduce the four comparisons with seeds 7 and 19 and wall losses of 38 and 12 dB.

| Wall loss | Seed | Direct | Return | Fixed | Deploy | Reactive |
|---|---:|---|---:|---:|---:|---:|
| 38 dB | 7 | 2/3 at 180 s | 126.1 | 144.5 | 144.5 | 139.8 |
| 38 dB | 19 | 2/3 at 180 s | 126.4 | 145.5 | 145.5 | 141.8 |
| 12 dB | 7 | 2/3 at 180 s | 124.3 | 136.8 | 136.8 | 139.8 |
| 12 dB | 19 | 2/3 at 180 s | 125.2 | 138.3 | 138.3 | 143.8 |

Returning from each panel finished fastest in these four trials and required the Scout to travel 25.2–25.9 m compared with 22.8 m for the other strategies. With the reactive relay, the Scout received each confirmation before leaving the corresponding inspection point. With 38 dB walls this strategy reduced the longest interval below the signal threshold from 21.2 s for either fixed approach to 8.6 s. At 12 dB both fixed approaches finished ahead of the reactive one. The deployed Relay reached its static position before the first capture. Two seeds on one map are an initial comparison only.

## Controlling for the Scout's waiting time

Add `--depart` to each mission command to have the Scout leave every panel immediately after capture. The direct link is then identical to the return strategy and appears only once. The fixed relay keeps the same calibrated location as in the original comparison. The Scout captures A, B and C at 24.4, 71.9 and 118.9 s in every run. Each photo takes 12 fragments, even when JPEG sizes differ slightly. The experiment ends on the last ACK, so the distance travelled after C can still vary.

| Wall loss | Seed | Direct return | Fixed | Deploy | Reactive |
|---|---:|---:|---:|---:|---:|
| 38 dB | 7 | 126.1 | 123.7 | 123.7 | 126.2 |
| 38 dB | 19 | 126.4 | 124.2 | 124.2 | 126.7 |
| 12 dB | 7 | 124.3 | 124.2 | 124.2 | 126.2 |
| 12 dB | 19 | 125.2 | 124.2 | 124.2 | 126.7 |

Both fixed strategies were fastest under this rule. The reactive controller can improve delivery while the Scout waits at a panel, but these runs do not establish an overall time advantage for mobility. The return trials are repeated controls using the same seeds.
