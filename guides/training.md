# Train two rovers to coordinate

[Guide index](README.md) · [Train and resume](#train-and-resume) · [Compare checkpoints](#comparing-validation-checkpoints) · [Read the logs](#training-logs)

**For inference only**, use the [portable demo](demo.md). Training requires an [exported scene](inspection02.md#reproduce-the-experiment) and the [training dependencies](../requirements-training.txt). Run commands from the repository root with the Python environment activated. For accelerated training, see [Windows setup](cuda.md).

## What the two rovers know

At each second, a separate policy network (the *actor*) on each rover gets a local observation and a list of allowed actions. Both use a known map. Scout knows its own shutter and receipt history. Relay learns about that progress through delivered status messages. Neither actor can read the other rover’s inbox or the simulator’s true packet probabilities.

The simulator runs [ten control ticks per decision](../relay_on_me/inspection02/multiagent.py). The episode ends immediately on success, collision or timeout. If a partner message expires while Relay is following Scout, the navigator stops that maneuver until the next decision. See the [message protocol](training-reference.md#what-the-two-rovers-know) and [shared corridor rules](state3.md#relay-and-handoff).

## Neural networks

The [two actors](../relay_on_me/learning/networks.py) have separate parameters. The *critic* estimates future return for each role from a broader view of the same situation. Training uses these estimates to judge the actions. At deployment the actors run independently.

| Component | Input | Output |
| --- | --- | --- |
| Scout | 50 numeric features and a four-entry action mask | Hold, advance, capture or return |
| Relay | 70 numeric features and an eight-entry mask | Hold, move toward base or partner, try one of four sites or request support |
| Critic | 120 numeric features, 12 mask entries and 3 link probabilities | One value estimate per rover |

Both actors use two hidden layers of 256 units with tanh activation. State supplies the numeric inputs directly. Vision encodes an 84 × 84 front camera frame through three convolutional layers into 128 features. It joins them with a 128-feature encoding of the numeric inputs. The critic uses simulator positions for its core inputs during Vision training. It preserves the actual local masks and coordination features. It never needs a camera frame.

For role $i$, let $z_i$ be the actor's output scores, $o_i$ its observation and $A_i$ the allowed actions. The actor normalizes probabilities over that set.

$$
\pi_i(a\mid o_i,A_i)=
\frac{\exp z_{i,a}}{\sum_{b\in A_i}\exp z_{i,b}}
\qquad (a\in A_i)
$$

Other actions have zero probability. During training the actor samples from this distribution. Evaluation selects the highest-probability legal action. When there is only one possible action, the step still trains the critic but gives the actor no choice to learn from. Check `choice_steps` alongside the losses.

## Reward and credit assignment

The [reward function](../relay_on_me/inspection02/rewards.py) rewards delivery and charges for both time and unfinished work. For a full episode with duration $T$, let $C$ be the set of confirmed photos. For each photo $j$ in $C$, $d_j$ is confirmation time minus shutter time in seconds, and $h_j$ is one if Scout is within 10 cm of the panel at confirmation. Let $U$ count all unconfirmed photo-seconds, including unfinished transfers.

$$
R_{\mathrm{team}} =
\sum_{j\in C}\left(30+20h_j+\max(0,6-0.25d_j)\right)
-0.1T-0.05U+F
$$

The terminal term $F$ is +100 for completion, −50 for timeout or −70 for collision. This equation sums the undiscounted team reward for the standard controllers. For example, two pending photos over a three-second interval add six photo-seconds to $U$. An on-site receipt four seconds after capture earns 55 points before time and movement costs.

Each rover pays 0.02 points per metre it travels. Scout also earns two points per capture and pays for optional idle steps and certain reversals under the [decision rules](../relay_on_me/inspection02/scout_rules.py). These individual adjustments explain why the actors’ training returns differ from the logged team score.

## How a training update works

The project uses Multi-Agent Proximal Policy Optimization (MAPPO). Each update alternates between collecting trajectories and fitting both actors and the critic to the same batch.

1. Each worker collects a complete episode. Store both actions, local observations, original masks, log probabilities, role rewards and critic inputs.
2. Estimate the advantage of each action relative to the critic's prediction. For one role, use $\delta_t=r_t+\gamma V_{t+1}-V_t$ and $A_t=\delta_t+\gamma\lambda A_{t+1}$, with zero continuation at the episode boundary. Normalize advantages separately per role.
3. Re-evaluate the sampled actions under their original masks. With ratio $r=\pi_{\mathrm{new}}(a)/\pi_{\mathrm{old}}(a)$ and normalized advantage $\hat A$, the [optimizer](../relay_on_me/learning/ppo.py) maximizes the clipped objective for each actor.

$$
J=\mathbb E\left[\min\left(r\hat A,\ \operatorname{clip}(r,1-\epsilon,1+\epsilon)\hat A\right)\right]
$$

Clipping limits the incentive to make a large change to the sampled action's probability. An entropy term encourages exploration. The critic minimizes mean squared error against the returns computed before the update. Each network has its own gradient norm limit. Old log probabilities and targets stay fixed across optimization passes.

## Train and resume

The command-line defaults support older experiments. Select the interface explicitly for a new run. These small runs verify the pipeline. The published training campaigns targeted 500,000 joint steps per initialization.

| Controller | Required flags | What changes |
| --- | --- | --- |
| [State](state3.md) | `--mode state --state-version 3` | Simulator pose and local coordination |
| [Vision](vision4.md) | `--mode vision --state-version 4` | Camera, odometry and revised waiting rule |

```powershell
python -m pip install -r requirements-training.txt
python -m relay_on_me.learning.train --name state-quick --mode state --state-version 3 --workers 2 --updates 2 --save-every 1 --eval-episodes 2
python -m relay_on_me.learning.validation_report .dist/training/state-quick
```

Open `.dist/training/state-quick/validation-summary.json`. To continue from the second update, start a new branch. To try the camera model, start a fresh run. The trainer rejects existing run names, so use a new name each time.

```powershell
python -m relay_on_me.learning.train --name state-next --resume .dist/training/state-quick/checkpoints/update-000002.pt --updates 3
python -m relay_on_me.learning.train --name vision-demo --mode vision --state-version 4 --workers 2 --minibatch 64 --updates 1
```

| Default | Value |
|---|---|
| Mode, device and seed | State, CPU, 7 |
| Workers and additional updates | 6 and 10 |
| Optimization passes and minibatch size | 4 and 128 joint steps |
| Adam learning rate | 0.0003 |
| Discount and advantage decay | 0.99 and 0.95 |
| Ratio clip and entropy coefficient | 0.2 and 0.01 |
| Critic loss coefficient and per-network gradient norm limit | 0.5 and 0.5 |
| Save interval and validation episodes | Every 5 updates and the final update, 2 episodes per save |

Use `--help` to see the options. A checkpoint stores both actors, the critic, Adam state, configuration, completed steps and episodes, update index and PyTorch random states. Resume branches into a new directory. It restores the training configuration and continues the episode schedule. Set the number of additional updates, save frequency, evaluation count and device separately. Use the same software, scene and device when checking exact reproduction.

Training cycles through seeded permutations of the 100 V2 train maps. Radio seeds occupy the lower half of the 31-bit range for training and the upper half for validation. Each mission uses either 12 or 38 dB wall attenuation. At each save the trainer selects the most probable legal action on a fixed set of up to 20 V2 eval layouts. Use `--eval-episodes 0` to disable these evaluations. The trainer excludes the final test maps and unfamiliar floor plan shapes. The policy controls departure, so the monitor displays these validation results separately from fixed-rule baseline comparisons.

## Comparing validation checkpoints

For a longer State experiment, start a separate run and evaluate the same 20 validation scenarios every ten updates. The following commands use six training episodes per update. Each checkpoint is saved before its evaluation.

```powershell
python -m relay_on_me.learning.train --name state-validation --mode state --state-version 3 --workers 6 --seed 7 --updates 100 --save-every 10 --eval-episodes 20 --device cpu
python -m relay_on_me.learning.validation_report .dist/training/state-validation
```

The [validation report](../relay_on_me/learning/validation_report.py) checks checkpoint availability, map and radio assignments and consistency of the logged success and ACK counts. It writes `validation-summary.json` and `validation-summary.csv` in the run folder. It compares all completed validation entries at the time of the command. Rerun after training if you inspected an intermediate snapshot.

Rank by completed missions, then total on-site confirmations, then lower mean capture-to-confirmation latency across confirmed photos. An exact tie favors the earlier update. The report leaves every weight file intact. Use the paired evaluator below for the selected checkpoint and the final one, passing a single path if they coincide. Selection on eval does not establish performance on unseen layouts. For older logs that predate coverage tracking, evaluate the saved weights directly.

## Matched mission evaluation

After the `state-quick` run, use the [offline evaluator](../relay_on_me/learning/evaluate.py) from the project root. The command below compares two checkpoints on two layouts in 22 missions, including the reference controllers. For all 20 layouts use `--count 20` and a new name. That schedules 220 missions.

```powershell
python -m relay_on_me.learning.evaluate --name state-check --workers 2 --count 2 .dist/training/state-quick/checkpoints/update-000001.pt .dist/training/state-quick/checkpoints/update-000002.pt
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

Regenerate both reports without running physics with `python -m relay_on_me.learning.report .dist/evaluations/state-check`. The report rejects missing, duplicate and mismatched missions. If all policy runs finished and the reference file has yet to be created, use `python -m relay_on_me.learning.references .dist/evaluations/state-check` first. Use a fresh name for a new campaign.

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

Once a saved policy has completed a real evaluation mission, use `log.evaluate(checkpoint_name, summary)` with its generated-map mission summary. The monitor matches results on the complete layout specification including split, geometry and radio profile, the radio seed, a 180 s deadline and the departure rule. The latest evaluation per checkpoint and configuration replaces earlier duplicates in the comparison. Use the same task, wheel model and camera settings for valid comparisons. Use only validation data to select checkpoints.

The optional paired evaluation interface writes `evaluations.jsonl` under `.dist/training/<experiment>/`. Existing benchmark reports stay under `.dist/environments/batches/`. The comparison panel distinguishes the full baseline sample from the matched subset, counts timeouts as failures and averages completion time over successes.

## Simulator reference

For implementation examples and the measurements behind the original design, see [the simulator reference](training-reference.md). It covers [reset and step](training-reference.md#multi-agent-environment), [reference checks](training-reference.md#reference-strategy-validation), [parallel simulation](training-reference.md#parallel-episode-collection) and [earlier controllers](training-reference.md#early-development-runs).
