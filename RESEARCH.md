# ATC Sim research

**Under what conditions does a group of agents outperform a single agent given equivalent resources?**

Change one independent variable at a time. Before comparing organizations, establish whether a single controller can complete a measurable task safely.

## DeepSeek workload and geometry · ASU AIR

[DeepSeek V4.1 Flash passed all four five-aircraft cases and three of four six-aircraft cases](docs/research/AIR_WORKLOAD.md). The original six-aircraft loss of separation did not recur in three new starting geometries. Each configuration was tested once.

## Autonomous intervention · ASU AIR

[Gemma 4 31B safely completed 7/32 missions](docs/research/AUTONOMOUS.md), including 3/16 requiring intervention under the original clearance schedule. Its first speed command worked in 14/16 intervention cases when scripted clearances handled landing. Gemma also maneuvered in every case where the original clearance schedule alone worked.

## Intervention decision · ASU AIR

[Gemma 4 31B chose correctly in 31 of 32 cases](docs/research/INTERVENTION.md). It recognized all 16 cases where automatic guidance sufficed and selected a slowdown in 15 of 16 cases requiring intervention. One response was truncated. A simple closing-distance calculation scored 32/32. This measures a single choice between fixed plans, separate from the closed-loop campaign below.

## Individual controller campaign · decision record

**Keep the next experiment at two aircraft.** The local Qwen 3.5 9B controller failed all eight development configurations. Each lost separation for 60 simulated seconds. Both stateless and one-step controllers passed the slower-follower and wider-spacing cases and failed the altered-altitude case. Replaying only their landing clearances reproduced all six held-out flight paths. Safe completion on these cases does not establish reliable conflict resolution.

| Stage | Evidence and decision |
|---|---|
|001A|Four deterministic policies reproduced the table below before any changes. Reference passed at 630 s.|
|001B–C|Stateless pilot, 59 calls, 105 commands, 21 rejected. Both landed by 295 s. First loss at 180 s despite warning at 165 s.|
|002|Every interval from 5 to 60 s tested in the protocol gave the same violation. Calls ranged from 5 to 59.|
|003|One and five prior views reduced rejections without improving safety. Ten ended in an unrecovered go-around and simulation timeout.|
|004|Three frozen single-field variations, all reference-feasible. Four safe outcomes in six exploratory model episodes. The [protocol amendment](docs/research/EXPERIMENT_PROTOCOL.md) removed an extra development-success prerequisite before held-out inference.|
|005|Deferred. The original feasible two-arrival task remains unsolved by the model. No group experiments.|

Fourteen unique model episodes plus three calibration calls used **911 requests, 6,205,570 input tokens, 27,470 output tokens and 5,787.283 active seconds**. No paid inference. All model traces passed offline reconstruction. These are one-shot results. Next, contrast fresh cases requiring intervention with matched cases where clearance alone suffices.

[Consolidated report](docs/research/FINDINGS.md) · [Cost chart](docs/research/pilot.svg) · [Results JSON](docs/research/aggregate.json) · [Configuration](docs/research/MODEL_CONFIGURATION.md) · [Limitations](docs/research/LIMITATIONS.md)

### Reproduce or resume locally

Branch `research/individual-competence` starts at d7ae501. Protocol and briefing freeze 0a931f8, runner afa98ff, tests and analysis 3e50130, replay b50f2e9, chart 262f07b, amendment fdc6df8, diagnostics 3585edb and b0d18b9. These are the original local run revisions. The PR reapplies the campaign to main after the squash merge of #59. Use git log --oneline c49460a..HEAD on the PR branch for the corresponding commits. Repository check passed scenario validation, 226 tests, Ruff and mypy. Legacy smoke limitations remain below.

In WSL from repository root with the existing environment and pinned Ollama model, run the following. Skip the deterministic loop if the verification directories already exist. The model stages reuse completed cells. With no checkpoints they perform actual local inference.

```bash
source .venv/bin/activate
python scripts/check.py
cd atc-benchmark
for agent in noop random heuristic reference; do
  atc-experiment experiments/001.json --agent "$agent" --output-dir outputs/verification
done
for stage in verify calibration pilot frequency memory transfer; do
  python experiments/campaign.py "$stage" || break
done
python experiments/audit.py
python experiments/analyze.py
python experiments/chart.py
python experiments/clearance_check.py
atc-experiment --reevaluate outputs/individual-v1/dev-5-0
```

Large files stay in ignored `atc-benchmark/outputs/individual-v1/`. Representative replay directories include `reference-dev` (safe deterministic), `speed-5-0` (safe model), `dev-5-0` (unsafe completion) and `dev-5-10` (timeout). Keep manifest, briefing, scenario and trace together with the request journal for offline audit.

## Workload and topology experiments

The reports retain the original experiment revisions for provenance. This series was cherry-picked onto main after the individual controller campaign, so the integration commits have different IDs.

[Experiment A · Workload characterization](docs/research/workload-characterization/README.md) profiles the 16 benchmark scenarios and compares their structure with periodic evaluation v1 results.

[Experiment B · Matched conflict topologies](docs/research/conflict-topology/README.md) varies conflict structure at fixed volume, timing and pair exposure.

[Experiment C · Controller outcomes](docs/research/topology-outcomes/README.md) compares four policies on the matched graphs and tests sensitivity to roster order and random seed.

[Experiment D · Counterbalanced topology comparisons](docs/research/topology-counterbalance/README.md) separates roster order, callsign assignment and horizontal orientation in matched controller runs.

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
