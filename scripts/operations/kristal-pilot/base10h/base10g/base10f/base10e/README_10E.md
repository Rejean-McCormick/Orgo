# Lot 10E — Durable authority batch

Docker Desktop actif (PostgreSQL 16 local), dépendances Orgo/Prisma déjà
installées. Depuis PS7 : py -3 -B "<dossier>\qualify.py".
Option --preflight : qualification des services et sources uniquement,
sans Docker. --workspace et --out sont optionnels; par défaut C:\mycode et
Downloads. Aucun npm install ni base existante. Conteneurs et staging jetables.
Le rapport ZIP est émis même en cas de blocage.

Verdict natif attendu DURABLE_AUTHORITY_FIXTURE_PASS_PRODUCTION_BLOCKED.
Le témoin local distinct ne prouve pas encore l'indépendance physique.
Les clés de fixture sont jetables, les configurations privées dans le staging;
aucun secret brut dans le rapport. Les gates propriétaire R10E restent ouvertes.
Ne pas lancer le service sur les données de production.
