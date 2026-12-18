# 10E — Autorité durable et témoin distinct, candidat expérimental

## Périmètre
540 références post-10D2; aucun runtime propriétaire modifié. Le lot reprend le
protocole Ed25519 déjà adopté (mêmes challenges, nonce, identité, génération,
époque, rôle, DB, cluster, marqueur, politique, lancement et opération).
Il remplace dans le harnais natif le simulateur en mémoire par trois processus:
témoin Python/SQLite, autorité Python/SQLite, signataire Node.js. Les services
écoutent uniquement sur loopback, ports aléatoires, secrets jetables. Pas de
production, pas de nouvelle dépendance npm/pip, pas de changement Compose.
Le témoin et l'autorité ont des fichiers SQLite séparés, authentification
distincte, et l'enveloppe persistante du témoin est authentifiée par HMAC
SHA-256. Les réponses du témoin lient un nonce frais, commande, arguments et
résultat à un MAC vérifié. La clé HMAC est partagée par les deux processus de
confiance; aucune garantie contre un administrateur ou coordinateur compromis.

## Protocole
SQLite journal DELETE et synchronous EXTRA explicitement vérifié, transactions
BEGIN IMMEDIATE, écritures bornées. Chaque mutation de l'autorité (y compris
numéro de décision et nonce, consommation de maintenance) possède un digest
canonique SHA-256 de l'état entier et une révision globale strictement croissante.
1. Lecture de l'autorité sous verrou transactionnel; contrôle MAINTENANCE/ACTIVE/
   DRAINING/FROZEN/QUARANTINE/RESTORE_CLOSED et identité.
2. Vérifier le témoin COMMITTED, identité du témoin et égalité exacte revision+digest.
3. Témoin: CAS COMMITTED -> INTENT (ancien et nouveau engagements).
4. Commit SQLite de l'autorité.
5. Témoin: INTENT -> COMMITTED (exact engagement préparé), puis nouvelle lecture.
6. Seulement ensuite transmettre une décision signable, liée au nonce.
   Le signataire conserve la durée 3 s et vérifie l'expiration avant signature.

Transactions préparées PostgreSQL et fencer 10C3 inchangés. Ces deux SQLite
ne constituent pas une transaction atomique répartie. En cas d'INTENT incomplet,
de divergence ou de perte de service: refus, PAS de réparation automatique.
Crash avant INTENT: état antérieur cohérent. Crash après INTENT ou commit
autorité avant témoin: blocage. Crash après confirmation: décision consommée
même si réponse perdue, pas de réessai de maintenance aveugle. Une décision
déjà retournée peut être encore utilisable jusqu'à expiration; la fermeture
SQL indépendante est indispensable. Aucun délai absolu de révocation.

## Cycle
- Provisionnement explicite de fichiers nouveaux. Pas de recréation manquante.
- MAINTENANCE: seuls migrate/seed enregistrés; consommation globale de chaque
  identifiant d'opération. ACTIVE sur attestations de la fixture, dont fermeture
  réelle des identités maintenance et consommation des deux opérations.
- ACTIVE: enregistrement explicite du lancement et empreinte de jeton;
  identité SQL observée par l'adaptateur natif avant enregistrement.
- DRAINING: seuls lancements déjà enregistrés, nouveau check initial refusé
  par ProtectedGate. Aucun retour à ACTIVE.
- FROZEN: seulement si les 10 faits 10D sont vrais (deux attestations, sorties,
  pas d'incertitude, audit du fence, zéro session, 2PC, PROCESSING, RUNNING,
  historique intact); leur digest est ancré. Le harnais fournit ces faits
  issus de SQL et du runtime, ce n'est pas une attestation autonome.
- QUARANTINE: terminal; aucune capture propre.
- Approbation synthétique à usage unique d'un successeur distinct, liée à une
  empreinte de dump fournie; transition RESTORE_CLOSED uniquement.
  Ni activation de génération 2, ni réconciliation, ni migration/seed cible.
  Cette approbation n'est PAS un mandat de restauration réelle.

## Qualification
17 scénarios de services (16 réussites fonctionnelles et une observation de
limite), dont arrêts de processus aux 4 frontières, rejeu, mauvaise identité,
corruption, disparition, rollback d'une base, joint rollback, vérificateur
TypeScript réel, maintenance, génération fermée, capture et adaptateur natif sur interface SQL simulée. Puis, sur Windows,
les deux scénarios PostgreSQL natifs 10D sont exécutés à l'identique, hormis
l'autorité et le gate de capture. Le scénario normal obtient FROZEN ancré avant
dump/restore; l'urgence perd le processus témoin pendant deux travaux bloqués:
fermeture locale, fencing SQL indépendant par le harnais, rollback de mutation,
claim incertain, aucun dump éligible. Aucune restauration des ACL source.
Les sources adoptées sont inchangées; non-régression PGlite 10D2 réutilisée.

## Limites bloquantes
Aucun témoin physiquement indépendant: deux fichiers et processus sur le même
hôte, même utilisateur. Un rollback conjoint des deux bases est accepté,
observé délibérément. Un acteur ayant les clés et les fichiers peut forger
les deux domaines. Protection des clés, transport TLS et gestion du cycle
d'identité réels non qualifiés; clé Ed25519 éphémère, redémarrage du signataire
change la clé. Les services en cours sont liés à l'ancienne clé. Aucun
fencing autonome en cas de perte du contrôleur; le harnais exécute le fence.
La preuve ne couvre pas un lancement cloné avec son secret en état ACTIVE,
ni une source SQL arbitraire, ni l'exhaustivité des écrivains, ni les effets
externes, ni la durabilité physique après coupure secteur. La limite de 10 000
nonces est volontairement bornée, pas une politique opérationnelle de rétention.
La perte du témoin après FROZEN et avant le dump/publication reste à réconcilier; aucune publication dans ce lot. Même le statut FROZEN n'est pas une preuve de production; la conservation
Kristal, la réconciliation et la publication restent à qualifier.
Documentation SQLite: https://www.sqlite.org/pragma.html#pragma_synchronous .
