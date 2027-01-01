# Episode measurements, version 1

Read `evaluation` in the score JSON and require `evaluation.version == 1`. These are episode measurements. No overall ranking or research weights are defined. The evaluator observes simulator ground truth independently of the agent's view, rewards and conflict predictions. Counts start at zero. Missing measurements are JSON `null`. An absent field is a schema error.

## Mission

| Field under `mission` | Definition |
| --- | --- |
| `eligible_at_start` | Count of aircraft initially requiring service. Initially landed, failed, exited or already handed-off aircraft are excluded. |
| `introduced`, `eligible_introduced` | Previously unseen callsigns observed after initialization, then the subset requiring service on first sight. The current scenarios have a static roster. |
| `objectives` | Per eligible callsign, one `goal` and one `outcome`. For arrivals, `land` requires status `landed`. For departures, `handoff` requires a completed handoff to center, including for traffic initially rolling or airborne. |
| `completed`, `failed`, `outstanding` | Counts by outcome. Terminal failure takes precedence. A terminal state without achieving the goal, including an exit without handoff, is a failure. Every other unfulfilled goal remains outstanding, even on timeout or abandonment. |
| `handoffs`, `missed_handoffs` | Eligible departures handed off, and eligible departures that exited without handoff. |
| `termination_reason`, `timeout` | Runtime stop reason and whether the tick budget expired. `running` denotes interim results. A run can terminate with all traffic terminal and still have failures. A handed-off aircraft may continue moving until exit. |
| `elapsed_seconds` | End minus initial simulation time in seconds, excluding wall time and inference. |

The completion denominator is `eligible_at_start + eligible_introduced`. This equals `completed + failed + outstanding`. A ratio with zero eligible aircraft is undefined. The roster assumes unique callsigns retained through the episode. Registration happens at initialization, after commands and after movement. New traffic must be visible before its first service transition.

These role goals follow the engine's landing and handoff rules. They do not establish procedural compliance or certify that the design intent of a particular scenario was achieved. Report safety and emergency outcomes alongside them. For example, a departure subject to a return-to-land instruction still has the simulator's departure objective, and the emergency outcome needs separate interpretation.

## Safety

Samples include initialization, the post-command start of each interval and the post-advance state after emergency updates, including the final boundary. Each start sample describes the next `tick_sec` seconds. A newly observed violation at the last boundary adds an incident and zero duration. Sampling can miss between-tick excursions and quantize durations. Changing tick size can change trajectories, control opportunities and detection.

| Field under `safety` | Definition |
| --- | --- |
| `separation_incidents` | Starts of distinct continuous violation runs per unordered aircraft pair. A clear sample followed by renewed loss counts again. The detector requires both distances strictly below their respective limits, applying wake minima and the parallel approach exemption. |
| `violation_pair_seconds` | Sum of active violating pair counts times interval length. Three simultaneous pairs for five seconds contribute 15 pair-seconds. |
| `violation_seconds` | Sum of interval lengths with at least one active pair. The same example contributes five seconds. |
| `min_horizontal_nm`, `min_vertical_ft` | Independent sampled minima in nautical miles and feet over all pairs in conflict-relevant statuses, including safe pairs. Either minimum can occur at a different time or for a different pair. Both are null without a pair. |
| `max_horizontal_deficit_nm`, `max_vertical_deficit_ft` | Independent maxima of required minus measured separation in each dimension during simultaneous violations. Null when no violation was observed. These are physical shortfalls with no modeled probability of collision. |
| `runway_incursions` | Count of simulator incursion events, currently landing while a different aircraft occupies the runway. The engine does not monitor general taxiway or ground movement. |
| `restricted_zone_violations` | Sampled entries per aircraft and polygon ID across all tracked positions. Includes initial presence and re-entry, unlike the legacy first-crossing event. Uses the simulator's 2D point-in-polygon test without an altitude gate. |
| `emergencies` | One record per aircraft flagged as an emergency, with the last `subtype` (default `generic`) and outcome `landed`, `terminal_failure`, `exited_airspace` or `outstanding`. A declaration and a loss are different observations. No unmodeled deadline or survival probability is inferred. |

Conflict-relevant statuses are airborne, on final, go-around, rolling, airborne departure and holding. This includes handed-off departures while still in the simulated airspace. Minima use an all-pairs scan for accuracy on the current small rosters.

## Efficiency

| Field under `efficiency` | Definition |
| --- | --- |
| `landings`, `landings_without_clearance_command` | Eligible arrivals reaching landed status, then the subset without any executed landing clearance during the episode. A pre-cleared landing is still an observed operation. |
| `takeoffs`, `passive_takeoffs` | Observed liftoffs of departures first seen waiting, and separately liftoffs from rolls already underway. Aircraft already airborne contribute neither. |
| `completed_operations` | `landings + takeoffs`. Counts runway work separately from mission success. A liftoff can be followed by a missed handoff. |
| `throughput_ops_per_hour` | `3600 * completed_operations / elapsed_seconds`, null at zero elapsed time. For pooled rates, sum the numerators and exposure times before dividing. |
| `arrival_delay_seconds`, `departure_delay_seconds` | Sums of `max(0, actual_time_sec - ideal_time_sec)` over counted landings and takeoffs with both timestamps. Uses only explicit scenario references. Incomplete work contributes no delay sample. |
| `arrival_delay_samples`, `departure_delay_samples` | Number of measured operations for each delay sum. A zero sample count gives a null delay. Use the corresponding count to compute a mean. |
| `departure_wait_seconds`, `holding_seconds` | Aircraft-seconds in `waiting_departure` or `holding` respectively at post-command interval starts. Includes unfinished waits. This measures occupancy of those states, without attributing avoidable delay. |
| `go_arounds` | Executed go-around commands. |
| `repeated_instructions` | Consecutive equal submitted action dictionaries per callsign, ignoring explicit no-ops. Includes rejected retries, regardless of elapsed time or changed conditions. Repetition alone does not imply unnecessary work. |

## Control

| Field under `control` | Definition |
| --- | --- |
| `agent_invocations` | Submissions associated with observations. The agent runner submits once for every call, including empty responses and exceptions. Direct live commands without an observation do not imply an agent invocation. |
| `issued`, `invalid` | Submitted action dictionaries and the subset rejected at validation or as stale. Malformed response elements that never became commands are tracked separately. |
| `rejection_reasons` | Counts by reason across all rejected records, including individual malformed elements and exceptions. The sum may exceed `invalid`. |
| `executed`, `no_ops` | Commands actually applied and the subset of explicit `no_op` commands. An empty action list contributes zero commands. |
| `pending`, `cancelled` | Accepted commands still queued at measurement time, and accepted commands removed without execution, e.g. after transfer of control. |
| `agent_exceptions`, `malformed_responses` | Raised agent exceptions, and submissions with one or more normalization errors. A response containing multiple malformed elements counts once here. |

The command accounting identity is `issued = invalid + executed + pending + cancelled`. Errors handled privately by an agent adapter and transport failures before reaching the stepper are invisible to this evaluator.

## Interpreting legacy results

Preserve `score`, `score_breakdown` and the other top-level legacy fields for historical comparisons. The score clamps negative totals to zero. It uses conflict pair-ticks, credits departures already in progress and can assign full credit while work remains. The old delay sum may use the current clock for unfinished traffic. The old minimum separation considers violating pairs only. Use the versioned fields above for operational comparisons and report observation schedules, tick sizes, durations and failure counts with results.
