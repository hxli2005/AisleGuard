# Draft reply to WareMax #48

**Unsent.** The contribution bundle is local. Attach the review archive or provide a public revision before posting.

---

I tested the margin and sample-count suggestions in [#48](https://github.com/darg-labs/waremax/issues/48), then evaluated an independent confirmation rule on unmodified WareMax 0.3.0 (`91f61d78`). The controller changes only the current robot assignment. I used the original registered simulator parameters, auction continuation, top-eight shortlist, 300 s horizon, routed reward and terminal service level.

The rule screens two resampled futures, locks one challenger, then compares it with delegation on fresh shared futures. It can stop after two agreeing pairs and otherwise uses up to eight fresh pairs, subject to the original per-decision branch cap. The 0.5-point margin is heuristic. The implementation reuses stateless delegation when the idle winner is certain and skips duplicate same-round choices only when equivalent to that delegation.

I selected on 2000–2009 and locked the code and configuration before running 1000–1029. The 30-seed results were as follows.

| Scenario | auction | committed causal | new | paired vs auction | paired vs causal |
|---|---:|---:|---:|---:|---:|
| MixedFleetTightPeak-v1 | 49.67 | 53.69 | 74.96 | +25.29 [18.85, 31.73] | +21.26 [16.22, 26.31] |
| MixedFleetTight-v1 | 75.49 | 84.80 | 90.01 | +14.52 [11.74, 17.29] | +5.21 [3.55, 6.87] |

Figures are percentages, then paired differences in percentage points with two-sided 95% t intervals. Peak used 431,784 branches across 30 episodes vs 559,532 for causal. Tight used 397,690 vs 480,784. Mean milliseconds per decision, including single-action decisions and a Gym step, were 34.60 vs 36.00 on Peak and 25.73 vs 40.78 on Tight. These mixes differ. Peak medians restricted to decisions with simulations were 43.58 vs 103.58 ms.

All nearest, auction and causal rows in these two scenarios reproduced on macOS arm64 apart from timing. I also found two points worth checking separately.

- The inline builder produced a 5×5 map even though the preset says 15×15. The highest station node is 5. See `crates/waremax-testing/src/runner.rs`.
- The native trace for Peak seed 2000 under auction contains two TaskComplete records for task 116 after a single assignment. Order 31 ends with three completed tasks against a total of two. I retained the official KPI. Requiring distinct tasks and fixing the due-order cohort still favors the new policy.

The accompanying package includes all selection rows, both 30-pair tables, per-decision traces, controls, the failed ablations and the source lock. I have not changed WareMax, its published rows, CLAIMS.md or upstream CI. Would an additive reference variant and a separate minimal event-trace regression be useful?
