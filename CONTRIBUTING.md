# Contribuer

```bash
python -m venv .venv && . .venv/bin/activate     # Windows : .venv\Scripts\activate
pip install -e ".[dev]"
pre-commit install                                # optionnel : ruff + vérifications à chaque commit
pytest -q                                         # tests hors ligne (LLM simulé, aucun service requis)
ruff check .
```

Règles :

* une branche par changement (`feat/...`, `fix/...`, `lab/...`) et une pull request vers `main` ; la CI
  (lint, tests sur Python 3.10 et 3.12, gate de régression, gate d'ASR) doit être verte ;
* messages de commit à l'impératif, préfixés (`feat:`, `fix:`, `docs:`, `test:`, `chore:`, `results:`) ;
* jamais de secret, de base `data/`, de corpus brut ni de vidéo non compressée dans un commit ;
* tout nouveau chiffre du rapport doit être produit par un script (`scripts/export_results_tex.py`), pas
  saisi à la main ;
* une nouvelle attaque doit avoir un oracle déterministe ; une nouvelle défense, un test qui la contourne
  en mode `baseline` et échoue en mode `hardened`.
