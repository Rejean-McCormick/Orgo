# Révision R2 — découverte du plugin Compose sur Windows

R1, rapport Windows b14320b68bd2 : le moteur et l'image PostgreSQL locale sont accessibles, le client Prisma correspond au couple revu; le seul contrôle FAIL est compose_cli (code 125). Les 532 références restent conformes; staging, liens de dépendances et processus enfants nettoyés. Aucun projet Compose créé.

L'environnement Docker de R1 ne conservait pas ProgramFiles. Le code Docker CLI Windows utilise ProgramFiles pour les répertoires système de découverte de plugins :
https://github.com/docker/cli/blob/master/cli-plugins/manager/manager_windows.go
La documentation Docker Desktop confirme que Compose est inclus :
https://docs.docker.com/compose/install/

Cause probable, pas confirmée sur le poste. R2 préserve exclusivement les chemins OS additionnels ProgramFiles, ProgramFiles(x86), ProgramW6432, ProgramData et ALLUSERSPROFILE, et impose un ProgramFiles absolu et existant sous Windows avant tout lancement Docker du harnais. Pas de transmission des variables DOCKER_*, COMPOSE_*, PG*, ni des secrets de l'environnement parent. Le contexte Docker est comme précédemment contrôlé afin de refuser un endpoint non local. Les secrets de fixture aléatoires demeurent injectés uniquement pour les commandes Compose prévues. Aucun binaire supplémentaire n'est installé. La version ou, en cas d'échec, la catégorie filtrée et le code de sortie du CLI sont rapportés; les chemins et sorties brutes ne sont pas exportés.

Sept tests supplémentaires : conservation des variables système, exclusion des overrides, versions DLV2/V5, version invalide, diagnostic commande inconnue et plugin non chargeable sans sortie brute. La configuration Compose et toute la chaîne SQL et Prisma restent identiques à R1, vérifiées par empreintes. La préqualification Linux ne démontre pas la réussite de la découverte de plugins Windows. Les douze gates propriétaires restent non qualifiées.
