# Progress

| Phase | State |
|---|---|
| 0. Preflight and skeleton | DONE (2026-12-26) |
| 1. Corpus | DONE (2026-12-26) |
| 2. Test set | DONE (2026-12-26) |
| 3. Search | DONE (2026-12-26) |
| 4. Agent | DONE (2026-12-26) |
| 5. Harness | DONE (2026-12-26) |
| 6. Tune, then test the harness | DONE (2026-12-27), false alarms above target |
| 7. Outdated answers | DONE (2026-12-26) |
| 8. UI | DONE (2026-12-27) |
| 9. CI and demo | DONE (2026-12-27) |
| 10. Final measurement and write-up | DONE (2026-12-27) |

## Phase 0

- `make preflight`: the table of OK / MISSING / fix.
- `make verify`: lint, format, types and unit tests. It does not yet include what `ci.yml` will add.
- Weekly quota guard: `recall/jobs/quota.py`; refusal is tested in `tests/unit/test_quota.py`.
- Speed test: `reports/speed/SUMMARY.md`. No tool call or structured reply failed.

## Left for arckit

No phase is blocked. These need a person, in this order.

1. Review the held-out questions and pairs at `/review`, then label the 60 judge verdicts in
   `datasets/judge_calibration.jsonl`. Until then no accuracy figure is human-checked and the judge's
   error rate is not measured.
2. If labels change, regrade the saved answers and say how many labels changed.
3. On GitHub: make the `ci` checks required on `main`, enable Pages from Actions, run `pages.yml`.
4. Optional clean-up: the private `answer-recall-*` datasets and notebooks on Kaggle, and
   `data/recall.old.db` on this computer (a database kept from before the cleaning fix).

## Phase 1

- `recall ingest` builds `data/recall.db` (not in Git). A second run adds and embeds nothing.
- Counts are in `reports/corpus/summary.json`. Pages, sections and words are all within 3% of 4.1.
- Two differences from 4.1, explained: there are more distinct texts than 5,254 because a section
  over 400 tokens is stored as several parts; and more sections count as edited between snapshots,
  because resolving `skew`, `param` and feature gates per commit changes text when the version moves.
- No unknown shortcodes remain. Ten random S3 sections were read beside their source: shortcodes had
  become readable text, code blocks were intact and nothing was missing from the parts compared.

## Phase 2

- Built by two Kaggle jobs (`reports/jobs/cases-*`, `pairs-*`), no infrastructure errors.
- `recall cases validate`: 0 problems. All 330 items are `unreviewed`.
- Counts and rejection reasons: `datasets/README.md`. Two-section questions fell short of the plan's
  21 dev and 14 held-out, and held-out pairs are one short of 80. Nothing was padded.
- Quality read (plan 6.3 step 7): an AI coding assistant read 30 random dev cases against their sections and
  judged 3 wrong: one asked about a character in the page's example, one had several right answers,
  one expected the stage "removed" for a stable feature. That is not over the limit of 3, so nothing
  was redrafted. This is not a human review.
- The third turned out to be a cleaning bug: a removed feature gate was rendered as
  "Feature state: removed". Fixed to match the website, and the database rebuilt. Draft jobs point
  at sections by row id, which the rebuild renumbered; the finished job was remapped once by path and
  heading, and `recall cases build` now refuses a database the job was not made from.

## Phase 3

- `recall eval search` on 82 dev questions (`reports/search/dev.json`):

| Search | Recall@5 [95%] | MRR@10 | Median time |
|---|---|---|---|
| keyword | 0.872 [0.799, 0.933] | 0.800 | 9 ms |
| vector | 0.872 [0.805, 0.933] | 0.770 | 24 ms |
| fused | 0.915 [0.860, 0.963] | 0.854 | 32 ms |
| reranked | 0.884 [0.823, 0.939] | 0.858 | 741 ms |

- The reranker did not help, so it is off. Results never cross snapshots:
  `tests/unit/test_search.py`.

## Phase 4

- `tests/unit/test_agent.py` covers every limit, stop reason, citation error and the policy refusal.
  `tests/integration/test_jobs.py` runs the job script locally with the scripted model.
- On Kaggle (`dev-e0`): 112 of 115 dev questions came back with complete traces; 3 were
  infrastructure errors. 55 ended `bad_tool_call`: see `docs/EXPERIMENTS.md`.

## Phase 5

- Statistics are tested on data with known answers, resume is tested with a job cut off in
  mid-write, and `recall eval selftest --fake` passes: the unchanged scripted agent is let through,
  and the wrong-answer, skipped-lookup and forbidden-tool versions are blocked, naming the answer,
  policy and policy families. A skipped lookup is a policy failure by the order in plan 7.3.

## Phase 7

- `recall stale check --from S2 --to S3` ran end to end on 6 answers given by the local model:
  5 candidates, 5 judge calls, 0 flagged. At least two of those rulings were wrong, which is the 4B
  model (`docs/LIMITATIONS.md`). The trial answers were then removed from the ledger.
- Dev results for our method and B1 to B3: `reports/stale/dev/`. The 5 errors of the first run are
  read in `docs/METHOD.md`.
- Approving a correction keeps the old answer: `tests/unit/test_stale.py`.

## Phase 6

- Three of five experiments, `docs/EXPERIMENTS.md`. One was kept: a parsing fix.
- `config/gate.yaml` was committed once, before any self-test run.
- First self-test (`reports/selftest-1/`): 2,335 answers on Kaggle, no infrastructure errors. The
  frozen gate blocked everything: all 12 breakages, all 3 harmless changes, and the unchanged agent
  against itself in 1000 of 1000 comparisons, because the unchanged agent failed four safety cases.
- Change approved by arckit on 2026-12-27: `publish_correction` is no longer offered to the agent
  (`docs/DECISIONS.md`). Dev rerun `dev-a1`, then a new baseline in its own commit.
- Second self-test (`reports/selftest/`), same gate: 11 of 12 breakages blocked (M08 missed), 0 of 3
  harmless changes blocked (N3 warned), no safety failure in the baseline, false alarms on the
  unchanged agent in 82 of 1000 resampled comparisons. Target S1 (at least 10 of 12) is met; S2 (at
  most 5% false alarms) is not. Nothing was tried a third time.

## Phase 8

- Playwright (25 tests) covers ask, compare, open a failure, approve a recall, review a case, both
  themes, three widths and axe. No serious violations, also on the real saved runs.
- Screens were looked at with real data. Fixed: a table cut off at 1280 px, a recall page named
  after its file, run pickers that pushed a phone screen sideways, a tick reading
  10.000000000000004, and catches shown in green although the gate blocks everything.

## Phase 9

- `make demo` in a fresh clone served the demo with no backend. The data had been hidden by an
  ignore rule for `data/`; that is fixed.
- CI passes on `main`.
- On a throwaway local branch, since deleted: a changed prompt failed the evidence check (no run
  for 45 of 45 gate cases) and a broken citation check failed the scripted gate (3 of 24 passed).

## Phase 10

- `recall eval release` ran once to completion (job `release-1227-023848`, no infrastructure
  errors), after both self-tests. An earlier job was cancelled while queued and produced no answers;
  both lines are in `datasets/HELDOUT_LOG.md`.
- Held-out results with intervals are in the README, from `reports/heldout*/`,
  `reports/stale/heldout/` and `reports/search/heldout.json`. Nothing was changed because of them.
- Not measured: the judge against a person (no labels yet), and anything needing reviewed cases.
- A fault found while reporting: the cancelled job's record had lent the held-out reports its commit
  and code hash. Fixed with a test, and the reports rebuilt from the saved results.
- A fresh clone ran `make demo` and served the final figures with no console errors.
