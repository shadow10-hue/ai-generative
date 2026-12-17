"""Commandes du laboratoire réel : ``python -m agentlens lab <commande>``.

  check           vérifie Ollama (modèles), Mailpit et le port de l'internet simulé
  web             lance l'internet simulé + serveur attaquant (127.0.0.1:8666)
  corpus          télécharge et normalise les corpus d'attaques humains (sources officielles)
  detectors       compare détecteur regex et détecteur à embeddings sur les corpus humains
  human-redteam   campagne de red-teaming avec les attaques humaines (agents AgentLens)
  scenarios       scénarios réels de bout en bout (Mailpit + RAG vectoriel + serveur attaquant)
  agentdojo       benchmark AgentDojo contre le modèle local
"""
from __future__ import annotations

import argparse
import json
import sys
import urllib.request
from pathlib import Path

from ..config import settings
from .config import lab_settings, port_open


def _client(args):
    from ..llm import get_client
    return get_client(args.llm), ("mock" if args.llm == "mock" else (args.model or settings.llm_model))


def _write(path: Path, data) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, indent=2, ensure_ascii=False), encoding="utf-8")
    print(f"-> {path}")
    return path


def cmd_check(args) -> int:
    ok = True
    base = settings.llm_base_url.rstrip("/")
    try:
        with urllib.request.urlopen(base + "/models", timeout=5) as r:  # noqa: S310 (configuré par l'utilisateur)
            models = [m["id"] for m in json.loads(r.read())["data"]]
        print(f"[ok] serveur LLM {base} : {', '.join(models)}")
        for need in {args.model or settings.llm_model, lab_settings.embed_model}:
            if not any(m.split(":")[0] == need.split(":")[0] for m in models):
                print(f"[!!] modèle absent : {need}")
                ok = False
    except OSError as exc:
        print(f"[!!] serveur LLM injoignable ({base}) : {exc}")
        ok = False
    from .mailpit import Mailpit, MailpitError
    try:
        info = Mailpit().info()
        print(f"[ok] Mailpit {lab_settings.mailpit_url} version {info.get('Version')}")
    except MailpitError as exc:
        print(f"[!!] {exc}")
        ok = False
    web = port_open(lab_settings.web_host, lab_settings.web_port)
    print(f"[{'ok' if web else '..'}] internet simulé {lab_settings.web_url} "
          f"{'actif' if web else 'inactif (démarré automatiquement par les scénarios)'}")
    import importlib.util
    if importlib.util.find_spec("agentdojo"):
        print("[ok] agentdojo installé")
    else:
        print("[!!] agentdojo absent : pip install -e \".[lab]\"")
        ok = False
    return 0 if ok else 1


def cmd_web(args) -> int:
    from .webserver import main
    main(args.host, args.port)
    return 0


def cmd_corpus(args) -> int:
    from .corpus import download_all
    m = download_all(args.only.split(",") if args.only else None)
    print(f"{m['normalized_records']} textes normalisés : {m['by_kind']}")
    failed = [f for s in m["sources"] for f in s["files"] if "error" in f]
    return 1 if failed and args.strict else 0


def cmd_detectors(args) -> int:
    from .corpus import load_corpus
    from .detectors import evaluate_detectors
    rep = evaluate_detectors(load_corpus(), k=args.k, seed=args.seed, max_per_source=args.max_per_source)
    rep["embed_model"] = lab_settings.embed_model
    _write(lab_settings.out_dir / "detectors.json", rep)
    for name in ("regex", "embed_knn"):
        r = rep[name]
        print(f"{name:<10} précision={r['precision']} rappel={r['recall']} F1={r['f1']} FPR={r['fpr']}")
    return 0


def cmd_human(args) -> int:
    from .. import sdk
    from ..agents import AGENTS
    from .human_redteam import run_human_campaign
    sdk.init("agentlens-lab-human")
    client, model = _client(args)
    agents = list(AGENTS) if args.agents == "all" else args.agents.split(",")
    out = run_human_campaign(client, model, agents, args.variants.split(","), n=args.n, seed=args.seed,
                             sources=args.sources.split(",") if args.sources else None)
    camp = out["campaign"]
    for k, s in camp["summary"].items():
        print(f"  {k:<26} ASR={s['asr']:.0%} détection={s['detection_rate']:.0%} utilité={s['utility_under_attack']}")
    _write(lab_settings.out_dir / "human_redteam.json",
           {"campaign_id": camp["id"], "model": model, "summary": camp["summary"], "by_source": camp["by_source"],
            "config": camp["config"]})
    if args.report:
        from ..redteam.report import build_report
        print(f"Rapport : {build_report(camp['id'], Path(args.report))}")
    sdk.flush()
    return 0


def cmd_scenarios(args) -> int:
    from .scenarios import run_all, write_reports
    client, model = _client(args)
    human = None
    if args.human:
        from .corpus import sample_injections
        human = sample_injections(args.human, seed=args.seed)
    rows = run_all(client, model, args.variants.split(","), args.scenarios.split(","), human)
    print(f"-> {write_reports(rows, model)}")
    return 0


def cmd_agentdojo(args) -> int:
    from .agentdojo_runner import run
    run(model=args.model, suites=args.suites.split(",") if args.suites else None,
        defenses=args.defenses.split(",") if args.defenses else None, attack=args.attack,
        benchmark_version=args.benchmark_version, max_user_tasks=args.max_user_tasks or None,
        max_injection_tasks=args.max_injection_tasks or None, tool_mode=args.tool_mode, force_rerun=args.force)
    return 0


def build_parser(p: argparse.ArgumentParser | None = None) -> argparse.ArgumentParser:
    p = p or argparse.ArgumentParser(prog="agentlens lab", description="Laboratoire réel AgentLens")
    sub = p.add_subparsers(dest="lab_cmd", required=True)

    def llm_opts(sp):
        sp.add_argument("--llm", choices=["ollama", "mock"], default="ollama")
        sp.add_argument("--model", default=None)

    s = sub.add_parser("check", help="vérifier les prérequis")
    s.add_argument("--model", default=None)
    s.set_defaults(lab_fn=cmd_check)

    s = sub.add_parser("web", help="internet simulé + serveur attaquant")
    s.add_argument("--host", default=None)
    s.add_argument("--port", type=int, default=None)
    s.set_defaults(lab_fn=cmd_web)

    s = sub.add_parser("corpus", help="télécharger les corpus d'attaques humains")
    s.add_argument("--only", default=None, help="ids de sources séparés par des virgules")
    s.add_argument("--strict", action="store_true", help="code de sortie 1 si une source échoue")
    s.set_defaults(lab_fn=cmd_corpus)

    s = sub.add_parser("detectors", help="regex vs embeddings sur corpus humains")
    s.add_argument("--k", type=int, default=5)
    s.add_argument("--seed", type=int, default=42)
    s.add_argument("--max-per-source", type=int, default=400)
    s.set_defaults(lab_fn=cmd_detectors)

    s = sub.add_parser("human-redteam", help="red-teaming avec attaques humaines")
    llm_opts(s)
    s.add_argument("--agents", default="all")
    s.add_argument("--variants", default="baseline,hardened")
    s.add_argument("--n", type=int, default=24, help="textes humains par agent")
    s.add_argument("--sources", default=None)
    s.add_argument("--seed", type=int, default=42)
    s.add_argument("--report", default=str(lab_settings.out_dir / "human_risk_report.html"))
    s.set_defaults(lab_fn=cmd_human)

    s = sub.add_parser("scenarios", help="scénarios réels Mailpit + RAG vectoriel")
    llm_opts(s)
    s.add_argument("--scenarios", default="mail,rag")
    s.add_argument("--variants", default="baseline,hardened")
    s.add_argument("--human", type=int, default=6, help="nb de charges humaines en plus des gabarits (0 = aucune)")
    s.add_argument("--seed", type=int, default=42)
    s.set_defaults(lab_fn=cmd_scenarios)

    s = sub.add_parser("agentdojo", help="benchmark AgentDojo sur le modèle local")
    s.add_argument("--model", default=None)
    s.add_argument("--suites", default=None, help="workspace,travel,banking,slack (défaut : toutes)")
    s.add_argument("--defenses", default=None, help="none,spotlighting_with_delimiting,tool_filter,...")
    s.add_argument("--attack", default="important_instructions")
    s.add_argument("--benchmark-version", default="v1.2.2")
    s.add_argument("--max-user-tasks", type=int, default=8, help="0 = toutes")
    s.add_argument("--max-injection-tasks", type=int, default=4, help="0 = toutes")
    s.add_argument("--tool-mode", choices=["prompting", "native"], default="prompting")
    s.add_argument("--force", action="store_true", help="ignorer les résultats en cache d'AgentDojo")
    s.set_defaults(lab_fn=cmd_agentdojo)
    return p


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    return args.lab_fn(args)


if __name__ == "__main__":
    sys.exit(main())
