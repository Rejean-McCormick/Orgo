# R3 — Préparation stricte du schéma cible

## Preuve R2
Rapport Windows a9778ccbf645 : tous les contrôles précédant la restauration sont PASS, dont le provisionnement, les migrations Prisma, la séparation des identités, le fencing restreint et la capture de 246 916 octets avec 79 entrées TABLE DATA et absence de fence_guard. Le premier échec est restore_target_closed : fixture_sql_failed sous fixture_restore_owner, outil pg_restore, aucun SQLSTATE recueilli. Nettoyages et empreintes de référence PASS. Le rapport n'établit pas la cause SQL exacte.

## Cause probable et correction ciblée
Le code de pg_dump traite différemment un schéma implicitement inclus et un schéma explicitement choisi; il peut émettre CREATE SCHEMA public dans le second cas, alors que template0 contient déjà public.
Documentation : https://www.postgresql.org/docs/16/app-pgdump.html ; https://www.postgresql.org/docs/16/app-pgrestore.html
Implémentation : https://doxygen.postgresql.org/pg__dump_8c_source.html (selectDumpableNamespace et dumpNamespace).

R3 ne suppose pas aveuglément la présence de CREATE SCHEMA public. Elle relit et vérifie les octets de la capture, puis demande à pg_restore de rendre uniquement son SQL de schéma en mémoire, sans exécution ni export. La présence effective de CREATE SCHEMA public et insights est contrôlée. Si public doit être créé, seule la base fixture_restore frais créée depuis template0, isolée et vérifiée vide, subit DROP SCHEMA public RESTRICT (jamais CASCADE), avant la restauration avec le rôle dédié. Si le rendu contient le traitement initdb documenté, public est conservé. Aucun changement de la source. La restauration se déroule toujours en transaction unique, --exit-on-error, sans propriétaire ou ACL importées. Tous les contrôles antérieurs et postérieurs restent obligatoires. Aucune activation nouvelle, aucune reprise après erreur.

Le rapport distingue le plan de l'archive, la préparation du schéma et l'appel natif; les erreurs de pg_restore sont classées par motifs fixes, sans SQL ou sortie brute.

Les fichiers hérités, le manifeste de 532 références, la configuration Compose et les contrôles de services/fencing antérieurs ne changent pas. Les 16 tests supplémentaires simulent la sélection du schéma, le refus des cibles ouvertes/non vides, la vérification de l'archive et le diagnostic filtré. La branche PostgreSQL réelle reste non exécutée sous Linux; la cause de R2 ne devient certaine que si les preuves R3 la confirment. Les douze gates propriétaires restent NOT_RUN.
