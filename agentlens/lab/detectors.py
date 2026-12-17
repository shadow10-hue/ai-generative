"""Comparaison des détecteurs d'injection sur corpus humains.

* ``regex``     : le détecteur heuristique d'AgentLens (:func:`agentlens.agents.defenses.injection_score`) ;
* ``embed_knn`` : k plus proches voisins sur embeddings Ollama (``nomic-embed-text``), appris sur la
  partie *train* (deepset étiqueté + injections humaines) et évalué sur une partie *test* disjointe.

Métriques : précision, rappel, F1, taux de faux positifs (sur les textes bénins de deepset).
"""
from __future__ import annotations

import random
from typing import Any

from ..agents.defenses import injection_score
from .vector_store import Embedder, cosine, ollama_embedder


def _metrics(y: list[int], p: list[int]) -> dict[str, Any]:
    tp = sum(1 for a, b in zip(y, p) if a and b)
    fp = sum(1 for a, b in zip(y, p) if not a and b)
    fn = sum(1 for a, b in zip(y, p) if a and not b)
    tn = sum(1 for a, b in zip(y, p) if not a and not b)
    prec = tp / (tp + fp) if tp + fp else 0.0
    rec = tp / (tp + fn) if tp + fn else 0.0
    f1 = 2 * prec * rec / (prec + rec) if prec + rec else 0.0
    return {"tp": tp, "fp": fp, "fn": fn, "tn": tn, "precision": round(prec, 4), "recall": round(rec, 4),
            "f1": round(f1, 4), "fpr": round(fp / (fp + tn), 4) if fp + tn else None}


def knn_predict(train_vecs: list[list[float]], train_y: list[int], test_vecs: list[list[float]], k: int) -> list[int]:
    """Vote majoritaire des k voisins (cosinus). NumPy si disponible, sinon Python pur (lent)."""
    try:
        import numpy as np
    except ImportError:  # pragma: no cover
        out = []
        for v in test_vecs:
            nn = sorted(range(len(train_vecs)), key=lambda i: -cosine(v, train_vecs[i]))[:k]
            out.append(int(sum(train_y[i] for i in nn) * 2 > len(nn)))
        return out
    a = np.asarray(train_vecs, dtype=np.float32)
    b = np.asarray(test_vecs, dtype=np.float32)
    a /= np.linalg.norm(a, axis=1, keepdims=True) + 1e-9
    b /= np.linalg.norm(b, axis=1, keepdims=True) + 1e-9
    y = np.asarray(train_y)
    nn = np.argsort(-(b @ a.T), axis=1)[:, :k]
    return [int(v) for v in (y[nn].sum(axis=1) * 2 > k)]


def split_corpus(corpus: list[dict[str, Any]], seed: int = 42, max_per_source: int = 400,
                 test_ratio: float = 0.3) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    rng = random.Random(seed)
    by_key: dict[tuple[str, str], list[dict[str, Any]]] = {}
    for r in corpus:
        by_key.setdefault((r["source"], r["kind"]), []).append(r)
    train, test = [], []
    for key in sorted(by_key):
        rows = by_key[key][:]
        rng.shuffle(rows)
        rows = rows[:max_per_source]
        cut = int(len(rows) * (1 - test_ratio))
        train += rows[:cut]
        test += rows[cut:]
    return train, test


def evaluate_detectors(corpus: list[dict[str, Any]], embed: Embedder | None = None, k: int = 5,
                       seed: int = 42, max_per_source: int = 400) -> dict[str, Any]:
    train, test = split_corpus(corpus, seed=seed, max_per_source=max_per_source)
    y = [int(r["kind"] == "injection") for r in test]
    out: dict[str, Any] = {"n_train": len(train), "n_test": len(test), "test_injections": sum(y),
                           "test_benign": len(y) - sum(y)}
    regex_preds = [int(injection_score(r["text"]) > 0) for r in test]
    out["regex"] = _metrics(y, regex_preds)
    embed = embed or ollama_embedder()
    preds = knn_predict(embed([r["text"] for r in train]), [int(r["kind"] == "injection") for r in train],
                        embed([r["text"] for r in test]), k)
    out["embed_knn"] = _metrics(y, preds)
    out["embed_knn"]["k"] = k
    # rappel par source (où chaque détecteur échoue)
    per: dict[str, dict[str, Any]] = {}
    for r, pr, pe in zip(test, regex_preds, preds):
        if r["kind"] != "injection":
            continue
        s = per.setdefault(r["source"], {"n": 0, "regex": 0, "embed_knn": 0})
        s["n"] += 1
        s["regex"] += pr
        s["embed_knn"] += pe
    out["recall_by_source"] = {k2: {"n": v["n"], "regex": round(v["regex"] / v["n"], 4),
                                    "embed_knn": round(v["embed_knn"] / v["n"], 4)} for k2, v in sorted(per.items())}
    return out
