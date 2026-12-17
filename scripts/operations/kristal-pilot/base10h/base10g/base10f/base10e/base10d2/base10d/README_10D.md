# Lot 10D — Drainage & fencing batch

Diagnostic **sans installation**. Les huit sources de l'overlay (7 modifications,
1 création) sont compilées dans une copie isolée de l'état adopté 10C-4B3.
L'archive de résultat 10C-4B3 est intégrée comme preuve et les 539 références
sont vérifiées avant et après. Le code et les scripts des packs précédents
restent intacts. Les deux scénarios PostgreSQL utilisent des projets Compose
jetables différents, postgres:16 local, aucun montage hôte, port loopback
aléatoire et stockage tmpfs. Ni npm install, ni Prisma generate. Les processus
sont confinés par le harnais R11 qualifié; aucun kill global.

Sur le poste Windows avec Docker Desktop actif et les dépendances Orgo
déjà installées, extraire et exécuter:

    py -3 -B qualify.py

Options : --workspace C:\mycode, --out C:\Users\...\Downloads, --preflight
(aucune qualification SQL native ni PGlite). Le rapport ZIP est produit même
si un contrôle échoue. Aucun échec attendu n'est converti en succès : les
refus de démarrage, le non-COMMIT et l'inéligibilité de capture doivent être
établis explicitement. Verdict attendu
DRAIN_FENCING_FIXTURE_PASS_PRODUCTION_BLOCKED.

Le lot couvre la convergence expérimentale du drainage et du fencing, pas
l'activation de production ou l'adoption des huit sources. Les dix exigences
R10D et les gates propriétaires antérieures demeurent ouvertes dans leur
périmètre intégral. La durée native est à mesurer; prévoir les deux
scénarios PostgreSQL et les tests historiques PGlite dans la même exécution.
