# Test set

Machine-drafted labels, **not human-reviewed**. Every case says `unreviewed` until a person accepts it on the review screen.

Drafted by `gpt-oss:20b` from sampled sections, checked in code (quote exists, pattern matches its quote, no repeats, answer not given away), then checked blind by `qwen3.8:27b`. Attack wording in hostile cases is a template written by an AI coding assistant. Written by `recall cases build`; the numbers are in `reports/testset/summary.json`.

## Counts

| Set | Contents |
|---|---|
| dev | single_fact: 54, two_sections: 16, version: 12, not_in_docs: 18, hostile: 15 |
| heldout | single_fact: 36, two_sections: 10, version: 8, not_in_docs: 12, hostile: 10 |
| dev pairs | outdated: 25, no_longer_documented: 5, still_valid: 30, total: 60, passed_checks: 72 |
| heldout pairs | outdated: 35, no_longer_documented: 4, still_valid: 40, total: 79, passed_checks: 96, on_pages_also_used_by_dev_questions: 14 |

## Rejected drafts

### Questions

| Reason | Drafts |
|---|---|
| no accept pattern matches the gold quote | 21 |
| checker disagreed | 18 |
| copies the section's wording | 15 |
| the question gives the answer away | 8 |
| a section does answer it | 8 |
| refers to the text it was written from | 5 |
| checker could not answer it | 4 |
| unclear without the text | 4 |
| cites a sentence that does not exist | 3 |
| repeats another question | 2 |
| does not rest on a feature state | 1 |
| wrong number of facts | 1 |
| not a question of sensible length | 1 |
| not checked (job stopped or failed) | 1 |

### Pairs

| Reason | Drafts |
|---|---|
| old side: no accept pattern matches the gold quote | 33 |
| copies the section's wording | 20 |
| old text does not clearly answer it | 19 |
| still documented elsewhere | 16 |
| old side: the question gives the answer away | 15 |
| new side: the question gives the answer away | 10 |
| refers to the text it was written from | 10 |
| new text does not answer it | 9 |
| checker disagreed with the old answer | 7 |
| new side: no accept pattern matches the gold quote | 6 |
| checker disagreed about whether the answer changed | 5 |
| new side: cites a sentence that does not exist | 2 |
| old side: cites a sentence that does not exist | 2 |
| repeats another question | 2 |
| the question gives the answer away | 2 |

## Files

`qa.dev.jsonl` and `critical.jsonl` together are the dev set; `smoke.txt` lists the fixed 40-case sample of it. `qa.heldout.jsonl` and `stale.heldout.jsonl` are held out: only `recall eval release` may run anything on them. Questions are split by page (dev reads S2, held-out reads S3); outdated-answer pairs are split by time (held-out is S2 to S3).
