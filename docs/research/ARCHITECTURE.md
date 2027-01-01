# Benchmark execution

The public entry points remain `atc-run`, `atc-batch`, `atc-live` and `simulator.engine.run`. The package has no new runtime dependencies. Source paths below are relative to [atc_benchmark](../../atc-benchmark/src/atc_benchmark).

| Responsibility | Current boundary |
| --- | --- |
| Simulation | `simulator/models.py`, `engine.py`, `validator.py`, `conflict_detection.py` and `decision_points.py` implement world transitions, validation and monitors. `SimulationStepper` owns one mutable world, readback queue, random stream, records and legacy scoring state. |
| Environment | `environment.observation_for` builds a detached view. `stepper.observe()` and `submit_actions()` are independently callable. A future restricted view can filter the projection before delivery, including decision points and provenance that might reveal hidden traffic. |
| Runtime | `runtime.run_episode` owns synchronous agent scheduling and response handling. `engine.run` remains a compatibility wrapper. The single and batch CLIs build the manifest and controller. `runner/live_server.py` drives the same stepper with a lock, WebSocket commands and a wall-time interval. |
| Agent | `agents/base.py` defines the single `act(observation)` protocol. Controllers receive data only. No organizational topology, communication or authority model is imposed. |
| Evaluation | `evaluation.Evaluator` passively samples the world, submissions, applied commands and transition events. It shares the simulator's separation and polygon predicates. It has no access to the controller and does not set rewards. The stepper publishes its result alongside the legacy score. |

## Using the boundary

```python
from pathlib import Path
from atc_benchmark.simulator.engine import SimulationStepper, load_world

stepper = SimulationStepper(load_world(Path("scenarios/holding_stack_001.json")))
obs = stepper.observe()  # prepares tick zero even without a trigger
assert obs["time_sec"] == 0 and not obs["decision_points"]
accepted, rejected = stepper.submit_actions([{"type": "no_op"}], observation=obs)
record = stepper.finish_tick()
assert record["executed_commands"][0]["command_id"] == accepted[0]["command_id"]
stepper.finalize("stopped")
score = stepper.build_score()
```

One observation version exists per episode tick. Repeated reads at the same tick return independent copies with the same ID. IDs are episode-local, without authentication or cross-session freshness guarantees. A submitted observation must match the current ID and simulation time. Untagged submissions remain supported for manual controls. Passing an empty list is distinct from executing a `no_op`. Agent code can mutate its local observation without changing the stored input, queue or simulator.

## One interval

1. At time *t*, `begin_tick()` applies due events once, including off-grid events on the next boundary. It detects actual and predicted conflicts, updates legacy counters and prepares decision points. Repeated calls before finishing are idempotent.
2. The default runtime calls the controller only on a nonempty decision-point list. Periodic mode calls at ticks 0, N, 2N and so on, irrespective of triggers. A controller sees current traffic, airport, weather, rules except the delay seed, trigger context, time, tick size and observation ID. It receives no future event schedule or scoring configuration. The snapshot still exposes extensive state, including targets and emergency data.
3. Each invocation produces one submission, including errors. Accepted commands are queued in submission order. A delayed airborne command becomes due on the first tick start at or after its scheduled time. Rejected attempts also get IDs. Delayed commands due after terminal status or handoff are cancelled. Other changing preconditions are generally checked at submission only.
4. `finish_tick()` executes due actions, samples the upcoming interval and records a post-command, pre-movement snapshot at *t*. It advances traffic, collects runway and polygon events, advances the clock by `tick_sec`, releases expired runway occupancy, updates emergencies and samples the end boundary. No additional interval is charged for a terminal sample.
5. Batch stops on all aircraft reaching terminal statuses or on budget exhaustion. A final-tick completion takes precedence. A handed-off departure can remain airborne until exit. `completed` means all traffic terminal, including possible failed objectives. The legacy explanation window is finalized only after the run. Its component deltas omit several end-of-run rewards and penalties.

## Live differences

The server publishes an initial preview before events, then the post-advance state, time and conflicts corresponding to the running score. The envelope's decision points and submissions describe the interval just processed. Disk traces use the batch convention. A live command arriving between ticks validates against the last boundary **before** the next events. Batch actions normally validate **after** those events. The trace preserves this ordering, including commands accepted while paused. A second runway clearance cannot reserve the same tick twice. The one-command-per-aircraft check is per submission, so separate live messages can combine heading and speed where one batch list would be rejected.

Live ends immediately on aircraft loss, user abandonment, terminal traffic or timeout. Batch continues to measure remaining traffic following a loss. User abandonment can leave accepted commands pending without advancing time. Pauses and wall-time message arrival can change the submission sequence. A live restart replaces the session in progress. Replays reproduce recorded ordering, without recreating wall-clock input or scheduling.

## Artifact contract

- Trace v2 retains one JSONL row per completed interval. `time` and `state` are at interval start after execution. `observation` is the pre-command view when invoked. `actions` retains proposed commands. `submissions` preserves grouping, phase, enqueue/rejection results and observation linkage. `executed_commands` and `cancelled_commands` provide actual dispositions and times. All command times are simulated seconds. `triggered_events` includes beginning and advance events.
- The last row and score contain `terminal` with the actual final state, sampled conflicts, reason, step count, pending queue and any unstepped submissions. Zero ticks produce an empty trace with terminal data in the score. The viewer adds the final boundary to disk replay without counting it as a simulation tick.
- The score contains `evaluation.version = 1`, legacy fields and the runner's manifest. Keep the score, trace and exact scenario bytes together. Programmatic users wanting verified replay should pass a manifest built from the unmodified scenario world. The verifier targets runner artifacts, not arbitrary external changes to a stepper.
- `runner.replay` re-submits the recorded actions and errors, recomputes the schedule, validation, delays, outcomes and score, then checks every row and the result. It never calls a model. This checks consistency, not authenticity or the correctness of the shared simulator predicates.

See [reproduction commands](BASELINE.md), [measurements](METRICS.md) and [decisions](DECISIONS.md).
