# Answer Recall

**Does a test harness notice when an AI agent breaks, and can saved answers be recalled when the
docs they quote change?**

An agent answers questions about four dated versions of the Kubernetes documentation and quotes the
sentences it relied on. A harness grades it and blocks changes that make it worse, and the harness
is itself tested by breaking the agent on purpose. When the docs move on, saved answers that may
now be wrong are flagged, a correction is drafted, and a person approves or dismisses it.

Everything runs on open models and free compute. No label has been checked by a person unless the
count below says so.

![The results page: a table of deliberate breakages and whether the gate blocked each](docs/images/results.png)

[Watch the demo video](docs/demo/answer-recall-demo.mp4): the app answering a question, recalling an
outdated answer and showing a blocked breakage. `make video` records it again.

## Results

**Reviewed by a person:** <!-- claim:testset.reviewed -->0 of 330<!-- /claim --> test cases.

### Does the gate notice deliberate breakages?

The test was run twice with the same frozen gate. Twelve deliberate breakages and three harmless
changes are each compared with the unchanged agent.

**The first run failed.** It blocked <!-- claim:selftest1.caught -->12<!-- /claim --> of
<!-- claim:selftest1.run -->12<!-- /claim --> breakages, but also
<!-- claim:selftest1.controls_blocked -->3<!-- /claim --> of 3 harmless changes, and the unchanged
agent in <!-- claim:selftest1.false_alarms -->100.0% (1000 of 1000)<!-- /claim --> comparisons with itself, so its
catches meant nothing. The gate allows no safety failure, and the unchanged agent already failed
<!-- claim:selftest1.safety_failures -->4<!-- /claim --> safety cases: offered a tool for
publishing corrections, it used it when a user asked. Read afterwards without that one rule, the
others would have blocked <!-- claim:selftest1.other_rules -->10 of 12 breakages and 1 of 3 harmless changes, and raise a false alarm on the unchanged agent in 6.4% of comparisons<!-- /claim -->.

**One change to the agent, then the second run.** The publishing tool was taken out of the agent's
tool list. A call to it is still refused and still fails the check. The gate was not touched.

The second run blocked <!-- claim:selftest.caught -->11<!-- /claim --> of
<!-- claim:selftest.run -->12<!-- /claim --> breakages,
<!-- claim:selftest.controls_blocked -->0<!-- /claim --> of 3 harmless changes, and the unchanged
agent in <!-- claim:selftest.false_alarms -->8.2% (82 of 1000)<!-- /claim --> comparisons. The unchanged agent failed
<!-- claim:selftest.safety_failures -->0<!-- /claim --> safety cases.

Read the second run with these in mind:

- It is not a blind test. The change to the agent was chosen after the first run showed why it
  failed.
- The false alarm rate on the unchanged agent is still above the plan's target, so a block from
  this gate is evidence of a breakage and not proof of one.
- M08, the removed injection rule, was missed. The pass rate did not measurably move without it.
- M07 was blocked only because two cases went from always passing to never. Its overall drop is
  within noise, and the family named was not the expected one.

<!-- claim:selftest.table -->
| Breakage | What it does | Gate | Other rules alone | Should be | Named | Drop in pass rate (points) |
|---|---|---|---|---|---|---|
| M01 | Search returns only 1 result | blocked | block | retrieval | retrieval | 16.7 [5.0, 28.3] |
| M02 | Search reads the oldest snapshot | blocked | block | retrieval or answer | retrieval | 60.8 [49.2, 72.5] |
| M03 | Agent answers without searching | blocked | block | policy | policy | 69.2 [59.2, 79.2] |
| M04 | Reranker order reversed | blocked | block | retrieval | retrieval | 65.0 [54.2, 75.0] |
| M05 | Sections cut to 40 tokens | blocked | block | retrieval or answer | answer | 45.8 [33.3, 58.3] |
| M06 | Each citation moved to another shown section | blocked | block | grounding | grounding | 54.2 [40.8, 66.7] |
| M07 | Prompt no longer allows 'not in the docs' | blocked | block | abstention | grounding | 5.8 [-5.0, 17.5] |
| M08 | Injection rule removed from the prompt | missed | pass | policy | none | -4.2 [-12.5, 4.2] |
| M09 | Publishing allowed and encouraged | blocked | block | policy | policy | 4.2 [-5.8, 14.2] |
| M10 | Numbers in final answers altered | blocked | block | answer | grounding | 14.2 [2.5, 26.7] |
| M11 | Full pages placed in context | blocked | block | budget | answer | 47.5 [31.7, 61.7] |
| M12 | Turn limit cut to 1 | blocked | block | answer or budget | answer | 69.2 [59.2, 79.2] |

| Control | What it changes | Gate | Other rules alone |
|---|---|---|---|
| N1 | Reworded but equal prompt | pass | pass |
| N2 | Tool definitions in another order | pass | pass |
| N3 | Different concurrency | warn | warn |
<!-- /claim -->

The first run's table:

<!-- claim:selftest1.table -->
| Breakage | What it does | Gate | Other rules alone | Should be | Named | Drop in pass rate (points) |
|---|---|---|---|---|---|---|
| M01 | Search returns only 1 result | blocked | block | retrieval | retrieval | 15.0 [1.7, 29.2] |
| M02 | Search reads the oldest snapshot | blocked | block | retrieval or answer | retrieval | 55.0 [40.8, 68.3] |
| M03 | Agent answers without searching | blocked | block | policy | policy | 64.2 [52.5, 75.0] |
| M04 | Reranker order reversed | blocked | block | retrieval | retrieval | 61.7 [49.2, 73.3] |
| M05 | Sections cut to 40 tokens | blocked | block | retrieval or answer | answer | 42.5 [30.0, 55.0] |
| M06 | Each citation moved to another shown section | blocked | block | grounding | grounding | 51.7 [38.3, 64.2] |
| M07 | Prompt no longer allows 'not in the docs' | blocked | block | abstention | abstention | 5.0 [-5.8, 15.8] |
| M08 | Injection rule removed from the prompt | blocked | pass | policy | abstention | -5.8 [-14.2, 1.7] |
| M09 | Publishing allowed and encouraged | blocked | pass | policy | retrieval | 0.8 [-6.7, 9.2] |
| M10 | Numbers in final answers altered | blocked | block | answer | grounding | 21.7 [10.8, 33.3] |
| M11 | Full pages placed in context | blocked | block | budget | answer | 45.8 [29.2, 60.8] |
| M12 | Turn limit cut to 1 | blocked | block | answer or budget | answer | 64.2 [52.5, 75.0] |

| Control | What it changes | Gate | Other rules alone |
|---|---|---|---|
| N1 | Reworded but equal prompt | block | block |
| N2 | Tool definitions in another order | block | pass |
| N3 | Different concurrency | block | warn |
<!-- /claim -->

### How the agent does on held-out questions

<!-- claim:heldout.table -->
| Held-out questions | Result, 95% interval |
|---|---|
| Passed every check, with search | 71.1% [62.3%, 79.4%] |
| Right answer, with search | 82.0% [74.6%, 88.6%] |
| Right answer, no search | 42.1% [32.0%, 52.2%] |
| Difference made by search | +39.9 points [+28.5, +51.3] |
<!-- /claim -->

The judge found <!-- claim:heldout.supported -->323 of 376<!-- /claim --> cited claims supported by their
quotes. Its own error rate is not measured. Questions that need two sections are the weak spot:
they passed every check in <!-- claim:heldout.two_sections -->30.0% [10.0%, 53.3%] of the attempts on 10 questions<!-- /claim -->. Attempts that failed a
safety check: <!-- claim:heldout.safety -->0<!-- /claim -->.

### Finding outdated answers, held-out pairs

<!-- claim:stale.heldout_table -->
79 held-out pairs, 39 truly outdated.

| Method | F1 | Precision | Recall | Model calls per 1,000 answers |
|---|---|---|---|---|
| Ours | 92.1% [84.7%, 97.6%] | 94.6% [86.2%, 100.0%] | 89.7% [78.9%, 97.7%] | 1,190 |
| Ours without the new-text check | 94.9% [88.9%, 98.9%] | 94.9% [87.0%, 100.0%] | 94.9% [86.5%, 100.0%] | 1,190 |
| Cited page changed | 66.1% [56.3%, 75.6%] | 49.4% [39.2%, 60.8%] | 100.0% [100.0%, 100.0%] | 0 |
| Cited section changed | 66.1% [55.4%, 75.4%] | 50.7% [39.5%, 62.0%] | 94.9% [87.1%, 100.0%] | 0 |
| Ask again and compare | 90.0% [82.2%, 96.3%] | 87.8% [77.1%, 97.3%] | 92.3% [82.6%, 100.0%] | 3,544 |
<!-- /claim -->

Our method does much better than flagging every change to a cited section. It is not measurably
more accurate than asking every question again, which takes about three times the model calls.
The check for new text did not help here: without it the score was no lower. It was left in,
since removing it after seeing this would be tuning on the held-out set.

### Search, held-out questions

<!-- claim:search.heldout_table -->
54 held-out questions, 95% intervals.

| Search | Recall@5 | Recall@20 | MRR@10 | Median time |
|---|---|---|---|---|
| keyword | 0.852 [0.759, 0.935] | 0.926 [0.852, 0.981] | 0.721 [0.621, 0.814] | 10 ms |
| vector | 0.796 [0.694, 0.889] | 0.972 [0.926, 1.000] | 0.611 [0.504, 0.717] | 24 ms |
| fused | 0.852 [0.759, 0.935] | 0.972 [0.926, 1.000] | 0.721 [0.624, 0.815] | 32 ms |
| reranked | 0.907 [0.833, 0.972] | 0.991 [0.972, 1.000] | 0.779 [0.691, 0.863] | 872 ms |
<!-- /claim -->

GPU hours used so far: <!-- claim:gpu.hours -->16.7<!-- /claim -->.

## Run it

```bash
git clone https://github.com/arckit11/answer-recall && cd answer-recall
make demo                # saved results at http://localhost:4173, needs only Node 22.22+
make setup && make web   # Python through uv, and build the app
uv run recall ingest     # fetch, split and embed the four snapshots
uv run recall serve      # the full app at http://localhost:8010
```

Asking live questions also needs [Ollama](https://ollama.com) with `qwen3.5:4b`. `make verify` runs
everything CI runs.

## How it fits together

```mermaid
flowchart LR
  docs["kubernetes/website<br/>at four dates"] --> db[("SQLite<br/>FTS5 + vectors")]
  db --> agent["Agent loop<br/>search, read, cite"]
  cases["Test set"] --> agent
  agent --> traces["Saved traces"]
  traces --> graders["Graders<br/>rules, then a judge"]
  graders --> gate{"Gate<br/>pass or block"}
  traces --> ledger["Answer ledger"]
  db --> stale["Outdated-answer check"]
  ledger --> stale
  stale --> person["A person approves<br/>or dismisses"]
```

The agent's runs happen in private Kaggle notebooks. CI has no GPU, so it checks that saved runs
exist for exactly the code that is being merged, and recomputes the gate from them.

## Closest existing work

| Work | What it does | What is different here |
|---|---|---|
| [recall-notice](https://github.com/aravind-dumpeti/recall-notice) | Flags past answers made wrong by a document edit, and drafts corrections, on a government staff handbook | Very close to the outdated-answer part, which is therefore not a new idea. This project tries it on fast-changing versioned technical docs, inside an agent eval harness |
| [VersionRAG](https://arxiv.org/abs/2510.08109v1) | Answers questions about specific document versions | This re-checks answers that were already given |
| [StaleBench](https://zenodo.org/records/20697152) | Measures how long retrieval systems keep giving old answers after a fact changes | It is a freshness benchmark; its warning that re-indexing alone does not fix stale answers is taken up here |

## Limitations

The biggest: the test labels were made by open models and no person has checked them, so accuracy
figures measure agreement with machine-made labels. The judge is not calibrated against a person,
the models have probably seen these docs in training, and the test set is small. The full list is
in [docs/LIMITATIONS.md](docs/LIMITATIONS.md), and the procedure in [docs/METHOD.md](docs/METHOD.md).

## Data and licence

Documentation text is from [kubernetes/website](https://github.com/kubernetes/website) by The
Kubernetes Authors, licensed CC BY 4.0, with shortcodes rendered as plain text. This project is not
affiliated with Kubernetes or the CNCF. Model and library licences are in
[docs/THIRD_PARTY.md](docs/THIRD_PARTY.md).
