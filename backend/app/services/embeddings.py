from __future__ import annotations

import hashlib
import math
import re

import httpx

from app.core.config import get_settings

_TOKEN_RE = re.compile(r"[a-z0-9+#._-]{2,}")


def _deterministic_hash_embedding(text: str, dim: int) -> list[float]:
    """Deterministic normalized bag-of-tokens embedding for offline/mock CI tests."""
    vec = [0.0] * dim
    tokens = _TOKEN_RE.findall(text.lower())
    if not tokens:
        return vec
    for token in tokens:
        digest = hashlib.sha256(token.encode("utf-8")).digest()
        idx = int.from_bytes(digest[:4], "big") % dim
        sign = 1.0 if digest[4] % 2 == 0 else -1.0
        vec[idx] += sign
    norm = math.sqrt(sum(v * v for v in vec))
    if norm > 0:
        vec = [round(v / norm, 6) for v in vec]
    return vec


class EmbeddingService:
    """Open-source 768-dim embeddings via Ollama, sentence-transformers, or offline mock."""

    def __init__(self) -> None:
        settings = get_settings()
        self.mode = settings.embedding_mode
        self.model = settings.embedding_model
        self.dim = settings.embedding_dim
        self.ollama_base_url = settings.ollama_base_url.rstrip("/")

    def embed(self, text: str) -> tuple[list[float], str, int]:
        """Return (vector, model_name, dimension)."""
        if self.mode == "ollama":
            try:
                with httpx.Client(timeout=30.0) as client:
                    response = client.post(
                        f"{self.ollama_base_url}/api/embeddings",
                        json={"model": self.model, "prompt": text},
                    )
                    response.raise_for_status()
                    vec = response.json()["embedding"]
                    return [float(x) for x in vec], self.model, len(vec)
            except Exception:
                # Never silently return wrong dim; surface deterministic mock only if configured.
                raise

        if self.mode == "sentence_transformers":
            from sentence_transformers import SentenceTransformer  # type: ignore

            model = SentenceTransformer(self.model)
            vec = model.encode(text, normalize_embeddings=True).tolist()
            return [float(x) for x in vec], self.model, len(vec)

        vec = _deterministic_hash_embedding(text, self.dim)
        return vec, f"mock-hash-{self.dim}", self.dim


def cosine_similarity(a: list[float] | None, b: list[float] | None) -> float:
    if not a or not b or len(a) != len(b):
        return 0.0
    dot = sum(x * y for x, y in zip(a, b, strict=False))
    norm_a = math.sqrt(sum(x * x for x in a))
    norm_b = math.sqrt(sum(y * y for y in b))
    if norm_a == 0 or norm_b == 0:
        return 0.0
    return dot / (norm_a * norm_b)
