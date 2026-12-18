# Orgo — lot 12 R3 (actualisation lot 14), intégration du pilote Kristal local
17 décembre 2026.

**Périmètre : données synthétiques, aucun déploiement ni données réelles.** Le pilote R1/R3 a démontré le parcours natif sur 78 tables métier. Le lot 12 l'adapte à la migration Education actuelle : 79 tables métier, historique Prisma distinct (80 tables au total), 3 migrations, 40 enums, 3 séquences, 5 fonctions. Les 13 fichiers transmis sont vérifiés mais ne sont jamais installés ni modifiés. Après examen des 6 modifications et 3 ajouts du delta lot 14, les 551 références strictes restent exactes avant et après ; les deux fichiers Education nommés restent capturés et intégrés à un instantané gelé de 553 références. Les preuves et pins historiques lot 12 R2 restent inchangés. Les deux sauvegardes .bak nommées sont exclues. Voir REVISION_R2.md pour le périmètre exact et les limites.

## Exécution et adoption
Sur Windows, PowerShell 7, Docker Desktop actif, image locale postgres:16, dépendances existantes Orgo et client Prisma 5.14.0 généré depuis le schéma courant :
```powershell
$data = Join-Path $env:LOCALAPPDATA "OrgoKristalPilot12"
New-Item -ItemType Directory -Path $data -Force | Out-Null
py -3 -B "$dest\integrate.py" --data-root $data
```
Le diagnostic qualifie le vrai runtime actuel dans une copie isolée, avec un nouveau conteneur/volume persistant. La nouvelle table reçoit une ligne synthétique annulée via le rôle de seed, uniquement pour démontrer sa conservation. Le service Education et le pair mTLS Worlds ne sont pas activés ; aucune qualification fonctionnelle Education n'est déclarée. Le code compare les deux schémas Prisma via le formatter local 5.14.0 sur copies privées, sans régénérer le client. Le moteur historique et les preuves intégrales 10H restent inchangés.

Seulement après PASS de tous les contrôles, répondre O pour installer le nouveau dossier `C:\mycode\Orgo\Orgo\scripts\operations\kristal-pilot-r3`. Il contient le pilote, les preuves établies et le manuel local ; aucun fichier propriétaire existant ni Compose n'est modifié. Aucune installation si le dossier existe, si les pins divergent ou si le diagnostic natif échoue. Aucun effacement de conteneur ou volume. Le pilote laisse le nouveau PostgreSQL arrêté et sa cible fermée ; ne pas redémarrer manuellement. Le rapport ZIP final ne contient pas le checkpoint, les clés, secrets ou données privées.

## Utilisation du dossier adopté
- `py -3 -B "<dossier>\pilot.py" --data-root "<racine privée existante>" --accept-test-data-only` : créer une nouvelle instance de démonstration et réaliser le cycle unique complet. Jamais de base existante, jamais de réactivation.
- `py -3 -B "<dossier>\pilot.py" --verify "<dossier privé de l'instance>"` : authentifier la publication locale déjà conservée.
- Le dossier privé contient les registres, secrets de test et le volume associé ; ne pas transmettre. Ne pas utiliser Docker prune. Pour un arrêt imprévu, conserver les ressources et transmettre le rapport uniquement.

Le profil historique Orgo/PGlite et ses scripts restent intacts. Ce livrable n'est pas encore un service de sauvegarde quotidienne ni une commande de restauration d'une base réelle. Le témoin et la garde des clés restent conjoints à l'identité OS, le stockage externe réel est refusé, la confidentialité des ACL OS, le fencing automatique indépendant, la réconciliation Worlds et la réactivation restent non qualifiés. Ne pas activer de mode production. Les neuf gates R09B et les gates propriétaires complètes ne sont pas réputées franchies.

## Preuves
R3 réel (25/25 contrôles), delta exact (5 modifiés, 8 ajoutés), manifeste courant. Préqualification Linux : tests unitaires locaux et vecteur Kristal synthétique non PostgreSQL ; la compilation avec les véritables dépendances et la restauration sur PostgreSQL 16 doivent réussir sur le poste Windows avant adoption.
