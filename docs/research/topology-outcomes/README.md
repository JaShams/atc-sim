# Experiment C · Controller outcomes on matched conflict graphs

**The heuristic's safety results varied by topology in the published roster order. Reversing the roster erased its chain–hub difference while preserving the measured workload.** The reference and no-op policies showed no difference on the main endpoints. A random policy's apparent hub penalty depended on seed. These eight fixtures do not establish a stable difficulty ranking.

[Primary episodes](data/primary.csv) · [Within-block differences](data/contrasts.csv) · [Heuristic trace notes](data/heuristic_traces.csv) · [Sensitivity episodes](data/sensitivity.csv) · [Paired seed results](data/seed_contrasts.csv) · [Analysis code](../../../atc-benchmark/experiments/topology_outcomes.py)

## Design

Use [Experiment B](../conflict-topology/README.md) unchanged. Ten airborne departures require ten handoffs. Every 300 s no-command profile has three simultaneous conflicts from 100 to 200 s and 300 pair-seconds. Compare **hub minus chain** within each block as designated in B. Both graphs connect four aircraft in one tree with six isolates. Maximum degree changes from two to three. Chain minus disjoint pairs is a broader contrast that also changes the number of participating aircraft. The fork plus pair supplies a fourth comparison point.

Run each distinct local batch policy once per fixture on clean revision `12595937cf14a2e62deab78aba5d4e350dba5e95` under Python 3.12.3. `heuristic` aliases `heuristic-v1`. Exclude human input and inference. Use the periodic Phase 0 interface with decisions every five simulated seconds starting at zero, delay seed zero, and B's 180-tick (900 s) feasibility budget. The random policy resets to seed zero each episode.

All 32 traces replayed exactly, including terminal state and score object. The analysis checks manifest settings, revision consistency, scenario hashes, B's simulator fingerprint and labeled workload graphs. Only [evaluation v1](../METRICS.md) supplies outcome measures. The primary CSV includes graph summaries from B beside separately measured outcomes. Pair-seconds sum the duration over violating pairs. Violation seconds count each affected interval once. Counts include all sampled incidents over the full episode. Timeouts mean the budget expired before all aircraft reached terminal statuses. Handed-off aircraft continue flying until exit. Elapsed time is episode duration, not time to the last handoff.

## Primary results

Totals across eight episodes per policy. Each policy had 80 eligible objectives. Every submitted command executed, with zero invalid commands, malformed responses or controller exceptions.

| Controller | Handoffs | Failed | Outstanding | Timeouts | Incidents | Pair-s | Violation s | Issued | Explicit no-ops |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| No-op | 0 | 80 | 0 | 0 | 24 | 2,400 | 800 | 0 | 0 |
| Random, seed 0 | 0 | 0 | 80 | 8 | 66 | 4,120 | 2,680 | 1,440 | 0 |
| Heuristic v1 | 79 | 0 | 1 | 7 | 10 | 1,000 | 600 | 1,550 | 1,087 |
| Reference v1 | 80 | 0 | 0 | 0 | 24 | 2,400 | 800 | 80 | 0 |

### Safety by topology

Each cell gives **incidents / pair-seconds per episode**. Both vertical-flight blocks independently yielded the same displayed values for every cell. They share geometry and should not be counted as independent replications.

| Controller | Disjoint pairs | Fork + pair | Chain | Hub |
| --- | ---: | ---: | ---: | ---: |
| No-op | 3 / 300 | 3 / 300 | 3 / 300 | 3 / 300 |
| Random, seed 0 | 8 / 470 | 8 / 540 | 7 / 325 | 10 / 725 |
| Heuristic v1 | 0 / 0 | 1 / 100 | 3 / 300 | 1 / 100 |
| Reference v1 | 3 / 300 | 3 / 300 | 3 / 300 | 3 / 300 |

**No-op** lets all aircraft exit without handoff, reproducing B's three encounters. **Reference** issues exactly ten handoffs and no other commands per case. Its [departure rules](../../../atc-benchmark/src/atc_benchmark/agents/reference_agent.py) leave this traffic on course until handoff eligibility, after the entire encounter. Both policies terminate at 885 s in each fixture. Their identical safety totals coexist with opposite mission results.

**Heuristic.** Relative to chain, hub has two fewer incidents, 200 fewer pair-seconds and 39 fewer repeated instructions per block. Both still spend 100 s with at least one violation. Disjoint pairs are the only primary heuristic treatment with no incidents. The chain's 78 repeats include two streams of 39 identical retries. Issued command counts below include explicit no-ops. Each block column shows D01–D03's vertical assignment.

| Treatment | Handoffs climb / level | Timeout climb / level | Issued climb / level | Repeats climb / level |
| --- | --- | --- | --- | --- |
| Pairs | 10 / 10 | yes / yes | 185 / 185 | 0 / 0 |
| Fork + pair | 10 / 10 | yes / yes | 187 / 186 | 39 / 39 |
| Chain | 9 / 10 | yes / no | 224 / 219 | 78 / 78 |
| Hub | 10 / 10 | yes / yes | 182 / 182 | 39 / 39 |

Six of seven heuristic timeouts occur after all handoffs. Only the fixed-climb chain leaves an objective outstanding. At 200 s D01 turns west following another predicted alert. It ends about 21.5 NM from the origin, inside the 23 NM handoff gate. In the fixed-level chain all handoffs finish by 440 s. There is little evidence here for a general completion effect.

## Why roster order matters

The [heuristic](../../../atc-benchmark/src/atc_benchmark/agents/heuristic_agent.py) selects the first airborne departure in a conflict and vectors it away from the other aircraft. Decision ordering and the one-command-per-aircraft rule matter when alerts overlap. In the original chain at zero, D01–D04 and D01–D07 compete for D01. The first wins. D01 and D03 both receive 090°, their existing eastbound heading, every five seconds through 195 s. All three pairs lose separation. In the hub the heuristic initially commands D01 west, D02 east and D03 north. Only D02–D08 remains in violation.

**Post hoc order check.** Reverse only the loaded aircraft dictionary in memory before each heuristic episode. Re-running the 300 s no-command rollout verified identical complete graph histories and rollout metrics for every case. Original files, callsigns and geometry are unchanged. In the reversed chain the first two orders send D04 and D07 west. In the hub a single initial order sends D08 south.

| Heuristic incidents per block | Pairs | Fork + pair | Chain | Hub |
| --- | ---: | ---: | ---: | ---: |
| Original order | 0 | 1 | 3 | 1 |
| Reversed order | 1 | 1 | 0 | 0 |

Reversal produces ten handoffs and a timeout in each case. The chain-minus-pairs contrast changes from +3 to −1 incidents. This is evidence that the policy's response depends on ordering. Reversal changes both pair orientation and alert processing order, so it cannot separate their effects.

## Random policy sensitivity

The random controller chooses speed or heading only. It cannot complete a handoff. Seed zero gives a hub-minus-chain difference of **+400 pair-seconds**. In an exploratory follow-up we paired seeds 0–9 across all shapes, retaining seed zero from the primary run. Each vertical block gave the same ten paired differences.

| Seed | 0 | 1 | 2 | 3 | 4 | 5 | 6 | 7 | 8 | 9 |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Hub minus chain, pair-s | +400 | −130 | 0 | −140 | −105 | +340 | −40 | +145 | −20 | −155 |

Hub exposure is greater in three seeds, lower in six and tied in one. Mean difference is +29.5 pair-seconds and median −30. Seed variation is conditional on these layouts. Additional runs do not supply additional scenarios. The 72 new random runs and eight order checks used fresh steppers, the same runtime and v1 evaluator in memory. They are separate from the replayed primary batch. `source_hash` refers to the original fixture before any roster reversal.

## What to test next

The original contrasts are descriptive. No significance tests, composite score or pooled controller estimates are warranted. The geometry and identities involved change with graph structure. Two blocks swap vertical roles on the same layout. The fixed schedule and handoff-only tasks also restrict generalization. B's safe feasibility demonstrations show that the observed losses are avoidable under simulator rules.

Next, counterbalance roster order and callsign assignment separately within each graph, keeping the same physical aircraft. Cross these with independent horizontal layouts and compare chain and hub within matched blocks. Track both incidence and pair duration alongside mission completion. Do this before treating a topology gap as evidence about controller capacity.

## Reproduce

From a clean checkout with Python 3.10+ and the development environment installed, use new paths. The batch runner can overwrite files, so create the batch directory exclusively before launching it.

```
set -e
mkdir -p outputs
mkdir outputs/C
python -m atc_benchmark.runner.batch_evaluate --scenarios-dir atc-benchmark/experiments/conflict_topology --agents noop,random,heuristic-v1,reference --interval-ticks 1 --max-ticks 180 --output-dir outputs/C
python atc-benchmark/experiments/topology_outcomes.py outputs/C outputs/verified
python scripts/check.py
```

The second Python command replays all primary traces, computes contrasts, extracts trace diagnostics and runs both sensitivity checks. The report archives compact CSVs. Keep the local batch directory for full traces. Re-running on a later clean report commit changes the revision column in `primary.csv`. All controller, simulator, evaluation and fixture sources are unchanged in Experiment C.
