# Individual controller campaign

[Research record](../../RESEARCH.md) · [Protocol](EXPERIMENT_PROTOCOL.md) · [Backend](MODEL_CONFIGURATION.md) · [Measurements](aggregate.json) · [Limits](LIMITATIONS.md)

## Decision

**Defer workload escalation and group experiments.** Qwen 3.5 9B landed both arrivals safely on two easier geometries. Neither tested controller handled the original closing conflict safely. The reference handled all four scenarios. The strongest explanation supported by replay is that automatic final guidance and initial spacing determined the observed paths once the model cleared both arrivals.

| Question | Evidence | Answer |
|---|---|---|
|1. Can the model operate the simulator?|Experimentally supported on these fixtures|Yes for some geometries. Zero of eight distinct development configurations passed.|
|2. How does it compare?|Experimentally supported|The stateless pilot landed two versus zero for no-op and random and one for heuristic. Only reference passed development.|
|3. What failed most often?|Experimentally supported|Ten unsafe episodes, each one 60 s separation loss. Invalid altitude led command rejections. One unrecovered go-around.|
|4. Does more frequent observation help?|Preliminary evidence|No observed safety gain. More commands and compute.|
|5. Does memory help?|Preliminary evidence|One prior view reduced invalid commands without changing paired outcomes. Ten prior views coincided with a timeout.|
|6. Does competence generalize?|Inconclusive|Both controllers passed two of three held-out cases. Development failure precludes a positive transfer claim.|
|7. Where does workload degradation begin?|Not yet evaluated|Only two-aircraft workloads tested.|
|8. How much computation?|Experimentally supported|911 local calls including calibration, 6,205,570 input and 27,470 output tokens, 5,787.283 client seconds. No paid API cost.|
|9. Which conclusions hold?|Experimentally supported|All 911 requests finished normally. Saved text reproduced the observations, actions and transitions. The same safety criterion separated safe from unsafe double landings.|
|10. What remains open?|Inconclusive|Reliability across samples, anticipation, effective intervention, causal effects of memory, scaling and equal-resource group comparisons.|

## 001A–C · development

The four pre-change runs at d7ae501 matched the [published table](../../RESEARCH.md#results) at reported precision including minima, incident duration and command counts. Reference took 630 s and eight commands. The model finished at 295 s but lost separation from 180 through the interval ending at 240 s, minimum 2.694 NM. Neither incurred a runway event of type runway_incursion. A faster finish under unsafe conditions fails the same criterion.

At zero the model cleared ARR1 and repeated ARR2's heading. Reference created vertical spacing from zero. At 5 s the first conflicting pair of instructions for ARR2 produced a rejection. At 25 s Qwen cleared ARR2 onto automatic final behind ARR1. This was legal. Neither choice alone establishes inevitable failure. The first visible prediction at 165 s warned of loss in 15 s. Qwen assigned ARR1 2400 ft and repeated ARR2 heading 090. Guidance controlled the descent. At 170 and 175 s it requested 300 ft, below the 1000 ft manual floor. No effective spacing intervention followed. At 180 s zero-incident success became impossible with 1320 s remaining. ARR1 landed at 240 s, ARR2 at 295 s. The reference's different path establishes feasibility, not a unique solution.

Of 105 pilot commands, 21 failed validation (16 altitude, four contradictory, one heading). Of 103 comparable same-aircraft submissions, 58 repeated the previous command. Three altitude target trend reversals, no speed assignments, one empty response list in 59 invocations, 52.5 commands per landing. Across 14 evaluation episodes 153 rejections comprised 108 invalid altitudes, 22 alignment failures, 18 contradictory entries, four invalid headings and one invalid go-around status. Zero malformed response envelopes, transport failures, retries or request timeouts. The single simulation timeout is distinct.

## 002 and 003 · one episode per row

![Measured safety and cost](pilot.svg)

| Interval s | Prior views | Calls | Commands | Rejected | Repeats | First observed prediction s | Input | Output | Peak input | Client s |
|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
|5|0|59|105|21|58|165|132311|2204|2436|191.86|
|10|0|30|52|11|27|170|67170|1098|2424|96.47|
|15|0|20|35|5|14|165|44817|728|2422|63.94|
|30|0|10|17|3|3|180|22311|347|2419|31.53|
|60|0|5|8|2|0|180|11119|159|2416|15.38|
|5|1|59|87|3|79|165|206249|1867|3895|231.78|
|5|5|59|103|4|85|165|487446|2068|9681|441.41|
|5|10|300|329|4|52|165|4201556|6850|16764|3358.85|

All eight lost separation for 60 s. The first seven landed both at 240 and 295 s. The 30 and 60 s schedules first showed a prediction at the loss boundary. Shorter cadences exposed advance warning without prevention. This comparison changes available compute. Memory adds prior views and proposals, including rejected attempts without explicit feedback. One and five steps increased repeat counts. The ten-step episode cost more per call and ran longer than projected. All prompts stayed under 24576 tokens.

At 240 s the ten-step controller sent ARR2 around and never re-cleared it. The trace contains 227 switches between opposite heading targets. By 1395 s even unrestricted descent at the simulator limit could not get from 3000 ft to below 300 ft in 105 s. ARR2 remained incomplete at 1500 s. This is observable non-recovery. The trace cannot establish whether the model understood the deadline or retained a plan.

## 004 · held-out pairs

Each case alters one initial field. Reference passed each. Both 5 s model variants produced the same outcomes within each pair. Counts and costs show stateless then one-step history. No incursions.

| Change | Reference s | Model landings | Min NM | Violation s | Finish s | Calls each | Rejections | Total tokens | Client s |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
|ARR2 speed 190 → 180 kt|645|2|3.347|0|310|62|29 / 7|136834 / 208873|213.92 / 228.63|
|ARR1 altitude 2600 → 2400 ft|630|2|2.694|60|295|59|19 / 3|134473 / 207532|203.75 / 225.64|
|ARR2 x −16 → −17 NM|640|2|3.694|0|310|62|31 / 11|138039 / 212443|207.96 / 248.86|

**Post hoc diagnostic.** [Replay](clearance_check.json) retained only executed landing clearances at their recorded times. All six held-out runs and the development runs with zero, one or five prior views matched every tick-end x, y and altitude exactly. The ten-step replay dropped the go-around and other commands, restoring two landings without fixing separation. This tests the realized trajectories only. Counterfactual observations were never submitted to Qwen.

## 005 · deferred

Zero new episodes and calls. Both controllers missed the development requirement in [the gate](../../atc-benchmark/experiments/005_capacity/gate.json). The two safe cases did not require corrective control beyond clearance timing. The next justified test is a fresh two-aircraft suite with paired geometries where early clearance alone either suffices or fails. Verify feasibility and freeze before testing. Keep the one-step comparison if testing validity costs. Do not expand until safe conflict resolution is reproducible.

A later capacity study should hold runway, cadence, service rules, target stream spacing and controller fixed, separately record initial concurrency, arrivals per minute, pair conflicts and runway occupancy, and report completion, delay where defined, commands per aircraft, safety and cost. Adding arrivals at time zero changes simultaneous load and potential pairs. Check deadline feasibility with explicit trajectories before attributing any saturation to the controller.
