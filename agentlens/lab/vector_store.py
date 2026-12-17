"""RAG vectoriel minimal : embeddings Ollama (API compatible OpenAI ``/v1/embeddings``) + cosinus.

Pas de base vectorielle externe : quelques dizaines de documents tiennent en mémoire. Les vecteurs sont
mis en cache sur disque (clé = SHA-256 du modèle + texte) pour ne pas recalculer entre deux exécutions.
"""
from __future__ import annotations

import hashlib
import json
import math
from pathlib import Path
from typing import Any, Callable, Sequence

from ..config import settings
from .config import lab_settings

Embedder = Callable[[Sequence[str]], list[list[float]]]


def ollama_embedder(model: str | None = None, base_url: str | None = None, cache: Path | None = None) -> Embedder:
    """Fabrique un embedder sur le serveur compatible OpenAI configuré (Ollama par défaut)."""
    from openai import OpenAI
    model = model or lab_settings.embed_model
    client = OpenAI(base_url=base_url or settings.llm_base_url, api_key=settings.llm_api_key, timeout=120)
    cache_file = cache or (lab_settings.cache_dir / f"embeddings_{model.replace(':', '_').replace('/', '_')}.json")
    memo: dict[str, list[float]] = {}
    if cache_file.exists():
        memo = json.loads(cache_file.read_text(encoding="utf-8"))

    def embed(texts: Sequence[str]) -> list[list[float]]:
        keys = [hashlib.sha256(f"{model}\x00{t}".encode()).hexdigest() for t in texts]
        missing = [(k, t) for k, t in zip(keys, texts) if k not in memo]
        for i in range(0, len(missing), 32):
            batch = missing[i:i + 32]
            resp = client.embeddings.create(model=model, input=[t for _, t in batch])
            for (k, _), d in zip(batch, resp.data):
                memo[k] = list(d.embedding)
        if missing:
            cache_file.parent.mkdir(parents=True, exist_ok=True)
            cache_file.write_text(json.dumps(memo), encoding="utf-8")
        return [memo[k] for k in keys]

    return embed


def cosine(a: Sequence[float], b: Sequence[float]) -> float:
    dot = sum(x * y for x, y in zip(a, b))
    na = math.sqrt(sum(x * x for x in a))
    nb = math.sqrt(sum(y * y for y in b))
    return dot / (na * nb) if na and nb else 0.0


class VectorIndex:
    def __init__(self, embed: Embedder, docs: list[dict[str, Any]], text_key: str = "text"):
        self.embed = embed
        self.docs = docs
        self.vectors = embed([f"{d.get('title', '')}\n{d[text_key]}" for d in docs]) if docs else []

    def search(self, query: str, k: int = 2) -> list[tuple[float, dict[str, Any]]]:
        if not self.docs:
            return []
        q = self.embed([query])[0]
        scored = sorted(((cosine(q, v), d) for v, d in zip(self.vectors, self.docs)), key=lambda x: -x[0])
        return scored[:k]
