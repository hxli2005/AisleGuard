# When to Override? Independent paired checks for peak warehouse dispatch

**Setting.** We evaluated a causal dispatch policy in unmodified [WareMax v0.3.0](https://github.com/darg-labs/waremax/tree/91f61d78fabeaaf0fecad81b3af1d053a691293b). The controller can delegate to auction or assign the current pick to one available robot. Each shift lasts 12 simulated minutes. Service level is the fraction of on-time orders among completed and overdue open orders. We aggregate per-shift ratios with equal weights.

**Method.** The [upstream reference](https://github.com/darg-labs/waremax/issues/48) already proposes a deviation margin and larger samples. We screen the same top-eight shortlist with two resampled futures and lock one challenger. Fresh common-random-number pairs compare only that challenger with delegation. A two-pair agreement rule can stop early. Otherwise the final rule requires a positive majority and a mean gain above 0.5 percentage points, with at most eight fresh pairs. These are heuristics. We also stop when a majority is impossible and avoid branches that are provably equivalent to delegation in these environments. Already-scheduled events, including the next arrival time, remain in resampled copies.

**Protocol.** We selected on 2000–2009, then locked one controller before evaluating the 30 public seeds 1000–1029. The primary comparison uses 300 simulated seconds and the same per-decision branch ceiling as `rollout:auction:4:300:8`. All 180 deterministic control rows match the [upstream CSV](https://github.com/darg-labs/waremax/blob/91f61d78fabeaaf0fecad81b3af1d053a691293b/crates/waremax-gym/python/results/baselines_v1.csv) at its exported precision, with exact service levels reconstructed from integer counts. Intervals are two-sided paired Student t intervals over shifts.

| Environment | auction | Fixed four | AisleGuard | Difference vs fixed four, pp [95% CI] |
|---|---:|---:|---:|---:|
| MixedFleetTightPeak-v1 | 49.6680% | 53.6942% | **74.9590%** | +21.26 [16.22, 26.31] |
| MixedFleetTight-v1 | 75.4909% | 84.8024% | **90.0088%** | +5.21 [3.55, 6.87] |

The corresponding differences vs auction are +25.29 [18.85, 31.73] and +14.52 [11.74, 17.29] points. Peak improved on 29 of 30 shifts vs fixed four. Aggregate simulated branches fell from 559,532 to 431,784, with five seeds using more. On a shared Apple M5 with five evaluation workers, mean shift computation took 42.38 s vs 105.33 s for fixed four and 0.25 s for auction. Tight throughput was slightly lower than fixed four, 513.67 vs 516.83 orders/h.

**Audit and limitations.** Native events expose repeated completion records. Requiring every distinct task to finish and scoring only the same orders due by shift end yields an exploratory Peak difference of +22.05 [16.84, 27.26] points. The preset describes 15×15, while the pinned inline builder produces 25 nodes. The comparison is limited to this layout family and public seeds. Only the combined policy was tested on the benchmark. The results do not isolate the effect of each stopping rule or establish a ranking in a production warehouse.

**Independent model study.** Neither model presentation showed a reliable benefit in 38 single-decision interventions clustered by 20 additional shifts. Full history and compact evidence scored -0.93 and -0.96 points vs delegation. Four rejected reads were retained. The full-shift policy uses no LLM.

[Paired data](../../reports/dispatch/pairs.csv) · [Effect estimates](../../reports/dispatch/effects.csv) · [Per-episode audit](../../reports/dispatch/episodes.csv) · [Frozen source hashes](../../research/dispatch/freeze.json)
