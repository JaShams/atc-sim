# Experiment A · measured tables

## Inventory at 300 s

N includes ground traffic. L/T count pending fresh operations. Q is queue length. Busy describes the active slot. Event times are scheduled. First includes inherited pairs. Dashes indicate unavailable values.

Scenario | N | Air | L/T | Q | Busy | Event | At(s) | Zones | Edges | Density | Largest | First(s) | Pair-s
--- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | ---
crossing_conflict_001 | 3 | 2 | 2/1 | 1 | 0 | none | — | 0 | 1 | 0.333 | 2 | 105 | 75
departure_between_arrivals_001 | 3 | 2 | 2/1 | 1 | 0 | none | — | 0 | 0 | 0.0 | 1 | — | 0
emergency_and_conflict_simultaneous_001 | 3 | 2 | 2/1 | 1 | 0 | emergency_declare | 0 | 0 | 1 | 0.333 | 2 | 0 | 300
emergency_during_runway_occupancy_001 | 3 | 1 | 1/1 | 1 | 1 | emergency_declare | 5 | 0 | 1 | 0.333 | 2 | 15 | 50
emergency_priority_landing_001 | 3 | 2 | 2/1 | 1 | 0 | emergency_declare | 10 | 0 | 0 | 0.0 | 1 | — | 0
engine_failure_return_priority_001 | 3 | 2 | 2/1 | 1 | 0 | engine_failure | 0 | 0 | 0 | 0.0 | 1 | — | 0
holding_stack_001 | 3 | 3 | 3/0 | 0 | 0 | none | — | 0 | 0 | 0.0 | 1 | — | 0
low_fuel_mixed_traffic_priority_001 | 4 | 2 | 2/2 | 2 | 0 | low_fuel_emergency | 5 | 0 | 0 | 0.0 | 1 | — | 0
procedure_arrival_star_001 | 1 | 1 | 1/0 | 0 | 0 | none | — | 0 | 0 | — | 1 | — | 0
procedure_departure_sid_001 | 1 | 0 | 0/1 | 1 | 0 | none | — | 0 | 0 | — | 1 | — | 0
restricted_zone_incursion_001 | 1 | 1 | 1/0 | 0 | 0 | none | — | 1 | 0 | — | 1 | — | 0
runway_occupied_goaround_001 | 2 | 2 | 1/0 | 0 | 1 | none | — | 0 | 1 | 1.0 | 2 | 0 | 140
tutorial_first_contact_001 | 2 | 1 | 1/1 | 1 | 0 | none | — | 0 | 0 | 0.0 | 1 | — | 0
two_arrivals_one_runway_001 | 2 | 2 | 2/0 | 0 | 0 | none | — | 0 | 1 | 1.0 | 2 | 180 | 120
wind_change_runway_switch_001 | 2 | 1 | 1/1 | 1 | 0 | wind_change | 15 | 0 | 0 | 0.0 | 1 | — | 0
wind_shift_active_final_queued_departure_001 | 2 | 1 | 1/1 | 1 | 0 | wind_change | 10 | 0 | 0 | 0.0 | 1 | — | 0

![Sampled conflict episodes](exposure.svg)

## Sensitivity

Sums across fixtures. Open counts episodes still active at the final sample.

Requested s | initial_pairs | future_pairs | edges | episodes | open_episodes | pair_seconds | truncated
--- | --- | --- | --- | --- | --- | --- | ---
60 | 2 | 1 | 3 | 3 | 3 | 165 | 0
120 | 2 | 2 | 4 | 4 | 3 | 305 | 0
300 | 2 | 3 | 5 | 5 | 2 | 685 | 0
600 | 2 | 3 | 5 | 5 | 2 | 1285 | 0

## Feature ranks

Upper and lower triangles use the same scenarios. See correlations.csv for sample counts.

Feature | aircraft | queue_length | occupied | restricted_zones | disruptions | edges | density | largest_component | initial_pairs | future_pairs | pair_seconds
--- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | ---
aircraft | 1.0 | 0.5505 | 0.0436 | -0.3876 | 0.4801 | 0.1713 | -0.2203 | 0.1713 | 0.0436 | 0.1664 | 0.1447
queue_length | 0.5505 | 1.0 | -0.1682 | -0.3611 | 0.6246 | -0.1714 | -0.4943 | -0.1714 | -0.1682 | -0.0611 | -0.1991
occupied | 0.0436 | -0.1682 | 1.0 | -0.0976 | 0.0476 | 0.5606 | 0.5572 | 0.5606 | 0.4286 | 0.3026 | 0.4984
restricted_zones | -0.3876 | -0.3611 | -0.0976 | 1.0 | -0.2277 | -0.1741 | — | -0.1741 | -0.0976 | -0.124 | -0.1703
disruptions | 0.4801 | 0.6246 | 0.0476 | -0.2277 | 1.0 | -0.051 | -0.3084 | -0.051 | 0.0476 | -0.1009 | -0.0498
edges | 0.1713 | -0.1714 | 0.5606 | -0.1741 | -0.051 | 1.0 | 0.9723 | 1.0 | 0.5606 | 0.7125 | 0.978
density | -0.2203 | -0.4943 | 0.5572 | — | -0.3084 | 0.9723 | 1.0 | 0.9723 | 0.5572 | 0.6456 | 0.955
largest_component | 0.1713 | -0.1714 | 0.5606 | -0.1741 | -0.051 | 1.0 | 0.9723 | 1.0 | 0.5606 | 0.7125 | 0.978
initial_pairs | 0.0436 | -0.1682 | 0.4286 | -0.0976 | 0.0476 | 0.5606 | 0.5572 | 0.5606 | 1.0 | -0.1816 | 0.6978
future_pairs | 0.1664 | -0.0611 | 0.3026 | -0.124 | -0.1009 | 0.7125 | 0.6456 | 0.7125 | -0.1816 | 1.0 | 0.5702
pair_seconds | 0.1447 | -0.1991 | 0.4984 | -0.1703 | -0.0498 | 0.978 | 0.955 | 0.978 | 0.6978 | 0.5702 | 1.0

## Evaluation v1

![Grouped completion scatter](completion.svg)
### Group 1 · heuristic-v1

{"name": "heuristic-v1", "version": 1} at 0bccda8d9c452ba48e0c3917df19d4829b223132, every tick, 5 s/tick, limit 300 ticks. 16 scenarios.

Spearman ρ with completion, timeout, incidents and commands. See correlations.csv for all endpoints.

Feature | Completion | Timeout | Incidents | Issued
--- | --- | --- | --- | ---
aircraft | 0.09 | 0.3928 | 0.4404 | 0.697
queue_length | 0.4424 | -0.1922 | 0.1667 | 0.3495
occupied | -0.2315 | 0.1429 | 0.4324 | 0.1355
restricted_zones | -0.3163 | 0.0976 | -0.1969 | -0.0926
disruptions | 0.0421 | 0.3333 | 0.3844 | 0.5873
edges | -0.0601 | 0.2548 | 0.5143 | 0.4029
density | -0.1575 | 0.2219 | 0.4584 | 0.1959
largest_component | -0.0601 | 0.2548 | 0.5143 | 0.4029
initial_pairs | -0.2315 | 0.1429 | 0.4324 | 0.2711
future_pairs | 0.1248 | 0.1816 | 0.2443 | 0.2488
pair_seconds | -0.0789 | 0.2492 | 0.5344 | 0.398

### Group 2 · noop

{"name": "noop"} at 0bccda8d9c452ba48e0c3917df19d4829b223132, every tick, 5 s/tick, limit 300 ticks. 16 scenarios.

Spearman ρ with completion, timeout, incidents and commands. See correlations.csv for all endpoints.

Feature | Completion | Timeout | Incidents | Issued
--- | --- | --- | --- | ---
aircraft | — | — | 0.2683 | —
queue_length | — | — | -0.0985 | —
occupied | — | — | 0.488 | —
restricted_zones | — | — | -0.2 | —
disruptions | — | — | 0.0976 | —
edges | — | — | 0.8704 | —
density | — | — | 0.8303 | —
largest_component | — | — | 0.8704 | —
initial_pairs | — | — | 0.488 | —
future_pairs | — | — | 0.6202 | —
pair_seconds | — | — | 0.8513 | —

### Group 3 · random

{"name": "random", "seed": 0} at 0bccda8d9c452ba48e0c3917df19d4829b223132, every tick, 5 s/tick, limit 300 ticks. 16 scenarios.

Spearman ρ with completion, timeout, incidents and commands. See correlations.csv for all endpoints.

Feature | Completion | Timeout | Incidents | Issued
--- | --- | --- | --- | ---
aircraft | — | — | 0.3657 | —
queue_length | — | — | 0.1006 | —
occupied | — | — | 0.504 | —
restricted_zones | — | — | -0.1721 | —
disruptions | — | — | 0.252 | —
edges | — | — | 0.7191 | —
density | — | — | 0.5835 | —
largest_component | — | — | 0.7191 | —
initial_pairs | — | — | 0.6299 | —
future_pairs | — | — | 0.3203 | —
pair_seconds | — | — | 0.7253 | —

### Group 4 · reference

{"name": "reference", "version": 1} at 0bccda8d9c452ba48e0c3917df19d4829b223132, every tick, 5 s/tick, limit 300 ticks. 16 scenarios.

Spearman ρ with completion, timeout, incidents and commands. See correlations.csv for all endpoints.

Feature | Completion | Timeout | Incidents | Issued
--- | --- | --- | --- | ---
aircraft | 0.4879 | -0.4667 | 0.0436 | 0.8384
queue_length | 0.289 | -0.2569 | -0.1682 | 0.2152
occupied | -0.1895 | 0.2182 | 0.4286 | -0.1238
restricted_zones | -0.5547 | 0.4472 | -0.0976 | -0.3665
disruptions | -0.0361 | 0.0727 | 0.0476 | 0.1788
edges | 0.0966 | -0.0778 | 0.5606 | 0.1178
density | -0.0281 | 0.0281 | 0.5572 | -0.1761
largest_component | 0.0966 | -0.0778 | 0.5606 | 0.1178
initial_pairs | -0.1895 | 0.2182 | 1.0 | 0.0825
future_pairs | 0.2752 | -0.2774 | -0.1816 | 0.0699
pair_seconds | 0.059 | -0.0381 | 0.6978 | 0.135
