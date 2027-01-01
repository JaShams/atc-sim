# ATC Sim research

**Under what conditions does a group of agents outperform a single agent given equivalent resources?**

Change one independent variable at a time. Before comparing organizations, establish whether a single controller can complete a measurable task safely.

## Experiment 001

**Hypothesis.** One controller can land both arrivals safely within 1,500 simulated seconds. A completion objective should distinguish that trajectory from passive or incomplete runs even when legacy points are high.

**Independent variable.** Controller implementation. The existing reference controller serves as a feasibility check. The mock LLM checks integration only.

**Controls.** [Configuration](atc-benchmark/experiments/001.json) and [unchanged scenario](atc-benchmark/scenarios/two_arrivals_one_runway_001.json). One airport, runway 09, one controller. ARR1 starts 12 NM west at 2,600 ft and 170 kt. ARR2 starts 16 NM west at 3,400 ft and 190 kt. Both head east. The faster follower closes a 4 NM gap with only 800 ft of vertical separation. All runs use the [standard observation and commands](ARCHITECTURE.md), five-second ticks and observation intervals, paused inference, a 1,500-second limit, participant seed 42 where applicable and effective simulator delay seed 0.

**Criterion.** `arrival_completion_v1` requires both initial arrivals landed by the deadline, zero separation incidents and zero runway incursions. The simulator flags this pair when horizontal distance is below 3 NM **and** vertical separation below 1,000 ft. Legacy points play no part.

## Results

| Controller | Landed / incomplete | Incidents | Violation s | Min NM | Commands | Calls | End (s) | Success |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | --- | --- |
| No-op | 0 / 2 | 1 | 1,085 | 0.000 | 0 | 300 | Timeout 1,500 | No |
| Random | 0 / 2 | 3 | 295 | 0.252 | 300 | 300 | Timeout 1,500 | No |
| Heuristic v1 | 1 / 1 | 1 | 60 | 2.694 | 300 | 300 | Timeout 1,500 | No |
| Reference | 2 / 0 | 0 | 0 | 3.972 | 8 | 126 | Completed 630 | Yes |
| Mock LLM, empty actions | 0 / 2 | 1 | 1,085 | 0.000 | 0 | 300 | Timeout 1,500 | No |

All runs expected two arrivals and recorded zero invalid commands, zero incursions and 800 ft minimum vertical separation. Minima are independent. Incomplete missions have null completion time. Repeated runs reproduced all operational metrics.

The reference controller cleared ARR1 and assigned ARR2 6,000 ft at time zero, then vectored ARR2 around a circuit. ARR1 landed at 240 s. ARR2 received landing clearance at 485 s and landed at 630 s. This establishes feasibility without changing physics or safety rules.

The original heuristic cleared ARR1 at zero and ARR2 at 20 s. From 165 s it repeatedly assigned the lead aircraft its existing 090° heading. Separation was lost from 180 to 240 s. At 240 s it sent ARR2 around because the runway was occupied. It issued only explicit no-ops afterward. The random controller only chooses heading or speed, so it cannot issue a landing clearance.

## Reproduce in WSL

From the repository root, with a Python 3.10+ virtual environment active, run

```bash
python -m pip install -e './atc-benchmark[dev]'
python scripts/check.py
cd atc-benchmark
for agent in noop random heuristic reference; do
  atc-experiment experiments/001.json --agent "$agent"
done
ATC_LLM_MOCK_RESPONSE='{"actions":[]}' atc-experiment experiments/001.json --agent llm
```

Each command prints a new directory under `outputs/experiment_001/` containing `manifest.json`, `trace.jsonl` and `metrics.json`. Run `atc-experiment --reevaluate outputs/experiment_001/<run_id>` with the printed directory to compute metrics from the first two files alone. Compare metrics, excluding directory IDs and manifest timestamps. The mock command needs no credentials. Without the mock setting the LLM adapter uses its configured HTTP backend.

## Measurement limits and audit

- Sample initial, post-command and end-of-tick states. Each transition into conflict for a pair starts an incident. Charge one tick per conflicting interval start and no extra time for the terminal sample. Short conflicts between samples can be missed and boundaries are quantized. The simulator's runway events and landing model define the physical outcomes.
- Legacy scoring multiplies penalties by conflicting samples. A diagnostic no-op run counted 217 at five-second ticks and 108 at ten seconds for one incident. Keep physics cadence fixed in comparisons.
- Legacy trigger scheduling produced zero calls and 100 points for no-op on both `holding_stack_001` and `procedure_arrival_star_001`. The default random run on this experiment's scenario also earned 100 with neither aircraft landed. Incomplete traffic can therefore appear successful under legacy scoring.
- Phase 0 already fixed missing final states for positive-length runs and reports missing baseline metrics. No hardcoded temporary paths were found in Python tests. Legacy zero-tick runs store terminal data only in the score. The two-tick batch smoke check still misses 16 of 48 legacy ranges. Review those ranges separately.
- One scenario and one random seed establish feasibility only. The mock supplies no evidence about model ability. No group comparison or real-world safety claim follows.

## History and open questions

- [Phase 0](docs/research/REPORT.md) at `fbe261c` introduced periodic execution, raw metrics, replay and a reference controller.
- Experiment 001 confirmed single-controller feasibility and repeatable offline measurement. The original heuristic failed. No controller tuning was performed.

**Future research backlog.** These questions are outside the current implementation.

- Individual capacity — how much traffic can one controller handle reliably?
- Temporal intelligence — can controllers anticipate conflicts before alerts?
- Observation frequency — how much does cadence matter at fixed physics resolution?
- Continuous operation — does performance degrade over long shifts?
- Multi-agent coordination — when do handoffs offset coordination costs?
- Organizational scaling — how should equal compute and communication budgets be defined?
- Institutional learning — can lessons transfer across episodes without leaking test scenarios?
