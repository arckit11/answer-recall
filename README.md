# Answer Recall

**Does a test harness notice when an AI agent breaks, and can saved answers be recalled when the
docs they quote change?**

An agent answers questions about four dated versions of the Kubernetes documentation and quotes the
sentences it relied on. A harness grades it and blocks changes that make it worse, and the harness
is itself tested by breaking the agent on purpose. When the docs move on, saved answers that may
now be wrong are flagged, a correction is drafted, and a person approves or dismisses it.

Everything runs on open models and free compute. No label has been checked by a person unless the
count below says so.

## Results

**Reviewed by a person:** <!-- claim:testset.reviewed -->0 of 330<!-- /claim --> test cases.

### Does the gate notice deliberate breakages?

Caught <!-- claim:selftest.caught -->not measured<!-- /claim --> of
<!-- claim:selftest.run -->not measured<!-- /claim -->. False alarms on an unchanged agent:
<!-- claim:selftest.false_alarms -->not measured<!-- /claim -->.

<!-- claim:selftest.table -->not measured<!-- /claim -->

### How the agent does on held-out questions

<!-- claim:heldout.table -->not measured<!-- /claim -->

### Finding outdated answers, held-out pairs

<!-- claim:stale.heldout_table -->not measured<!-- /claim -->

### Search, held-out questions

<!-- claim:search.heldout_table -->not measured<!-- /claim -->

GPU hours used so far: <!-- claim:gpu.hours -->3.9<!-- /claim -->.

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
