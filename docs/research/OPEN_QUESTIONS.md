# Questions for the research design

## Before using these results to rank policies

1. **What counts as completing a mission?** V1 uses one goal per aircraft, landing or handoff. Should the contract also require exit, procedure constraints, emergency deadlines, holding instructions, an explicit runway switch or a safe diversion? Which scenarios should enter a scored suite while those actions are unavailable?
2. **How should safety affect comparisons?** Decide whether to use admissibility thresholds, a set of trade-offs or a ranking rule. Decide how to treat inherited violations, severity, simultaneous losses, sampled duration and differing exposure. No new weights have been chosen.
3. **What ends an episode?** Batch continues after a loss until all traffic is terminal or time runs out. Live stops immediately on a loss. Decide how to handle post-handoff observation, partial failures, abandonment, deadlines and censored delays in a common protocol.
4. **What is the comparison budget?** A decision-point signal provides useful information and changes the number of calls. A fixed cadence also allows different total calls when durations differ. Specify allowable observations, decision opportunities, latency and compute budgets before comparing architectures.
5. **Which tasks and seeds support generalization claims?** Define scenario families, held-out cases, traffic load, disturbance distributions, replications and uncertainty estimates. The current 16 fixed fixtures support regression and diagnosis. They do not establish a capacity curve.

## Subsequent work

- Decide how to calibrate arrival and departure references, define feasible timing windows and measure avoidable delay. Only the tutorial provides ideal times.
- Decide whether to enforce reciprocal approach protection, polygon clearance throughout a path, procedural limits, auto-release of indefinite occupancy and delayed command revalidation. Version changed rules and fixtures explicitly.
- Decide which private state, alerts and command feedback each controller may see. Specify how live, human, classical and learned controllers share the same information contract.
- Define clock behavior for wall time, virtual latency, paused time, interruption and agent-controlled scheduling. Then address control ownership, negotiated transfers, message delivery and shared or private memory. External model choice, training and institutional learning remain outside Phase 0.
