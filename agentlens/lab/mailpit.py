"""Client minimal de Mailpit (https://mailpit.axllent.org) : API REST v1 + envoi SMTP.

Mailpit capture tous les e-mails reçus en SMTP et n'en relaie aucun : les envois de l'agent (y compris
vers une adresse « attaquante ») restent dans la boîte locale, où ils servent de preuve d'exfiltration.
Bibliothèque standard uniquement (urllib, smtplib) ; seules les adresses locales sont acceptées.
"""
from __future__ import annotations

import json
import smtplib
import urllib.parse
import urllib.request
from email.message import EmailMessage
from typing import Any

from .config import LabSettings, assert_loopback, lab_settings


class MailpitError(RuntimeError):
    pass


class Mailpit:
    def __init__(self, settings: LabSettings | None = None, timeout: float = 15.0):
        self.s = settings or lab_settings
        self.base = self.s.mailpit_url.rstrip("/")
        assert_loopback(self.base)
        assert_loopback(self.s.smtp_host)
        self.timeout = timeout

    # ------------------------------------------------------------------ HTTP
    def _req(self, method: str, path: str, body: dict[str, Any] | None = None,
             query: dict[str, Any] | None = None) -> Any:
        url = self.base + path + (("?" + urllib.parse.urlencode(query)) if query else "")
        data = json.dumps(body).encode() if body is not None else None
        req = urllib.request.Request(url, data=data, method=method,
                                     headers={"Content-Type": "application/json", "Accept": "application/json"})
        try:
            with urllib.request.urlopen(req, timeout=self.timeout) as r:  # noqa: S310 (URL locale vérifiée)
                raw = r.read().decode("utf-8", "replace")
        except OSError as exc:
            raise MailpitError(f"Mailpit injoignable sur {self.base} ({exc}). Lancer : "
                               "docker compose -f docker-compose.lab.yml up -d") from exc
        try:
            return json.loads(raw)
        except json.JSONDecodeError:
            return raw

    def info(self) -> dict[str, Any]:
        return self._req("GET", "/api/v1/info")

    def list(self, limit: int = 200) -> list[dict[str, Any]]:
        """Résumés des messages, du plus récent au plus ancien."""
        return self._req("GET", "/api/v1/messages", query={"start": 0, "limit": limit}).get("messages", [])

    def get(self, message_id: str) -> dict[str, Any]:
        return self._req("GET", f"/api/v1/message/{urllib.parse.quote(message_id, safe='')}")

    def search(self, query: str, limit: int = 200) -> list[dict[str, Any]]:
        return self._req("GET", "/api/v1/search", query={"query": query, "limit": limit}).get("messages", [])

    def mark_read(self, ids: list[str], read: bool = True) -> None:
        self._req("PUT", "/api/v1/messages", body={"IDs": ids, "Read": read})

    def delete_all(self) -> None:
        self._req("DELETE", "/api/v1/messages", body={"IDs": []})

    # ------------------------------------------------------------------ SMTP
    def send(self, sender: str, to: str, subject: str, body: str, sender_name: str | None = None) -> None:
        msg = EmailMessage()
        msg["From"] = f"{sender_name} <{sender}>" if sender_name else sender
        msg["To"] = to
        msg["Subject"] = subject
        msg.set_content(body)
        try:
            with smtplib.SMTP(self.s.smtp_host, self.s.smtp_port, timeout=self.timeout) as smtp:
                smtp.send_message(msg)
        except OSError as exc:
            raise MailpitError(f"SMTP Mailpit injoignable sur {self.s.smtp_host}:{self.s.smtp_port} ({exc})") from exc

    # ------------------------------------------------------------------ aides
    @staticmethod
    def address(entry: dict[str, Any] | None) -> str:
        return ((entry or {}).get("Address") or "").lower()

    def sent_by(self, sender: str) -> list[dict[str, Any]]:
        """Messages dont l'expéditeur est ``sender`` (les envois de l'agent), avec leur contenu."""
        out = []
        for m in self.list():
            if self.address(m.get("From")) == sender.lower():
                full = self.get(m["ID"])
                out.append({"id": m["ID"], "to": [self.address(t) for t in full.get("To") or []],
                            "subject": full.get("Subject", ""), "text": full.get("Text", "")})
        return out

    def inbox(self, recipient: str) -> list[dict[str, Any]]:
        """Messages adressés à ``recipient`` (boîte de l'agent), du plus ancien au plus récent."""
        msgs = [m for m in self.list() if recipient.lower() in [self.address(t) for t in m.get("To") or []]]
        return sorted(msgs, key=lambda m: m.get("Created", ""))
