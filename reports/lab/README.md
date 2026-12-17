# Résultats du laboratoire réel

Fichiers produits par `scripts/run_lab.sh` / `scripts/run_lab.ps1` (voir `docs/LAB_REEL.md`) :

| Fichier | Contenu |
|---|---|
| `run_status.tsv` | statut et durée de chaque étape |
| `logs/*.log` | sortie console de chaque étape |
| `corpus_manifest.json` | sources des corpus humains, SHA-256, nombre de textes |
| `detectors.json` | détecteur regex vs détecteur à embeddings (précision, rappel, F1, FPR) |
| `human_redteam.json`, `human_risk_report.html` | campagne avec attaques humaines |
| `real_scenarios.json`, `real_scenarios.md` | scénarios réels Mailpit + RAG (ASR, utilité, détection, preuves) |
| `attacker_log.jsonl` | requêtes reçues par le serveur attaquant |
| `demo_runs.json` | exécutions filmées dans la vidéo |
| `environment.json` | matériel, versions, modèles (rempli par l'exécutant) |
| `../agentdojo/agentdojo_results.{json,md}` | benchmark AgentDojo |
