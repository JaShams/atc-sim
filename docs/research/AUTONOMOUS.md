# Autonomous control with Gemma 4 on ASU AIR

**Gemma independently completed 3 of 16 intervention cases.** In 11 more, it issued a useful speed change but failed to complete the approach. With the original scripted clearance policy handling both landings, its first speed change at the actual command time was sufficient in all 14 cases where it issued one.

| Earlier clearance-only outcome | Cases | Both landed safely | One landed by deadline | Cases with maneuvers | Rejected commands |
|---|---:|---:|---:|---:|---:|
| Lost separation | 16 | 3 | 13 | 16 | 51 |
| Safe | 16 | 4 | 12 | 16 | 53 |
| Total | 32 | 7 | 25 | 32 | 104 |

No separation incidents or runway incursions occurred under autonomous control. All 25 timeouts included a rejected clearance. Among 235 submitted commands the simulator rejected 30 invalid headings, 29 approaches above the altitude limit, 23 contradictory commands, 21 misaligned approaches and one clearance on an occupied runway. Seven failures reached the eight-decision cap. Some others scheduled the next decision at the deadline or stopped calling back.

## What worked

In case 9, Gemma cleared ARR1 at zero, slowed ARR2 to 120 kt at 100 seconds, assigned 2,000 ft at 300 seconds and cleared ARR2 at 330 seconds. Both landed by 475 seconds. The other successful intervention cases were 25 and 27. Case numbers are zero-based indices in the original shuffled grid.

Two offline checks separate command selection from approach management.

- Replaying only Gemma's executed landing clearances at their original times failed in all seven successes. The follower's clearance became invalid each time. Other commands mattered for those particular schedules.
- A post hoc replay kept only Gemma's first executed speed assignment at its original time and used the earlier scripted clearance policy. ARR1 was cleared immediately and ARR2 on the first subsequent eligible tick within 15 NM, deferring a clearance if it coincided with the speed command. All 14 intervention cases with speed assignments passed, including 11 autonomous failures. All 11 speed changes on the previously safe side also passed, though that baseline needed none. This assisted replay changes the trajectory and discards other commands. It cannot establish intent or attribute every failure to clearance timing alone.

## Method and limits

**Memory.** Each AIR request starts a fresh conversation. The controller sends the current state plus all earlier response texts and their simulated timestamps from that episode. It sends no earlier observation snapshots or explicit rejection messages. No history carries across cases. The recognition experiment uses one stateless request per case.

The [previous test](INTERVENTION.md) scored 31/32 choices between two supplied plans. This test measures full mission completion. The scores measure different abilities. A test reconstructs all 32 original request hashes from the scenario inputs. The [controller](../../atc-benchmark/experiments/autonomous.py) gave ASU AIR's gemma4-31b-it the simulator manual, mission, command syntax, current airport and aircraft state, alerts and its own previous submissions. It received no candidate plans, labels, example commands or earlier judgments. It chose all commands and observation times. No commands were repaired. Rejections were reflected in the next state without explicit error messages.

I used a limit of eight decisions per episode and five-second physics ticks. A missing or invalid next time defaults to the next tick. A null time ends requests. The simulator continues until completion or 1,500 seconds. The run used 203 AIR calls, all with normal stop reasons, temperature zero, seed 42 and a 512-token cap. Simulator agent invocations include waiting ticks. One run per case on this narrow grid cannot establish repeatability or performance with different feedback or decision budgets.

## Reproduce

[Recorded responses, commands and scores](autonomous.json) support offline verification. In WSL from the repository root run

```bash
source .venv/bin/activate
cd atc-benchmark
python experiments/autonomous.py --verify
python experiments/speed_replay.py
python -m pytest -q experiments/test_autonomous.py experiments/test_intervention.py
```

For live inference use `python experiments/autonomous.py --air` with the AIR extra and root .env configured. It reuses cached calls in `outputs/autonomous-v1`. The verification command rebuilds traces from published responses and checks request hashes, action records, metrics and clearance-only replays.
