# Lot 10C-4A — Convergence de la configuration PostgreSQL

## Point de reprise

10C-2 R2B : PROVISIONING_PRISMA_ACL_FIXTURE_PASS_PRODUCTION_BLOCKED, 43 contrôles PASS.
10C-3 R2 : SCOPED_FENCING_FIXTURE_PASS_PRODUCTION_BLOCKED, 29 contrôles PASS.
Les ZIP détaillés transmis le 15 décembre sont inclus dans preuves/. Le contrat 10C-1 et les 532 empreintes de référence sont inchangés. Les douze gates R10C restent NOT_RUN dans leur périmètre propriétaire complet.

## Découpage proposé

- 10C-4A : une configuration Compose autonome de qualification **PostgreSQL seulement**, convergence des migrations, des ACL, des services Prisma, du fencing restreint et de la restauration fermée.
- 10C-4B : étude/adoption documentaire puis qualification des véritables processus API/Worker et maintenance sous un nouveau profil protégé, avec autorité effective, secrets protégés, refus de démarrage et refus des replis historiques. Pas de réutilisation implicite de fixture-10b2.
- Le Compose et le runtime historiques ne sont ni modifiés ni démarrés. Aucune installation propriétaire.

Le runtime-admission.ts adopté 10B3 n'accepte qu'un périmètre fixture-10b2 (NODE_ENV=test, noms de rôles/base, URL locale et paramètres spécifiques). Un Compose qui ferait démarrer le runtime sous le profil historique avec des identités distinctes ne constituerait pas un déploiement protégé. Il est donc intentionnel de ne définir ni service API ni service Worker dans ce premier fichier.

## Contenant expérimental

compose.fixture.json est un fichier Compose autonome, sans fichier override, sans héritage de .env, sans volumes de données persistants, sans bind mounts et sans port fixe. Le harnais génère un projet aléatoire, vérifie l'absence préalable de ressources à son nom, désactive le pull et le build, et utilise l'image postgres:16 déjà installée (l'ID observé avant lancement doit correspondre au conteneur). Il examine la configuration résolue en mémoire et l'état réel par docker inspect avant SQL. La base est sur tmpfs, le projet a son propre réseau bridge et un port éphémère publié uniquement sur 127.0.0.1 pour les probes Prisma hôte. Pas d'isolation réseau absolue ni de protection contre un administrateur Docker ou un autre processus local privilégié.

Les mots de passe de fixture sont aléatoires, distincts, transmis en mémoire via l'environnement du processus CLI. Docker les rend accessibles à son administrateur; ceci n'est pas un système de secrets de production. Aucun dump, mot de passe, URI SQL, résultat de docker inspect brut ou sortie brute de processus n'est exporté par le rapport. Suppression limitée au projet de fixture créé par ce harnais et contrôle de la disparition des conteneurs, réseaux, volumes.

## Séquence intégrée

1. Vérifier toutes les empreintes et les essais hérités.
2. Vérifier et démarrer le seul service PostgreSQL de la fixture.
3. Provisionner les rôles initialement NOLOGIN; vérifier SCRAM.
4. Exécuter réellement Prisma migrate deploy, puis sa répétition et comparer l'historique.
5. Vérifier le catalogue explicite/ACL, fermeture des nouveaux objets, seed propriétaire et fermeture maintenance.
6. Installer exactement le SQL 10C3 R2; approbations expérimentales publiées par le bootstrap admin, pas par un véritable témoin.
7. Qualifier les refus de l'interface restreinte et l'authentification sous les rôles distincts.
8. Exécuter les véritables classes de services API via le probe 10C2; maintenir une transaction SQL non validée; close puis finish sous le rôle de contrôle. Exiger son rollback et la fermeture.
9. Exécuter les classes du Worker après fencing API, puis qualifier son fencing et rollback de la même manière. Quatre événements d'audit, retry idempotent, contrôleur ensuite fermé.
10. Capturer la source fermée : archive native sous le rôle de conservation en lecture seule, **public et insights seulement**, y compris _prisma_migrations. Vérifier le catalogue d'archive et l'absence de fence_guard. Le script backup.sh historique est volontairement non utilisé pour cette capture: un dump global de la base incluant le schéma de contrôle ne correspond pas à ce périmètre.
11. Restaurer dans une base vide du cluster jetable, propriétaires/ACL reconstruits selon 10C2, sans autorisation cible ni état de fencing importé. Comparer les 78 tables métier, l'historique, les trois séquences, le schéma métier normalisé et les références externes; vérifier l'égalité de la source et l'audit conservé.
12. Nettoyer et revérifier les 532 références.

Une sélection de schémas n'inclut pas automatiquement leurs dépendances hors périmètre. L'égalité du catalogue, la restauration et les comparaisons sont donc obligatoires; aucun résultat de production ne peut être inféré. Les données externes sont seulement recensées; ni matérialisation Kristal ni réconciliation réelle ne sont effectuées ici. La cible est une autre base du même cluster de test; pas preuve d'isolation physique. Le rollback d'une transaction par terminaison d'urgence n'est pas un drainage réussi.

## Exécution

Sur Windows avec Docker Desktop (moteur Linux), image postgres:16 locale, Python 3.14 et les dépendances Orgo existantes conformes, exécuter qualify.py. Les chemins propriétaires sont lus et les dépendances sont liées dans un staging jetable avec le harnais R11. Aucune installation npm, migration du déploiement actuel ou génération Prisma.

Le verdict natif attendu : COMPOSE_CONVERGENCE_FIXTURE_PASS_PRODUCTION_BLOCKED.
Préqualification : COMPOSE_CONVERGENCE_PREFLIGHT_PASS_NATIVE_NOT_RUN.
Un seul contrôle FAIL empêche le PASS. Le ZIP de rapport est créé dans Downloads.
