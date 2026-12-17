# Lot 10D — Gel et drainage coopératif (candidat de fixture)

## Décisions candidates

- D10D-01 : distinguer une décision DRAINING signée, fraîche, liée au lancement déjà admis et à la génération, d'une autorité absente, falsifiée, périmée ou mise en quarantaine. La seconde ferme irréversiblement et interdit toute attestation de drainage.
- D10D-02 : le démarrage, les entrées directes, la migration et le seed ne peuvent accepter DRAINING. Un nouveau lancement est refusé.
- D10D-03 : fermer l'entrée HTTP avant le body parser, y compris les routes publiques, sauf liveness sans SQL. Une acquisition de ticket synchrone après admission est requise. Une requête déjà admise conserve son contexte asynchrone jusqu'à la fin de réponse; une fermeture prématurée ou un résultat 5xx marque l'état incertain.
- D10D-04 : Worker : suivre les unités heartbeat, ProcessManager, nettoyage, escalade et outbox. Refuser un nouveau claim lorsque DRAINING est observé. Inclure le renouvellement Outbox asynchrone dans la fin de l'unité. Un échec protégé marque l'état incertain et ne réécrit pas aveuglément le claim.
- D10D-05 : l'observation périodique (250 ms) et les appels d'autorisation partagent la décision monotone du lancement. Un ACTIVE après DRAINING est une incohérence, pas une réouverture. Le budget local expérimental est de 25 s monotoniques à partir de l'observation ; ce n'est pas une borne absolue de fencing ni de COMMIT.
- D10D-06 : attestation locale uniquement si tous les tickets sont terminés, aucune incertitude et fermeture du vrai contexte Nest/Prisma, puis dernière décision signée DRAINING. Un résultat local n'est jamais à lui seul un checkpoint.
- D10D-07 : fencer 10C3 indépendant côté PostgreSQL : close puis finish dans des transactions séparées, identité dédiée, refus des reconnexions, zéro session. Aucun nouveau privilège administratif pour les applications.
- D10D-08 : pour autoriser une capture de fixture, exiger les deux attestations, sorties propres, absence d'incertitude, audit de fencing, zéro session, zéro transaction préparée, zéro Outbox PROCESSING, zéro opération d'intégration RUNNING et historique Prisma inchangé. Un PENDING non claimé peut rester dans la capture. Un arrêt d'urgence ne confère jamais cette autorisation.
- D10D-09 : aucune opération sur les dépôts propriétaires, aucun nouveau schéma, migration, Compose propriétaire ou secret. Les huit sources candidates sont une overlay locale; le profil historique demeure inchangé en intention et sa non-régression doit être exécutée.
- D10D-10 : la qualification ne prouve ni l'exhaustivité des écrivains ni la cohérence des effets réels externes, ni la durabilité d'une autorité indépendante. Les contrats propriétaires complets restent à adopter et qualifier.

## Machine locale

OPEN -> DRAINING -> LOCAL_DRAINED (attestation après fermeture) ;
OPEN/DRAINING -> UNCERTAIN -> aucune attestation positive.
Pas de retour automatique à OPEN. La décision DRAINING n'est pas une dérogation
aux signatures, à la fraîcheur, à l'identité, à l'ancrage ou aux autres champs.
L'état local n'est pas durable; l'autorité de fixture empêche le redémarrage
pendant la campagne. La clôture SQL relève du fencer indépendant.

## Scénarios natifs indépendants

**A** : véritables API et Worker; deux mutations concurrentes bloquées par les
verrous d'une transaction administrateur en lecture seule (tâche HTTP et
notification in_app déjà claimée). Lancer DRAINING signé, observer les deux
compteurs non nuls, interdire nouvelles admissions, conserver liveness,
libérer les verrous, vérifier le COMMIT HTTP et le terminal Outbox sans
nouveau claim. Exiger deux attestations locales, fermer les roles via 10C3,
vérifier absence de sessions/2PC/claims actifs et historique Prisma,
capturer un dump natif PostgreSQL en lecture seule et restaurer dans une
cible fermée. Les ACL de la source et le schéma de contrôle ne sont pas importés.

**B** : même travail bloqué dans un cluster indépendant; perdre l'autorité
(403, sans décision DRAINING valable). Exiger incertitude des deux processus,
appliquer le fencing avant libération des verrous, constater non-validation
de la mutation et le claim PROCESSING laissé incertain, pas de claim suivant,
pas d'attestation locale positive, pas de capture. Ne pas effacer ni
réessayer automatiquement le claim.

**C** : non-régression PGlite du candidat, avec le harnais 10C4B3, les neuf
fichiers de tests unitaires et les deux d'intégration inchangés, 35 succès
unitaires et 37 intégration + un skip historique, seed réel, API et heartbeat.
Les références de départ et de fin sont les mêmes 539 empreintes.

## Limites explicites

Les tickets HTTP suivent fin/abandon de réponse, pas une preuve de chaque
COMMIT ni de tâches asynchrones détachées. Le Worker attend les unités
identifiées, pas tous les écrivains possibles. Les droits DML de fixture
restent larges, les identités accessibles au même utilisateur local; la
barrière locale ne couvre pas le SQL arbitraire. L'absence de témoin réel,
de fencing autonome en cas de perte du contrôleur, de gestion des secrets,
de réconciliation des effets externes et de publication durable reste
bloquante. Le diagnostic ne livre pas un nouveau Kristal : seulement le
prérequis source gelée et le dump PostgreSQL/restore isolé.
