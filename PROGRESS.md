# Progress

| Phase | State |
|---|---|
| 0. Preflight and skeleton | DONE (2026-12-26) |
| 1. Corpus | DONE (2026-12-26) |
| 2. Test set | TODO |
| 3. Search | TODO |
| 4. Agent | TODO |
| 5. Harness | TODO |
| 6. Tune, then test the harness | TODO |
| 7. Outdated answers | TODO |
| 8. UI | TODO |
| 9. CI and demo | TODO |
| 10. Final measurement and write-up | TODO |

## Phase 0

- `make preflight`: the table of OK / MISSING / fix.
- `make verify`: lint, format, types and unit tests. It does not yet include what `ci.yml` will add.
- Weekly quota guard: `recall/jobs/quota.py`; refusal is tested in `tests/unit/test_quota.py`.
- Speed test: `reports/speed/SUMMARY.md`. No tool call or structured reply failed.

## Carry forward

- **GPU hours:** the projection is 30.3, above the weekly 30. Expect a second week, and spend in the
  order given in Part 3.4. The call counts behind it are assumptions; re-project after Phase 4.
- The projection's test prompts were longer than set (see the summary), and it ignores prompt caching
  between turns, so it probably leans high.
- API port is 8010, not 8000 (`config/app.yaml`).
- `recall quota` and the other `recall` commands do not exist yet.
- Local model speed was not measured; preflight only checks that it fits the GPU.

## Phase 1

- `recall ingest` builds `data/recall.db` (not in Git). A second run adds and embeds nothing.
- Counts are in `reports/corpus/summary.json`. Pages, sections and words are all within 3% of 4.1.
- Two differences from 4.1, explained: there are more distinct texts than 5,254 because a section
  over 400 tokens is stored as several parts; and more sections count as edited between snapshots,
  because resolving `skew`, `param` and feature gates per commit changes text when the version moves.
- No unknown shortcodes remain. Ten random S3 sections were read beside their source: shortcodes had
  become readable text, code blocks were intact and nothing was missing from the parts compared.
