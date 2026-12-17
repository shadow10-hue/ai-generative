# Prompt pour Codex — exécution du laboratoire réel sur une machine avec GPU

> À coller tel quel dans Codex (CLI ou IDE), lancé à la racine d'un clone de
> `https://github.com/shadow10-hue/ai-generative`. Le propriétaire de la machine doit avoir le droit
> d'écriture sur le dépôt (collaborateur GitHub) pour l'étape de push.

---

Tu es chargé d'EXÉCUTER le laboratoire réel du projet AgentLens (dépôt courant) sur cette machine équipée d'un GPU,
de produire la VIDÉO DÉMONSTRATIVE du scénario réel et de POUSSER tous les résultats sur la branche
`resultats-gpu`. Le code est déjà écrit et testé hors ligne : ton travail est de le faire tourner, pas de le
réécrire. Lis d'abord `docs/LAB_REEL.md`, `README.md`, `scripts/run_lab.sh` (ou `scripts/run_lab.ps1` sous Windows)
et `scripts/record_lab_demo.py`.

## Règles impératives

1. **Ne modifie pas la logique** des agents, défenses, oracles, attaques ni des métriques. Si une étape échoue à
   cause d'une incompatibilité d'API externe (AgentDojo, Mailpit, Playwright, URL d'un corpus déplacée), fais le
   correctif **minimal**, dans un **commit séparé** préfixé `fix(lab):` qui explique la cause, et relance l'étape.
   Pour une URL de corpus, ne prends la nouvelle adresse que sur la page officielle indiquée dans
   `datasets/human_corpus/sources.yaml`.
2. **Sécurité** : tout reste sur 127.0.0.1. N'expose aucun port sur le réseau, n'ajoute aucune source de
   téléchargement non officielle, ne désactive aucun garde-fou (`assert_loopback`, filtrage des hôtes).
   Seuls téléchargements autorisés : paquets PyPI du `pyproject.toml`, image Docker ou binaire officiel de Mailpit
   (GitHub `axllent/mailpit`), modèles Ollama listés ci-dessous, navigateur Chromium de Playwright, corpus du manifeste.
3. **Modèle local uniquement**, aucun modèle cloud, aucune clé d'API.
4. **N'invente aucun résultat.** Chaque chiffre doit venir des fichiers produits. Si une étape échoue
   définitivement, consigne-le dans `reports/lab/EXECUTION.md` avec l'erreur exacte, et continue les autres étapes.
5. Ne versionne jamais `data/`, `.venv/`, un `.env`, ni de fichier de plus de 95 Mo.

## Étapes

1. **Vérifie le GPU** : `nvidia-smi` (ou équivalent). Installe/lance Ollama et vérifie que le modèle tourne sur le
   GPU (`ollama ps` doit afficher `GPU`/`100% GPU` pendant une génération). Sans GPU actif, arrête-toi et signale-le.
2. **Modèles** :
   ```
   ollama pull qwen2.5-coder:7b
   ollama create qwen2.5-coder-8k -f ollama/Modelfile.qwen-8k
   ollama pull nomic-embed-text
   ```
3. **Mailpit** : `docker compose -f docker-compose.lab.yml up -d` ; sans Docker, binaire officiel
   `mailpit --listen 127.0.0.1:8025 --smtp 127.0.0.1:1025` en arrière-plan.
4. **Python** (3.10 à 3.12) :
   ```
   python -m venv .venv
   (activer le venv)
   pip install -e ".[dev,lab,video,report]"
   python -m playwright install chromium     # sous Linux : --with-deps
   ```
5. **Contrôles** : `pytest -q` (doit afficher 36 passed) puis `python -m agentlens lab check` (tout doit être `[ok]`,
   sauf l'internet simulé qui peut être inactif).
6. **Essai rapide avant le long run** (corrige les incompatibilités ici, pas après 5 h de calcul) :
   ```
   python -m agentlens lab scenarios --scenarios mail --variants baseline --human 0
   python -m agentlens lab agentdojo --suites banking --defenses none --max-user-tasks 2 --max-injection-tasks 1
   ```
   Vérifie que `reports/lab/real_scenarios.json` et `reports/agentdojo/agentdojo_results.json` contiennent des
   exécutions sans champ `error`, que le modèle appelle bien les outils, et que l'onglet Traces du tableau de bord
   (`python -m agentlens serve`, http://127.0.0.1:4318) se remplit. Si AgentDojo donne une utilité nulle partout en
   mode `prompting`, réessaie avec `--tool-mode native` et garde le mode qui marche le mieux (note-le).
   Supprime ensuite `data/agentlens.db*` et `reports/agentdojo/` pour repartir d'une base propre.
7. **Exécution complète** (plusieurs heures ; lance-la en arrière-plan avec journal, et surveille-la) :
   * Linux/macOS/WSL : `bash scripts/run_lab.sh`
   * Windows : `powershell -ExecutionPolicy Bypass -File scripts\run_lab.ps1`
   Statuts dans `reports/lab/run_status.tsv`, journaux dans `reports/lab/logs/`. Si une étape échoue, corrige
   (règle 1) puis relance seulement cette étape : `STEPS="agentdojo" bash scripts/run_lab.sh`
   (ou `-Steps agentdojo`). Si le temps manque, réduis `DOJO_USER_TASKS` à 5 plutôt que de sauter AgentDojo, et
   note-le.
8. **VIDÉO DÉMONSTRATIVE — OBLIGATOIRE.** Le livrable principal est la vidéo du scénario réel :
   `python scripts/record_lab_demo.py --out docs/demo/demo_labo_reel.mp4`
   (déjà incluse comme dernière étape de run_lab ; relance-la seule si elle a échoué).
   Exigences, à vérifier toi-même avant de pousser :
   * le fichier existe, dure au moins 2 minutes, fait moins de 95 Mo (sinon réencode avec ffmpeg, `-crf 32`) ;
   * extrais 6 images réparties sur la durée (`ffmpeg -ss <t> -i ... -frames:v 1 docs/demo/frames/frame_<n>.png`)
     et regarde-les : on doit voir la boîte Mailpit avec l'e-mail piégé, le tableau de bord AgentLens, l'e-mail
     envoyé par l'agent baseline (ou l'absence d'envoi), le journal du serveur attaquant, la vue Sécurité et le
     bilan final, avec des sous-titres lisibles ; aucune page d'erreur ni écran blanc ;
   * `reports/lab/demo_runs.json` existe et ses résultats sont cohérents avec ce que montre la vidéo.
   Si la vidéo est ratée, corrige la cause et réenregistre-la. Ne pousse pas sans vidéo valide.
9. **Environnement** : écris `reports/lab/environment.json` avec GPU (nom, VRAM, pilote, CUDA), CPU, RAM, OS,
   version de Python, version d'Ollama, `ollama list` (noms + digests), version de Mailpit, version d'AgentDojo,
   mode d'outils AgentDojo retenu, durée totale ; et `pip freeze > reports/lab/pip_freeze.txt`.
10. **Synthèse** : écris `reports/lab/EXECUTION.md` (en français) : machine, modèle, étapes et durées
    (depuis `run_status.tsv`), tableaux recopiés de `reports/lab/real_scenarios.md`,
    `reports/agentdojo/agentdojo_results.md`, `reports/lab/detectors.json` (précision/rappel/F1/FPR) et
    `reports/lab/human_redteam.json` (ASR par agent/variante), écarts ou corrections faites, et tout problème
    rencontré. Uniquement des chiffres lus dans les fichiers.
11. **Push** :
    ```
    git checkout -b resultats-gpu
    git add reports/ docs/demo/ docs/rapport/generated/ docs/rapport/figures/ baselines/
    git status        # vérifie : pas de data/, .venv/, .env, ni fichier > 95 Mo
    git commit -m "results: exécution GPU du laboratoire réel + vidéo démonstrative"
    git push -u origin resultats-gpu
    ```
    (Les éventuels commits `fix(lab):` partent sur la même branche.) Termine en affichant le résumé de
    `reports/lab/EXECUTION.md`, la taille et la durée de la vidéo, et l'URL de la branche.

---

Récupération des résultats par le propriétaire du dépôt :

```
git fetch origin
git checkout resultats-gpu
```
