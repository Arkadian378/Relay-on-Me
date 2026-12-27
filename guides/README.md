# Experiment guide

Start with the [installation and first run](../README.md#set-up-the-experiment). Each guide below describes a distinct experiment or tool. Model selection used the development split. The final test and out-of-distribution (OOD) results come from a separate frozen comparison.

## Run an inspection

| Task | Guide |
| --- | --- |
| Build a floor plan, edit radio settings, publish twins | [Environments](environments.md) |
| Run a three-panel baseline, adjust the camera or drive manually | [Inspection 02](inspection02.md) |
| Download trained weights and try the portable or recorded-start simulation | [Offline demo](demo.md) |
| Launch and stop a paid simulation, verify the images and replay a log | [Cyberwave missions](cloud-mission.md) |
| Check motion and SDK feedback independently | [Playground](playground.md) |
| Revisit the one-panel prototype | [Inspection 01](inspection01.md) |

## Train and evaluate

- [Training](training.md) covers the observation contract, rewards, CPU runs, resuming, validation and paired evaluation. [Windows CUDA](cuda.md) covers the GPU setup and timing.
- [State v3](state3.md) explains the wait budget, the Relay support action and how the robots negotiate a shared corridor.
- [Vision v3](vision3.md) describes the camera and odometry inputs. [Vision v4](vision4.md) explains which Scout waits were removed and how to train with the revised action mask.

## Read the evidence

| Question | Experiment |
| --- | --- |
| What happens on unseen maps? | [Final test and OOD evaluation](final-evaluation.md) |
| What changes if Relay stays parked or loses the option to provide support? | [Fixed-weight interventions](cooperation.md) |
| What if we retrain without crossing or support? | [Stability and ablations](stability.md) |
| Does higher attenuation change the outcome? | [Paired wall losses](wall-loss.md) |
| Why did the earlier vision policy time out? | [State and Vision comparison](vision-comparison.md) and [delivery traces](vision-delivery.md) |
| Did the Scout fix survive retraining? | [Four-way development comparison](vision4-comparison.md) |
| Can we stop training earlier? | [Checkpoint selection](early-selection.md) |
| How sensitive are results to the optimizer schedule? | [Schedules](schedules.md) and [three-seed replication](lr-replication.md) |
