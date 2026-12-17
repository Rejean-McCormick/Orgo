# Lot 10D-2 — Adoption groupée du drainage Orgo

Ce pack adopte exactement les huit sources validées dans le lot 10D (7 modifications, 1 nouveau drain.ts) et ajoute six suppléments documentaires. Aucun nouveau changement source par rapport à 10D. 539 empreintes initiales, 540 finales. Les 13 originaux sont sauvegardés dans C:\mycode\.koali-update\kristal-operations-10d2-20261216.

Le rapport natif 10D est inclus et épinglé : 154 contrôles PASS, verdict DRAIN_FENCING_FIXTURE_PASS_PRODUCTION_BLOCKED. Il sert de preuve native pour les mêmes octets. Le batch ne relance pas Docker. Il refait les tests source, la compilation/typecheck, le vrai seed, les 35 tests unitaires et 38 tests intégration (37 pass + 1 skip historique), l'API et le heartbeat Worker sous PGlite isolé, avec le harnais hérité et son nettoyage. Aucun npm install, aucune génération Prisma, aucune base utilisateur.

## Utilisation

Arrêter les processus Orgo concernés et les éditeurs/modifications parallèles. Consulter DIFF_10D2.patch. Exécuter dans PS7 : `py -3 -B "<dossier>\adopt.py"`. Répondre O uniquement après les tests réussis. Le rapport ZIP est écrit dans Downloads, y compris en cas de blocage. Verdict attendu FIXTURE_DRAIN_CODE_ADOPTION_PASS_PRODUCTION_BLOCKED, état ADOPTED.

Options exclusives : --preview (diff seul), --verify (empreintes et sauvegardes après adoption), --rollback (validation puis approbation distincte), --preflight (source uniquement, aucune installation); --root et --output permettent de cibler une copie et un dossier de rapports. Le dossier de sauvegarde existant est protégé; après rollback il n'est pas automatiquement réutilisé ni supprimé.

Le profil historique reste par défaut. Aucune activation de production, aucun changement de Compose, schéma, migrations, permissions ou secrets. L'installation multi-fichiers n'est pas atomique globalement; compensation si erreur, conservant les sauvegardes, sans écrasement volontaire de divergence. Éviter strictement toute modification concurrente. Ne pas confondre les attestations locales avec le gel opérationnel durable. R10D et les gates propriétaires précédentes restent ouvertes. La preuve 10D n'inclut pas la construction d'un Kristal ni la réconciliation réelle des effets.
