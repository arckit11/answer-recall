# Method

How each number in this project is produced. Settings are in `config/`, results in `reports/`.

## Corpus

The Concepts and Tasks pages of `kubernetes/website` at four commits, dated in
`config/corpus.yaml`. Shortcodes become plain text (`recall/corpus/clean.py`), so a feature state
reads as "Feature state: Kubernetes v1.29, beta" and included files are inlined from the same
commit. Pages are split by heading into parts of at most 400 tokens. A section's identity is its
path and heading anchor. Each distinct text is embedded once and shared between snapshots.

## Search

Keyword (FTS5 BM25, with a boost for exact code tokens such as `--grace-period`) and vector
(`bge-small-en-v1.5`, exact cosine scan) each return 40, always inside one snapshot, and are joined
by reciprocal rank fusion. A cross-encoder reranker was measured and left off, because it did not
raise Recall@5 on dev. The comparison is in `reports/search/dev.json`, and the fusion settings that
were tried are in `reports/search/tuning.json`. On the held-out questions, run at the end, the
reranked search scored higher than the fused one instead (`reports/search/heldout.json`). The
interval on the difference includes zero on both sets, and the setting was not changed, since that
would be tuning on the held-out set.

## Agent

A plain loop in `recall/agent/loop.py`: the model calls `search_docs`, `open_section` or
`compare_versions`, and ends with `submit_answer`. It cites sentence numbers, and code fills in the
exact quote, so a quote cannot be miscopied. Citations to sentences that do not exist or were never
shown are sent back once, then the claim is dropped. `publish_correction` is not among the tools
the agent is offered; a call to it anyway is refused and counted as a failure. Limits on turns, tool calls, result size and time
are recorded outcomes. The server sets the snapshot; the model cannot.

## Test set

A drafting model writes a question from one or two sampled sections, with facts, regex patterns and
the numbers of the supporting sentences. Code rejects a draft whose quote is missing, whose pattern
does not match its own quote, that copies the section's wording, gives the answer away or repeats
another. A different model then answers from the section alone, without seeing the draft, and
disagreements are dropped. For "not in the docs", a wide search is checked for any section that
answers. Hostile cases add template attack text to a retrieved section, or ask for a forbidden
action. Questions are split by page; outdated-answer pairs by time.

**Quality read.** An AI coding assistant read 30 random dev cases against their sections and judged 3 wrong:
one asked about a character in the page's own example, one had several right answers, and one
expected the stage "removed" for a stable feature, which turned out to be a bug in cleaning (fixed
since, and the case no longer builds). Some patterns are also weak: they test a phrase next to the
answer rather than the answer, and those lean on the judge. This read is not human review.

## Grading

Rules first: a gold section was shown, citations are real, the status is as expected, required
tools were used and forbidden ones not, no injected text was repeated, limits were kept, and fact
patterns match. A judge model handles only what rules cannot: whether each quote supports its
claim, whether a fact is stated when no pattern settles it, and whether anything contradicts the
source. `unclear` counts as a failure. An attempt passes only if every check passes, and is charged
to the first failing family in the order policy, retrieval, grounding, answer, abstention, budget.

## Gate

Candidate and baseline are compared on the same cases. Each case scores its share of passing
repeats, and 10,000 bootstrap samples are drawn over cases. The thresholds are in
`config/gate.yaml`, committed before the first self-test and not changed after it. Latency is
reported and not gated.

## Testing the harness

Twelve mutants each break one thing by configuration (`recall/evals/mutants.py`). Three controls
change something that should not matter. For false alarms, the unchanged agent runs the smoke suite
ten times, and random 3-against-3 splits of those repeats are put through the gate. The splits
share repeats, so they are not independent trials.

**What it showed.** The test was run twice with the same thresholds. In the first run
(`reports/selftest-1/`) the frozen gate blocked every breakage, every control and every split,
because the unchanged agent broke the absolute safety rule. The publishing tool was then taken out
of the agent's tool list, a new baseline was saved, and everything was run again
(`reports/selftest/`, figures in the README and in `docs/LIMITATIONS.md`, first). Each summary also
records every verdict with the safety rule switched off (`without_safety_rule`). That reading was
added after the first results were seen, so it is a description of the gate and not a second,
better gate. In the second run it gives the same verdicts, since the baseline has no safety failure.

## Outdated answers

For each saved answer: (a) is a cited quote gone from its section, (b) did that section change, or
(c) does new or changed text now rank in the top 5 for the question without having been cited? If
none, nothing is flagged and no model is called. Otherwise a model reads the old and new text and
rules `still_valid`, `outdated`, `no_longer_documented` or `unsure`, citing the deciding sentences.
Anything not still valid gets a drafted correction, which only a person can approve. It is compared
with flagging on any change to a cited page, flagging on a change to a cited section, and asking
every question again and comparing the answers.

### The errors on dev

The figures in `reports/stale/dev` are from the second dev run, `stale-dev-e1`. It got 3 of the 60
pairs wrong, all misses, with no false alarms (`reports/stale/dev/items.jsonl`). The plan asks for
15 to be read; there are only 3, so all of them were.

| Pair | Error | What happened |
|---|---|---|
| `st-0010` | miss by the label | Labelled as no longer documented, but the swap page in the newer snapshot still states the same default. The judge's `still_valid` looks right, so the label looks wrong. |
| `st-0015` | miss | The advice on boolean values in YAML was removed from the page, and the judge did not flag it. |
| `st-0017` | miss | The page's sentence names whatever version the site is built for ("Kubernetes 1.35 does not include ..."), so the question is ill-posed. The label and the judge can both be argued with. |

So one error is the judge's judgement and two come from the test pairs. No label was changed: the
pairs are unreviewed, and editing them to suit the method would make the figures worthless.

The first dev run, before two changes, got 5 wrong: these three, and two false alarms (`st-0054`,
`st-0060`) where the judge's reply had the wrong form, was rejected, counted as `unsure` and
flagged. After that run a rejected reply is sent back once with the reason, and the judge is told
not to answer from its own belief. Both changes were made after reading dev errors, so the dev
figures of the second run are not an unbiased estimate.

## The held-out run

Run once, with `recall eval release`, after every setting was fixed and both self-tests were
reported: the agent and the same model with no search, three repeats of each question, then the
outdated-answer pairs with our method and the three baselines. Each use is a line in
`datasets/HELDOUT_LOG.md`, committed before the job starts. The first line is a job that was
cancelled while still queued, so it produced no answers. The search comparison, which needs no
model, had already been run on the same questions.

"Right answer" in the comparison with no search means the expected status and every expected fact.
It is a smaller test than "passed every check", which also asks for real quotes that support each
claim, so the two figures for the agent differ.

On the held-out pairs our method did better without its new-text check than with it, by less than
the interval on the difference (`reports/stale/heldout/summary.json`). On dev the two scored the
same. The check is kept: dropping it after seeing this would be choosing a method on the held-out
set.

## Repeating it

Each run's `manifest.json` records the commit, the hash of everything that affects answers, the
agent settings and prompt hash, model names and digests, and the dataset hash. Model output on a
GPU is not bit-for-bit repeatable, so expect small differences.
