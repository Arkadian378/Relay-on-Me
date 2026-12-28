# How to compare the experiments

[Guide index](README.md) · [Unseen maps](#unseen-maps) · [Cyberwave](#cyberwave-demonstrations) · [Relay movement](#does-relay-need-to-move)

The project uses the same three-photo deadline in several experiments. Each experiment changes a different part of the system, so its denominator matters.

| Question | Hold fixed | Compare |
| --- | --- | --- |
| Can a trained team handle a new building? | Map and radio assignments, training budgets | State and Vision on previously unseen layouts |
| Does movement help? | Trained weights, starts, map and radio settings | Allow movement or park Relay with its radio on |
| Can the team adapt if we remove a behavior? | Training budget and initialization set | Train new models with and without that option |
| Can the controller drive simulated Beast rovers? | One State model and the transfer protocol | Inspect cloud camera files, recorded positions and receipts |

For a matched pair, a **gain** means only the candidate finished. A **loss** means only the comparison model finished. Report both counts. When comparing time, use missions that both completed. For photo latency, use the same panels confirmed by both. Otherwise a method that times out on the longest cases can appear faster.

## Unseen maps

We ran **1,200 local missions on 40 unseen maps**. State and Vision each had 15 attempts per map, combining five independent training runs with three sets of radio conditions. We [fixed the models and test plan](../relay_on_me/learning/final_protocol.json) before the first mission.

| Floor plans | State | Vision | Both finished | Both timed out |
| --- | ---: | ---: | ---: | ---: |
| 30 layouts with familiar shapes | 407/450 (90.4%) | 411/450 (91.3%) | 397 | 29 |
| 10 larger layouts with new shapes | 110/150 (73.3%) | 109/150 (72.7%) | 98 | 29 |

![Mission completion by floor plan. Both models finished every rectangle and square, but only 38 of 75 linked-room missions.](mission-success.svg)

**Linked rooms were the hardest.** Both models finished only 38 of 75 missions there. On one warehouse layout, neither model finished any of its 15 attempts. Vision finished four more missions on familiar shapes. State finished one more on the new shapes.

**Most failures happened after the last photo.** In 156 of 163 timeouts, Scout had taken all three photos but the base was still missing data. Five missions missed a photo and two ran out of time waiting for the last receipt. The simulator recorded zero collisions. See the [breakdown by layout and failure stage](final-evaluation.md).

## Cyberwave demonstrations

The same State model ran all three demonstrations with 38 dB of simulated signal loss per wall. Times follow the mission clock. The last column counts confirmations that reached Scout before it left the panel. These demonstrations are separate from the local tests.

| Layout | Finish | Confirmed images | Confirmed at the panel |
| --- | ---: | ---: | ---: |
| Labyrinth | 86.0 s | 3/3 | 2 |
| Industrial L | 82.6 s | 3/3 | 3 |
| Warehouse U | 130.4 s | 3/3 | 1 |

[Cloud run details](cloud-mission.md#three-custom-maps-on-27-december-2026) include wall time, camera placement and shutdown checks.

In the warehouse replay, Scout captured photo B at 55.0 s and photo C at 92.0 s. The base reassembled B at 125.8 s. Scout received the final receipt for B at 126.0 s, **71 seconds after capture**. The first transfer delayed the second because the [photo queue](radio.md#simulate-a-transfer) serves one file at a time. The last receipt for C arrived at 130.4 s.

## Does Relay need to move?

**Moving Relay helped on two of the 20 development maps.** The team completed 27 missions that failed with Relay parked, but lost two on a third map. Results matched on the other 17 maps. Overall, movement added **25 completions in 300 trials**.

We replayed the same starting conditions and radio settings with the same trained State models. We changed only what Relay could do. Each row covers 20 layouts, three radio settings per layout and five training runs.

| Relay behavior | Missions finished | Photos confirmed | Confirmed at panel |
| --- | ---: | ---: | ---: |
| Move and choose where to help | **295/300** | **895/900** | **659** |
| Stay parked with its radio on | 270/300 | 855/900 | 545 |
| Move, use support only when required | 268/300 | 850/900 | 560 |

The [same study](cooperation.md) also tested six hand-written strategies once each on the 60 map and radio combinations. A strategy that coordinates corridor crossings and reserves time to return finished **all 60**. It remains a strong alternative on these maps.

### What happens if we retrain without corridor coordination or support positions?

We trained each variant from scratch three times. One kept the option to choose a support position but removed the coordinated crossing. Another removed both. Each cell below counts completed missions out of 180. The two rightmost columns come from a separate experiment that varied signal loss through walls.

| State model | Selected during training | End of training | 12 dB per wall | 38 dB per wall |
| --- | ---: | ---: | ---: | ---: |
| Full model | **174** | 156 | **176** | **168** |
| No coordinated crossing | 167 | 160 | 168 | 150 |
| No support positions | 164 | 160 | 163 | 153 |

The full model led when we selected models using validation results. At the end of training, both simpler models finished four more missions than the full model. See [training stability](stability.md) and [signal loss through walls](wall-loss.md).


### Why does Vision limit when Scout can wait?

The original Vision model sometimes told Scout to wait even when it could move and had no pending photos. [Preventing those waits](vision4.md) raised completions from **220/300 to 284/300** without retraining. We then trained Vision again with the new rule.

On [300 fresh development cases](vision4-comparison.md), the original Vision model finished 219 missions. It finished 285 with the rule applied during operation and 294 after retraining. State finished 292 and received more receipts at the panels than retrained Vision (641 versus 592).



## Choose the next check

- If most failures occur after the last shutter, [read the transfer events](radio.md#read-a-transfer-in-the-replay) before changing navigation.
- To separate wall loss from map geometry, [compare each layout at both loss settings](wall-loss.md).
- To check whether a particular training run drives an apparent improvement, [repeat the comparison across initializations](lr-replication.md).
- Use development layouts for these checks. The [final comparison](final-evaluation.md#protocol-fixed-before-execution) records results after model selection.
