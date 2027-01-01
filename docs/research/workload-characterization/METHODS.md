# Workload v1 · measurement contract

## Reproduce

Use a clean checkout with Python 3.10+ (measured on WSL Ubuntu, Python 3.12.3). From the root with a virtual environment active, choose unused output paths. Both writers refuse existing directories. No keys, network services, inference or visualization packages are needed.

```
python -m pip install -e './atc-benchmark[dev]'
python scripts/check.py
atc-characterize atc-benchmark/scenarios/crossing_conflict_001.json --output-dir outputs/one
atc-characterize atc-benchmark/scenarios --lookahead-sec 60 --lookahead-sec 120 --lookahead-sec 300 --lookahead-sec 600 --output-dir outputs/profiles
python scripts/workload_report.py outputs/profiles/profiles.json outputs/report --outcomes docs/research/workload-characterization/analysis/outcomes.csv
diff -r outputs/profiles docs/research/workload-characterization/data
diff -r outputs/report docs/research/workload-characterization/analysis
```

`python -m atc_benchmark.runner.characterize` is equivalent to `atc-characterize`. The default is 300 s. [Report generation](../../../scripts/workload_report.py) creates the inventory, sensitivity and rank tables, CSVs and SVGs. The [interpretation](README.md) is authored for this fixed suite. To independently collect a new comparison in an unused directory from a clean commit, run

```
python -m atc_benchmark.runner.batch_evaluate --agents noop,random,heuristic-v1,reference --interval-ticks 1 --max-ticks 300 --output-dir outputs/A-periodic
python scripts/summarize.py outputs/A-periodic --verify --csv outputs/A-check.csv
python scripts/workload_report.py outputs/profiles/profiles.json outputs/new-report --batch outputs/A-periodic
```

For an existing multi-controller batch use its root in the last two commands. Use the full matched suite. Check that the expected number of episodes is present. Revision fields will differ for new runs. For the published comparison we replayed all 64 existing Phase 0 periodic episodes against the current engine and matched [periodic.csv](../periodic.csv) byte for byte with the verification summary. Only evaluation v1 and manifest fields entered the analysis. The arrival-only pilot uses a different objective contract and one development scenario. It is excluded, as are legacy scores, default schedules and repeat copies.

## Boundaries and provenance

[workload.py](../../../atc-benchmark/src/atc_benchmark/workload.py) is a measurement client of the simulation layer. It loads validated initial state and steps a deep copy. It uses neither participant observations nor a controller. The runner handles files. Evaluation remains unchanged. The separate research script joins outcomes only after profiling.

The [JSON Schema](workload_v1.schema.json) describes an array ordered by requested seconds then input path, one profile per scenario and horizon. Scenario ID is the filename stem, hash is SHA-256 over exact scenario bytes. Base checkout was `fdc6df8`. Simulator provenance hashes the concatenation of each package-relative POSIX path in UTF-8, NUL and binary SHA-256 of its bytes, in sorted simulator Python file order followed by `evaluation.py` and `environment.py`. This avoids a self-referential report commit hash. Preserve source bytes, Python version, ordering and platform when reproducing floating-point boundaries.

CSV uses dotted scalar paths. Graph histories, per-aircraft terminal records and limitation text remain in JSON. Null becomes an empty cell. An absent event type among observed types has a known count of zero. No imputation is applied to undefined observations. All times below use simulated seconds from zero.

## A · Intrinsic properties

Source is `load_world` before due events, with simulator defaults and status normalization. Each count sums one indicator per qualifying item.

| Fields | Definition |
| --- | --- |
| aircraft, arrivals, departures | Roster cardinality N and counts by role. |
| active, requiring_service | Exclude landed, exited_airspace and terminal_failure for active. Also exclude handed-off aircraft for service, matching evaluation v1 eligibility. |
| airborne, queued, queue_length | Airborne includes airborne, on_final, go_around, holding and airborne_departure. Queued counts waiting_departure statuses. Queue length counts airport departure queue entries independently. |
| landing_demand, takeoff_demand | Service-eligible arrivals and service-eligible waiting departures. An underway roll is existing occupancy work. A rolling or airborne departure can still require handoff. |
| configured_runways, available_runways | Distinct layout runway IDs, falling back to the airport runway ID. Availability is one if an active runway exists and its shared occupancy slot is empty, zero otherwise. Layout geometry does not supply separate schedulable slots. This ignores wind compliance, protection and clearance legality. |
| occupied, occupied_by, release_sec | Occupant present, callsign if present, configured release boundary if supplied. With occupancy but no timestamp there is no timed release. |
| demand_per_available_runway | (Landing demand + takeoff demand) / available slots, null at zero slots. Units are aircraft per free slot. |
| initial_emergencies, restricted_zones, procedure_aircraft | Count flagged aircraft, configured rule polygons and aircraft with nonempty waypoint lists. |
| pilot_delay, wind_speed_kt, wind_dir_deg, protection_nm, roll_sec | Positive possible readback delay from configured bounds, initial wind speed in knots and direction in degrees, arrival protection distance in nautical miles, configured takeoff roll seconds. |
| scheduled.events, by_type | All unapplied scheduled records and their frequency map, even beyond lookahead. |
| scheduled.emergencies, disruptions, first_disruption_sec | Count emergency_declare, low_fuel_emergency and engine_failure events. Disruptions add wind_change. Earliest listed disruption time is null if none. A time-zero declaration remains scheduled. |
| scheduled.runway_assignments | Wind events explicitly setting active_runway. A reassignment need not change capacity. |

**Unavailable.** Runtime supplies the budget, so scenario_horizon_sec and intrinsic scheduled.events_per_min are null. No closure or dynamic polygon event exists, so runway_closures and zone_changes are unsupported. Offered_load is null. The engine reserves 50 s after landing and max(35 s, roll length) for a takeoff, with tick-boundary release. Only the tutorial supplies ideal times. There is no common exogenous request schedule, some initial service lacks a release, and arrival protection depends on trajectory. Dividing nominal occupancy by an arbitrary prediction window would confound workload with the analyst's horizon.

## B · Standardized no-command measurements

Config specifies `no_commands`, requested lookahead H, scenario tick Δ and a 60 s onset window. Observe initialization and each post-advance state through the last whole tick ≤ H, including the endpoint. Stop on all traffic terminal. Empty synthetic worlds follow the stepper's non-completion rule. Record observed_sec T, truncated (T < H) and termination (all_terminal takes precedence, otherwise tick_floor or lookahead). Record each first terminal status and time. Loss or exit removes future exposure even when other trajectories continue. Missing subsequent interactions are censored.

At each interval start `begin_tick` applies due events, then `finish_tick` advances normal movement, runway and emergency rules. Current scheduled events change no instantaneous separation predicate. No extra event processing occurs at T. scheduled_events_applied counts due records actually triggered. applied_events_per_min = 60 × count / T, null for T = 0. Off-grid events fire at the next interval start.

Use `detect_conflicts` on sampled states. For relevant statuses (airborne set plus rolling), both horizontal and vertical distances must be strictly below simulator minima, with wake extensions and the parallel approach exemption. No interpolation. Let C(t) be the set of sorted callsign pairs at t. All initial callsigns are nodes, including queued and terminal traffic. The current simulator has no traffic-introduction event.

| Fields | Definition |
| --- | --- |
| nodes, edges | N and E = cardinality of the union of C(t). Each edge stores pair and chronological episodes. |
| isolated, density, average_degree, maximum_degree | Count degree-zero vertices, 2E/[N(N−1)], 2E/N and max neighbor count. Density null for N < 2. Both degree summaries null for N = 0. |
| components, nontrivial_components, largest_component, largest_fraction | Count connected components including singletons, count sizes ≥ 2, maximum size L (empty graph 0), L/N (null for N = 0). One node gives one singleton and L/N = 1. |
| episodes, open_episodes, pair_seconds | A run starts on entry into C(t), including t = 0. First clear sample ends it. Re-entry starts another episode on the same edge. Each duration observed_sec is end_sec − start_sec, substituting T for an open end (null). Count runs, count open ends and sum durations, equivalently Δ × sum of pair counts at t < T. An endpoint-only onset adds zero duration. |
| initial_pairs, future_pairs | Count pairs with first sample time f = 0 or 0 < f ≤ T respectively. An inherited pair never becomes a new future pair. |
| first_future_sec, median_first_sec | Minimum positive f and median of all distinct pairs' f including zero. Null when the respective set is empty. |
| future_within_30s, 60s, 120s, 300s | For each w count unique pairs with 0 < f ≤ w. Null when T < w. |
| peak_simultaneous, peak_onsets_60s | Maximum cardinality of C(t), and maximum number of episode starts in (t−60,t] over sampled t. Includes inherited starts and recurrences. Left edge clips to available history. |

Aggregate connectivity can combine disjoint times. An isolated vertex can share a runway, approach constraint or emergency response. Between-tick crossings may be invisible. A clear sample at aircraft loss does not imply a successful resolution.

**Predictor check.** On fresh initial worlds with only the alert lookahead set to 300, `predict_conflicts` extrapolates current heading, speed and vertical rate with wind, using present wake/approach conditions and starting at Δ. It returns four pairs. Both inherited losses appear at 5 s. It misses the rolling departure encounter as the departure changes flight state, and reports the two-arrival threshold at 185 instead of 180 s. Rollout preserves actual dynamics and event timing. Manual checks of saved no-op trace conflicts found crossing clear at 100, active at 105 through 175 and clear at 180 (15 × 5 = 75 pair-s). Emergency during occupancy was active from 15 through 60 and clear at 65 (50 pair-s). Two arrivals first conflicted at 180. Simultaneous emergency was active at zero.

**Cost.** With K ticks, P candidate pairs (worst N(N−1)/2) and A internal alert projection steps per tick, pair work can reach O(KP(1+A)) at fixed layout complexity. Add normal simulator costs including event scans, state copies and retained tick records. The measurement pass stores O(K + sum |C(t)| + N) samples and terminal records. Grouping is linear in samples plus O(E log E + N log N) for sorting. Traversal takes O(N+E). Each horizon starts fresh.

## C · Outcomes and inference limits

The batch reader requires clean revision metadata and evaluation version 1. Join on stem and exact hash, checking tick duration. Stratify by controller name, full config including version or seed, code revision, schedule, tick length and budget. Reject duplicate scenarios within strata. Use the 300 s row once per scenario. Other horizons are sensitivity checks. The outcome CSV is a normalized archive for offline reproduction.

Completion = completed / (eligible at start + eligible introduced), null for zero denominator. Failed and outstanding are separate v1 objective counts. Timeout is the runtime indicator. Incidents count violating runs, violation_pair_sec sums their sampled exposure. Emergency landings count landed emergency aircraft, fraction divides by observed emergencies or is null without any. Issued and invalid are submitted and rejected commands. Completion_sec is elapsed episode time only for full nonempty completion, which can include time after handoff until exit. Such times condition on success. See [v1 definitions](../METRICS.md).

For each variable pair drop missing observations, assign average ranks for ties and compute Pearson correlation of ranks. Report n and ρ rounded to four decimals. Leave coefficients blank for n < 3 or constant ranks. Density has only 13 cases. The tables are descriptive, with no hypothesis tests, fitted weights or pooled controllers. Multiple comparisons, exposure duration, inherited losses, simulator artifacts, policy limitations and related fixture designs all constrain interpretation.
