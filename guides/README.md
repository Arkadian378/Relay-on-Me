# Relay on Me guides

[Project overview](../README.md) · [Run the demo](../README.md#set-up-the-experiment) · [Understand the method](#understand-the-method) · [Read the evidence](#read-the-evidence)

**Start with one photo.** Open the [web replay](https://arkadian378.github.io/Relay-on-Me/) and select panel B in Warehouse U. Follow the [delivery timeline](demo.md#explore-the-web-replay) to see why Scout waits 71 seconds for the receipt. To run both trained models yourself, use the [portable demo](demo.md#portable-demo).

## Understand the method

| Question | Where to start | What to inspect |
| --- | --- | --- |
| Why does a photo stall? | [Signal and delivery](radio.md) | Wall crossings, fragment retries and receipt time |
| Where should Relay move? | [Support positions](radio.md#choose-a-relay-site) | The weaker link between the panel, Relay and the base |
| Can both rovers use the same path? | [Corridor access](state3.md#relay-and-handoff) | The request, release and arrival events |
| How long can Scout wait? | [Time budget](radio.md#decide-whether-to-wait) | Predicted delivery time and remaining driving time |
| How does a rover decide? | [State](state3.md) · [Vision](vision3.md) · [Waiting rule](vision4.md) | Local inputs, camera readings and allowed actions |
| How does the team learn? | [Training and reward](training.md) | Shared reward, individual costs and the critic’s training inputs |

## Run an inspection

| What you want to do | Guide |
| --- | --- |
| Watch recorded missions and compare two teams on one clock | [Web replay](demo.md#explore-the-web-replay) |
| Tour the dashboard, edit a map and follow a photo from capture to confirmation | [Illustrated dashboard guide](dashboard.md) |
| Download the models, run the portable demo or replay a recorded start | [Offline demo](demo.md) |
| Edit a floor plan, change radio settings or publish a layout | [Map editor](environments.md) |
| Compare five strategies, adjust the camera or drive manually | [Three-panel inspection](inspection02.md) |
| Launch and stop a paid simulation, verify photos or replay a mission | [Cyberwave missions](cloud-mission.md) |
| Check whether a rover moves and reports its position | [Playground](playground.md) |
| Trace the project back to its first inspection | [Single-panel prototype](inspection01.md) |

## Train and evaluate

1. **Prepare the scene.** Follow the [export steps](inspection02.md#reproduce-the-experiment). The public demo supplies trained models and a simplified scene. Training uses the exported warehouse.
2. **Run a short experiment.** Start with [two updates](training.md#train-and-resume) and [inspect the logs](training.md#training-logs). For hardware comparisons see [CPU and GPU training on Windows](cuda.md).
3. **Choose a model.** A *checkpoint* is a saved training state. [Compare checkpoints](training.md#comparing-validation-checkpoints) on validation maps before evaluating on unseen layouts.
4. **Compare like with like.** Use [matched missions](training.md#matched-mission-evaluation) to hold the map, starting positions and radio settings fixed. For earlier model interfaces and implementation examples, see the [simulator reference](training-reference.md).

## Read the evidence

Read the [experiment overview](experiments.md) for the main tables, floor plan chart and guidance on which comparisons support each conclusion. The detailed studies below retain their original file names and model identifiers so that a result can be matched to its run.

| Question | Experiment |
| --- | --- |
| How often did the team finish on unseen maps? | [Final results by floor plan](final-evaluation.md) |
| What if Relay stays parked or cannot choose a support position? | [Same models, different movement options](cooperation.md) |
| Can retraining make up for losing those options? | [Model selection and training stability](stability.md) |
| What if walls block more of the signal? | [Signal loss through walls](wall-loss.md) |
| Why did the original Vision model time out? | [State and Vision comparison](vision-comparison.md) and [photo delivery logs](vision-delivery.md) |
| Did the new waiting rule still help after retraining? | [Four-way comparison](vision4-comparison.md) |
| Can we stop training earlier? | [Early model selection](early-selection.md) |
| Does lowering the learning rate help? | [Training schedules](schedules.md) and [three independent runs](lr-replication.md) |

## Read a log

| Field or label | Meaning |
| --- | --- |
| `capture` | Scout took a distinct photo at the target. |
| `received` | The base reassembled and verified the image. |
| `confirmed` or ACK | The final acknowledgement reached Scout. |
| `ack_at_panel` | Scout was within 10 cm of the panel at confirmation. |
| `choice_steps` | Number of decisions where a rover had at least two legal actions. |
| `train` and `eval` | Map sets for learning and validation respectively. |
| `test` and `ood` | Unseen layouts with familiar shapes and larger sites with unfamiliar shapes respectively. |
