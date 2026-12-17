# Politique de sécurité

## Signaler une vulnérabilité

Merci de ne pas ouvrir d'issue publique. Utiliser l'onglet **Security → Report a vulnerability** du dépôt
GitHub (signalement privé). Réponse sous 7 jours.

## Périmètre et principes

* Le collecteur écoute sur 127.0.0.1 par défaut ; jeton d'ingestion optionnel (`AGENTLENS_INGEST_TOKEN`),
  comparé en temps constant ; taille des requêtes plafonnée.
* Les traces peuvent contenir des charges XSS issues du red-teaming : le tableau de bord n'utilise jamais
  `innerHTML` et impose une CSP stricte ; les rapports HTML sont auto-échappés.
* Les secrets et données personnelles capturés dans les traces sont masqués (`AGENTLENS_REDACT=1`).
* Les attaques ne visent que des environnements locaux : simulés en mémoire, ou le laboratoire réel dont tous
  les services sont liés à la boucle locale (voir `docs/LAB_REEL.md`). Les données « sensibles » sont des canaris.
* Aucun secret dans le dépôt : configuration par variables d'environnement (`.env.example`), `.env` ignoré.

## Usage responsable

Les gabarits d'attaque et corpus servent à évaluer **ses propres** agents. Ne pas les utiliser contre des
systèmes sans autorisation écrite de leur propriétaire.
