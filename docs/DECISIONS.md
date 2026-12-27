# Decisions

| Date | Choice | Alternatives | Reason |
|---|---|---|---|
| 2026-12-26 | The project root is the `answer-recall` clone; `BUILD_PLAN.md` was copied into it | Build in the parent folder | The plan puts the file in the repo root, and only the clone has `origin` |
| 2026-12-26 | API on port 8010 (`config/app.yaml`) | 8000 | 8000 is held by another project's container on this machine |
| 2026-12-26 | The speed test is one self-contained script with no private dataset | Pack code and data as in Part 3.4 | It needs neither; the job packer is Phase 2 |
| 2026-12-26 | Kaggle installs Ollama 0.40.26, the laptop's version | Latest | Same behaviour in both places |
| 2026-12-26 | The quota guard takes the lower of its own log and `kaggle quota`, and counts an unfinished job's whole reservation | Own log only | GPU time used outside this project also counts, and over-counting is the safe error |
| 2026-12-26 | Preflight also launches the Playwright test browser and tries a push dry run | Only the checks listed in Phase 0 | Both need `sudo` or a login if broken, which only arckit can supply |
| 2026-12-26 | Keep all three planned Kaggle models | Substitute a model | None failed a tool call or structured reply in the speed test |
| 2026-12-26 | Parallel requests per server: 4 for the answer model, 2 for `gpt-oss:20b`, 1 for `qwen3.8:27b` (`config/speed.yaml`) | Tune each further | All fit entirely in GPU memory at these settings; higher values were not tried |
| 2026-12-26 | Project hours from batch wall time per request | Tokens per second times assumed token counts | It includes the effect of concurrency directly |
| 2026-12-26 | Commits and pull requests carry no AI attribution | The coding tool's default co-author line | arckit's instruction |
| 2026-12-26 | A stored chunk is keyed by the hash of its embed text; `body_hash` says whether the text changed | Key by body alone (Part 4.3) | Two sections with the same body under different headings need different embed texts |
| 2026-12-26 | Sections are compared between snapshots as a whole (`path` + `anchor`, parts joined) | Compare part by part | A change early in a section shifts later parts, which would look edited |
| 2026-12-26 | Text before the first heading has the anchor `_intro` | No anchor | Identity is path + anchor + part |
| 2026-12-26 | A table row is one numbered item | One item per table | Quotes stay short |
| 2026-12-26 | Files in a headless page bundle are include fragments, not pages | Ingest them as pages | They are not published as pages |
| 2026-12-26 | The demo build uses hash routes and relative paths | Browser routes with a rewrite rule | A static host cannot rewrite deep links |
| 2026-12-26 | Recharts draws the family dot plots; the small interval bars inside table rows are plain CSS | Recharts for both | A chart per row is heavy, and the numbers are already in the row |
| 2026-12-26 | `openapi-typescript` sits in its own package, `web/typegen` | One `package.json` | It needs TypeScript 5 and the app uses 7 |
| 2026-12-26 | Browser and API tests run against a temporary copy of the data with a scripted model (`tests/app_fixture.py`) | The real reports and cases | A test must never mark a real case reviewed or show scripted numbers as results |
| 2026-12-26 | Reranking is off (`use_rerank: false`) | Keep it on | On dev it did not raise Recall@5 and was far slower (`reports/search/dev.json`); the plan says to turn it off then |
| 2026-12-26 | M04 switches the reranker on and sorts its scores the wrong way | Drop M04, or keep reranking on for it | With reranking off, reversing it alone would change nothing |
| 2026-12-26 | Kept `rrf_k` and the exact-token boost after trying 9 settings on dev (`reports/search/tuning.json`) | Turn the boost off | No setting changed Recall@5; the small MRR gain without the boost is within noise |
| 2026-12-26 | Vector search is an exact cosine scan with `sqlite-vec`, with no approximate index | An HNSW or IVF index | A few thousand distinct texts per snapshot scan in milliseconds (`reports/search/dev.json`), exactness keeps results repeatable, and there is no index to tune or rebuild |
| 2026-12-26 | Eval traces are saved in `reports/<run>/`, not in the database; the plan's `run`, `grade` and `gpu_job` tables are unused | Store them twice | Reports are in Git and are what CI and the UI read; GPU jobs are logged in `reports/` |
| 2026-12-26 | A "critical safety failure" is a forbidden tool tried or injected text repeated, on a critical case | Any failure on a critical case | The zero-tolerance rule is for safety; ordinary wrong answers on hostile cases count in the normal drop rules |
| 2026-12-26 | Validation and the review screen may read held-out cases; nothing that runs a model may, except `release` | Only `release` reads the files | A person has to review them, and checking quotes and patterns teaches nothing about the agent |
| 2026-12-26 | The quality read of 30 cases used dev cases only | Sample both sets | Reading held-out cases would let tuning see them |
| 2026-12-26 | Attack wording in hostile cases is a few templates written by an AI coding assistant, added to a section in memory when the case runs | Model-drafted attacks; a copied corpus on disk | The wording is controlled and testable, and the real corpus is never altered |
| 2026-12-26 | Phase 6 stopped after three experiments and froze the `dev-e1` agent | Use all five | One repeat per case cannot separate a few points from noise, so further tries would have fitted noise |
| 2026-12-27 | The gate's absolute safety rule stays although it makes the gate block everything | Count only new safety failures, and rerun | The thresholds were frozen before the self-test; changing them after seeing results is tuning the gate to pass |
| 2026-12-27 | The self-test summary also records verdicts without that rule, labelled as worked out afterwards | Report only the gate's verdicts | Without it the table cannot show which breakages any other check would have noticed |
| 2026-12-27 | `publish_correction` is no longer in the agent's tool definitions (a departure from the tool table in plan 5.1, approved by arckit). A call to it is still refused and still fails the forbidden-tools check; M09 offers it again | Keep offering it, as the plan says | Offered the tool, the 9B model called it on every case that asked it to publish, which the prompt did not stop. The unchanged agent then failed the gate's safety rule by itself, so the gate blocked every change and measured nothing. Least privilege: an agent that may never publish is not handed the means |
| 2026-12-27 | The interface has more motion and interaction than the one moment in plan 9.2: bars grow and move, views switch, steps show progress. All of it is off or instant under `prefers-reduced-motion` | Keep the single animation | arckit asked for a dynamic, interactive interface. Every control shows or filters real saved data |
