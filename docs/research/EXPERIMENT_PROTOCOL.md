# Individual pilot protocol v1

Exploratory, one episode per distinct cell. No significance tests or repeated deterministic sampling. Controls are experiments/001.json, its aircraft, physics, paused clock, standard projection and arrival_completion_v1. Success means both land by 1500 s with zero incidents and incursions. Preserve incomplete episodes separately. No tuned prompt or scenario substitutions. Confirmatory work requires fresh cases.

| Stage | Question and directional hypothesis | Change and maximum new calls |
|---|---|---|
|001A|Do deterministic policies reproduce the published table? Expect exact agreement at reported precision.|Four unchanged policies, zero inference|
|001B|Can a briefed stateless model succeed? Predict safe completion.|Local model, 5 s, no history, 300|
|001C|What precedes failure? Expect repeated commands or missed alerts.|Offline comparison only, zero|
|002|Do fewer opportunities reduce repeats at a cost in missed interventions?|Reuse B, then 10/15/30/60 s, 325 total. Only cadence field changes in briefing.|
|003|Does history improve safe completion?|Reuse B, then 1/5/10 prior views and submitted actions, 5 s, 900. No feedback or extra calls.|
|004|Does competence transfer? Expect successes to persist across single changes.|Three held-out deltas from development, reference feasibility first. Stateless and preselected one-step history, 5 s, 1800. See amendment below.|
|005|Does safe completion fall as simultaneous load rises?|Gated by gate.json. Retain successful controller, 5 s, extend a fixed initial stream one aircraft at a time. Validate all deadlines before inference. Up to 1200 new calls.|

**Protocol amendment before held-out inference.** The initial protocol imposed a development-success gate on 004. After unsafe development runs through history five, while history ten was in progress, removed this extra restriction to cover the requested paired evaluation. If development fails, test whether the failure recurs. A held-out success alone cannot establish transfer of a demonstrated skill. No change to scenarios, model, history selection, prompt, metrics or capacity gate. Treat results as exploratory.

Planning estimates based on prior stages, excluding retries. B at 300 calls about 655k tokens and 18 min warm. 002 at 65 calls about 148k tokens and 3.5 min. 003 at 177 calls about 1.6M tokens and 30–60 min. 004 at roughly 360 calls about 1.04M tokens and 22 min, with up to 1800 calls, about 5.2M tokens and 110 min if all time out at similar per-call costs. These are estimates, not stopping criteria.

Use local Ollama only. Calibrate on three development views outside trials. Estimate before stages using measured calls, token counts and wall time. Limit all requests including calibration and retries to 10000 and 43200 active seconds. Retry transport once, stop on persistent backend errors or repeated malformed output. Retain original requests' outcomes. Distinguish invalid actions from malformed envelopes. Compare mission first, then landings, safety, timing, commands and compute separately. No equal compute claim. Only observed deviations and sufficient bounds establish failure, divergence from reference alone does not.
