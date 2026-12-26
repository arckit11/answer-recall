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
