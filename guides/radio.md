# From a camera frame to a delivery receipt

[Guide index](README.md) · [Run the demo](demo.md#portable-demo) · [Inspect a replay](#read-a-transfer-in-the-replay)

A useful relay position must serve **two links in both directions**. A good connection to Scout alone can leave a picture stranded. This guide follows the learned team's two-hop route. The direct baseline uses a separate, shorter route.

![Scout sends a photo around a wall through Relay. A receipt travels back along the same route.](photo-delivery.svg)

## Estimate the signal on one link

For each pair of endpoints the [channel model](../relay_on_me/radio.py) measures horizontal distance $d$ in metres and counts the wall footprints $w$ intersected by the segment. Each wall contributes its configured loss once. A thicker wall does not incur extra loss for the same crossing.

$$
\bar P(d,w) = P_1 - 10n\log_{10}(\max(d,1)) - wL
$$

| Symbol | Meaning | Default in the map editor |
| --- | --- | ---: |
| $P_1$ | Received power at one metre | −39 dBm |
| $n$ | Path loss exponent | 2.2 |
| $L$ | Loss per wall | 38 dB |
| $P_{50}$ | Midpoint of the reception curve | −72 dBm |
| $s$ | Width parameter of that curve | 2 dB |
| $\ell$ | Additional probability of losing a transmission | 0.02 |
| $\sigma$ | Standard deviation of shadowing | 2 dB |

The planner ranks positions using nominal power $\bar P$. During a mission, [Radio.sample](../relay_on_me/inspection02/mission.py) adds a separate, slowly varying offset to each link. At each 0.1 s tick, the offset retains some of its previous value. This gives shadowing a two-second correlation time.

$$
X_t=\rho X_{t-1}+\sqrt{1-\rho^2}\,\epsilon_t,
\quad \rho=e^{-0.1/2},\quad \epsilon_t\sim\mathcal N(0,\sigma^2)
$$

With $P_t=\bar P+X_t$, the probability of receiving one transmission is

$$
p_t=\frac{1-\ell}{1+\exp((P_{50}-P_t)/s)}.
$$

At the midpoint the default probability is **0.49**. The map uses this power as a coverage threshold. Packet delivery remains probabilistic on both sides of that threshold. These parameters describe a simulation. They have not been calibrated against physical radios.

## Choose a relay site

Consider a panel five metres from a candidate site. Without shadowing the signal is about −54.4 dBm with no wall, or −92.4 dBm with one 38 dB wall. Moving around a corner can therefore help even if it increases the distance.

The [map builder](../relay_on_me/inspection02/environments_v2.py) first computes Scout’s routes and reserves space around them. For each panel $j$, the [support planner](../relay_on_me/inspection02/state3.py) ranks reachable sites $x$ on the remaining grid $G$ by the weaker of their two links. Here $u_j$ is the panel position and $b$ is the base.

$$
x_j^*=\arg\max_{x\in G}\min\bigl(\bar P(x,u_j),\bar P(x,b)\bigr)
$$

A site with powers −55 and −81 dBm scores −81 dBm. A second site with −67 and −66 dBm scores −67 dBm and wins. The second site's weaker link clears the default midpoint by 5 dB. The policy still decides when to request support. The planner also checks whether [a shared corridor](state3.md#relay-and-handoff) could reach a useful site when the reserved grid leaves B or C uncovered.

## Simulate a transfer

Scout visits panels in order. A captured file enters a queue. Only the oldest unconfirmed file advances in a given tick. The [transfer state machine](../relay_on_me/radio.py) divides a file of $B$ bytes into $N=\lceil B/1150\rceil$ fragments. Each fragment must complete this sequence before the next one starts.

| Tick on a successful attempt | Transmission | Receiver action |
| ---: | --- | --- |
| 1 | Scout → Relay | Receive the fragment. |
| 2 | Relay → Base | Store a new sequence number once. On the final fragment, reassemble the file and verify its checksum. |
| 3 | Base → Relay | Receive the acknowledgement for that fragment. |
| 4 | Relay → Scout | Advance to the next fragment or mark the photo confirmed. |

A failed hop restarts that fragment from Scout after a delay. A failed attempt occupies five ticks including the delay, regardless of which hop failed. If the receipt was lost, the base may see the same fragment again. It ignores duplicates. A verified file can therefore exist at the base when Scout still reports a pending delivery.

## Decide whether to wait

Scout estimates the Scout–Relay probability $p_{SR}$ from the last fresh peer reception. Relay reports its own reading of the base beacon, which lets Scout estimate $p_{RB}$. Holding these readings fixed and sampling each transmission independently gives the probability of one complete attempt.

$$
q=(p_{SR}p_{RB})^2
$$

The expected number of failed attempts before one success is $1/q-1$. Each failure costs 0.5 s, and the final successful attempt costs 0.4 s. The [wait estimator](../relay_on_me/inspection02/wait_budget.py) uses the **full size** of each pending file. It cannot see the transfer's internal progress.

$$
\widehat T=N\left[0.4+0.5\left(\frac{1}{\max(q,10^{-9})}-1\right)\right]\ \text{seconds}
$$

For a single 11,500-byte photo, $N=10$. With both hop probabilities at 0.95, $q$ is about 0.815 and estimated service takes **5.14 s**. Lower just one hop to 0.60 and service rises to **14.39 s**. The weaker link changes which actions Scout can take.

At the first decision after photographing A or B, an optional wait requires fresh readings, exactly one pending file, an estimate of at most eight seconds and enough remaining time. For elapsed mission time $t$, estimated remaining drive $D$ and recovery reserve $R$, the available slack is

$$
S=180-t-1.15D-8-R.
$$

Scout needs $S\geq\max(0,\widehat T-a)$, where $a$ is the age of the latest photo. The eight-second window includes the shutter second. Choosing to wait commits Scout until confirmation or expiry. Panel C retains a bounded wait but skips the early-panel feasibility test. [Recovery planning](../relay_on_me/inspection02/wait_budget.py) reserves additional time to drive back into coverage if no reserved site covers C.

This forecast assumes stationary links. Motion, correlated shadowing and work already completed on the transfer can all change the observed delay.

## Read a transfer in the replay

Run the [portable demo](demo.md#portable-demo). Open one model's `summary.json` beside the replay and inspect `events.A`. The following example comes from a local run with the published State model. Image sizes and timings can vary across renderers.

| Field | Example | What it establishes |
| --- | ---: | --- |
| `capture` | 11.0 s | Scout took the picture. |
| `bytes` and `chunks` | 15,092 and 14 | The file requires 14 round trips. |
| `attempts` and `drops` | 14 and 0 | All attempts succeeded on the first try. |
| `received` | 16.4 s | The base verified the file. |
| `confirmed` | 16.6 s | The last receipt reached Scout. |

The observed latency is $16.6-11.0=5.6$ seconds, exactly $14\times0.4$ seconds. The final two ticks account for the difference between reception and confirmation.

When a run times out, check the first missing event in panel order. Missing `capture` points to movement or inspection. Missing `received` points to an incomplete or queued transfer. Missing `confirmed` after `received` means the final receipt has not returned. In `trace.jsonl`, `progress` gives the number of fragments at the base, the number acknowledged at Scout and the total. Compare those counts with the link readings before attributing a delay to a wall.

[Compare wall losses](wall-loss.md) · [Review delivery failures](vision-delivery.md) · [Evaluate on unseen maps](final-evaluation.md)
