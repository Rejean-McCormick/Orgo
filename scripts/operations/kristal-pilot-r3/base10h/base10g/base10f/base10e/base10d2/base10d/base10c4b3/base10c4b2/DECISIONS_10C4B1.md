# Lot 10C-4B1 — Contrat de démarrage protégé Orgo

## Périmètre et point de reprise

Les lots 10C-2 R2B, 10C-3 R2 et 10C-4A R3 sont qualifiés dans leurs périmètres de fixture. Le dernier rapport confirme 67 contrôles PASS (83 tests de harnais, 532 références), Compose 5.5.1, PostgreSQL 16.13, Prisma 5.14.0, 78 tables métier + historique, 52 lignes et trois séquences comparées, restauration fermée sans ancien ACL ni fence_guard, quatre événements de fencing, nettoyage complet. Aucun démarrage réel de l'API ou du Worker dans cette composition; les classes de services sont appelées par probes hôte. Le runtime 10B-3 adopté fournit le point d'ancrage fixture-10b2, et le profil historique/PGlite reste inchangé.

D10B et D10C restent applicables. Le sous-lot 10C-4B1 adopte le contrat avant le code. Douze contrôles de démarrage ciblés seront exécutés dans 10C-4B2 et les étapes suivantes, sans transformer un résultat de fixture en PASS des gates complètes R09B/R10B/R10C.

## Décisions proposées

| ID | Décision | Exigence essentielle |
|---|---|---|
| D10C4B-01 | Sélecteur et point d'entrée distincts | Lanceur protégé explicite, pas de repli historique en cas de perte de configuration |
| D10C4B-02 | Identité immuable du lancement | Liaison instance/génération/époque/purpose/identité réelle SQL et lancement unique |
| D10C4B-03 | Décision fraîche et autorité externe | Signature liée au challenge, indépendance du domaine restauré, fixture sans autorité de production |
| D10C4B-04 | Séparation réelle des secrets et déploiement | Un secret propre à chaque service, injection contrôlée, projet autonome et aucune dépendance d'auto-maintenance |
| D10C4B-05 | Admission SQL sans élargissement des pouvoirs | Sonde de lecture bornée, aucune permission de gestion ou de fencing au runtime |
| D10C4B-06 | Maintenance explicite à usage unique | Migration et seed soumis à états/approbations distincts, aucune exécution par démarrage normal |
| D10C4B-07 | Perte d'autorité et redémarrage | Fermeture latched, aucun regrant automatique, fencing indépendant et état incertain traité |
| D10C4B-08 | Qualification et adoption progressives | Vrai runtime en fixture fermée, non-régression puis adoption distincte; profil de production bloqué |

## D10C4B-01 : point d'entrée, profils et frontières

- Le projet et le point d'entrée protégés sont opt-in, distincts du Dockerfile/Compose historiques. Point d'entrée protégé dédié API ou Worker, avec purpose fixé dans la commande/image de lancement et non déterminé par le seul environnement. Le point d'entrée appelle une initialisation protégée explicite; la suppression des variables ou la demande d'un autre profil ne peut pas entrainer le runtime historique sous ce lanceur. Il doit vérifier la config avant l'import/initialisation susceptible d'avoir des effets, puis revalider avant ouverture HTTP ou heartbeat. L'appel direct de createApp, worker ou du CLI de maintenance avec des paramètres partiels doit être testé.
- Le nom candidat **protected-postgres** est réservé au profil futur: indisponible/refusé tant que le vrai témoin, transport authentifié, isolation réelle des secrets et gates de production manquent. Une fixture ultérieure distincte **protected-postgres-fixture** peut exercer les vraies fonctions dans le projet jetable; exige un sélecteur explicite, le lanceur protégé, NODE_ENV=test, périmètre jetable et autorité de test distincte. Aucun endpoint de test configurable en protected-postgres; aucune clé de test utilisée en production. Le profil fixture-10b2 et le défaut historique ne sont ni alias ni fallback; préserver leur comportement adopté.
- Les variables d'environnement ne constituent pas une frontière de sécurité contre un acteur ayant la maîtrise du processus. Un exécutable historique lancé avec le secret opérationnel serait potentiellement capable d'accéder à SQL si le rôle est ouvert. Le vrai contrôle repose sur l'isolation des identités/secrets et le fencing indépendant. L'impossibilité de lancement direct via ce contexte doit être démontrée, pas supposée.

## D10C4B-02/03 : identité et contrat d'autorité

L'autorité propriétaire de reprise décide; PostgreSQL n'est pas le témoin et un état ACTIVE en SQL n'est jamais l'autorité. Le provisioning lie un identifiant d'instance aléatoire, génération positive, époque monotone de la politique, ID de cluster, OID et nom de database, OID et nom de login, marqueur de génération, digest de politique ACL approuvée et purpose fixe au lancement. Les identifiants d'instance et de lancement ne sont pas des PID. Les rôles SQL restent distincts par instance/génération; les noms précis seront qualifiés, pas recopiés de fixture_api/fixture_worker.

Contrat candidat orgo.protected-admission/v1: challenge à usage unique comprenant version/audience, purpose (api, worker ou opération de maintenance dédiée), instance, génération, époque, identités attendues, ID unique du lancement, nonce et, pour maintenance, ID d'opération. Réponse signée sur octets bornés et entièrement vérifiés, inclut même challenge, key_id, issued_at, expires_at, numéro de décision, état et assertions de preuve. Type/clé/compte/champs inconnus ou signature invalide refusés; aucun nonce, audience, lancement, génération ou décision périmés; fraîcheur et incertitude d'horloge vérifiées de manière fail-closed, délais expérimentaux à mesurer, aucun cache de dernier ACTIVE. Vérifier clé ancrée hors domaine de restauration, gestion de rotation et révocation; authentifier le demandeur et le transport, borner taille/délai et refuser redirection. Aucun secret privé de signature dans le runtime ou la cible. Les booléens signés ne sont que des assertions dont le producteur doit prouver l'origine (témoin, approbation, fencing et SQL), non un remplacement du protocole 09E/09F. Demandeur non autorisé ne peut obtenir la décision d'une autre identité. Les décisions de contrôle/activation et de maintenance ne sont pas interchangeables.

Conditions conjointes avant runtime : état ACTIVE ancré, aucune INTENT non résolue, autorisation de génération consommée, prédécesseur fenced vérifié, aucune quarantaine, ACL et identité accordées, autorité fraîche, endpoint/identité du lancement authentifiés. Préinitialisation logique -> sonde SQL en lecture seule -> nouvelle décision -> initialisation -> décision avant listen/premier travail -> contrôles continus. Aucune mutation ou attribution de rôle par cette sonde. Ne pas attribuer des droits SQL sur la foi d'une décision cliente. Admission d'un processus n'est ni garantie de COMMIT ni preuve de drainage.

## D10C4B-04/05 : déploiement et sonde

Configuration autonome; ne pas surcharger automatiquement docker-compose.yml, ne jamais partager orgo_data ni publier un port DB de production par défaut. Rôle bootstrap absent des processus normaux, projets et données distincts, connexions limites explicites, contrôle TLS/canal selon profil. Un fichier secret monté uniquement au service autorisé est un candidat; Compose secrets/garde d'environnement ne prouvent pas confidentialité envers l'hôte ou le même UID. Éviter secrets en args, image, labels, rapport, .env partagée et Compose résolu; le runtime construit le DSN en mémoire, avec encodage correct, désactive les URL alternatives/héritées; pas de fuite de DATABASE_URL ou de secret d'autres rôles vers enfant. La bibliothèque Prisma 5.14 reste en place, la migration et le seed utilisent leurs propres identités.

Sonde SQL minimale : après autorité logique, confirmer session_user ET current_user réels et OID, nom/OID base et marqueur, cluster et PostgreSQL 16, attributs non privilégiés, aucune appartenance ou détention d'objet métier, CONNECT attendu, ACL effective/politique approuvée vérifiée côté contrôle, max_prepared_transactions=0. Candidat: lecture des métadonnées du catalogue avec privilège minimal; pour identifiant cluster, choisir entre EXECUTE spécifique à pg_control_system() et interface de lecture dédiée (pas de rôle général pg_read_all_stats ni CREATEROLE). Si SECURITY DEFINER est nécessaire: propriétaire NOLOGIN, schémas de confiance et search_path fixe, aucun SQL/identifiant fourni, PUBLIC EXECUTE révoqué, résultats bornés, session_user réel distinct de current_user du definer, contrôle du scope. Le choix exact et les tests d'abus précèdent l'adoption du SQL. Marqueur dans la DB n'est pas anti-rollback indépendant. Aucune ouverture par la sonde ou lecture de secret de contrôle.

Le Compose normal n'a pas de depends_on migrate/seed, ni de démarrage automatique d'un rôle fermé. Les profils Compose organisent des services mais ne sont pas des autorisations; un service ciblé explicitement peut s'exécuter. Maintenir un garde applicatif et des identités non accessibles hors opération. Ne pas démarrer les vrais fournisseurs dans la fixture et ne pas confondre denyFixtureProvider() actuel avec une politique d'effets de production.

## D10C4B-06/07 : maintenance, perte, arrêt

| Situation | Comportement exigé |
|---|---|
| Runtime ACTIVE | API/Worker autorisés séparément; migration/seed interdits |
| Maintenance autorisée | Runtime fermé/fenced; exact purpose, instance, génération, operation_id et approbation one-shot durable |
| Migration | véritable prisma migrate deploy, vérification de checksum/historique/ACL, pas de seed automatique |
| Seed | seulement initialisation/maintenance approuvée, jamais après restore implicite; révocation exacte après exécution |
| Résultat maintenance inconnu | garder admissions fermées, vérifier résultat physique et historique; pas de réessai aveugle |
| DRAINING / perte d'autorité / quarantaine | liveness peut vivre mais readiness fausse, nouvelles admissions refusées, Worker arrête les unités; identité et sessions fenced indépendamment |
| Redémarrage | nouvelle identité de lancement et décision fraîche, jamais regrant depuis état en cache; refus maintenu en état fermé/incertain |

Transition locale : CLOSED -> VALIDATING -> ADMITTED -> CLOSED_LATCHED. Une décision refusée/erreur fermant le processus ne peut pas être réouverte par une réponse ultérieure. L'arrêt volontaire normal suit également le chemin de fermeture prévu; au redémarrage le vrai état durable prévaut. Vérifier les requêtes déjà commencées, transactions, outbox et effets incertains; pas de promesse que le middleware annule une transaction. Le contrôle externe peut révoquer, terminer et observer; une révocation d'urgence n'est jamais un checkpoint de gel réussi. Ne pas réactiver le prédécesseur. L'API peut répondre 503 hors liveness; absence de port au démarrage refusé et absence de heartbeat/effet avant admission. Les tests de redémarrage, disparition de gardien/contrôleur et défaut du transport sont explicites.

## D10C4B-08 : séquence d'implémentation

1. 10C-4B1 : adoption documentaire avec 532 empreintes avant/après, aucun runtime modifié.
2. 10C-4B2 : copie isolée des sources adoptées, nouveau lanceur et profil de fixture protégée, test du transport simulé et sonde réelle, véritables API/Worker et maintenance contrôlée; sans activer protected-postgres.
3. 10C-4B3 (si preuves suffisantes) : non-régression et adoption distincte du code candidat; déploiement protégé réel encore conditionné au témoin, aux secrets, aux protections physiques et gates complètes. Aucun changement de Compose historique dans 10C-4B1.
4. Les chemins de mutation Prisma, tenant, Work et contrat d'effets restent propriétaires. Ne pas déployer de nouveau service externe décidé par ce contrat; sélectionner et qualifier le transport et le stockage réel ultérieurement. Critères dans GATES_10C4B.json et LOCAL_VALIDATION.md.

## Références techniques

- Docker Compose profiles : https://docs.docker.com/compose/how-tos/profiles/
- PostgreSQL 16 CREATE FUNCTION : https://www.postgresql.org/docs/16/sql-createfunction.html
- Prisma Connection URLs (documentation v6 comme contexte seulement; valider le comportement effectif de 5.14) : https://www.prisma.io/docs/orm/v6/reference/connection-urls
