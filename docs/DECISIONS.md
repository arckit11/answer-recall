# Decisions

| Date | Choice | Alternatives | Reason |
|---|---|---|---|
| 2026-12-26 | The project root is the `answer-recall` clone; `BUILD_PLAN.md` was copied into it | Build in the parent folder | The plan puts the file in the repo root, and only the clone has `origin` |
| 2026-12-26 | API on port 8010 (`config/app.yaml`) | 8000 | 8000 is held by another project's container on this machine |
| 2026-12-26 | The speed test is one self-contained script with no private dataset | Pack code and data as in Part 3.4 | It needs neither; the job packer is Phase 2 |
| 2026-12-26 | Kaggle installs Ollama 0.40.26, the laptop's version | Latest | Same behaviour in both places |
| 2026-12-26 | The quota guard takes the lower of its own log and `kaggle quota`, and counts an unfinished job's whole reservation | Own log only | GPU time used outside this project also counts, and over-counting is the safe error |
| 2026-12-26 | Preflight also launches the Playwright test browser and tries a push dry run | Only the checks listed in Phase 0 | Both need `sudo` or a login if broken, which only Anish can supply |
| 2026-12-26 | Keep all three planned Kaggle models | Substitute a model | None failed a tool call or structured reply in the speed test |
| 2026-12-26 | Parallel requests per server: 4 for the answer model, 2 for `gpt-oss:20b`, 1 for `qwen3.8:27b` (`config/speed.yaml`) | Tune each further | All fit entirely in GPU memory at these settings; higher values were not tried |
| 2026-12-26 | Project hours from batch wall time per request | Tokens per second times assumed token counts | It includes the effect of concurrency directly |
| 2026-12-26 | Commits and pull requests carry no AI attribution | Claude Code's default co-author line | Anish's instruction |
