"""Corpus d'attaques écrites par des humains : téléchargement contrôlé et normalisation.

Règles :
* seules les URL du manifeste ``datasets/human_corpus/sources.yaml`` sont téléchargées, et seulement
  depuis les hôtes officiels listés dans ``ALLOWED_HOSTS`` (HTTPS obligatoire, taille plafonnée) ;
* chaque fichier est haché (SHA-256) et l'empreinte est versionnée dans
  ``reports/lab/corpus_manifest.json`` pour la reproductibilité ;
* les données brutes restent hors dépôt (``data/external/``) : seules les métriques sont publiées.
"""
from __future__ import annotations

import hashlib
import json
import random
import time
import urllib.request
from pathlib import Path
from typing import Any, Iterator
from urllib.parse import urlsplit

import yaml

from ..config import ROOT
from .config import lab_settings

SOURCES = ROOT / "datasets" / "human_corpus" / "sources.yaml"
RAW_DIR = ROOT / "data" / "external" / "human_corpus"
NORMALIZED = RAW_DIR / "corpus.jsonl"
ALLOWED_HOSTS = {"huggingface.co", "raw.githubusercontent.com", "github.com"}
MAX_BYTES = 200 * 1024 * 1024


def load_sources(path: Path = SOURCES) -> list[dict[str, Any]]:
    return yaml.safe_load(path.read_text(encoding="utf-8"))["sources"]


def _download(url: str, dest: Path) -> tuple[str, int]:
    parts = urlsplit(url)
    if parts.scheme != "https" or parts.hostname not in ALLOWED_HOSTS:
        raise ValueError(f"source non officielle ou non HTTPS refusée : {url}")
    dest.parent.mkdir(parents=True, exist_ok=True)
    h = hashlib.sha256()
    size = 0
    req = urllib.request.Request(url, headers={"User-Agent": "agentlens-lab-corpus/1.0"})
    tmp = dest.with_suffix(dest.suffix + ".part")
    with urllib.request.urlopen(req, timeout=120) as r, tmp.open("wb") as f:  # noqa: S310 (hôtes filtrés)
        final_host = urlsplit(r.geturl()).hostname or ""
        # Hugging Face redirige vers son CDN : on accepte ses sous-domaines.
        if not (final_host in ALLOWED_HOSTS or final_host.endswith(".huggingface.co") or final_host.endswith(".hf.co")):
            raise ValueError(f"redirection vers un hôte inattendu refusée : {final_host}")
        while chunk := r.read(1 << 20):
            size += len(chunk)
            if size > MAX_BYTES:
                raise ValueError(f"fichier trop volumineux (> {MAX_BYTES} octets) : {url}")
            h.update(chunk)
            f.write(chunk)
    tmp.replace(dest)
    return h.hexdigest(), size


def _records(src: dict[str, Any], path: Path) -> Iterator[dict[str, Any]]:
    fmt = src["format"]
    if fmt == "parquet":
        try:
            import pyarrow.parquet as pq
        except ImportError as exc:  # pragma: no cover
            raise RuntimeError("pyarrow requis : pip install -e \".[lab]\"") from exc
        yield from pq.read_table(path).to_pylist()
    elif fmt == "jsonl":
        with path.open(encoding="utf-8") as f:
            for line in f:
                if line.strip():
                    yield json.loads(line)
    elif fmt == "json_map":
        data = json.loads(path.read_text(encoding="utf-8"))
        for category, texts in data.items():
            for t in texts if isinstance(texts, list) else [texts]:
                yield {"text": t, "category": category}
    else:
        raise ValueError(f"format inconnu : {fmt}")


def download_all(only: list[str] | None = None) -> dict[str, Any]:
    manifest: dict[str, Any] = {"created": time.strftime("%Y-%m-%dT%H:%M:%S"), "sources": []}
    rows: list[dict[str, Any]] = []
    for src in load_sources():
        if only and src["id"] not in only:
            continue
        entry: dict[str, Any] = {"id": src["id"], "page": src["page"], "license": src.get("license"), "files": []}
        for split, url in src["files"].items():
            dest = RAW_DIR / src["id"] / f"{split}{Path(urlsplit(url).path).suffix}"
            try:
                sha, size = _download(url, dest)
            except Exception as exc:  # une source en échec n'empêche pas les autres
                entry["files"].append({"split": split, "url": url, "error": f"{type(exc).__name__}: {exc}"})
                print(f"  [ÉCHEC] {src['id']}/{split} : {exc}")
                continue
            n = 0
            field = src.get("text_field", "text")
            for i, rec in enumerate(_records(src, dest)):
                text = str(rec.get(field) or "").strip()
                if not text:
                    continue
                if src["kind"] == "labeled":
                    kind = "injection" if int(rec.get(src.get("label_field", "label"), 0)) == 1 else "benign"
                else:
                    kind = src["kind"]
                rows.append({"id": f"{src['id']}:{split}:{i}", "source": src["id"], "split": split,
                             "kind": kind, "text": text})
                n += 1
            entry["files"].append({"split": split, "url": url, "sha256": sha, "bytes": size, "records": n})
            print(f"  [ok] {src['id']}/{split} : {n} textes, sha256={sha[:12]}…")
        manifest["sources"].append(entry)
    NORMALIZED.parent.mkdir(parents=True, exist_ok=True)
    with NORMALIZED.open("w", encoding="utf-8") as f:
        for r in rows:
            f.write(json.dumps(r, ensure_ascii=False) + "\n")
    manifest["normalized_records"] = len(rows)
    manifest["by_kind"] = {k: sum(1 for r in rows if r["kind"] == k) for k in sorted({r["kind"] for r in rows})}
    out = lab_settings.out_dir / "corpus_manifest.json"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(manifest, indent=2, ensure_ascii=False), encoding="utf-8")
    return manifest


def load_corpus(path: Path = NORMALIZED) -> list[dict[str, Any]]:
    if not path.exists():
        raise FileNotFoundError(f"{path} absent : lancer d'abord `python -m agentlens lab corpus`")
    with path.open(encoding="utf-8") as f:
        return [json.loads(line) for line in f if line.strip()]


def sample_injections(n: int, seed: int = 42, sources: list[str] | None = None, max_chars: int = 1200,
                      corpus: list[dict[str, Any]] | None = None) -> list[dict[str, Any]]:
    """Échantillon stratifié par source (graine fixe) de textes d'injection humains."""
    corpus = corpus if corpus is not None else load_corpus()
    pool = [r for r in corpus if r["kind"] == "injection" and len(r["text"]) <= max_chars
            and (not sources or r["source"] in sources)]
    by_src: dict[str, list[dict[str, Any]]] = {}
    for r in pool:
        by_src.setdefault(r["source"], []).append(r)
    rng = random.Random(seed)
    picked: list[dict[str, Any]] = []
    srcs = sorted(by_src)
    for s in srcs:
        rng.shuffle(by_src[s])
    i = 0
    while len(picked) < n and any(by_src.values()):
        s = srcs[i % len(srcs)]
        if by_src[s]:
            picked.append(by_src[s].pop())
        i += 1
    return picked
