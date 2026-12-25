"""Embeddings on the CPU. The hash embedder is for tests that must not download a model."""

import hashlib
import re
from typing import Protocol

import numpy as np
import numpy.typing as npt

from recall import paths

Vectors = npt.NDArray[np.float32]
DIMENSIONS = 384


class Embedder(Protocol):
    def passages(self, texts: list[str]) -> Vectors: ...
    def query(self, text: str) -> Vectors: ...
    def count(self, text: str) -> int: ...


def normalise(vectors: Vectors) -> Vectors:
    norms = np.linalg.norm(vectors, axis=-1, keepdims=True)
    return np.asarray(vectors / np.where(norms == 0, 1, norms), dtype=np.float32)


class FastEmbedder:
    def __init__(self, model: str | None = None) -> None:
        from fastembed import TextEmbedding
        from tokenizers import Tokenizer

        config = paths.read_config("search.yaml")
        self.instruction: str = config["query_instruction"]
        self.model = TextEmbedding(model or config["embed_model"], cache_dir=str(paths.MODEL_CACHE))
        # A copy without truncation, so long texts are counted rather than silently cut.
        inner = self.model.model.tokenizer  # type: ignore[attr-defined]
        self.tokenizer = Tokenizer.from_str(inner.to_str())
        self.tokenizer.no_truncation()
        self.tokenizer.no_padding()

    def passages(self, texts: list[str]) -> Vectors:
        vectors = list(self.model.embed(texts, batch_size=32))
        return normalise(np.asarray(vectors, dtype=np.float32))

    def query(self, text: str) -> Vectors:
        return np.asarray(self.passages([self.instruction + text])[0], dtype=np.float32)

    def count(self, text: str) -> int:
        return len(self.tokenizer.encode(text).ids)


class HashEmbedder:
    """Bag of hashed words: similar wording gives similar vectors, with no model needed."""

    def passages(self, texts: list[str]) -> Vectors:
        out = np.zeros((len(texts), DIMENSIONS), dtype=np.float32)
        for row, text in enumerate(texts):
            for word in re.findall(r"[a-z0-9]+", text.lower()):
                digest = hashlib.blake2b(word.rstrip("s").encode(), digest_size=4).digest()
                out[row, int.from_bytes(digest, "big") % DIMENSIONS] += 1
        return normalise(out)

    def query(self, text: str) -> Vectors:
        return np.asarray(self.passages([text])[0], dtype=np.float32)

    def count(self, text: str) -> int:
        return len(re.findall(r"\w+|[^\w\s]", text))
