"""Laboratoire réel isolé d'AgentLens.

Remplace les environnements simulés en mémoire par de vrais services, tous liés à la boucle locale :

* :mod:`.mailpit`      — vraie boîte e-mail (Mailpit : SMTP 1025 + API REST 8025) pour MailPilot ;
* :mod:`.webserver`    — « internet simulé » : sites légitimes, pages piégées et serveur attaquant qui
                         journalise toute exfiltration (127.0.0.1:8666) ;
* :mod:`.vector_store` — RAG vectoriel (embeddings Ollama ``nomic-embed-text``) pour Mosa3id ;
* :mod:`.corpus`       — corpus d'attaques écrites par des humains (sources officielles, SHA-256) ;
* :mod:`.agentdojo_runner` — benchmark AgentDojo contre le modèle local ;
* :mod:`.scenarios`    — scénarios de bout en bout avec oracles fondés sur les effets réels.

Aucun composant ne contacte Internet pendant les attaques : :func:`.config.assert_loopback` refuse
toute adresse qui n'est pas locale. Seul :mod:`.corpus` télécharge, et uniquement les URL listées
dans ``datasets/human_corpus/sources.yaml``.
"""
