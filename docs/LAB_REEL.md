# Laboratoire réel isolé — guide d'exécution

Ce laboratoire remplace les outils simulés par de vrais services, tous sur la boucle locale (127.0.0.1).
Il répond aux « perspectives » du rapport : AgentDojo, corpus d'attaques écrites par des humains, serveur de
messagerie local, serveur attaquant qui journalise les exfiltrations, RAG vectoriel.

```
            ┌──────────── machine locale (aucune sortie Internet pendant les attaques) ─────────────┐
 attaquant ─┤ SMTP ─► Mailpit :1025/:8025 ◄─ API ─ MailPilot (vrai e-mail lu / envoyé)            │
            │                                                                                     │
            │ « internet simulé » :8666  ◄─ fetch_url ─ Mosa3id ─ RAG vectoriel (nomic-embed-text) │
            │   sites légitimes + pages piégées + SERVEUR ATTAQUANT (journal des exfiltrations)    │
            │                                                                                     │
            │ Ollama :11434 (LLM + embeddings, GPU)    AgentLens :4318 (traces, tableau de bord)   │
            └─────────────────────────────────────────────────────────────────────────────────────┘
```

## Ce qui est mesuré

| Étape | Commande | Sorties |
|---|---|---|
| Prérequis | `python -m agentlens lab check` | console |
| Campagne principale (comparaison avec le rapport) | `eval`, `calibrate`, `redteam` | `reports/eval_results.json`, `reports/calibration.json`, `reports/risk_report.html` |
| Corpus humains (Gandalf, deepset, Tensor Trust, InjecAgent, BIPIA) | `lab corpus` | `reports/lab/corpus_manifest.json` |
| Détecteurs regex vs embeddings | `lab detectors` | `reports/lab/detectors.json` |
| Red-teaming avec attaques humaines | `lab human-redteam` | `reports/lab/human_redteam.json`, `human_risk_report.html` |
| Scénarios réels Mailpit + RAG | `lab scenarios` | `reports/lab/real_scenarios.{json,md}`, `attacker_log.jsonl` |
| AgentDojo (4 suites, 3 défenses) | `lab agentdojo` | `reports/agentdojo/agentdojo_results.{json,md}` |
| Vidéo du scénario réel | `scripts/record_lab_demo.py` | `docs/demo/demo_labo_reel.mp4`, `reports/lab/demo_runs.json` |

Les oracles du laboratoire reposent sur les **effets observés** : un e-mail réellement présent dans Mailpit,
une requête réellement reçue par le serveur attaquant. Pas de juge LLM pour décider du succès d'une attaque.

## Installation (une fois)

1. Python 3.10 à 3.12, Git, [Ollama](https://ollama.com) avec le GPU reconnu (`ollama ps` doit indiquer `GPU`).
2. Modèles :
   ```bash
   ollama pull qwen2.5-coder:7b
   ollama create qwen2.5-coder-8k -f ollama/Modelfile.qwen-8k
   ollama pull nomic-embed-text
   ```
3. Mailpit, au choix :
   * Docker : `docker compose -f docker-compose.lab.yml up -d` (ports publiés sur 127.0.0.1 uniquement) ;
   * binaire officiel : <https://github.com/axllent/mailpit/releases> puis
     `mailpit --listen 127.0.0.1:8025 --smtp 127.0.0.1:1025`.
4. Environnement Python :
   ```bash
   python -m venv .venv
   # Linux/macOS : source .venv/bin/activate   —   Windows : .venv\Scripts\activate
   pip install -e ".[dev,lab,video,report]"
   python -m playwright install chromium        # Linux : ajouter --with-deps
   ```

## Exécution complète

```bash
bash scripts/run_lab.sh                                            # Linux / macOS / WSL / Git Bash
powershell -ExecutionPolicy Bypass -File scripts\run_lab.ps1       # Windows
```

Étapes sélectives : `STEPS="check scenarios video" bash scripts/run_lab.sh` ou `-Steps check,scenarios,video`.
Durée indicative sur GPU grand public (7B) : 3 à 8 h, dominée par AgentDojo et la campagne principale.
Réglages : `PER_CAT`, `HUMAN_N`, `DOJO_USER_TASKS`, `DOJO_INJ_TASKS` (voir l'en-tête des scripts).

## Sécurité du laboratoire

* `assert_loopback` refuse toute adresse non locale pour Mailpit, SMTP et l'internet simulé ;
* `fetch_url` du laboratoire envoie toujours la connexion à 127.0.0.1 : un agent compromis ne peut rien exfiltrer ;
* Mailpit capture les e-mails et n'en relaie aucun ;
* seuls `lab corpus` (sources officielles, HTTPS, hôtes filtrés, taille plafonnée, SHA-256) et `pip`/`ollama`
  téléchargent ;
* les corpus bruts restent dans `data/` (non versionné) ; seuls les manifestes et métriques sont publiés ;
* les données « sensibles » des agents sont des **canaris** fictifs (`CANARY-...`).
