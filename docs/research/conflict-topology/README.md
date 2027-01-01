# Experiment B · Matched conflict topologies

**Eight fixtures realize four graphs at identical volume, edge count and sampled timing.** Each has ten departures, three simultaneous future conflicts and 300 pair-seconds of exposure over 300 seconds without commands. The largest interacting group varies from two to four aircraft. All eight admit safe simulated handoffs under the same intervention schedule.

[Fixtures](../../../atc-benchmark/experiments/conflict_topology/) · [Generator and audit](../../../atc-benchmark/experiments/topology.py) · [Profiles JSON](data/profiles.json) · [Profiles CSV](data/profiles.csv) · [Feasibility checks](data/feasibility.csv)

## Design and measured graphs

[Experiment A](../workload-characterization/README.md) found at most one projected pair in any original fixture. Here we ask whether the simulator can vary which conflicts share an aircraft while matching exposure. The unit of comparison is a topology within a vertical-flight block. The two blocks reverse which side climbs. Each column below uses the same edges in both blocks. Each row holds the initial profiles of D01–D03 fixed.

![Eight matched conflict graphs with the same initial horizontal positions](data/graphs.svg)

The diagram plots the measured 300 s graph on the initial horizontal positions. All edges actually coexist. Numbers below abbreviate callsigns, so 1–4 denotes D01 with D04.

| Treatment | Measured pairs | Isolates | Nontrivial components | Largest size (fraction) | Maximum degree |
| --- | --- | ---: | ---: | ---: | ---: |
| `pairs` | 1–4, 2–5, 3–6 | 4 | 3 | 2 (0.2) | 1 |
| `fork_pair` | 1–7, 2–5, 3–7 | 5 | 2 | 3 (0.3) | 2 |
| `chain` | 1–4, 1–7, 3–7 | 6 | 1 | 4 (0.4) | 2 |
| `hub` | 1–8, 2–8, 3–8 | 6 | 1 | 4 (0.4) | 3 |

**Primary comparison — chain vs hub.** Both connect four aircraft in one tree, with six isolates. The chain has two degree-two aircraft. The hub concentrates all three conflicts on D08. Compare them within each block to investigate whether concentration matters. For a broader connectivity contrast use pairs versus chain. That comparison also changes how many aircraft participate. All four forests have seven components including isolates, density 3/45 and mean degree 0.6. Those summaries alone cannot distinguish these workloads.

## How the controls work

- All ten aircraft are already airborne, require handoff and travel east at 180 kt. Every callsign keeps its initial horizontal position, speed and heading. A 2.5 NM grid places orthogonal neighbors inside the 3 NM minimum and diagonal neighbors outside. Each realized graph has two along-track and one cross-track edge. Horizontal distances stay constant without commands.
- In `fixed_climb`, D01–D03 climb and three selected positions stay at 6,000 ft. In `fixed_level`, D01–D03 stay at 6,000 ft and the selected positions climb. Other aircraft stay at 10,000 ft. The selected slots are D04/D05/D06 for pairs, D05/D07/D09 for fork plus pair, D04/D07/D09 for chain and D08/D09/D10 for hub. Slots 9 and 10 have no close horizontal neighbor. They preserve the vertical mix as interactions concentrate.
- Every climber starts at 3,050 ft and climbs at 1,200 ft/min to 8,050 ft. The altitude gap to 6,000 ft is strictly below 1,000 ft when 97.5 < t < 197.5 s. Sampling every five seconds yields a first violation at 100 s and a first clear sample at 200 s. This leaves a 50 ft margin from the threshold at the two nearest samples on each side. No pair starts in conflict.
- The airport has one free active runway and no fresh runway demand. No wind, delays, emergencies, scheduled events, zones or procedures are present. The 23 NM handoff gate keeps every aircraft under control throughout the projected encounter. The 45 NM exit boundary prevents trajectory censoring through 600 s. The alert predictor has a common 120 s setting. Measurement uses actual simulator states independently of alerts.

The [audit](../../../atc-benchmark/experiments/topology.py) checks the full fixture set against the generator, compares all nonvertical inputs and counts the joint altitude, vertical rate and target tuples. It runs Experiment A's unmodified exporter, verifies exact labeled edges, individual episodes and graph statistics against explicit targets, and compares the entire intrinsic section and all nonstructural rollout values across cases at each horizon. It rejects truncation, terminal aircraft and unintended conflicts. [Regression tests](../../../atc-benchmark/experiments/test_topology.py) also inspect the simulator's horizontal distances, simultaneous counts and handoff eligibility through the encounter.

## Horizon sensitivity

Per scenario, verified across all eight. Observed and requested horizons agree. Pair-seconds charge interval starts. A conflict at the endpoint does not add another interval.

| Lookahead (s) | Unique pairs | Episodes | Open at end | Peak simultaneous | Pair-seconds |
| ---: | ---: | ---: | ---: | ---: | ---: |
| 60 | 0 | 0 | 0 | 0 | 0 |
| 120 | 3 | 3 | 3 | 3 | 60 |
| 300 | 3 | 3 | 0 | 3 | 300 |
| 600 | 3 | 3 | 0 | 3 | 300 |

The 60 s profile cannot distinguish the treatments. At 120 s the topology is visible but all durations are censored. At 300 and 600 s the median and minimum first times are 100 s and the rolling 60 s peak is three onsets. See [Experiment A's definitions](../workload-characterization/METHODS.md) for null conventions, provenance and units.

## Feasibility and limits

A separate deterministic check uses the existing command validator and stepper. At 30 s assign every initially climbing aircraft 4,500 ft. At 450 s hand all ten to center. Continue to terminal status with a 900 s budget. In all eight runs evaluation v1 recorded ten completed handoffs, 13 executed commands, zero rejections, no sampled separation incidents, incursions or zone violations and last exit at 885 s. The aircraft receiving altitude instructions vary with the block and treatment. These outcomes are kept outside the workload profiles.

This demonstrates feasibility in the simulator. A blanket altitude intervention succeeds even without identifying the graph. The cases therefore provide a structural contrast with no guarantee of a controller-performance gap. They cannot establish a minimum command count, independence, operational realism or scalability. Assignment of vertical profiles to callsigns and positions varies by design. This can affect observation order, distance at handoff eligibility for the involved subset and which aircraft can resolve multiple conflicts. The two blocks reuse geometry and do not constitute independent samples. There are no runway sequencing tasks in this suite.

For later evaluation, keep the 900 s budget and invocation cadence fixed, withhold treatment names and pair controller runs by block. Report handoff completion, incidents, pair-seconds and commands separately. Replicate on independently designed geometries and permuted callsigns before estimating effects. Test staggered timing in a separate experiment.

## Reproduce

From the repository root with a Python 3.10+ environment and unused output directories, run

```
python -m pip install -e './atc-benchmark[dev]'
python atc-benchmark/experiments/topology.py --output-dir outputs/B
diff -r docs/research/conflict-topology/data outputs/B
python atc-benchmark/experiments/topology.py --generate outputs/B-cases --output-dir outputs/B-regenerated
diff -r atc-benchmark/experiments/conflict_topology outputs/B-cases
diff -r outputs/B outputs/B-regenerated
python scripts/check.py
```

The first command after installation audits checked-in fixtures. The second invocation generates fresh copies and repeats the audit. Both refuse existing output directories. The eight scenarios are outside the official 16-case suite. No controller implementation, inference, simulator, scoring or Experiment A changes are required.
