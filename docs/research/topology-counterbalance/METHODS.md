# Experiment D · Protocol and reproduction

## Question and comparisons

In [Experiment C](../topology-outcomes/README.md), reversing the roster removed the heuristic's original chain–hub safety gap. Here we estimate an equal-weight, within-condition difference across controlled permutations. We keep [B's fixtures](../conflict-topology/README.md), [A's exposure definition](../workload-characterization/METHODS.md) and C's controller protocol. The simulator, controllers and evaluation are unchanged from `b05b6303d537d7506dc62c3713753d088fe3a1ce`.

The primary comparison is **hub minus chain** in separation pair-seconds. Both have a four-aircraft interacting component, six isolates and three edges. Maximum degree changes from two to three. The broader chain-minus-pairs comparison changes the number of aircraft involved. Fork plus pair remains a separate treatment. Compare the four shapes within the same controller, vertical block, angle, roster order, callsign assignment and layout. Report the two blocks separately. They exchange which side climbs on the same geometry.

## Counterbalancing

A slot means the aircraft's original D01–D10 identity in the source fixture, regardless of its displayed callsign. The [runner](../../../atc-benchmark/experiments/counterbalance.py) loads a fresh fixture and transforms it in memory.

1. **Roster order.** Use a ten-row Williams design. Start from (0, 1, 9, 2, 8, 3, 7, 4, 6, 5), add the row number modulo ten and map each symbol to its one-based position in the starting sequence. Row 0 is original order and 5 is its reverse. Each slot appears once in each position. Each ordered pair occurs once as immediate neighbors and each slot precedes each other slot five times.
2. **Callsign assignment.** A second, independently selected row specifies the physical slots in ascending callsign order. Give its first slot D01, second D02 and so on, while preserving the selected roster order. Update both aircraft records and dictionary keys. Across the full 10 × 10 crossing every physical slot takes every combination of roster position and name once. These B fixtures have no queued traffic, named occupants, events or other references needing remapping.
3. **Orientation.** Rotate initial positions counterclockwise by 0°, 90°, 180° or 270° about (6, 0) NM. One quarter turn maps (x, y) to (6 − y, x − 6). Keep the airport, 090° flight direction and 180 kt speed fixed so relative bearings change with respect to flight. Within an angle all shapes use the same horizontal positions. Each edge sees all four orientations across the grid.
4. **Secondary layout.** Before rotation place D04 and D05 directly south of D01 and D02 respectively, at the same 2.5 NM offset. This folds the two lateral arms inward, changing the background neighbors and approach directions without changing the intended conflict graph. This is a separate sensitivity check. It does not supply independent traffic draws.

| Analysis panel | Layout | Controllers | Orders × names × rotations | Episodes per shape, block and controller |
| --- | --- | --- | --- | ---: |
| Common | Original | No-op, random, heuristic v1, reference v1 | 10 × 2 × 4 | 80 |
| Expanded | Original | Heuristic v1 | 10 × 10 × 4 | 400 |
| Folded | Secondary | Heuristic v1 | 10 × 2 × 4 | 80 |

The two-name panels use rows 0 and 5 to reverse every pair's lexicographic priority. The expanded panel covers every label rank because the heuristic explicitly sorts alerts by callsign. It **includes** the 640 common heuristic episodes. The primary file has 2,560 common runs plus 2,560 additional heuristic runs. The folded file adds 640 runs. The 5,760 episodes represent 3,840 transformed inputs from eight source fixtures.

## Checks and evaluation

- Load the eight 300 s profiles, verifying the source hashes, simulator fingerprint and Experiment B graph targets. Before evaluating any variant, replay a no-command projection with `workload.rollout` and compare all intrinsic and rollout fields to its original B profile. Map pairs back to physical slots, sort and require exact graph and episode equality. This checks three simultaneous 100–200 s episodes with 300 pair-seconds, zero inherited conflicts and no truncation.
- Each treatment has ten airborne departures requiring handoff. The separation encounter ends before any nominal handoff eligibility. The largest possible radius at 200 s is at most √(21² + 5²) NM, below the 23 NM gate. Under B's safe altitude intervention, all positions reach the gate by 450 s, remain inside the 45 NM exit boundary then, and exit by 885 s. The horizontal transformations leave the separation argument for that intervention intact.
- Give each unchanged built-in policy a fresh copy and invoke at every five-second boundary from zero until all traffic is terminal or 180 ticks (900 s). Use `runtime.run_episode` and the existing stepper's [evaluation v1](../METRICS.md). Random starts at seed zero for each run, matching C. Its actions depend on roster index. No inference, tuning or legacy score enters the analysis.
- The primary and folded CSVs store operational summaries. The 300 s baseline window is used only to match workload, never to truncate controller outcomes. Pair-seconds and violation seconds span the actual full episode. The former sum overlapping pair durations. The latter count a violating interval only once. Completion is handoffs divided by ten. Timeouts can include completed handoffs because the simulation continues after transfer. Issued commands include explicit no-ops. `repeated` counts repeated instructions as defined by v1.
- `variant_sha256` hashes compact sorted-key JSON of the source file hash and initial simulator snapshot with the aircraft dictionary converted to an ordered array. The source hash covers rules and settings outside the snapshot. `scenario` refers to the unmodified source. The [analysis](../../../atc-benchmark/experiments/analyze_counterbalance.py) reconstructs each variant hash, checks the expected design and objective accounting, and compares 14 recorded integer measurements with C's 32 primary and eight reversed-order episodes. No full traces are archived for D.

## Estimands and interpretation

[Means](data/tables/means.csv) are arithmetic averages over each panel's cells. For each [contrast](data/tables/contrasts.csv), subtract the two outcomes before summarizing. Negative hub-minus-chain values mean less of that measure on the hub. Keep signed differences, ties, extremes and medians. The [figure](data/tables/hub-chain.svg) averages only over labels in each displayed cell. The [sensitivity table](data/tables/sensitivity.csv) varies one factor at a time within each shape, holding all other factors fixed. It reports how many matched sets have nonzero range, the mean range and the maximum range. Ranges across different numbers of factor levels need not be comparable.

[Variance decomposition](data/tables/heterogeneity.csv) describes how much the hub-minus-chain exposure difference changes across the finite grid. For each factor take the population variance of its level-specific mean differences. Because the design is fully crossed within each panel and equally weighted, these marginal terms are orthogonal. Subtract their sum from the population variance of the cell differences to get the combined interaction remainder. Units are squared pair-seconds. These are descriptive quantities, without a sampling model, independent-replication claim or significance tests.

## Reproduction

Run from the repository root in a fresh Python environment (tested with Python 3.12.3 on WSL). The scripts refuse existing output directories. Worker count changes concurrency only.

```
python -m pip install -e './atc-benchmark[dev]'
python atc-benchmark/experiments/counterbalance.py outputs/D --workers 4
python atc-benchmark/experiments/counterbalance.py outputs/fold --folded --workers 4
python atc-benchmark/experiments/analyze_counterbalance.py outputs/D/episodes.csv outputs/fold/episodes.csv outputs/D-tables
diff outputs/D/episodes.csv docs/research/topology-counterbalance/data/episodes.csv
diff outputs/fold/episodes.csv docs/research/topology-counterbalance/data/folded.csv
diff -r outputs/D-tables docs/research/topology-counterbalance/data/tables
python scripts/check.py
```

To regenerate only the analysis, pass the two checked-in CSVs to `analyze_counterbalance.py` with an unused destination. The [tests](../../../atc-benchmark/experiments/test_counterbalance.py) check balance, physical identity, geometry, exposure, paired subtraction, archive completeness, regenerated tables and a fresh controller run.
