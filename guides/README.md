# Experiment guide

Start with the [local demo](../README.md#set-up-the-experiment) to compare State and Vision on the same inspection. To see the results first, jump to [unseen maps](../README.md#unseen-maps) or [the moving and parked Relay comparison](../README.md#does-relay-need-to-move).

## Run an inspection

| What you want to do | Guide |
| --- | --- |
| Download the models, run the portable demo or replay a recorded start | [Offline demo](demo.md) |
| Edit a floor plan, change radio settings or publish a layout | [Map editor](environments.md) |
| Compare five strategies, adjust the camera or drive manually | [Three-panel inspection](inspection02.md) |
| Launch and stop a paid simulation, verify photos or replay a mission | [Cyberwave missions](cloud-mission.md) |
| Check whether a rover moves and reports its position | [Playground](playground.md) |
| Trace the project back to its first inspection | [Single-panel prototype](inspection01.md) |

## Train and evaluate

- [Training](training.md) covers what the rovers observe, how they earn rewards and how to resume and compare runs. See [graphics acceleration on Windows](cuda.md) for setup and timing.
- [State](state3.md) explains how long Scout can wait, how Relay picks a support position and how the rovers share a corridor.
- [Vision inputs](vision3.md) describes how each rover uses its camera and estimates movement. [Vision training](vision4.md) explains when Scout can wait and how to train with that rule.

## Read the evidence

We used development maps to choose the models. We then tested the selected models on new layouts and unfamiliar floor plan shapes.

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
