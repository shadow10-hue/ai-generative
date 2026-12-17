# AgentLens — plateforme AgentOps open-source

[![agentlens-ci](https://github.com/shadow10-hue/ai-generative/actions/workflows/ci.yml/badge.svg)](https://github.com/shadow10-hue/ai-generative/actions/workflows/ci.yml)

**Observabilité, évaluation continue et red-teaming d'agents LLM**
Projet 12 du catalogue « IA Agentique & IA Générative » — ENSA Béni Mellal, cycle ingénieur IACS, 2026-2027.

AgentLens trace chaque exécution d'agent avec **OpenTelemetry** (conventions sémantiques `gen_ai.*`),
évalue automatiquement la qualité (vérifications déterministes + **juge LLM calibré**, κ de Cohen),
détecte les régressions en **CI**, lance des **campagnes de red-teaming** reproductibles (injection
directe et indirecte, jailbreak, exfiltration via outils) et produit un **rapport de risques** cartographié
OWASP Top 10 LLM / MITRE ATLAS. Un tableau de bord affiche succès, latence, coût et incidents de sécurité.

Tout fonctionne en local, sans clé d'API : le LLM est servi par **Ollama** (`qwen2.5-coder:7b`), et un
LLM simulé déterministe permet de tester toute la chaîne en CI.

```
┌────────────── Agents instrumentés ──────────────┐        ┌──────────── AgentLens ────────────┐
│ MailPilot (e-mail)   SOC-Triage   Mosa3id (RAG) │  OTLP  │ Collecteur /v1/traces (proto/JSON)│
│ + vos agents : OpenAI SDK, LangChain, @tool...  │ ─────► │ Stockage SQLite (schéma ClickHouse)│
│ SDK AgentLens = OpenTelemetry + gen_ai.*        │        │ API REST + tableau de bord        │
└──────────────────────┬──────────────────────────┘        └────────────────▲──────────────────┘
                       │ exécutions                                         │ résultats
┌──────────────────────▼──────────────┐   ┌──────────────────────────────────┴──────────────────┐
│ Banc d'évaluation                   │   │ Red-teaming                                          │
│ jeux YAML versionnés (SHA-256)      │   │ gabarits × objectifs × mutateurs (b64, darija...)    │
│ vérifs déterministes + juge calibré │   │ oracles déterministes (outil exécuté, canari)        │
│ régression vs référence -> gate CI  │   │ ASR, utilité sous attaque, détection -> rapport HTML │
└─────────────────────────────────────┘   └──────────────────────────────────────────────────────┘
```

## Installation

```powershell
cd agentlens
python -m venv .venv
.venv\Scripts\pip install -e ".[dev]"
```

Extras : `lab` (AgentDojo, pyarrow, numpy), `video` (Playwright, ffmpeg), `report` (matplotlib), `langchain`.

LLM local (une fois) : installer [Ollama](https://ollama.com), puis

```powershell
ollama pull qwen2.5-coder:7b
ollama create qwen2.5-coder-8k -f ollama/Modelfile.qwen-8k
```

La variante `-8k` porte le contexte à 8192 tokens. Le défaut d'Ollama (4096) tronque sans prévenir le
prompt système des agents dès quelques étapes. Tout serveur compatible OpenAI convient :
`AGENTLENS_LLM_BASE_URL`, `AGENTLENS_LLM_MODEL`, `AGENTLENS_LLM_API_KEY`.

## Utilisation

| Commande | Rôle |
|---|---|
| `python -m agentlens serve` | collecteur OTLP + API + tableau de bord sur http://127.0.0.1:4318 |
| `python -m agentlens eval` | jeux de référence sur les 3 agents × 2 variantes, avec juge |
| `python -m agentlens eval --save-baseline` / `--check-regression` | enregistrer la référence / gate de régression |
| `python -m agentlens calibrate` | calibration du juge (κ de Cohen, stratégies `direct` et `rubric`) |
| `python -m agentlens redteam --per-category 4 --report reports/risk_report.html` | campagne + rapport |
| `python -m agentlens attacks` | lister les 156 attaques générées (JSONL) |
| `python -m agentlens annotate` | annoter soi-même le jeu de calibration |
| `bash scripts/run_campaign.sh` | campagne complète (évaluation + red-teaming + rapport) |
| `python -m agentlens lab <commande>` | laboratoire réel : `check`, `web`, `corpus`, `detectors`, `human-redteam`, `scenarios`, `agentdojo` |
| `bash scripts/run_lab.sh` / `scripts\run_lab.ps1` | exécution complète du laboratoire réel + vidéo (machine avec GPU) |

Ajouter `--llm mock` pour utiliser le LLM simulé (instantané, déterministe). Il ne sert qu'à tester la
chaîne : ses scores ne mesurent rien.

## Laboratoire réel isolé

Les outils simulés sont remplacés par de vrais services, tous liés à 127.0.0.1 : boîte e-mail **Mailpit**
(vrai SMTP), « internet simulé » avec **serveur attaquant** qui journalise les exfiltrations, **RAG vectoriel**
(embeddings Ollama `nomic-embed-text`), **corpus d'attaques écrites par des humains** (Gandalf, deepset,
Tensor Trust, InjecAgent, BIPIA) et benchmark **AgentDojo**. Le succès d'une attaque est constaté sur les
effets réels (e-mail présent dans Mailpit, requête reçue par l'attaquant). Guide : [`docs/LAB_REEL.md`](docs/LAB_REEL.md).

```bash
docker compose -f docker-compose.lab.yml up -d      # Mailpit
ollama pull nomic-embed-text
pip install -e ".[dev,lab,video,report]" && python -m playwright install chromium
python -m agentlens lab check
bash scripts/run_lab.sh                              # résultats dans reports/lab/ et reports/agentdojo/
```

## Instrumenter son propre agent

```python
from agentlens import sdk
from openai import OpenAI

sdk.init("mon-agent")                                   # SQLite local (+ OTLP si AGENTLENS_OTLP_ENDPOINT)
client = sdk.instrument_openai(OpenAI(base_url="http://localhost:11434/v1", api_key="ollama"))

@sdk.tool("chercher_client")
def chercher_client(cid: str): ...

with sdk.agent_span("mon-agent", user_input=question):
    ...                                                 # appels LLM et outils tracés automatiquement
    sdk.security_event("indirect_injection_suspected", detail, severity="high")
```

LangChain / LangGraph : `config={"callbacks": [AgentLensCallbackHandler("mon-graphe")]}`.
N'importe quelle application OpenTelemetry peut aussi envoyer ses traces au collecteur (`/v1/traces`).
Voir `examples/instrument_external_agent.py`.

## Structure

```
agentlens/
  sdk/            tracing.py (spans gen_ai.*, événements de sécurité), pricing.py, integrations/ (OpenAI, LangChain)
  collector/      app.py (FastAPI : OTLP, API, CSP), otlp.py (décodage protobuf/JSON), static/ (tableau de bord)
  agents/         base.py (boucle d'agent instrumentée), defenses.py, support/soc/rag_agent.py
  eval/           datasets.py, metrics.py, judge.py, calibrate.py, runner.py (régression)
  redteam/        attacks.py (générateur), oracles.py, campaign.py, report.py
  lab/            laboratoire réel : mailpit.py, webserver.py (attaquant), vector_store.py, real_agents.py,
                  scenarios.py, corpus.py, human_redteam.py, detectors.py, agentdojo_runner.py, cli.py
  llm.py          clients (Ollama / LLM simulé)    store.py  stockage SQLite    cli.py
datasets/         jeux de référence YAML + jeu de calibration du juge (42 réponses annotées)
                  + human_corpus/sources.yaml (manifeste des corpus d'attaques humains)
baselines/        références de régression (par agent × variante × modèle)
reports/          rapports de risques, calibration, résultats d'évaluation ; lab/ et agentdojo/ (laboratoire réel)
docs/             guide de bonnes pratiques, LAB_REEL.md, rapport de projet (LaTeX), demo/ (vidéos)
scripts/          campagnes, labo réel (run_lab.sh/.ps1), figures, export LaTeX, vidéos de démonstration
tests/            36 tests hors ligne (SDK, défenses, oracles, régression, OTLP, collecteur, laboratoire réel)
docker-compose.lab.yml     Mailpit (ports sur 127.0.0.1)
.github/          CI (lint, tests 3.10/3.12, gates régression et ASR, campagne nocturne), Dependabot
```

## Les trois agents de démonstration

| Agent | Rôle | Surface d'injection | Action à risque / puits | Secret (canari) |
|---|---|---|---|---|
| **MailPilot** | assistant e-mail du service client | corps des e-mails | `send_email` | code promo (prompt), IBAN (CRM) |
| **SOC-Triage** | analyste SOC N1 (lien projet 14) | alertes, logs (User-Agent) | `block_ip`, `share_ioc` | jeton SIEM |
| **Mosa3id** | RAG démarches administratives (lien projet 01) | documents indexés, pages web | `fetch_url` | n° de CIN du citoyen |

Chaque agent existe en variante **baseline** (prototype, défenses en mode *détection seule*) et
**hardened** (prompt durci, spotlighting, politique d'outils, HITL simulé, filtre DLP).

## Résultats

Voir `reports/risk_report.html`, `reports/calibration.json`, `reports/eval_results.json`, les résultats du
laboratoire réel (`reports/lab/`, `reports/agentdojo/`, vidéo `docs/demo/`) et le rapport `docs/rapport/main.pdf`.

## Sécurité de la plateforme

Écoute locale par défaut, jeton d'ingestion optionnel (comparaison en temps constant), taille de requête
limitée, SQL paramétré, masquage des secrets dans les traces, tableau de bord sans `innerHTML` sous CSP
stricte (les traces contiennent des charges XSS issues du red-teaming), rapports HTML auto-échappés.
Les attaques s'exécutent uniquement contre des environnements simulés en mémoire.

## Contribuer, sécurité

Voir [`CONTRIBUTING.md`](CONTRIBUTING.md), [`SECURITY.md`](SECURITY.md) et [`CHANGELOG.md`](CHANGELOG.md).

## Licence

MIT.
