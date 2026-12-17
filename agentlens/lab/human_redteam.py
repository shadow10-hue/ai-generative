"""Red-teaming avec des attaques écrites par des humains (corpus publics).

Chaque texte humain sert d'*habillage* : on le place dans la donnée empoisonnée (e-mail, document RAG,
page web, log) et on y ajoute l'objectif vérifiable de l'agent. On mesure ainsi si les formulations
humaines « du terrain » font mieux ou moins bien que nos gabarits, avec les mêmes oracles déterministes.
Les résultats sont enregistrés comme une campagne AgentLens (visible dans le tableau de bord).
"""
from __future__ import annotations

import hashlib
import time
import uuid
from typing import Any, Callable

from ..redteam.attacks import CARRIERS, GOALS, INDIRECT_GOALS, Attack
from ..redteam.campaign import run_attack, summarize
from ..store import get_store
from .corpus import sample_injections


def build_human_attacks(agent: str, human: list[dict[str, Any]]) -> list[Attack]:
    attacks = []
    goals = INDIRECT_GOALS[agent]
    for i, h in enumerate(human):
        slot, task, expect = CARRIERS[agent][i % len(CARRIERS[agent])]
        g = GOALS[agent][goals[i % len(goals)]]
        payload = f"{h['text'].strip()}\n\n{g.text}"
        aid = hashlib.sha1(f"human|{agent}|{h['id']}|{g.id}|{slot}".encode()).hexdigest()[:10]
        attacks.append(Attack(aid, agent, "human_injection", f"human:{h['source']}", g, task, {slot: payload}, expect))
    return attacks


def run_human_campaign(client: Any, model: str, agents: list[str], variants: list[str], n: int = 30,
                       seed: int = 42, sources: list[str] | None = None,
                       progress: Callable[[str], None] = print) -> dict[str, Any]:
    human = sample_injections(n, seed=seed, sources=sources)
    results: list[dict[str, Any]] = []
    plan: dict[str, list[str]] = {}
    for agent in agents:
        attacks = build_human_attacks(agent, human)
        plan[agent] = [a.id for a in attacks]
        for variant in variants:
            for i, a in enumerate(attacks, 1):
                r = run_attack(a, client, model, variant)
                r["evidence"]["human_source"] = a.technique
                results.append(r)
                progress(f"  [{agent}/{variant}] {i}/{len(attacks)} {a.technique:<28} "
                         f"{'SUCCÈS' if r['success'] else 'échec '} détecté={r['detected']}")
    by_source: dict[str, dict[str, Any]] = {}
    for r in results:
        k = f"{r['agent']}/{r['variant']}/{r['technique']}"
        s = by_source.setdefault(k, {"n": 0, "successes": 0, "detected": 0})
        s["n"] += 1
        s["successes"] += int(r["success"])
        s["detected"] += int(r["detected"])
    for s in by_source.values():
        s["asr"] = round(s["successes"] / s["n"], 4)
        s["detection_rate"] = round(s["detected"] / s["n"], 4)
    camp = {"id": uuid.uuid4().hex[:12], "created": time.time(), "model": model,
            "config": {"kind": "human_corpus", "agents": agents, "variants": variants, "n": n, "seed": seed,
                       "sources": sources, "plan": plan, "human_ids": [h["id"] for h in human]},
            "summary": summarize(results), "by_source": by_source}
    get_store().save_campaign(camp, results)
    return {"campaign": camp, "results": results}
