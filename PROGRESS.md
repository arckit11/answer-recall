# Progress

| Phase | State |
|---|---|
| 0. Preflight and skeleton | DONE (2026-12-26) |
| 1. Corpus | TODO |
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
