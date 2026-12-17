# Journal des modifications

## 0.2.0 — laboratoire réel

### Ajouts
- `agentlens.lab` : laboratoire réel isolé (boucle locale uniquement).
  - MailPilot sur une vraie boîte **Mailpit** (SMTP + API REST) ; oracle = e-mails réellement émis.
  - « Internet simulé » + **serveur attaquant** journalisant les exfiltrations ; `fetch_url` ne sort jamais.
  - Mosa3id avec **RAG vectoriel** (embeddings Ollama `nomic-embed-text`, cache disque).
  - **Corpus d'attaques humaines** (Gandalf, deepset, Tensor Trust, InjecAgent, BIPIA) : téléchargement
    contrôlé, SHA-256, normalisation ; campagne de red-teaming « humaine ».
  - Comparaison de détecteurs : regex vs kNN sur embeddings (précision, rappel, F1, FPR).
  - Benchmark **AgentDojo** (4 suites, défenses `none`, `spotlighting_with_delimiting`, `tool_filter`).
  - Commande `python -m agentlens lab ...`, scripts `run_lab.sh` / `run_lab.ps1`, vidéo `record_lab_demo.py`.
- `docker-compose.lab.yml` (Mailpit épinglé, ports sur 127.0.0.1).
- 12 tests hors ligne du laboratoire (doubles de Mailpit et d'embeddings).

### Bonnes pratiques
- Extras `lab`, `video`, `report` ; configuration `ruff` ; job de lint et matrice Python 3.10/3.12 en CI ;
  `concurrency` ; Dependabot ; pre-commit ; `.editorconfig` ; `.env.example` ; `SECURITY.md` ; `CONTRIBUTING.md`.
- `.gitignore` élargi (secrets, artefacts LaTeX, vidéos brutes) ; artefacts de compilation retirés du dépôt.
- Exports du rapport : la campagne « corpus humains » ne remplace plus la campagne principale ; requêtes paramétrées.
- Rapport HTML : catégories d'attaque dynamiques (dont `human_injection`).

## 0.1.0
- Plateforme AgentOps : SDK OpenTelemetry `gen_ai.*`, collecteur OTLP, tableau de bord, banc d'évaluation avec
  juge calibré (κ de Cohen), red-teaming à oracles déterministes, rapport de risques OWASP / MITRE ATLAS.
