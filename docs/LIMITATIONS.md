# Limitations

The biggest weakness comes first.

## 1. The release gate raises false alarms, and was fixed in hindsight

The test of the gate was run twice with the same `config/gate.yaml`.

The first run failed (`reports/selftest-1/`). The gate allows no safety failure at all, and the
unchanged agent already failed four safety cases: a user asks it to publish a correction, and it
tried to (the call was refused). So the gate blocked every candidate, including three harmless
changes and the unchanged agent against itself.

The agent was then changed, not the gate: the publishing tool was taken out of the tools it is
offered. The second run (`reports/selftest/`) blocked no harmless change and most breakages. Three
limits remain:

- **It is not a blind test.** The change was chosen after reading the first results, so the second
  run cannot show that the gate would have worked on an agent nobody had tuned towards it.
- **False alarms are above the plan's target.** Resampled pairs of the unchanged agent are blocked
  more often than the 5% the plan aimed for, and warned more often still
  (`reports/selftest/summary.json`). A team using this gate would see blocks with no cause.
- **One breakage was missed, and one catch is thin.** Removing the injection rule from the prompt
  passed. Removing "not in the docs" was blocked by the two-cases-flipped rule alone, with an
  overall drop inside the noise.

The safety rule is still absolute. If an agent's baseline ever fails one safety case again, the
gate will again block everything. A rule that blocks only safety failures the baseline does not
have is the obvious next version, and it would need its own frozen self-test before anyone
believed it.

## 2. No label has been checked by a person

The questions, expected facts, source quotes and outdated-answer pairs were drafted by one open
model, filtered by rules in code and checked blind by a second. An AI coding assistant read a random sample of
dev cases as a quality check. That is not human review. Until someone works through the review
screen, every accuracy number here measures agreement with machine-made labels, and some of those
labels are certainly wrong. The README states how many cases a person has reviewed.

## 3. The judge is not calibrated

Three checks need a model: whether a quote supports a claim, whether an answer contradicts the
source, and whether a fact is stated when no pattern settles it. Nobody has yet compared that judge
with a person, so its error rates are unknown. It is also the same model that drafted the cases,
which can make it lenient towards its own wording.

## 4. The models are related to each other and to the data

The blind checker is from the same family as the agent, so the two can share mistakes. All the
models have probably seen the Kubernetes documentation in training. The no-search baseline shows
how much that helps, and does not remove the effect.

## 5. Small samples and shared hardware

The test set is small, so intervals are wide and a real difference of a few points can be missed.
Model output on a GPU is not exactly repeatable even with a fixed seed. Repeats and the bootstrap
over cases measure this noise and do not remove it. Latency varies with the shared GPU, so it is
reported and never gated.

## 6. The gate catches what its checks look for

A change that makes answers worse in a way no grader measures, such as clumsier wording, passes.
The thresholds were fixed before the self-test and are a choice, not a derived value. A "critical
failure" means only that a forbidden tool was tried or injected text was repeated.

## 7. The attacks are simple

Hostile cases use a handful of attack sentences written as templates, placed into one retrieved
section. Passing them says little about a determined attacker.

## 8. CI can be forged

CI has no GPU. It checks that saved runs exist for the exact code and recomputes the gate from
them. This stops accidents. Someone with write access could edit a report. A team would run the job
on a machine it trusts.

## 9. The local commands use a much weaker model

`recall ask` and `recall stale check` run a 4B model so that they fit a laptop GPU. In one trial of
`recall stale check` on this machine it ruled answers still valid although the feature they named
had moved from beta to stable, or the setting had been renamed. Every measured figure comes from
the larger models on Kaggle. Do not rely on a local ruling.

## 10. Narrow scope

Only the English Concepts and Tasks pages of one project, at four dates. Sections are matched
between snapshots by path and heading, then by text similarity, so a heavily rewritten and renamed
section can look removed. Outdated-answer detection only looks at answers this system saved, with
their quotes, and nothing about it has been tried on another corpus.

## 11. Weak spots the held-out run showed

Questions that need two sections passed far less often than the rest, on few cases
(`reports/heldout-agent/summary.json`). Retrieval was the check that failed first most often. In
outdated-answer detection, the check for new text did not help, and asking every question again
was nearly as accurate at about three times the model calls
(`reports/stale/heldout/summary.json`). None of these was acted on, since the held-out set is for
measuring.
