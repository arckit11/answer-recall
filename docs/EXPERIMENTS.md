# Agent experiments on dev

The plan allows at most five changes tried on the dev questions, one repeat each (Phase 6). Each is
listed here whether or not it was kept. Figures are in `reports/<run>/summary.json`. The held-out
set is not run until the end.

| # | Run | Change | Result | Kept |
|---|---|---|---|---|
| 0 | `dev-e0` | None: the agent as built. | 55 of 112 graded answers ended `bad_tool_call`. 3 more were counted as infrastructure errors. | first run |
| 1 | `dev-e1` | Read `claims` sent as a string with `missing` inside it; count the server's tool-call parse failure as a bad call. | running | |
