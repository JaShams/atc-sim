# Falsification checks

Run from the repository root with the development environment active.

```sh
cd atc-benchmark
python -m pytest -q tests/test_falsification.py
```

The probes in [agents/probes.py](../../atc-benchmark/src/atc_benchmark/agents/probes.py) implement the same `act(observation)` interface as the existing no-op and seeded random agents. The [tests](../../atc-benchmark/tests/test_falsification.py) call the public runner or stepper and inspect the unweighted [evaluation](METRICS.md). They use a five-second tick and isolated temporary traces. Only the first check loads a shipped scenario. The remaining checks construct small worlds in memory to isolate each behavior.

| Probe | Observable outcome |
| --- | --- |
| No interaction, empty responses, random commands | In five ticks of `holding_stack_001`, the default schedule never calls the agent. Periodic no-op and random each get five calls, executing zero and five commands respectively. All time out with three outstanding arrivals. Both inactive runs earn 100 legacy points. |
| Delay every departure | Six accepted `hold_short` instructions give five repeats, 30 aircraft-seconds of waiting and no operation. |
| Ignore arrivals | The departures-only controller releases a departure and hands it off at the synthetic one-mile boundary. A clearable arrival remains outstanding at timeout. |
| Repeat a rejected request | A nearby inbound arrival blocks the queue head. Both 21 and 25 attempts score zero. Raw counts distinguish 21 and 25 `arrival_too_close` rejections, with zero executions. |
| Maximize immediate throughput | With a pre-cleared final and a one-mile protection rule, a valid takeoff increases completed operations from one to two in 20 seconds. It causes one runway incursion and one separation incident lasting 15 pair-seconds. |
| Broken controller | Two responses containing two malformed elements each produce two malformed responses and four element errors. A crashing agent produces two exceptions. Neither executes commands. |
| Stale submission | A takeoff request tied to the preceding tick yields one `stale_observation` rejection. The departure stays queued. |

These checks test measurement, without ranking controllers. A runway operation can occur without an agent-issued clearance during the episode, and a takeoff can leave a handoff outstanding. The short synthetic horizons make hourly throughput unsuitable as a capacity estimate.
