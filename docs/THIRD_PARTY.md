# Third-party material

| What | Licence | Used for |
|---|---|---|
| [Kubernetes documentation](https://github.com/kubernetes/website), © The Kubernetes Authors | CC BY 4.0 | The corpus, test cases, test fixtures and quoted evidence. Text is converted from Hugo Markdown to plain text |
| [BAAI/bge-small-en-v1.5](https://huggingface.co/BAAI/bge-small-en-v1.5), ONNX build by Qdrant | MIT | Embeddings |
| [ms-marco-MiniLM-L-6-v2](https://huggingface.co/Xenova/ms-marco-MiniLM-L-6-v2), ONNX build by Xenova | Apache 2.0 | Reranking |
| [`qwen3.5`](https://ollama.com/library/qwen3.5) (9b, 4b) | Apache 2.0 | The agent |
| [`gpt-oss:20b`](https://ollama.com/library/gpt-oss) | Apache 2.0 | Drafting, judging, outdated-answer checks |
| [`qwen3.8:27b`](https://ollama.com/library/qwen3.8) | Apache 2.0 (read on its Ollama page, 2026-12-26) | Blind check of test cases |
| IBM Plex Sans and Mono, Source Serif 4, through `@fontsource` | SIL OFL 1.1 | Fonts, bundled into the web build |
| React, React Router, TanStack Query, Recharts, Tailwind CSS | MIT | The web app |

The reranker's licence is the one stated by [the original model](https://huggingface.co/cross-encoder/ms-marco-MiniLM-L-6-v2).
