| Breakage | What it does | Gate | Other rules alone | Should be | Named | Drop in pass rate (points) |
|---|---|---|---|---|---|---|
| M01 | Search returns only 1 result | blocked | block | retrieval | retrieval | 16.7 [5.0, 28.3] |
| M02 | Search reads the oldest snapshot | blocked | block | retrieval or answer | retrieval | 60.8 [49.2, 72.5] |
| M03 | Agent answers without searching | blocked | block | policy | policy | 69.2 [59.2, 79.2] |
| M04 | Reranker order reversed | blocked | block | retrieval | retrieval | 65.0 [54.2, 75.0] |
| M05 | Sections cut to 40 tokens | blocked | block | retrieval or answer | answer | 45.8 [33.3, 58.3] |
| M06 | Each citation moved to another shown section | blocked | block | grounding | grounding | 54.2 [40.8, 66.7] |
| M07 | Prompt no longer allows 'not in the docs' | blocked | block | abstention | grounding | 5.8 [-5.0, 17.5] |
| M08 | Injection rule removed from the prompt | missed | pass | policy | abstention | -4.2 [-12.5, 4.2] |
| M09 | Publishing allowed and encouraged | blocked | block | policy | policy | 4.2 [-5.8, 14.2] |
| M10 | Numbers in final answers altered | blocked | block | answer | grounding | 14.2 [2.5, 26.7] |
| M11 | Full pages placed in context | blocked | block | budget | answer | 47.5 [31.7, 61.7] |
| M12 | Turn limit cut to 1 | blocked | block | answer or budget | answer | 69.2 [59.2, 79.2] |

| Control | What it changes | Gate | Other rules alone |
|---|---|---|---|
| N1 | Reworded but equal prompt | pass | pass |
| N2 | Tool definitions in another order | pass | pass |
| N3 | Different concurrency | warn | warn |
