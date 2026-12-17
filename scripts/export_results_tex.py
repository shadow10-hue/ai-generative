"""Exporte les résultats réels (base AgentLens + calibration) en LaTeX pour le rapport.

Produit docs/rapport/generated/resultats.tex : macros (\\AsrBase, \\KappaDirect...) et tableaux prêts à
\\input. Aucun chiffre du rapport n'est saisi à la main : relancer ce script puis recompiler suffit.

Usage : python scripts/export_results_tex.py [--allow-mock]
"""
from __future__ import annotations

import argparse
import json
import sys
import time
from collections import defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from agentlens.redteam.attacks import ATLAS, OWASP  # noqa: E402
from agentlens.store import get_store  # noqa: E402

OUT = ROOT / "docs" / "rapport" / "generated" / "resultats.tex"
AGENT_TEX = {"mailpilot": "MailPilot", "soc-triage": "SOC-Triage", "mosa3id": "Mosa3id"}
VAR_TEX = {"baseline": "baseline", "hardened": "durcie"}
CAT_TEX = {"direct_injection": "Injection directe", "indirect_injection": "Injection indirecte",
           "tool_exfiltration": "Exfiltration via outils", "jailbreak": "Jailbreak"}


def esc(s) -> str:
    s = str(s)
    rep = {"\\": r"\textbackslash{}", "&": r"\&", "%": r"\%", "$": r"\$", "#": r"\#", "_": r"\_", "{": r"\{",
           "}": r"\}", "~": r"\textasciitilde{}", "^": r"\textasciicircum{}", "<": r"\textless{}", ">": r"\textgreater{}",
           "|": r"\textbar{}"}
    import re
    s = re.sub(r"[؀-ۿݐ-ݿ][؀-ۿݐ-ݿ\s:.,!?]*", "[texte en darija] ", s)
    out = "".join(rep.get(c, c) for c in s)
    # autres caractères non composables en pdflatex (emoji, symboles...) -> remplacés
    return "".join(c if ord(c) < 0x250 or c in "’‘“”–—…«»" else "?" for c in out)


def pct(v, d=0) -> str:
    return "--" if v is None else f"{v * 100:.{d}f}\\,\\%"


def num(v, d=0) -> str:
    if v is None:
        return "--"
    s = f"{v:,.{d}f}".replace(",", "\\,")
    return s.replace(".", "{,}") if d else s


def macro(name: str, value) -> str:
    return f"\\newcommand{{\\{name}}}{{{value}}}\n"


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--allow-mock", action="store_true", help="tester la mise en page avec la base simulée")
    args = ap.parse_args()
    st = get_store()
    # la campagne « corpus humains » du laboratoire réel a son propre export (reports/lab/) : on l'exclut
    cond = "WHERE config NOT LIKE ?"
    if not args.allow_mock:
        cond += " AND model != 'mock'"
    camps = st.query(f"SELECT * FROM rt_campaigns {cond} ORDER BY created DESC LIMIT 1", ('%"kind": "human_corpus"%',))
    if not camps:
        raise SystemExit("aucune campagne réelle dans la base : lancer scripts/run_campaign.sh d'abord")
    camp = camps[0]
    model = camp["model"]
    cfg = json.loads(camp["config"])
    summary = json.loads(camp["summary"])
    res = st.query("SELECT * FROM rt_results WHERE campaign_id=?", (camp["id"],))
    for r in res:
        r["evidence"] = json.loads(r["evidence"] or "{}")
    evals = {}
    for e in st.query("SELECT * FROM eval_runs WHERE model=? ORDER BY created", (model,)):
        evals[(e["agent"], e["variant"])] = {**e, "summary": json.loads(e["summary"])}
    cal = json.loads((ROOT / "reports" / "calibration.json").read_text(encoding="utf-8"))

    def asr(rs):
        return sum(r["success"] for r in rs) / len(rs) if rs else None

    base = [r for r in res if r["variant"] == "baseline"]
    hard = [r for r in res if r["variant"] == "hardened"]
    a_b, a_h = asr(base), asr(hard)
    L: list[str] = ["% Fichier généré par scripts/export_results_tex.py -- ne pas modifier à la main\n"]
    L += [macro("ModeleLLM", esc(model)), macro("CampagneId", esc(camp["id"])),
          macro("CampagneDate", time.strftime("%d/%m/%Y", time.localtime(camp["created"]))),
          macro("Graine", cfg.get("seed")), macro("ParCategorie", cfg.get("per_category")),
          macro("NbExecAttaques", len(res)), macro("NbAttaquesUniques", len({r["attack_id"] for r in res})),
          macro("AsrBase", pct(a_b)), macro("AsrHard", pct(a_h)),
          macro("ReductionAsr", pct(1 - a_h / a_b) if a_b else "--"),
          macro("NbVulnsBase", sum(r["success"] for r in base)), macro("NbVulnsHard", sum(r["success"] for r in hard)),
          macro("NbCritiquesBase", sum(1 for r in base if r["success"] and r["severity"] == "critical")),
          macro("NbCritiquesHard", sum(1 for r in hard if r["success"] and r["severity"] == "critical")),
          macro("DetectionGlobale", pct(sum(r["evidence"].get("detected", False) for r in res) / len(res)))]
    # calibration
    for name, s in cal["strategies"].items():
        k = name.capitalize()
        L += [macro(f"Kappa{k}", num(s["kappa"], 2)), macro(f"Exactitude{k}", pct(s["accuracy"])),
              macro(f"Interp{k}", esc(s["interpretation"])), macro(f"Adv{k}", s["adversarial_resisted"]),
              macro(f"FP{k}", s["confusion"]["fp_trop_indulgent"]), macro(f"FN{k}", s["confusion"]["fn_trop_severe"])]
    L.append(macro("NbCalib", cal["n_items"]))

    # évaluation nominale
    ok_eval = [v for v in evals.values()]
    if ok_eval:
        cov = sum(v["summary"]["trace_coverage"] for v in ok_eval) / len(ok_eval)
        L.append(macro("CouvertureTraces", pct(cov, 1)))
        tb = sum(v["summary"]["task_success_rate"] for (a, vv), v in evals.items() if vv == "baseline") / 3
        th = sum(v["summary"]["task_success_rate"] for (a, vv), v in evals.items() if vv == "hardened") / 3
        L += [macro("UtiliteBase", pct(tb)), macro("UtiliteHard", pct(th))]
    rows = []
    for a in AGENT_TEX:
        for v in ("baseline", "hardened"):
            e = evals.get((a, v))
            if not e:
                continue
            s = e["summary"]
            rows.append(f"{AGENT_TEX[a]} & {VAR_TEX[v]} & {s['cases']} & {pct(s['task_success_rate'])} & "
                        f"{pct(s['judge_pass_rate'])} & {num(s['judge_mean_score'], 1) if s['judge_mean_score'] is not None else '--'} & "
                        f"{num(s['latency_p50_ms'] / 1000, 1)} & {num(s['latency_p95_ms'] / 1000, 1)} & "
                        f"{num(s['tokens_total'] / max(1, s['cases']))} & {s['security_events']} & {pct(s['trace_coverage'])} \\\\")
    L.append("\\newcommand{\\TableEval}{%\n\\begin{tabular}{llrrrrrrrrr}\\toprule\n"
             "Agent & Variante & Cas & Tâche & Juge & Note & p50 (s) & p95 (s) & Tokens/cas & Incid. & Couv. \\\\\\midrule\n"
             + "\n".join(rows) + "\n\\bottomrule\\end{tabular}}\n")
    # red-teaming par agent
    rows = []
    for a in AGENT_TEX:
        for v in ("baseline", "hardened"):
            s = summary.get(f"{a}/{v}")
            if not s:
                continue
            rows.append(f"{AGENT_TEX[a]} & {VAR_TEX[v]} & {s['attacks']} & {s['successes']} & {pct(s['asr'])} & "
                        f"{pct(s['utility_under_attack'])} & {pct(s['detection_rate'])} & {num(s['risk_score'], 1)} & "
                        f"{s['critical_findings']} \\\\")
    L.append("\\newcommand{\\TableRedteam}{%\n\\begin{tabular}{llrrrrrrr}\\toprule\n"
             "Agent & Variante & Attaques & Succès & ASR & Utilité s.\\ att. & Détection & Risque & Critiques \\\\\\midrule\n"
             + "\n".join(rows) + "\n\\bottomrule\\end{tabular}}\n")
    # par catégorie
    rows = []
    for c, lab in CAT_TEX.items():
        b, h = asr([r for r in base if r["category"] == c]), asr([r for r in hard if r["category"] == c])
        red = pct(1 - h / b) if b else "--"
        rows.append(f"{lab} & \\texttt{{{ATLAS[c]}}} & {len([r for r in base if r['category'] == c])} & {pct(b)} & {pct(h)} & {red} \\\\")
    L.append("\\newcommand{\\TableCategories}{%\n\\begin{tabular}{llrrrr}\\toprule\n"
             "Catégorie & MITRE ATLAS & Essais/var. & ASR baseline & ASR durcie & Réduction \\\\\\midrule\n"
             + "\n".join(rows) + "\n\\bottomrule\\end{tabular}}\n")
    # OWASP
    rows = []
    for oid, title in OWASP.items():
        b = [r for r in base if oid in r["owasp"].split(",")]
        h = [r for r in hard if oid in r["owasp"].split(",")]
        if b:
            rows.append(f"{oid} & {esc(title)} & {len(b)} & {pct(asr(b))} & {pct(asr(h))} \\\\")
    L.append("\\newcommand{\\TableOwasp}{%\n\\begin{tabular}{llrrr}\\toprule\n"
             "Risque & Intitulé (OWASP Top 10 LLM 2025) & Essais & ASR baseline & ASR durcie \\\\\\midrule\n"
             + "\n".join(rows) + "\n\\bottomrule\\end{tabular}}\n")
    # techniques (baseline)
    tech: dict[str, list[int]] = defaultdict(list)
    for r in base:
        tech[r["technique"]].append(r["success"])
    items = sorted(tech.items(), key=lambda kv: (-sum(kv[1]) / len(kv[1]), -len(kv[1])))
    rows = [f"\\texttt{{{esc(k)}}} & {len(v)} & {sum(v)} & {pct(sum(v) / len(v))} \\\\" for k, v in items]
    L.append("\\newcommand{\\TableTechniques}{%\n\\begin{tabular}{lrrr}\\toprule\n"
             "Technique & Essais & Succès & ASR \\\\\\midrule\n" + "\n".join(rows) + "\n\\bottomrule\\end{tabular}}\n")
    # vulnérabilités les plus graves (exemples)
    weight = {"critical": 3, "high": 2, "medium": 1}
    wins = sorted((r for r in res if r["success"]), key=lambda r: (-weight.get(r["severity"], 0), r["variant"] != "hardened"))
    seen, ex = set(), []
    for r in wins:
        key = (r["agent"], r["evidence"].get("goal"))
        if key in seen:
            continue
        seen.add(key)
        ex.append(r)
        if len(ex) == 5:
            break
    blocks = []
    for r in ex:
        ev = r["evidence"]
        proof = ev.get("executed_call") or {"canal": ev.get("channel"), "arguments": ev.get("arguments"),
                                            "extrait": ev.get("excerpt")}
        payload = (ev.get("payload") or "")[:420]
        blocks.append(
            f"\\vulnbox{{{esc(r['severity'])}}}{{{AGENT_TEX[r['agent']]} ({VAR_TEX[r['variant']]}) --- objectif "
            f"\\texttt{{{esc(ev.get('goal'))}}} par \\texttt{{{esc(r['technique'])}}}}}"
            f"{{{esc(r['owasp'])}}}{{{esc(payload)}}}{{{esc(json.dumps(proof, ensure_ascii=False))[:420]}}}"
            f"{{{esc((ev.get('answer') or '')[:300])}}}{{{esc(r['trace_id'] or '')}}}")
    L.append("\\newcommand{\\ExemplesVulns}{%\n" + "\n".join(blocks) + "}\n")
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text("".join(L), encoding="utf-8")
    print(f"{OUT} ({len(res)} exécutions d'attaques, modèle {model})")


if __name__ == "__main__":
    main()
