# Experiment 001 architecture

The [individual campaign](atc-benchmark/experiments/campaign.py) reuses this stepper, projection, periodic runtime, manifest and offline evaluator. Its local participant renders the three v1 briefing files, serializes the complete observation and optionally prepends a bounded chronological history to that observation. The original generic LLM adapter remains available for legacy runs. A separate local client preserves raw outputs and transport failures without credential-bearing settings. The [audit](atc-benchmark/experiments/audit.py) rebuilds prompts and compares every transition from saved text without a network call. See [checkpoint semantics](docs/research/MODEL_CONFIGURATION.md).

Five logical responsibilities share the [Python package](atc-benchmark/src/atc_benchmark). The [experiment runner](atc-benchmark/src/atc_benchmark/runner/experiment.py) connects them. See [RESEARCH.md](RESEARCH.md) for the protocol and results.

| Layer | Ownership |
| --- | --- |
| Simulation | `SimulationStepper` owns the mutable world, clock, events, command queue, movement, runway occupancy and physical conflict detection. It can step without a participant. Legacy score accounting and Phase 0 monitors still run for compatibility. Neither determines experiment success. |
| Environment | `stepper.observe()` constructs a detached view. `environment.standard` projects the experiment schema. `submit_actions()` calls the existing validator and returns enqueued commands and rejections with reasons. The trace records both. No private feedback channel goes to individual agents. |
| Runtime | `runtime.run_episode` schedules synchronous calls, normalizes responses, advances the world and finalizes the trace. The experiment converts durations to whole ticks using the scenario tick. |
| Agent | `Agent.act(observation)` receives a copy and returns a dictionary containing an `actions` list. The adapter for an LLM includes the whole standard view in its prompt. |
| Evaluation | `evaluation.evaluate_arrivals` reconstructs static samples from trace data and applies the shared safety predicates. It never advances a world or calls a controller. The runner evaluates the saved files even on the first run. |

## Standard observation and commands

All participants see time, tick length, observation ID, airport and runway state, weather, traffic, active clearances, assigned targets, performance limits, routes, holds, emergencies and operating rules. They receive the same decision points, including actual conflicts, projected conflicts (70-second lookahead here), runway and clearance alerts, and trigger context with thresholds and already triggered event IDs. Alerts do not control the periodic schedule. Future events, ideal times, scoring and outcome settings, delay seeds and pending commands are withheld.

`available_actions` lists the command vocabulary from `ALLOWED_ACTION_TYPES`. The validator checks current legality, including one command per aircraft per submission and runway reservations. Acceptance queues a command. Execution may be delayed or cancelled. Empty actions issue no commands. Explicit `no_op` counts as one. Rejections include malformed entries. Agent exceptions remain separate trace diagnostics.

## One episode

1. Capture the initial state before events. At each boundary *t*, apply due events once, then compute conflicts, predictions and alerts.
2. At zero and each configured interval, observe and call the participant with simulation time paused. Validate against the post-event world and enqueue in submission order.
3. Drain commands due at *t*, including zero-delay commands. Record execution and cancellation, then the post-command, pre-motion `state`.
4. Advance physics one tick, collect runway and zone events, advance the clock, release expired occupancy, update emergencies and save `end_state`.
5. Stop when all traffic is terminal or the duration expires. Completion on the final boundary takes precedence. Attach `terminal` to the last row. No extra decision or interval follows.

Experiment traces extend trace v2 with first-row `initial_state` and per-row `end_state`. The manifest stores the effective config, seeds, scenario hash, rule settings and software revision. Keep it with the trace for offline measurement. The evaluator checks timeline continuity and terminal consistency. It does not authenticate recordings.

## Changing one component

- Select a participant with `--agent`. For a new implementation, follow `agents/base.py` and extend the factory, choices and safe manifest fields in `runner/run_scenario.py`.
- Pass a different projection to `run_episode` to change visibility. Change `runtime.interval_seconds` for cadence. A different schedule can reuse the same stepper operations and record format.
- For another objective, write a function consuming saved rows and manifest settings, version it and select it in the runner. Preserve the existing evaluator for reproducibility.
- For legacy comparisons use `atc-run` or `atc-batch`. Their default trigger scheduling (periodic for reference), scores, live controls and score-based replay verifier remain separate. See the [Phase 0 contract](docs/research/ARCHITECTURE.md).
