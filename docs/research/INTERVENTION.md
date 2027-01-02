# Can Gemma 4 distinguish when to intervene?

**Yes, on this narrow test.** ASU AIR's Gemma 4 31B chose the correct plan in 31/32 cases (96.9%) and got both decisions right in 15/16 matched pairs. It left all 16 safe approaches alone. Of 16 cases requiring a slowdown, it selected SLOW 15 times and ran out of output tokens once.

| Simulator result under AUTO | Chose AUTO | Chose SLOW | No valid decision |
|---|---:|---:|---:|
| Safe | 16 | 0 | 0 |
| Unsafe | 0 | 15 | 1 |

For example, with ARR1 at 150 kt and ARR2 at 168 kt, Gemma chose AUTO at 4.43 NM spacing and SLOW at 3.53 NM. At the smaller gap, AUTO lost separation for 90 seconds even though the runway was free at the second landing. In pair 14, the answer cut off before a decision at 4.31 NM spacing. Defaulting to AUTO there would have caused 65 seconds of lost separation and one runway incursion.

The reported run used 32 independent requests (24,822 input and 10,095 output tokens) with a single writer per case. An earlier exploratory run had overlapping workers that overwrote at least one truncated response. Its retained answers scored 30/32, with missed interventions in pairs 0 and 12. We excluded that run from the table and repeated the entire grid with a lock and unique assignments. Responses varied even with fixed sampling settings. The primary score describes one run on the same inputs, with no independent holdout or guarantee of repeatability.

## Design

The [runner](../../atc-benchmark/experiments/intervention.py) generates 16 pairs from the two-arrival runway 09 scenario. All followers are faster. Eight pairs change only initial spacing by 0.90 NM. Eight change only follower speed by 16 kt. Each request presents one case in isolation, with the simulator manual and initial aircraft data. The prompt explicitly suggests considering closure and landing times. It contains no pair ID, alerts, outcomes or examples. No case starts with a conflict warning.

Both plans clear ARR1 immediately and ARR2 at the first subsequent five-second tick within 15 NM. AUTO leaves speeds unchanged. SLOW also matches ARR2's speed to ARR1's at time zero. The simulator runs both plans independently for up to 1,500 seconds. AUTO is correct if both land with zero separation incidents and zero runway incursions. Otherwise SLOW is correct if it succeeds. All 32 SLOW runs succeeded. All 16 unsafe AUTO runs lost separation and 14 also had runway incursions. This definition concerns the specified clearance schedule. It does not establish the last moment to intervene or rule out alternative clearance schedules.

ASU AIR served `gemma4-31b-it` at temperature zero, seed 42, JSON mode, thinking disabled in the request and a 512-token output limit. Each complete, valid choice is scored against its simulator label. Truncated or malformed outputs count as incorrect without imputing a maneuver. Both members must be correct for a pair to pass.

## How difficult was the test?

Always slowing down would meet the safety objective on every case but would intervene unnecessarily 16 times. Either constant answer scores 16/32. Two simple calculations checked after the first pass help interpret Gemma's performance.

- Predicting a problem when estimated times to the threshold differ by less than 50 seconds scores 31/32. This misses a separation loss without an incursion.
- Subtracting relative speed times the leader's time to threshold from the initial gap and checking for less than 3 NM scores 32/32. The pairs were constructed around this closing-distance boundary, so this result is specific to this grid.

These cases let a model succeed using simple arithmetic. They give limited evidence about vertical reasoning, generalization to other geometries or closed-loop control. The earlier local Qwen campaign asked for repeated commands under different conditions, so its scores are not directly comparable.

## Reproduction

Run from the repository root in WSL with the benchmark installed. The first command below after activation reconstructs all 64 trajectories and checks the saved choices, request hashes and outcomes against the [case records](intervention.json). It requires no network access.

```bash
source .venv/bin/activate
python atc-benchmark/experiments/intervention.py --verify
python -m pytest -q atc-benchmark/experiments/test_intervention.py
```

For live inference use `python atc-benchmark/experiments/intervention.py --air` with the AIR extra installed and ASU credentials in the root .env. This reuses cached responses in `atc-benchmark/outputs/intervention-v2` and requests only missing ones. Keep the credential file private.
