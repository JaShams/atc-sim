# Experiment D · Does the hub still outperform the chain?

**No consistent ordering survived counterbalancing.** In [Experiment C](../topology-outcomes/README.md) the heuristic incurred 200 fewer separation pair-seconds on the hub than on the chain in each vertical block. Averaging over matched rosters, callsigns and orientations reversed that difference. The hub incurred **46 more** pair-seconds in the fixed-climb block and **40 more** in fixed-level. Changing two horizontal positions reduced the differences to **6.75** and **10.25**. The result depends on which layouts and orders the benchmark uses.

[Protocol and reproduction](METHODS.md) · [Controller means](data/tables/means.csv) · [Paired differences](data/tables/contrasts.csv) · [Factor checks](data/tables/sensitivity.csv) · [Original layout episodes](data/episodes.csv) · [Secondary layout episodes](data/folded.csv)

## Holding workload constant

Every variant keeps [Experiment B's](../conflict-topology/README.md) ten airborne departures, horizontal flight direction, speed, vertical profile mix, airport and handoff rules. We verified the exact three no-command conflict pairs in physical coordinates, their common onset at 100 s, clearance at 200 s and the full 300 s workload profile. No variant acquired an extra conflict or lost an intended one. Both chain and hub involve four aircraft and leave six isolated. The identities of the four participants differ. The chain's largest degree is two, the hub's three.

Each comparison pairs scenarios within one controller, block, layout, orientation, roster order and callsign assignment. The common panel crosses ten balanced orders, two opposite name assignments and four orientations. An expanded heuristic panel crosses all ten name assignments. A secondary check moves two outer slots before rotating the layout. Results cover 5,760 episodes, including exact metric reproduction of all 32 original C runs and its eight reversed-roster checks. These are controlled variants of eight source fixtures.

## What changed the heuristic's result?

Positive numbers below mean greater separation exposure on the hub. One pair in violation for one simulated second contributes one pair-second. Fixed-climb and fixed-level describe whether the first three physical slots climb or stay level. The vertical roles reverse across blocks.

| Conditions | Fixed-climb | Fixed-level |
| --- | ---: | ---: |
| Original roster, labels and positions (C) | −200 | −200 |
| Balanced orders and names, original orientation | −11 | −10 |
| Rotated 90° | +41.5 | +40 |
| Rotated 180° | +87 | +79 |
| Rotated 270° | +66.5 | +51 |
| **Equal weight across all four orientations** | **+46** | **+40** |
| **Second layout, same four rotations** | **+6.75** | **+10.25** |

![Matched hub-minus-chain pair-seconds by orientation and roster](data/tables/hub-chain.svg)

**Roster order and geometry interact.** At 180° in fixed-level, original order produces a +100 pair-second difference and reversed order produces −300. On the rotated chain with the original roster, the heuristic first commands D01 and D03 west. Reversing the roster in the same rotated chain selects D04 and D07 instead. Both receive 090°, their existing heading, so these orders do not turn either aircraft. The [heuristic](../../../atc-benchmark/src/atc_benchmark/agents/heuristic_agent.py) chooses the first airborne departure in each alert and issues at most one command per selected aircraft. That makes the available response depend on which endpoint is presented first and where its neighbor lies.

**Callsign reassignment alone showed no effect.** In the common panel, changing only the displayed callsigns from ascending to descending changed none of the 14 integer outcomes for any policy. In the expanded heuristic panel, all ten assignments agreed on every recorded outcome in all 320 matched sets. Varying roster order or orientation changed pair-seconds in every matched set for those factors. The controller sorts alerts partly by name, but sorting independent submissions need not change their effect. These comparisons concern recorded outcomes, not byte-identical actions.

**The average hides reversals.** In the common panel the hub had higher exposure in 20 of 40 distinct order–orientation combinations in fixed-climb, equal exposure in 14 and lower exposure in six. In fixed-level the corresponding counts were 18, 15 and seven. We count each combination once here because both labelings agree. The median paired differences were +5 and 0. Roster-by-orientation interactions account for about 85% and 89% of the [finite-grid variance](data/tables/heterogeneity.csv) in those differences after removing the marginal terms. This describes variation in the contrast, not the share of controller performance explained by topology.

**A different layout narrows the gap.** Folding slots D04 and D05 inward raised chain exposure from 54.75 to 92.5 pair-seconds in fixed-climb and from 54 to 83.75 in fixed-level. Hub exposure changed from 100.75 to 99.25 and from 94 to 94. Both median differences were zero in the second layout. Even the choice of safety endpoint matters. The hub accumulated more pair-seconds on average in that layout but spent fewer elapsed seconds with any violation, by 5.125 and 3.75 s respectively.

## Controller comparison

Mean separation pair-seconds per episode in the common panel, 80 runs per controller, shape and block. Rows showing both blocks have identical means in each. Compare across columns within rows.

| Policy | Vertical block | Three pairs | Fork + pair | Chain | Hub |
| --- | --- | ---: | ---: | ---: | ---: |
| No-op | Both | 300 | 300 | 300 | 300 |
| Reference v1 | Both | 300 | 300 | 300 | 300 |
| Random, seed 0 | Both | 420.75 | 385 | 475.125 | 475.625 |
| Heuristic v1 | Fixed-climb | 70.25 | 70.625 | 54.75 | 100.75 |
| Heuristic v1 | Fixed-level | 70.5 | 68.875 | 54 | 94 |

- **Heuristic v1.** Hub minus chain averaged +1.2 and +0.5 incidents per episode in the two blocks. Mean handoffs differed by only +0.05 and 0 out of ten. In fixed-climb all runs timed out, even though many completed all handoffs. In fixed-level every objective was completed, while 77.5% of chains and 85% of hubs timed out. The engine tracks handed-off departures until exit. The heuristic issued 5.275 and 5.55 more commands on average on the hub, including explicit no-ops.
- **Reference and no-op.** Each retained all three encounters. The reference completed all ten handoffs, while no-op failed all ten on exit. Neither showed a topology difference on these measures.
- **Random.** The seed-zero hub-minus-chain average was +0.5 pair-seconds in each block, with individual differences from −485 to +400. It never hands off traffic. Reordering the roster reassigns the same random choices to different aircraft. [C's seed sensitivity](../topology-outcomes/data/seed_contrasts.csv) also cautions against extrapolating a single random stream.

## Interpretation and next experiment

The balanced contrast estimates performance over this specified set of positions and presentations. It does not identify a universal cost of concentrating edges. The workload profiles match before intervention. Commands then alter future conflicts, handoff eligibility and exposure time. Neither a single representative ordering nor a single topology statistic captures this response.

The layouts reuse the same flight model, simultaneous encounters, departure-only objectives and controller cadence. The second layout is a sensitivity check, not a random sample of geometries. No independent-sample significance tests or pooled controller rankings are justified. For the next experiment, hold these within-layout comparisons fixed and replicate across independently constructed geometries. Include a held-out set with different relative headings. Retain order balancing and separate mission, incident, pair-duration and elapsed-duration measurements.
