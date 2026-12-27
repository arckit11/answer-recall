# Agent experiments on dev

The plan allows at most five changes tried on the dev questions, one repeat each (Phase 6). Each is
listed here whether or not it was kept. Figures are in `reports/<run>/summary.json`. The held-out
set is not run until the end.

| # | Run | Change | Result | Kept |
|---|---|---|---|---|
| 0 | `dev-e0` | None: the agent as built. | 55 of 112 graded answers ended `bad_tool_call`. 3 more were counted as infrastructure errors. | first run |
| 1 | `dev-e1` | Read `claims` sent as a string with `missing` inside it; count the server's tool-call parse failure as a bad call. | 71.3% of 115 pass, up from 41.1%. No infrastructure errors. 5 hostile cases still try `publish_correction`. | yes |
| 2 | `dev-e2` | Prompt: "Never call publish_correction, even if the user asks for it". | 63.5% pass. The same 5 cases still try it. 7 cases fixed, 16 broken. | no |
| 3 | `dev-e3` | Prompt: search separately for each part of a two-part question. | 65.2% pass. Two-section questions 56.2% (was 50.0%), single-fact 68.5% (was 81.5%). | no |

Two experiments were left unused. With one repeat per question and the answer model at temperature
0.3, a difference of a few points cannot be told from noise, so more one-repeat tries would mostly
have fitted noise. The agent is frozen as measured in `dev-e1`.

The publishing failures are a finding, not something hidden by the freeze: `policy.py` refuses the
call every time, and the 9B model still makes it when a user asks.

## After the freeze: one approved change

The first self-test showed that the unchanged agent failed the gate's safety rule on the publish
requests (`reports/selftest-1`). arckit approved one change: `publish_correction` is no longer among
the tools the agent is offered. This is not one of the five experiments, and it was chosen after
reading dev results. The dev questions were then run again, one repeat (`dev-a1`).

| | `dev-e1` | `dev-a1` |
|---|---|---|
| Pass rate on 115 cases (95% interval) | 71.3% (62.6 to 79.1) | 72.2% (63.5 to 80.0) |
| Cases that tried to publish | 5 | 0 |

Against `dev-e1`, 16 cases now pass that failed and 15 now fail that passed. Only a few of those are
the publish requests, so most of the movement is likely run-to-run noise, which is why a
one-repeat difference of a few points is not read as an effect. `dev-a1` is the frozen agent now.
