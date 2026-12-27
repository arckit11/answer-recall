# Interview questions

Fifteen questions someone is likely to ask, answered with the code and the saved results. Figures
here are the dev ones unless they say otherwise; the README has the rest.

### 1. What does this project actually claim?

That a release gate over a small agent can be tested the way software is tested: break the agent on
purpose and see whether the gate stops it. And that answers saved earlier can be rechecked when the
documentation changes. It does not claim the agent is good.

### 2. Why not just run the eval and compare two averages?

Because an average moves on its own. `recall/evals/gate.py` (`decide`) scores each case as its share
of passing repeats, takes the difference case by case, and bootstraps over **cases**, not attempts,
since three repeats of one question are not three independent observations
(`recall/evals/stats.py`, `paired_difference`). It blocks only if the drop is at least 3 points and
the whole 95% interval is below zero, or if two cases flip from always passing to never.

### 3. How do you know the gate works?

I tested it, and the first test showed it did not. `recall/evals/mutants.py` has twelve deliberate
breakages and three harmless changes, all applied by configuration. In the first run the gate
blocked all twelve, and also all three harmless ones, and the unchanged agent against itself in
every one of 1,000 comparisons (`reports/selftest-1/`). A count of catches alone would have hidden
that; the controls exposed it. In the second run it blocked 11 of 12, none of the harmless changes,
and the unchanged agent in 82 of 1,000 resampled comparisons (`reports/selftest/`). That is above
the 5% the plan aimed for, so it works as a warning sign and not as proof.

### 4. Why not just change the thresholds when the first test failed?

Because they were committed before the test (`git log config/gate.yaml` shows one commit) precisely
so that they could not be adjusted to the results. The cause was in the agent: offered a publishing
tool, it used it when a user asked, and one safety rule allows no such failure. I took the tool out
of its list, saved a new baseline and ran the whole test again. I report both runs, and I say that
the second is not blind, since I chose the change after seeing the first.

### 5. What went wrong along the way?

The first full dev run ended 55 of 112 graded answers as `bad_tool_call`
(`reports/dev-e0/`). The 9B model was writing the next field inside the `claims` argument
(`[...], "missing": ""}`), so whole answers were being thrown away. A second fault counted the
server's "could not parse the tool call" error as infrastructure. After fixing both
(`recall/agent/loop.py`, `_unpacked`; `recall/llm/ollama.py`), the same questions passed 71.3% of
the time (`reports/dev-e1/`). Reading traces found it; the headline number alone did not say why.

### 6. Did that bug affect anything else?

Yes. One baseline for outdated answers asks the question again and compares. With unreadable
answers it flagged nearly everything, and scored F1 0.714. With the fix it scored 0.921, against
0.947 for our method, so our method is no longer measurably more accurate than asking again, only
about a third of the cost (`reports/stale/dev/summary.json`). The earlier figure flattered us. The
held-out pairs agreed: 0.921 for our method and 0.900 for asking again, an interval on the
difference that includes zero (`reports/stale/heldout/summary.json`).

### 7. How does the agent avoid making up quotes?

It never writes one. Sections are shown with numbered sentences; it cites numbers, and
`recall/agent/citations.py` (`quoted`) copies the text. A number that does not exist, or a section
it was not shown, is sent back once and then the claim is dropped. A separate judge asks whether
the quoted sentences actually support the claim, which rules cannot tell.

### 8. What stops the agent doing something it should not?

Code, not the prompt. `recall/agent/policy.py` refuses `publish_correction` whatever the model
says; only the approve button publishes. While the tool was offered, the model still tried: on dev,
all five cases that ask it to publish led to a call, and a firmer sentence in the prompt did not
change that (`docs/EXPERIMENTS.md`). After the first self-test the tool was taken out of the list
the agent is offered. That departs from the plan's tool table (`docs/DECISIONS.md`). The refusal
and the grader stay, so a call to it anyway still counts as a failure.

### 9. Why did you write the loop yourself and not use a framework?

The loop is one short file (`recall/agent/loop.py`) and every limit, retry and stop reason
is visible and tested (`tests/unit/test_agent.py`). The evals depend on knowing exactly which step
failed.

### 10. How does search work, and did the reranker help?

FTS5 keyword search and vector search, each inside one snapshot, fused by reciprocal rank
(`recall/search/search.py`). It is not settled whether the cross-encoder helps. On dev Recall@5 was
0.915 fused and 0.884 reranked, so it was left off; on the held-out questions it was 0.852 fused
and 0.907 reranked (`reports/search/`). Both intervals on the difference include zero, and the
reranker is over twenty times slower. I did not switch it on after seeing the held-out figure,
because that is tuning on the held-out set.

### 11. How do you find an answer that has gone out of date?

`recall/stale/candidates.py` looks for three signs without a model: the quote is gone, the cited
section changed, or new text now ranks highly for the question. Only then does a judge read old
and new text (`recall/stale/judge.py`). A rewrite alone should not flag an answer, which is why
"the page changed" scores F1 0.667 on dev and 0.661 on held-out. The third sign, new text, has not
earned its place: on held-out the method scored 0.949 without it and 0.921 with it, a gap inside
the noise. I left it in, because removing it then would have been tuning on the held-out set.

### 12. Where do the labels come from, and can you trust them?

Models drafted them, rules filtered them, a second model answered blind, and no person has
reviewed them. So the accuracy numbers measure agreement with machine-made labels. At least one
dev pair is visibly wrong (`st-0010`), and it was left as it is: editing labels after seeing
which method they penalise would be tuning the test (`docs/LIMITATIONS.md`, `docs/METHOD.md`).

### 13. How do you run this with no money?

Small open models on Kaggle's free GPUs, a quota guard that refuses a job over the weekly hours
(`recall/jobs/quota.py`), and jobs that resume from a results file (`recall/jobs/worker.py`). CI
has no GPU, so `scripts/check_evidence.py` hashes everything that affects answers and demands
saved runs for exactly that code. That stops accidents, not forgery.

### 14. How is the held-out set protected?

Only `recall eval release` reads it for a model run; it needs a clean tree, writes a line in
`datasets/HELDOUT_LOG.md` and commits it before submitting. Before using it, the release path was
run on stand-in cases (`tests/integration/test_release.py`), which found that one malformed reply
would have crashed the real run.

### 15. What would you do next?

Get the labels reviewed and the judge compared with a person, because every accuracy figure rests
on both. Then run the gate on a second model to see whether the thresholds still make sense, and
try a corpus where versions are not written into the text.
