# AisleGuard in two minutes

A warehouse supervisor needs a decision before dispatch. Each check has a price and a return time. A result may arrive after the manual fallback has become impossible. AisleGuard lets you see exactly when that happens.

Run `make demo` at the repository root with Python 3.11 or 3.12. Open the printed loopback URL. The application is offline. Choose **EN 摘要** for an English summary or export a bilingual Markdown handover.

1. Keep XY at 10. With ten minutes available, step through the two checks. Inventory is sufficient, the station is unavailable, and the manual line takes the last eight minutes.
2. Move the deadline to nine. The robust rule immediately uses the manual line. Under B3, the planner ignores simulated time during lookahead. Its second negative result can eliminate the fallback.
3. Open the maintenance tab. Select an aisle to compare a feasible closed tour with a blocked pick location. All closure rules and service-time conversions are synthetic.
4. Step through a permit change and inspect the superseded receipt. A request for an extension never authorizes itself.

The [research report](../reports/latest.md) covers 60 paired parent scenarios. On 48 locally frozen questions, planning two steps ahead with a moving clock lowered mean excess regret from 0.958 to 0.250. Mean query spend rose. An independent full public-state planner matched the reference. The language track is controlled. No live model calls were made by this project. The CLI execution queue is blocked pending assurance that no extra credits or overage charges can be used.

`make verify` checks the offline package. `make report` regenerates the tables and charts. `make replay` reconstructs one failed development trajectory and its fix. The [public evaluations](sources.md) use the original upstream scoring functions and locally implemented deterministic policies. These runs carry no leaderboard or production claims.
