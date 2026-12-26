# WareMax control data

[MIT license](LICENSE) · [Source at the pinned revision](https://github.com/darg-labs/waremax/tree/91f61d78fabeaaf0fecad81b3af1d053a691293b/crates/waremax-gym/python/results).

- `baselines_v1.csv` is the unmodified upstream file, including methods and scenarios outside this study. Only the three prespecified causal controls in Peak and Tight enter the comparison. No oracle runs are executed.
- `dev-controls.csv` preserves the header and the 60 original rows in `headroom_sweep_v1.csv` with candidate in {big-mix-due1-r12, big-mix-due1-r9} and policy in {nearest_robot, auction, rollout:auction:4:300:8}. Row order and line endings are unchanged.

The SHA-256 digests of both inputs and this subset are recorded in [environment.json](../../research/dispatch/environment.json). Local simulations have separate receipts in [runs/dispatch](../../runs/dispatch).
