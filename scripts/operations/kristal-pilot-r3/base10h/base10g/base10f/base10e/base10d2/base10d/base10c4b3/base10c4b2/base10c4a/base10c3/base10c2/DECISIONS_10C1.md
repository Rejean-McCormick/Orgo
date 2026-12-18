# Décisions à adopter — lot 10C-1 (documents uniquement)

- D10C-01 — Déploiement PostgreSQL protégé distinct, nouvelle instance/volume; aucune conversion ni activation historique.
- D10C-02 — Identités et secrets séparés par responsabilité, instance et génération; identité SQL réelle vérifiée.
- D10C-03 — Politique ACL propriétaire, catalogue et privilèges effectifs; historique Prisma protégé, 2PC désactivé, nouveaux objets fermés avant revue.
- D10C-04 — Migration Prisma et seed explicites, hors démarrage normal; maintenance et erreurs bloquantes.
- D10C-05 — Cycle de vie des identités, fermeture d'admission, drainage, révocation et preuve; jamais de réouverture automatique.
- D10C-06 — Contrôle demandeur sans privilèges généraux; exécuteur de fencing distinct, restreint et audité, à qualifier.
- D10C-07 — Conservation en lecture seule, restauration isolée sans reprise des ACL/owners; politique cible reconstituée séparément.
- D10C-08 — Configuration candidate autonome, secrets isolés, activation protégée encore bloquée; préservation du profil historique.

La matrice R10C-01..12 est NOT_RUN. Les gates R09B/R10B restent ouvertes. Aucune nouvelle identité SQL ni modification de déploiement n'est autorisée par cette installation. Le profil fixture-10b2 est test-only, non utilisable comme autorité de production.

Références PostgreSQL 16 consultées :
- https://www.postgresql.org/docs/16/role-attributes.html
- https://www.postgresql.org/docs/16/sql-alterrole.html
- https://www.postgresql.org/docs/16/ddl-priv.html
- https://www.postgresql.org/docs/16/sql-alterdefaultprivileges.html
- https://www.postgresql.org/docs/16/ddl-schemas.html
- https://www.postgresql.org/docs/16/predefined-roles.html
- https://www.postgresql.org/docs/16/app-pgrestore.html

Consulter CHANGEMENTS.diff avant de répondre O. Les six documents sont mis à jour avant tout futur lot de code. Le rollback exact est disponible après vérification des sauvegardes; ne pas modifier en parallèle les fichiers contrôlés pendant l'installation.
