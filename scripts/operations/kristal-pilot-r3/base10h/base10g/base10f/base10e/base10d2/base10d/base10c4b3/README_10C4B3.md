# Lot 10C-4B3 — adoption groupée, sans activation de production

## Provenance et périmètre

Le lot 10C-4B2 R2 est qualifié avec le verdict
`PROTECTED_STARTUP_BATCH_FIXTURE_PASS_PRODUCTION_BLOCKED` (122 contrôles PASS).
Son archive de résultat et son pack exact sont intégrés. Les dix sources R2
(3 modifications, 7 créations) ne sont pas modifiées. Six documents sont
complétés par des blocs append-only. Les 532 références de départ deviennent
539. Le profil historique, les migrations, Prisma 5.14.0, Compose et les secrets
ne sont pas modifiés. Aucune mise en service du profil protégé n'est effectuée.

## Exécution unique

Sur Windows, arrêter les processus Orgo concernés et les éditeurs qui pourraient
modifier les fichiers. Aucune purge globale Python/Node, aucun Docker nécessaire.
Extraire le ZIP dans un nouveau répertoire hors des dépôts, puis:

    py -3 -B install.py

Dépendances Orgo et PGlite déjà installées requises; pas d'installation npm,
de génération Prisma ni de base existante sollicitée. Deux variantes
(original/candidat) compilées et testées dans des espaces temporaires, à partir
des seules sources épinglées. Deux instances PGlite en mémoire par variante:
intégration puis seed et runtime. Les ports sont loopback et choisis
dynamiquement. Un marqueur aléatoire est lu via Prisma avant tout test.
Les tests historiques sont exécutés tels quels, par fichier, via un superviseur
Node séparé du chargeur tsx. 35 tests unitaires et 38 tests d'intégration,
dont 1 skip historique explicitement vérifié, exigés par variante.
Le seed historique, l'API réelle (live/ready) et le heartbeat Worker sont vérifiés.
Le candidat exécute aussi les 41 tests du protocole et 8 du transport R2.
Les processus, jonctions et dossiers de staging doivent être fermés.

Après les deux qualifications, examiner DIFF_10C4B3.patch et répondre O
uniquement si l'adoption est souhaitée. Avant l'adoption, 9 originaux sont
sauvegardés et vérifiés sous
C:\mycode\.koali-update\kristal-operations-10c4b3-20261216.
Les documents précèdent le code. Les 539 références doivent être conformes.
Un résultat `FIXTURE_CODE_ADOPTION_PASS_PRODUCTION_BLOCKED` signifie
uniquement adoption du code expérimental, non activation de production.

Options: --preview (diff et état sans installation), --preflight (comparaison
statique et tests du noyau, sans PGlite), --verify (état adopté et sauvegarde),
--rollback (restauration originale confirmée avec O). --root et --output
permettent un autre espace local. Après rollback, l'existence du dossier de
sauvegarde empêche une nouvelle installation automatique; conserver ce dossier.

Limites: pas de transaction globale sur 16 fichiers, pas de garantie face à
des modifications concurrentes. L'installateur compare les empreintes avant
chaque changement, compense les opérations déjà terminées si possible et
refuse d'écraser les modifications parallèles identifiées. Toute interruption
brutale peut laisser un état mixte: ne pas relancer aveuglément; garder
la sauvegarde et transmettre le rapport. Les gates propriétaires complètes,
l'autorité physique, le fencing automatique, les secrets, le stockage durable
et les effets externes restent ouverts. Le nouveau harnais PGlite n'a pas été
exécuté nativement en Linux faute de dépendances installées. Il doit être
qualifié sur le poste Windows; les tests synthétiques ne remplacent pas cela.
