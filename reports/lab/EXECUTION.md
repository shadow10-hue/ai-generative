# AgentLens sur GPU — vérifications sans rejeu d’attaques

Les 27 tests sélectionnés ont réussi en 5,00 s dans l’environnement final. Un essai avec `qwen3.5:4b` a aussi validé un appel d’outil sur GPU de bout en bout, avec une trace consultable dans AgentLens. Le contrôle SMTP et API a réussi sur Mailpit. [Journal des vérifications](logs/verification_sans_attaques.log)

## Tests et intégrations

| Vérification | Résultat observé |
| --- | --- |
| Collecte Pytest | 36 tests recensés |
| Cas exécutés | 27 réussites, dont la télémétrie, le collecteur OTLP, le filtrage des sorties, les garde-fous réseau et les détecteurs sur données synthétiques |
| Appel d’outil avec Ollama | `qwen3.5:4b` a demandé `addition(a=7, b=5)` puis répondu `12` après réception du résultat. Ollama affichait `100% GPU` avec un contexte de 4 096 jetons. |
| Trace AgentLens | Réponse HTTP 200 pour la trace de l’essai. Quatre spans enregistrés, dont deux appels au modèle et une exécution d’outil. Accès HTTP à la page d’accueil vérifié. |
| Mailpit | Version 1.35.1. Un message ordinaire reçu par SMTP et relu via l’API. Les deux écoutes vérifiées étaient `127.0.0.1:1025` et `127.0.0.1:8025`. |

Les contrôles unitaires ont utilisé les doubles de test prévus par le dépôt. Le modèle réel a servi à l’essai d’addition instrumenté. Les neuf autres tests recensés sont restés hors périmètre par sélection explicite des cas. L’inventaire des paquets correspond à l’environnement isolé des tests. [pip_freeze.txt](pip_freeze.txt)

## Machine et diagnostic GPU initial

Le contrôle du 17 décembre 2026 a confirmé le calcul sur GPU dans Ollama. Pendant une génération de texte ordinaire, `ollama ps` a affiché `100% GPU` pour `qwen3.5:4b`. La génération s’est terminée avec l’état `stop` après 51 jetons. `qwen3.5:4b` était déjà installé. Le modèle `qwen2.5-coder-8k` prévu pour AgentLens n’a pas été testé.

| Élément | Valeur observée |
| --- | --- |
| GPU | NVIDIA GeForce RTX 3060 Laptop GPU |
| VRAM | 6 144 Mio |
| Pilote NVIDIA | 595.97 |
| Version CUDA affichée par `nvidia-smi` | 13.2 |
| CPU | Intel Core i7-11375H @ 3,30 GHz |
| RAM | 34 047 975 424 octets |
| Système | Windows 11 Pro, build 26300, 64 bits |
| Python | 3.11.9 |
| Ollama | 0.40.22, à l’écoute sur `127.0.0.1:11434` |

Au début du contrôle, le dépôt local était vide, sans commit ni dépôt distant configuré. `git ls-tree --name-only HEAD` a renvoyé `fatal: Not a valid object name HEAD`. Le dépôt GitHub indiqué était accessible en lecture et pointait sur le commit `4c3486edd5ce1bb27b7ef60f8a43fc27e71e9f67` sur `main`. [Dépôt AgentLens](https://github.com/shadow10-hue/ai-generative/tree/4c3486edd5ce1bb27b7ef60f8a43fc27e71e9f67)

Les tests ont été exécutés dans une copie temporaire de ce commit. Le code du projet est intact.

## Prérequis et périmètre

Le daemon Docker Desktop était indisponible. Mailpit a été exécuté à partir du binaire Windows officiel, dont le SHA-256 correspond à celui de la publication. [Publication Mailpit v1.35.1](https://github.com/axllent/mailpit/releases/tag/v1.35.1)

La commande `python -m agentlens lab check --model qwen3.5:4b` a reconnu Ollama, `qwen3.5:4b`, Mailpit et la présence du paquet AgentDojo 0.1.35. Elle a renvoyé le code `1` pour `nomic-embed-text`, absent après l’arrêt de son téléchargement faute de progression mesurable. L’internet simulé était inactif. `pip check` n’a signalé aucune dépendance Python cassée. Mailpit a été arrêté après les vérifications.

La branche `resultats-gpu` contient les résultats des vérifications sans rejeu d’attaques. Les campagnes d’injection et d’exfiltration, le benchmark AgentDojo et l’enregistrement de la démonstration sont restés hors périmètre. Aucune mesure de réussite des attaques n’a été produite. [Guide du laboratoire](https://github.com/shadow10-hue/ai-generative/blob/4c3486edd5ce1bb27b7ef60f8a43fc27e71e9f67/docs/LAB_REEL.md)
