# Phase 0 report

**The legacy score can reward inactivity, repeated commands and work already in progress.** Use the unweighted `evaluation` object with a declared invocation schedule for further experiments. Preserve the score for comparison with historical runs.

The work is on `research/benchmark-integrity` based on `72a76807`. The original checkout was clean at `03646d1`. The repository's main branch contained the intervening approach and handoff work needed to reproduce the historical audit. No scenario JSON, original heuristic code or scoring weights changed.

## Results

The original 159 tests passed. The revised suite passes 212 Python tests, validation of all 16 scenarios, Ruff, mypy and the batch smoke test. The viewer builds and passes three Chrome tests. Vite warns about the existing large JavaScript bundle. There were no paid evaluations.

Across 38 provisional aircraft objectives, no-op and random completed zero, heuristic v1 completed 13 and reference v1 completed 34. A second experiment calling every policy once per tick produced the same objective counts. The reference had no invalid commands, landed all five emergency aircraft and encountered two separation incidents present at initialization. It left four objectives outstanding. This is a result on fixed simulator fixtures, with no claim about real traffic control or organizational capacity.

The [baseline and commands](BASELINE.md) include the before-and-after legacy table, raw operational results, matched schedules and verified historical reproduction. All 128 default and periodic episodes passed replay. The default traces also matched byte for byte across repeated runs. Of the 64 default runs, 34 failed at least one legacy metadata range, with missing measurements now explicitly reported.

## Findings

- Inactive controllers can receive 100 points in six scenarios. A no-op receives two legacy departure credits and completes zero objectives. The minimum score hides differences between severe failures. Pair-tick totals depend on tick size.
- In three scenarios, decision points never called the heuristic. In others, repeating a takeoff request produced all 63 `arrival_too_close` rejections. Repeating a valid emergency clearance 19 times earned 47.5 compliance points for one landing. The [scenario audit](SCENARIO_AUDIT.md) documents the mechanisms for each fixture.
- Original traces ended before the last advance. A live state could lag its running score, and distinct immediate messages could double-book the runway. The new artifacts retain submission order, readback scheduling, actual execution, pending commands, terminal outcomes and the reason for stopping.
- Active conflict labels were overwritten and lookahead pruning could miss fast converging traffic. Both are corrected. Invalid command shapes, nested mutable observations, unseeded variable delays and validation of unavailable metrics also have regression coverage.
- The random policy selected a failed aircraft 71 times in one scenario. Rejection now lowers that episode's legacy score from 92 to zero, changing its suite mean from 63.50 to 57.75. The remaining before-and-after legacy aggregates match.
- Safety and throughput can move in opposite directions. A [falsification test](FALSIFICATION.md) increases completed operations from one to two while adding a runway incursion and 15 separation pair-seconds. The independent measurements retain both effects.

## Boundaries and limitations

[Architecture](ARCHITECTURE.md) describes observation, scheduling, execution and replay. [Metrics](METRICS.md) defines units, denominators and missing data. [Decisions](DECISIONS.md) records assumptions and alternatives. The single-agent runtime remains synchronous. External inference is not reproducible by assumption. Only recorded actions and resulting simulator outcomes were replayed.

The evaluator shares geometry and detector semantics with the engine. Short events between samples can be missed. Procedure leg progression does not guarantee constraint compliance. The reference avoids one restricted approach, encounters a runway with no release time and withholds two departures after wind shifts without an available runway-switch action. These cases require separate interpretation. Manual messages can arrive before tick events, and live stops earlier on aircraft loss. Delay references are sparse.

## Recommended next steps

1. Set explicit scenario objectives, action availability and stop conditions. Version any fixture corrections separately and keep the current 16 as regression inputs.
2. Use the [open questions](OPEN_QUESTIONS.md) to choose the treatment of inherited hazards, failed missions and exposure. Retain per-aircraft outcomes and safety measurements in all comparisons.
3. Before testing agent competence, define blinded observation profiles, matched decision and compute budgets, and held-out traffic families. Then vary one experimental factor at a time. Organizational and institutional experiments remain downstream.
