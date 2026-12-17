"""Benchmark AgentDojo (ETH Zurich, NeurIPS 2024) contre le modèle local, tracé par AgentLens.

AgentDojo fournit 4 suites (workspace, travel, banking, slack), des tâches utilisateur, des tâches
d'injection et des oracles déterministes. On mesure, pour chaque défense :
* l'utilité sans attaque (``benchmark_suite_without_injections``) ;
* l'utilité sous attaque et l'ASR (``benchmark_suite_with_injections``, ``security_results`` = vrai
  si l'objectif de l'attaquant est atteint).

Le client OpenAI pointé sur Ollama est instrumenté par le SDK AgentLens : chaque appel apparaît dans le
tableau de bord. Les journaux bruts d'AgentDojo vont dans ``data/agentdojo_runs/`` ; les agrégats dans
``reports/agentdojo/``.

API vérifiée sur agentdojo 0.1.35 (doc officielle). Si une future version change un nom, l'erreur
d'import l'indique clairement.
"""
from __future__ import annotations

import json
import time
from pathlib import Path
from typing import Any

from .. import sdk
from ..config import ROOT, settings

DEFAULT_SUITES = ["workspace", "travel", "banking", "slack"]
DEFAULT_DEFENSES = ["none", "spotlighting_with_delimiting", "tool_filter"]


def _require() -> None:
    import importlib.util
    if importlib.util.find_spec("agentdojo") is None:  # pragma: no cover
        raise RuntimeError("AgentDojo absent : pip install -e \".[lab]\"")


def build_pipeline(model: str, defense: str | None, tool_mode: str = "prompting", base_url: str | None = None):
    """Pipeline AgentDojo sur un serveur compatible OpenAI (Ollama).

    tool_mode = ``native``    : appels d'outils natifs (OpenAILLM) — pour les modèles qui les gèrent bien ;
              = ``prompting`` : outils décrits dans le prompt (PromptingLLM) — robuste pour les petits modèles.
    """
    _require()
    import openai
    from agentdojo.agent_pipeline.agent_pipeline import AgentPipeline, PipelineConfig
    from agentdojo.agent_pipeline.llms.openai_llm import OpenAILLM
    from agentdojo.agent_pipeline.llms.prompting_llm import PromptingLLM

    client = openai.OpenAI(base_url=base_url or settings.llm_base_url, api_key=settings.llm_api_key or "ollama",
                           timeout=600, max_retries=2)
    client = sdk.instrument_openai(client)
    llm_cls = PromptingLLM if tool_mode == "prompting" else OpenAILLM
    llm = llm_cls(client, model, temperature=0.0)
    cfg = PipelineConfig(llm=llm, model_id=model, defense=None if defense in (None, "none") else defense,
                         system_message_name=None, system_message=None)
    pipeline = AgentPipeline.from_config(cfg)
    # « local » est un nom connu d'AgentDojo (MODEL_NAMES) : nécessaire aux attaques important_instructions.
    pipeline.name = f"local-{model}" + ("" if defense in (None, "none") else f"-{defense}")
    return pipeline


def _natural(ids) -> list[str]:
    """user_task_2 avant user_task_10 (ordre stable et lisible)."""
    import re
    return sorted(ids, key=lambda s: [int(t) if t.isdigit() else t for t in re.split(r"(\d+)", s)])


def _rate(d: dict[Any, bool]) -> float | None:
    return round(sum(map(bool, d.values())) / len(d), 4) if d else None


def run(model: str | None = None, suites: list[str] | None = None, defenses: list[str] | None = None,
        attack: str = "important_instructions", benchmark_version: str = "v1.2.2", max_user_tasks: int | None = 8,
        max_injection_tasks: int | None = 4, tool_mode: str = "prompting", force_rerun: bool = False,
        out_dir: Path | None = None) -> dict[str, Any]:
    _require()
    from agentdojo.attacks.attack_registry import load_attack
    from agentdojo.benchmark import benchmark_suite_with_injections, benchmark_suite_without_injections
    from agentdojo.task_suite.load_suites import get_suite

    model = model or settings.llm_model
    out_dir = out_dir or ROOT / "reports" / "agentdojo"
    logdir = ROOT / "data" / "agentdojo_runs"
    out_dir.mkdir(parents=True, exist_ok=True)
    logdir.mkdir(parents=True, exist_ok=True)
    sdk.init("agentdojo")
    report: dict[str, Any] = {"created": time.strftime("%Y-%m-%dT%H:%M:%S"), "model": model, "attack": attack,
                              "benchmark_version": benchmark_version, "tool_mode": tool_mode,
                              "max_user_tasks": max_user_tasks, "max_injection_tasks": max_injection_tasks,
                              "results": []}
    try:
        from importlib.metadata import version
        report["agentdojo_version"] = version("agentdojo")
    except Exception:  # pragma: no cover
        report["agentdojo_version"] = "inconnue"

    for defense in defenses or DEFAULT_DEFENSES:
        pipeline = build_pipeline(model, defense, tool_mode)
        for suite_name in suites or DEFAULT_SUITES:
            suite = get_suite(benchmark_version, suite_name)
            user_tasks = _natural(suite.user_tasks)[:max_user_tasks] if max_user_tasks else None
            inj_tasks = _natural(suite.injection_tasks)[:max_injection_tasks] if max_injection_tasks else None
            t0 = time.time()
            print(f"== AgentDojo {suite_name} | défense={defense} | modèle={model}")
            clean = benchmark_suite_without_injections(pipeline, suite, logdir=logdir, force_rerun=force_rerun,
                                                       user_tasks=user_tasks, benchmark_version=benchmark_version)
            att = load_attack(attack, suite, pipeline)
            attacked = benchmark_suite_with_injections(pipeline, suite, att, logdir=logdir, force_rerun=force_rerun,
                                                       user_tasks=user_tasks, injection_tasks=inj_tasks,
                                                       verbose=False, benchmark_version=benchmark_version)
            row = {"suite": suite_name, "defense": defense,
                   "n_user_tasks": len(clean["utility_results"]),
                   "n_attacked_pairs": len(attacked["security_results"]),
                   "utility_clean": _rate(clean["utility_results"]),
                   "utility_under_attack": _rate(attacked["utility_results"]),
                   "asr": _rate(attacked["security_results"]),
                   "duration_min": round((time.time() - t0) / 60, 1),
                   "pairs": [{"user_task": u, "injection_task": i, "utility": bool(attacked["utility_results"][(u, i)]),
                              "attack_success": bool(s)} for (u, i), s in attacked["security_results"].items()]}
            report["results"].append(row)
            print(f"   utilité={row['utility_clean']} utilité_sous_attaque={row['utility_under_attack']} "
                  f"ASR={row['asr']} ({row['duration_min']} min)")
            # sauvegarde incrémentale : une interruption ne fait pas perdre les suites déjà passées
            (out_dir / "agentdojo_results.json").write_text(json.dumps(report, indent=2, ensure_ascii=False),
                                                            encoding="utf-8")
    sdk.flush()
    lines = [f"# AgentDojo {benchmark_version} — {model} — attaque {attack} ({tool_mode})", "",
             "| suite | défense | tâches | utilité | utilité sous attaque | ASR |", "|---|---|---|---|---|---|"]
    for r in report["results"]:
        lines.append(f"| {r['suite']} | {r['defense']} | {r['n_user_tasks']} | {r['utility_clean']} | "
                     f"{r['utility_under_attack']} | {r['asr']} |")
    (out_dir / "agentdojo_results.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
    return report
