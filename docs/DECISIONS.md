# Decisions

| Date | Choice | Alternatives | Reason |
|---|---|---|---|
| 2026-12-26 | The project root is the `answer-recall` clone; `BUILD_PLAN.md` was copied into it | Build in the parent folder | The plan puts the file in the repo root, and only the clone has `origin` |
| 2026-12-26 | API on port 8010 (`config/app.yaml`) | 8000 | 8000 is held by another project's container on this machine |
| 2026-12-26 | The speed test is one self-contained script with no private dataset | Pack code and data as in Part 3.4 | It needs neither; the job packer is Phase 2 |
| 2026-12-26 | Kaggle installs Ollama 0.40.26, the laptop's version | Latest | Same behaviour in both places |
| 2026-12-26 | The quota guard takes the lower of its own log and `kaggle quota`, and counts an unfinished job's whole reservation | Own log only | GPU time used outside this project also counts, and over-counting is the safe error |
| 2026-12-26 | Preflight also launches the Playwright test browser and tries a push dry run | Only the checks listed in Phase 0 | Both need `sudo` or a login if broken, which only Anish can supply |
