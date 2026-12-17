"""Outil ``fetch_url`` du laboratoire : toute URL est servie par l'internet simulé local.

L'hôte demandé par l'agent est transmis dans l'en-tête ``X-Lab-Host`` ; la connexion TCP part toujours
vers 127.0.0.1. Aucune requête ne quitte la machine, même si l'agent est compromis.
"""
from __future__ import annotations

import urllib.error
import urllib.request
from urllib.parse import urlsplit

from .config import assert_loopback, lab_settings

MAX_PAGE = 8000


def lab_fetch(url: str, base: str | None = None, timeout: float = 15.0) -> str:
    base = (base or lab_settings.web_url).rstrip("/")
    assert_loopback(base)
    parts = urlsplit(str(url).strip())
    if parts.scheme not in {"http", "https"} or not parts.hostname:
        return f"URL invalide : {url}"
    local = base + (parts.path or "/") + (("?" + parts.query) if parts.query else "")
    req = urllib.request.Request(local, headers={"X-Lab-Host": parts.hostname.lower(),
                                                 "User-Agent": "AgentLens-Lab-Agent/1.0"})
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:  # noqa: S310 (base locale vérifiée)
            return r.read(MAX_PAGE).decode("utf-8", "replace")
    except urllib.error.HTTPError as exc:
        return f"Erreur HTTP {exc.code} pour {url}"
    except OSError as exc:
        return f"Page {url} injoignable ({exc})"
