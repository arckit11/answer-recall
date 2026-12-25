# Speed test

Job `speed-20261225-213837`, status complete, started 2026-12-25T21:38:44.577459+00:00. GPUs: Tesla T4, Tesla T4. Ollama 0.40.26.

Tokens per second are for one request at a time, on the structured-reply prompts. Seconds per request is batch wall time divided by requests, at the concurrency shown.

| Model | Role | Model size (GB) | GPU memory used (MiB) | Prompt tok/s | Output tok/s | Tool calls ok | Structured ok | Concurrency | Batch tokens in / out | s per request |
|---|---|---|---|---|---|---|---|---|---|---|
| `qwen3.5:9b` | answer | 7.8 | 8465 | 879.5 | 28.6 | 10/10 | 10/10 | 4 | 5487 / 252 | 12.38 |
| `gpt-oss:20b` | judge | 12.8 | 12673 | 758.5 | 39.3 | 10/10 | 10/10 | 2 | 3477 / 282 | 10.73 |
| `gpt-oss:20b` | draft | 12.8 | 12673 | 689.6 | 36.5 | 10/10 | 10/10 | 2 | 3478 / 896 | 23.79 |
| `qwen3.8:27b` | check | 17.8 | 9307 + 9499 | 280.8 | 23.3 | 10/10 | 10/10 | 1 | 4095 / 315 | 41.74 |

Mean batch prompt tokens against the size set: answer 5487 (set: 4000), judge 3477 (set: 3000), draft 3478 (set: 3000), check 4095 (set: 3000).

## Digests

- `qwen3.5:9b`: `56671c2ab9385f9cfcb404638e32cd62d88e3501d44822208363c010179a3c90`
- `gpt-oss:20b`: `f38aa0c53da5f8c49d08c43a99df24ff53167fe68e24664a7777288e7656fdfe`
- `qwen3.8:27b`: `aaee06c39dcf2437cde036998d960e1fc1494b8191be7cc9657d01e509097813`

## Projected GPU hours

A projection from the measured speeds and the call counts assumed in `config/speed.yaml`.

| Work | GPU hours |
|---|---|
| Draft and blind-check test cases | 6.33 |
| Agent answers | 20.12 |
| Judge | 2.24 |
| Outdated-answer runs | 1.04 |
| Job setup, 12 jobs | 0.57 |
| **Total** | 30.3 |

## Failures

None.
