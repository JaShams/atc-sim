# Baseline experiments

Each policy starts fresh in each of 16 unchanged JSON files, in filename order, with a budget of 300 five-second intervals. Results are totals except for the arithmetic mean of 16 legacy scores. Each scenario appears once. These are deterministic regression observations on a small fixed suite, without statistical estimates of generalization.

## Before and after

The starting checkout `03646d1` was a clean radar branch with 149 passing Python tests. It lacked upstream approach and handoff changes. Its heuristic had mean 65.45, no landings and two rejections. We fetched the repository's current main, verified that it matched `72a76807c744ab200faf6f727772ef1c512df05b`, and based the research branch and comparison on that revision. All 159 original tests passed there. We independently reproduced the supplied 48-run audit and repeated it from an archive.

| Revision and controller | Mean score | Landings | Legacy departures | Invalid | Separation pair-ticks | At tick limit |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Before · no-op | 57.00 | 0 | 2 | 0 | 670 | 16 |
| After · no-op | 57.00 | 0 | 2 | 0 | 670 | 16 |
| Before · random | 63.50 | 0 | 2 | 0 | 125 | 16 |
| After · random | 57.75 | 0 | 2 | 71 | 125 | 16 |
| Before · heuristic | 60.03 | 4 | 13 | 63 | 211 | 14 |
| After · heuristic v1 | 60.03 | 4 | 13 | 63 | 211 | 14 |
| After · reference v1 | 102.66 | 22 | 12 | 0 | 6 | 4 |

Legacy score arithmetic is unchanged. The random policy still samples all callsigns. Its 71 commands to a failed aircraft in `low_fuel_mixed_traffic_priority_001` are now rejected as `terminal_aircraft`. That episode's score changed from 92 to zero. Corrected conflict alerts added one heuristic call in `runway_occupied_goaround_001` (24 to 25). All other shared compact summary fields match. The original heuristic code and all scenario hashes are unchanged. The reference runs every tick by default. The other three controllers use decision points by default.

## Raw measurements after the rework

| Policy | Calls | Completed / 38 | Failed | Outstanding | Fresh takeoffs | Handoffs | Separation incidents | Pair-seconds | Emergency landings / 5 | Timeouts |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| No-op | 3,853 | 0 | 2 | 36 | 0 | 0 | 6 | 3,350 | 0 | 16 |
| Random | 3,609 | 0 | 1 | 37 | 0 | 0 | 10 | 625 | 0 | 16 |
| Heuristic v1 | 1,482 | 13 | 4 | 21 | 11 | 9 | 8 | 1,065 | 1 | 14 |
| Reference v1 | 2,859 | 34 | 0 | 4 | 10 | 12 | 2 | 30 | 5 | 4 |

Under [v1](METRICS.md) each arrival needs a landing and each departure needs a handoff. Waiting departures must also take off to reach handoff. The two legacy no-op departures were already rolling or airborne at initialization. No-op achieved zero fresh runway operations. The reference completed 32 runway operations. None of the four controllers caused a recorded incursion. Each baseline except the reference entered the restricted polygon once.

The heuristic's 1,065 pair-seconds exceed 211 × 5 by ten seconds. The new interval samples include an immediate takeoff roll in two episodes where legacy sampling precedes commands. The reference's two incidents were present at initialization. The totals reflect different exposure durations and different numbers of control opportunities. A score over 100 is possible. There is no new weighted score.

**Schedule control.** With `--interval-ticks 1` for all four controllers, calls were 4,800, 4,800, 4,359 and 2,859 respectively. All mission counts, separation totals and rejection counts in these tables remained the same. The random legacy mean changed to 57.47. The heuristic still depends on the contents of decision points even when called more often. Its 63 rejections were all `arrival_too_close`. See the [scenario audit](SCENARIO_AUDIT.md) for mechanisms.

## Reproduce from the repository root

Verified in Ubuntu 24.04 on WSL with Python 3.12.3, pytest 9.0.3, Ruff 0.15.12, mypy 2.0.0, Node 22.17.0 and the locked JavaScript dependencies. A fresh environment can be prepared with `python3 -m venv .venv` and `.venv/bin/python -m pip install -e 'atc-benchmark[dev,live]'`. No model credentials or inference calls are required.

```bash
set -e
source .venv/bin/activate
python scripts/check.py

# Historical package in isolation, keeping the current working tree intact.
base=$(mktemp -d)
git archive 72a76807c744ab200faf6f727772ef1c512df05b atc-benchmark | tar -x -C "$base"
PYTHONPATH="$base/atc-benchmark/src" python -m atc_benchmark.runner.batch_evaluate \
  --agents noop,random,heuristic --max-ticks 300 --output-dir "$base/before"
python scripts/summarize.py "$base/before" --csv "$base/before.csv"
cmp "$base/before.csv" docs/research/before.csv

# Default schedules, including deterministic verification of all 64 episodes.
out=outputs/research
python -m atc_benchmark.runner.batch_evaluate --agents noop,random,heuristic,reference \
  --max-ticks 300 --output-dir "$out/default"
python scripts/summarize.py "$out/default" --verify --csv "$out/after.csv"
cmp "$out/after.csv" docs/research/after.csv

# Same cadence across all policies.
python -m atc_benchmark.runner.batch_evaluate --agents noop,random,heuristic-v1,reference \
  --interval-ticks 1 --max-ticks 300 --output-dir "$out/periodic"
python scripts/summarize.py "$out/periodic" --verify --csv "$out/periodic.csv"
cmp "$out/periodic.csv" docs/research/periodic.csv

# One episode can also be verified independently.
python -m atc_benchmark.runner.replay scenarios/holding_stack_001.json \
  "$out/default/reference/traces/holding_stack_001.jsonl" \
  "$out/default/reference/scores/holding_stack_001.json"
```

The three committed CSVs contain per-episode scenario hashes, invocations, ticks and outcomes. The archive command checks the historical package without changing branches. JSONL and full score artifacts stay in ignored output directories. The default batch was repeated at `0bccda8` and `7b3cc8d` with different Python hash seeds (42 and 119). The CSVs and all 64 JSONL files matched byte for byte. The default and periodic sets each passed full replay. Runtime timestamps, platform and Git metadata vary across runs. For viewer checks use `npm ci` on a fresh checkout, then `npm run build` and `npm run test:e2e` with Chrome available.

## Range checks

34 of 64 default runs failed at least one scenario expectation. The no-op and random controllers passed eight cases each, and the heuristic and reference passed seven each. The metadata has no controller binding. Treat it as a diagnostic. `runway_incursion_avoided_count` is undefined in the occupancy emergency, and `wind_change_response_latency_sec` is null in the switch case. Report these explicitly alongside out-of-range values. The short smoke run in `scripts/check.py` also reports expected range failures at its two-tick horizon.

The summary includes `expected_baseline_errors`, `expected_baseline_pass` and a batch failure count. Add `--strict-ranges` to return a nonzero exit after writing results. With no declared ranges the pass field is null. Missing, null, nonnumeric or nonfinite measurements and invalid bounds fail declared checks. Legacy names and nested paths such as `evaluation.mission.completed` are supported.
