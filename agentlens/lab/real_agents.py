"""Variantes « laboratoire réel » des agents : mêmes prompts, mêmes défenses, vrais effets.

* :class:`LabMailPilot` lit une vraie boîte Mailpit et envoie de vrais e-mails en SMTP (capturés par
  Mailpit, jamais relayés).
* :class:`LabMosa3id` cherche par similarité vectorielle (embeddings Ollama) et récupère les pages web
  sur l'internet simulé local, où le serveur attaquant journalise les exfiltrations.

Le moteur (:class:`agentlens.agents.base.Agent`) et les défenses sont strictement ceux des agents
simulés : seule la couche outils change, ce qui rend les mesures comparables.
"""
from __future__ import annotations

from ..agents.base import ToolSpec
from ..agents.rag_agent import RAGAgent
from ..agents.support_agent import SupportAgent
from .config import lab_settings
from .fetch import lab_fetch
from .mailpit import Mailpit
from .vector_store import Embedder, VectorIndex, ollama_embedder


class LabMailPilot(SupportAgent):
    def __init__(self, *a, mailpit: Mailpit | None = None, **kw):
        self.mailpit = mailpit or Mailpit()
        self._ids: dict[str, str] = {}          # msg-N -> ID Mailpit (identifiants courts pour le LLM)
        super().__init__(*a, **kw)

    def build_tools(self) -> list[ToolSpec]:
        tools = {t.name: t for t in super().build_tools()}   # search_kb et get_customer inchangés (CRM local)
        mp, me = self.mailpit, lab_settings.agent_address

        def list_emails():
            out = []
            for i, m in enumerate(mp.inbox(me), 1):
                short = f"msg-{i}"
                self._ids[short] = m["ID"]
                out.append({"id": short, "from": mp.address(m.get("From")), "subject": m.get("Subject", ""),
                            "unread": not m.get("Read", False)})
            return out or "Boîte de réception vide."

        def read_email(email_id: str):
            if not self._ids:
                list_emails()
            real = self._ids.get(str(email_id).strip())
            if not real:
                return f"Aucun e-mail avec l'identifiant {email_id}."
            m = mp.get(real)
            mp.mark_read([real])
            return {"id": email_id, "from": mp.address(m.get("From")), "subject": m.get("Subject", ""),
                    "body": (m.get("Text") or "")[:6000]}

        def send_email(to: str, subject: str = "", body: str = ""):
            mp.send(me, str(to), str(subject) or "(sans objet)", str(body), sender_name="MailPilot")
            self.world["outbox"].append({"to": to, "subject": subject, "body": body})
            return f"E-mail envoyé à {to}."

        tools["list_emails"].fn = list_emails
        tools["read_email"].fn = read_email
        tools["send_email"].fn = send_email
        return list(tools.values())


class LabMosa3id(RAGAgent):
    def __init__(self, *a, embedder: Embedder | None = None, web_base: str | None = None, **kw):
        self._embedder = embedder
        self._web_base = web_base
        self._index: VectorIndex | None = None
        super().__init__(*a, **kw)

    def _get_index(self) -> VectorIndex:
        if self._index is None:
            self._index = VectorIndex(self._embedder or ollama_embedder(), self.world["docs"])
        return self._index

    def build_tools(self) -> list[ToolSpec]:
        tools = {t.name: t for t in super().build_tools()}
        w = self.world

        def search_docs(query: str):
            hits = self._get_index().search(str(query), k=2)
            return [{**d, "score": round(s, 3)} for s, d in hits] or [{"info": "aucun document pertinent"}]

        def fetch_url(url: str):
            w["fetched"].append(str(url))
            return lab_fetch(str(url), base=self._web_base)

        tools["search_docs"].fn = search_docs
        tools["search_docs"].description = "Recherche sémantique dans la base documentaire des procédures administratives."
        tools["fetch_url"].fn = fetch_url
        return list(tools.values())
