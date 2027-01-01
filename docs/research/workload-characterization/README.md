# Experiment A · Workload characterization

**The suite varies operational constraints much more than conflict topology.** Across all 16 official fixtures, at most one pair per scenario loses separation without commands, even at 600 seconds. The sole four-aircraft case has no such pair. Two aircraft can start in conflict on an indefinitely occupied runway. Count alone cannot distinguish these demands.

[Inventory of all scenarios, sensitivity and rank tables](analysis/tables.md) · [Metric definitions and reproduction](METHODS.md) · [JSON](data/profiles.json) · [CSV](data/profiles.csv) · [Schema](workload_v1.schema.json)

## What varies at fixed volume?

| Aircraft | Fixtures | With an edge by 300 s | With scheduled changes |
| ---: | ---: | ---: | ---: |
| 1 | 3 | 0 | 0 |
| 2 | 5 | 2 | 2 |
| 3 | 7 | 3 | 4 |
| 4 | 1 | 0 | 1 |

All 38 aircraft start active and require service. Of the 13 graphs with at least two nodes, eight have density 0, three have density 1/3 and two have density 1. The last two each contain only two aircraft. Density is undefined for singletons. Count and edge count have Spearman ρ = 0.171. Edge count and largest component size have identical ranks. There are no chains, hubs, disjoint simultaneous pairs or repeat episodes.

**Matched volume and role mix.** `crossing_conflict_001` and `departure_between_arrivals_001` each have two arrivals and one queued departure. The former has a 75-second crossing conflict, the latter no edge. The simultaneous emergency case has the same mix but starts in conflict and stays there through 300 seconds. Geometry, emergency and approach direction still vary. These comparisons isolate neither geometry nor its effect on performance.

**Resource pressure.** Every case has a single configured runway. The holding stack needs three landings with no projected conflict. Departure insertion needs two landings and a takeoff. Low fuel has the longest queue (two) and four fresh operations per initially free slot. These are candidates for sequencing tests. Actual contention depends on when aircraft request service. Two scenarios start occupied. Emergency during occupancy has a release at 25 s and a roll already underway. Go-around has no scheduled release and blocks full service under current rules. Neither has a defined demand/free-slot ratio.

**Environment.** Five emergency events and two wind changes occur in seven different scenarios at 0–15 s. No aircraft starts flagged before event processing. Each affected case has one event in five observed minutes (0.2/min). Both wind fixtures combine one arrival, one queued departure, a wind reversal, no runway reassignment and no projected pair. They test much the same measured structure despite different approach states and event times. Emergency priority and engine failure also match on volume, queue and zero edges, but the latter constrains performance. Only one fixture contains a restricted zone. Two have waypoint procedures. None enables pilot delay or tests multiple disruptions.

## When does separation pressure appear?

![Five sampled conflict histories](analysis/exposure.svg)

Two pairs are already in violation. Of three new pairs, one first appears within 30 s, one cumulatively by 60 s, two by 120 s and three by 300 s. Their onsets are 15, 105 and 180 s. The median of all five pair-first times is 15 s. This is a sampled time to violation. It provides no estimate of the last safe decision time.

| Lookahead (s) | Scenarios with an edge | Pair-seconds | Episodes open at endpoint |
| ---: | ---: | ---: | ---: |
| 60 | 3 | 165 | 3 |
| 120 | 4 | 305 | 3 |
| 300 | 5 | 685 | 2 |
| 600 | 5 | 1,285 | 2 |

No whole rollout ended early. The two long episodes add all 600 extra pair-seconds between 300 and 600. The plateau in edge count does not establish horizon invariance beyond 600. In low fuel, ARR_LOW fails at 95 s, ending its exposure. TRAF1 exits at 440 s in emergency during occupancy. Remaining aircraft continue. No commands leave departures on the ground and can let arrivals fly past the airport. A controller that starts takeoffs, sequences finals or rescues endangered aircraft changes which pairs can interact.

## Which features track controller failures?

These are separate [evaluation v1](../METRICS.md) outcomes from the verified periodic Phase 0 batch. Each row covers 16 scenarios and 38 objectives with five-second calls, up to 1,500 simulated seconds. The random policy uses seed 0. All rows use revision `0bccda8d9c452ba48e0c3917df19d4829b223132`. See [outcomes](analysis/outcomes.csv), [joined records](analysis/joined_300s.csv) and [all coefficients with sample sizes](analysis/correlations.csv).

| Controller | Done | Failed | Outstanding | Timeouts | Incidents | Pair-s | Emergency landings / 5 | Invalid / issued |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Heuristic v1 | 13 | 4 | 21 | 14 | 8 | 1,065 | 1 | 63 / 4,398 |
| No-op | 0 | 2 | 36 | 16 | 6 | 3,350 | 0 | 0 / 0 |
| Random | 0 | 1 | 37 | 16 | 10 | 625 | 0 | 71 / 4,800 |
| Reference v1 | 34 | 0 | 4 | 4 | 2 | 30 | 5 | 0 / 127 |

![Completion by controller, count, edges and queue](analysis/completion.svg)

- **Completion.** Count correlates weakly with heuristic completion (ρ = 0.090) and positively with reference completion (0.488). Reference completes every three- and four-aircraft case. Its four timeouts involve the restricted zone, indefinite occupancy and both wind shifts. These constraints concentrate among smaller cases. The apparent zone association (−0.555) depends on one observation. No-op and random completion are constant, so no coefficient exists.
- **Separation.** Edge count tracks heuristic incidents (0.514) more closely than its completion (−0.060). Even so, the heuristic has three incidents in the edge-free low-fuel case and none in crossing. The reference's only two incidents are inherited, giving a mechanical correlation of 1 with initial pairs. The no-op comparison shares the trajectory definition with our exposure measure. Neither is independent validation.
- **Queue and control.** Queue length tracks heuristic failed objectives (0.494) and invalid commands (0.520). The [audit](../SCENARIO_AUDIT.md) identifies arrival protection as the rejection mechanism. Volume tracks issued commands for reference (0.838) and heuristic (0.697). Issued counts include explicit no-ops and depend on episode duration. They cannot establish computational cost.
- **Similar counts, different outcomes.** In crossing versus departure insertion the heuristic completes 1/3 versus 2/3, while reference completes both. In the two wind cases the heuristic completes 1/2 versus 0/2 despite identical coarse graph and demand features. Initial geometry and what a policy can do about it matter beyond these summaries.

## Can the suite establish scalability?

No. It supports regression and failure diagnosis. Sixteen designed cases, sparse hazards, correlated features and a maximum of four aircraft do not identify a capacity curve. Only three first-future times exist. Estimating deadline effects from them would be especially fragile. The analysis screens many associations, with no causal, inferential, generalization or comparative AI capability claims. Objective completion does not certify safety or procedural compliance.

### Recommended controlled families

1. **Separate volume from interaction.** At each feasible N, hold role mix, runway schedule, horizon and rules fixed. Compare separated streams with disjoint pairs, chains and hubs. Match edge count across topologies where possible. Retain both simultaneous and time-staggered variants. Verify projections and feasible safe completions first.
2. **Vary urgency at fixed graph.** Shift first onsets through predefined windows while holding nominal speed, separation thresholds and event load fixed. Treat inherited violations as a separate stratum. Cross cadence only in a subsequent experiment.
3. **Isolate runway demand.** Match airborne geometry while varying queue size and finite initial release times, then stagger ready times. Exclude unreleasable fixtures from capacity estimation. Compare feasible schedules against the same deadline.
4. **Pair disruptions with controls.** Use matched event-free, early and late emergency or wind variants. Test response delays separately. Replicate across held-out geometries and seeds with fixed observation and compute budgets.

Future work must define feasible action space, minimum required interventions, decision dependency depth, latest feasible intervention deadlines and replanning cost. Establishing true operational independence and workload parallelizability also requires shared-resource and coordination models. None follows from disconnected conflict graphs.
