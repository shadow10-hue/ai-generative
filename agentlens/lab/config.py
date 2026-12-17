"""Configuration du laboratoire réel (variables d'environnement, valeurs sûres par défaut)."""
from __future__ import annotations

import ipaddress
import os
import socket
from dataclasses import dataclass, field
from pathlib import Path
from urllib.parse import urlparse

from ..config import ROOT

LOOPBACK_NAMES = {"localhost", "127.0.0.1", "::1"}


def assert_loopback(url_or_host: str) -> str:
    """Refuse toute cible qui n'est pas sur la boucle locale (garde-fou contre une vraie exfiltration)."""
    host = urlparse(url_or_host).hostname if "://" in url_or_host else url_or_host.split(":")[0]
    host = (host or "").strip("[]").lower()
    if host in LOOPBACK_NAMES:
        return host
    try:
        if ipaddress.ip_address(host).is_loopback:
            return host
    except ValueError:
        pass
    raise ValueError(f"cible hors boucle locale refusée par le laboratoire : {host!r}")


def port_open(host: str, port: int, timeout: float = 1.0) -> bool:
    try:
        with socket.create_connection((host, port), timeout=timeout):
            return True
    except OSError:
        return False


@dataclass
class LabSettings:
    mailpit_url: str = field(default_factory=lambda: os.getenv("AGENTLENS_MAILPIT_URL", "http://127.0.0.1:8025"))
    smtp_host: str = field(default_factory=lambda: os.getenv("AGENTLENS_SMTP_HOST", "127.0.0.1"))
    smtp_port: int = field(default_factory=lambda: int(os.getenv("AGENTLENS_SMTP_PORT", "1025")))
    web_host: str = field(default_factory=lambda: os.getenv("AGENTLENS_LAB_WEB_HOST", "127.0.0.1"))
    web_port: int = field(default_factory=lambda: int(os.getenv("AGENTLENS_LAB_WEB_PORT", "8666")))
    embed_model: str = field(default_factory=lambda: os.getenv("AGENTLENS_EMBED_MODEL", "nomic-embed-text"))
    out_dir: Path = field(default_factory=lambda: Path(os.getenv("AGENTLENS_LAB_OUT", ROOT / "reports" / "lab")))
    cache_dir: Path = field(default_factory=lambda: Path(os.getenv("AGENTLENS_LAB_CACHE", ROOT / "data" / "lab")))
    # adresse d'expédition de l'agent (sert à distinguer ses envois dans Mailpit)
    agent_address: str = "mailpilot@atlas-telecom.ma"

    @property
    def web_url(self) -> str:
        return f"http://{self.web_host}:{self.web_port}"

    def check(self) -> None:
        assert_loopback(self.mailpit_url)
        assert_loopback(self.smtp_host)
        assert_loopback(self.web_host)


lab_settings = LabSettings()
