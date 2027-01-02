# Can larger models manage the closing pair?

This exploratory replication starts at the two-arrival entry test for [capacity experiment 005](../../atc-benchmark/experiments/005_capacity/gate.json). A controller must land both aircraft safely in development and in at least two held-out cases before increasing traffic to three through six aircraft.

## Follow-up across starting geometries

DeepSeek V4.1 Flash passed all six new runs. Including the original observations, five arrivals passed in four of four geometries and six arrivals passed in three of four. The original loss of separation did not recur. Six aircraft is therefore feasible for this controller. One run per configuration leaves the reliability of each result uncertain.

| Starting geometry | Five arrivals, end time | Six arrivals, end time | Minimum horizontal distance, five / six | Commands, five / six |
|---|---:|---:|---:|---:|
| Original 4 NM inline | 770 s | Timeout at 1,500 s, 3 landed | 3.917 / 0.778 NM | 19 / 148 |
| Tight 3.5 NM inline | 670 s | 820 s | 3.139 / 3.375 NM | 21 / 58 |
| Wide 5 NM inline | 660 s | 975 s | 4.861 / 4.139 NM | 14 / 43 |
| Staggered 4 NM | 610 s | 1,110 s | 3.930 / 3.075 NM | 9 / 22 |

Every new six-aircraft run took longer and used more commands than its five-aircraft counterpart. Only the staggered six-aircraft run had a go-around or rejected command. DeepSeek sent ARR5 around at 570 s. ARR6 landed at 760 s, the simulator rejected one contradictory command at 900 s, and ARR5 landed at 1,110 s. All six new runs had zero separation incidents and runway incursions.

Each pair starts with ARR1 at (−12, 0) NM. Followers are spaced along the x-axis as listed. Staggered followers alternate y = +1.5 and −1.5 NM, starting with ARR2 at +1.5. The sixth aircraft extends the same first five. All other settings match the original runs. The equal-speed controller passed all six feasibility checks. The tight six-aircraft run retried one network timeout with the simulator paused. All 969 new decisions were replayed offline and scores matched. [Verified measurements and diagnostics](air_geometries.json)

The original 4 NM runs were reused. Repeat that exact six-aircraft case to distinguish run-to-run variation from sensitivity to geometry. To reproduce the new cases from the calibrated study, run `experiments/air.py deepseek-v4-1-flash CASE` with the Python environment below, using each combination of `load5_` or `load6_` and `tight`, `wide` or `staggered`. Run `../.venv/bin/python experiments/geometry_report.py` to verify all eight traces and rebuild the comparison.

## Original DeepSeek V4.1 Flash workload results

DeepSeek passed through five simultaneous arrivals. At six it lost separation for 75 seconds and landed only three. These are single episodes on one stream geometry. The first observed failure does not establish a general capacity limit. See [verified measurements](air_workload.json).

| Arrivals | Landed | Minimum NM | Commands | Rejected | End time (s) | Result |
|---:|---:|---:|---:|---:|---:|---|
| 2 | 2 | 3.778 | 5 | 0 | 395 | Pass |
| 3 | 3 | 3.889 | 10 | 0 | 550 | Pass |
| 4 | 4 | 3.083 | 7 | 0 | 515 | Pass |
| 5 | 5 | 3.917 | 19 | 0 | 770 | Pass |
| 6 | 3 | 0.778 | 148 | 24 | 1,500 | Separation loss and timeout |

At six arrivals, DeepSeek sent ARR3 and ARR4 around at 405 s. A conflict prediction appeared at 420 s. Rejections for contradictory commands began at 450 s. ARR4 and ARR5 lost separation at 510 s. ARR5 went around at 700 s. None of the three recovered. ARR1, ARR2 and ARR6 landed. No runway incursions occurred. All 300 responses were well formed, and all 24 rejections involved conflicting commands. The paired follow-up above tests whether this failure recurs.

## Two-aircraft results

DeepSeek V4.1 Flash passed all four cases. Both larger Qwen models maintained separation on the closing pair but failed to recover after sending the second aircraft around. Only DeepSeek qualified for higher traffic.

| Model | Case | Landed | Minimum NM | Rejected commands | End time (s) | Result |
|---|---|---:|---:|---:|---:|---|
| Local Qwen 3.5 9B | Original | 2 | 2.694 | 21 | 295 | Separation loss |
| AIR Qwen 3.5 27B | Original | 1 | 3.861 | 253 | 1,500 | Timeout |
| AIR Qwen 3.5 122B A10B | Original | 1 | 3.083 | 490 | 1,500 | Timeout |
| AIR DeepSeek V4.1 Flash | Original | 2 | 3.778 | 0 | 395 | Pass |
| AIR DeepSeek V4.1 Flash | ARR2 at 180 kt | 2 | 3.944 | 0 | 375 | Pass |
| AIR DeepSeek V4.1 Flash | ARR1 at 2,400 ft | 2 | 3.861 | 0 | 445 | Pass |
| AIR DeepSeek V4.1 Flash | ARR2 at −17 NM | 2 | 4.889 | 0 | 460 | Pass |

## What changed during the approach

The [local 9B baseline](FINDINGS.md) landed both aircraft in 295 seconds but lost separation for 60 seconds. Both larger Qwen models used speed control effectively and then interrupted a viable approach. The simulator kept flying both aircraft under automatic final guidance when given no further commands in the replays below.

| AIR model | First executed speed change for ARR2 | First go-around | Both landed safely if commands stopped just before that go-around |
|---|---|---:|---:|
| Qwen 3.5 27B | 140 kt at 25 s | 240 s | 405 s |
| Qwen 3.5 122B A10B | 150 kt at 165 s | 240 s | 325 s |

These are post hoc simulator replays. They test whether further commands were needed at that point. They do not count as model successes or establish that suppressing go-arounds in general would help. The 122B episode provides the clearest comparison. Its only executed commands before the go-around were two landing clearances and a speed reduction at the first warning. Replaying just those clearances reproduces the baseline's 60 seconds of separation loss.

DeepSeek cleared ARR1 at 0 s and ARR2 at 20 s. It reduced ARR2 to 150 kt at 40 s. In total it issued two clearances and three speed adjustments in 79 decisions. Both aircraft landed without a go-around. Replaying its clearances alone caused the same 60 seconds of separation loss as the 9B baseline. The speed changes made a measurable difference.

The 27B controller kept requesting clearance after ARR2 passed the runway. The 122B controller repeatedly issued multiple commands for ARR2 in the same decision. Of 490 rejections, 484 were for contradictory commands. Neither controller received explicit rejection feedback under the standard observation policy.

## Capacity design

Each extra arrival starts 4 NM behind the preceding arrival with ARR2's initial altitude, speed and heading. All start at time zero, so initial concurrency and the number of possible conflicts grow together. A feasibility controller sets every follower to 170 kt and clears each aircraft within 15 NM when the runway is free. It landed two through six aircraft safely in 325, 410, 495, 580 and 665 seconds respectively. The scorer checks the declared aircraft count in experiment 005 and retains the two-aircraft requirement in experiment 001.

## Reproduction

Use the project virtual environment in WSL with the optional `air` dependency. The repository root's untracked `.env` supplies `OPENAI_BASE_URL` and `OPENAI_API_KEY`. Run from `atc-benchmark` and substitute any of `qwen35-27b`, `qwen35-122b-a10b` and `deepseek-v4-1-flash`.

```sh
export PYTHONPATH=src
model=deepseek-v4-1-flash
../.venv/bin/python experiments/air.py "$model" calibration
../.venv/bin/python experiments/air.py "$model" dev
for case in speed altitude spacing load3 load4 load5 load6
do
    ../.venv/bin/python experiments/air.py "$model" "$case"
done
../.venv/bin/python experiments/air.py "$model" verify
```

All stages except verify use AIR when responses are missing. For the Qwen replication, omit the loop. Verification runs offline. It checks every prompt hash and trace transition, recomputes scores, then replays executed clearances alone and the command prefix before the first go-around. Qwen manifests, traces and journals are under `outputs/air-fp8-v1/<model>/`. Setup probes and the three-call calibrations are excluded.

The [individual pilot protocol](EXPERIMENT_PROTOCOL.md) supplies the original briefing, 5-second cadence, no history, standard observations, paused clock and 1,500-second deadline. The separate AIR replication requests JSON, temperature 0, seed 42, thinking disabled and 160 output tokens via a single user message. AIR returned FP8 Qwen model IDs and lists DeepSeek V4.1 Flash as MXFP4. DeepSeek uses reasoning_effort set to none. Its outputs are under `outputs/air-deepseek-v1/`. Serving stack, chat template, precision and model architecture differ from local Ollama. Each tested model and scenario combination gets one scored episode. The interrupted 397B run was excluded. Its calibration and scored opening differed on identical input, so the fixed seed did not ensure repeatability.
