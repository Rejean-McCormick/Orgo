# Lot 10H — Conservation persistante des clés et témoin séparé

## Statut et périmètre
Fixture uniquement. Base 10G R2 inchangée (306 fichiers), preuve native
140/140, références propriétaires 542. Pas d'installation, ni de changement
du runtime Orgo, Konnaxion, Compose, migrations, credentials ou données réelles.
Le format Kristal v9 et l'enveloppe 10G restent inchangés. Le portefeuille de
clés et le témoin sont des mécanismes expérimentaux extérieurs au format.

## 10H-A — coffre persistant
Le processus custodian, à usage unique, charge un registre KEK AES-256-GCM
authentifié sous une clé maîtresse de 256 bits aléatoire. Le registre contient
identité de domaine, révision croissante, états ACTIVE/DECRYPT_ONLY/RETIRED.
La clé de données de chaque archive reste gérée par le codec 10G. Aucun KEK,
DEK ou secret maître n'est renvoyé dans le protocole de sortie ou rapport.
Les archives passent par des pipes locaux bornés, aucun secret dans argv
ou les journaux. Le master est persisté dans un FICHIER de fixture distinct
du registre chiffré et de la clé MAC du témoin. Ce fichier n'est PAS un
coffre OS, DPAPI, TPM, HSM, KMS, stockage inviolable ou clé exportable
de production. L'isolation du répertoire temporaire est une hypothèse.
Aucun effacement sécurisé ni contrôle DACL Windows qualifié.

## 10H-B — reprise et rotation
Le processus de garde est redémarré à chaque commande. Un autre processus
récupère le registre après extinction du premier; aucune mémoire du premier
n'est nécessaire. La rotation et la retraite restent des transitions,
non un écrasement du fichier d'archive. La première publication est vérifiée
avant rotation; après rotation l'ancienne clé permet la lecture seule.
La nouvelle archive est authentifiée et admise avant retraite de l'ancienne.
Le registre persistant atteint révision 5 : initialisation, admission initiale,
rotation KEK, admission nouvelle, retraite ancienne. Seule la publication
courante du checkpoint est restaurable; tout autre digest est refusé.
Un seul checkpoint et une seule publication admise par clé active pour
cette fixture. Aucun catalogue multi-checkpoint, escrow ou politique de
rétention de production. La perte du master est bloquante; aucun secret
ou état neuf n'est généré automatiquement.

## 10H-C — témoin séparé
Un autre exécutable Python, avec son propre fichier SQLite et sa propre
clé MAC, tient un journal chaîné HMAC-SHA256. Chaque entrée engage séquence,
précédent MAC et état (domaine, engagement scope+hash archive, révision
et empreinte du registre chiffré, digest de publication, phase).
Chaque opération vérifie l'intégralité du journal (borné), avec comparaison
du head précédent avant mutation. SQLite BEGIN IMMEDIATE, journal DELETE
et synchronous EXTRA sont imposés et vérifiés. Les services locaux à usage
unique échangent par pipes; le nonce de requête doit être reflété. Le
custodian interroge de nouveau le témoin avant livraison des octets.
Le témoin ne reçoit pas de KEK, DEK ni archive. Le témoin ancre la
persistance de la conservation; il ne remplace pas le témoin d'autorité
10E, dont l'état FROZEN est contrôlé par le bridge 10F avant et après.
Le témoin et le registre restent sur le même hôte et la même identité OS.
La chaîne MAC n'est pas une signature publique ni un compteur matériel.
Un utilisateur privilégié ou processus hostile du même compte n'est pas
dans ce modèle de menace. Pas de protocole réseau ni authentification
distante, et pas de preuve de concurrence générale entre lecteurs et
opérations métier.

## 10H-D — ordonnancement et interruptions
Pour toute mutation, y compris une nouvelle publication, le registre
chiffré change de révision et de digest. Le témoin écrit INTENT sous
compare-and-set du head courant. Le registre est écrit en temporaire,
flush+fsync puis os.replace (même répertoire). La synchronisation du
répertoire n'est pas qualifiée sur Windows. Ensuite le témoin commit
exactement la valeur INTENT. Si INTENT est présent ou si le registre ne
correspond pas au head, aucune ouverture ni nouvelle mutation. Pas de
réparation automatique d'INTENT, ni d'annulation réputée sûre.
Après commit sans accusé, relire et vérifier le head; ne pas rejouer
aveuglément. Les 3 interruptions sont injectées dans de vrais processus
avec os._exit, pas des coupures électriques. Les tests couvrent les deux
rollbacks isolés, altérations, pertes de clés, mauvais scope, refus de
rejeu, concurrence d'INTENT, rotation/retraite après redémarrage.
Le recul simultané des deux magasins vers une version cohérente est
reproduit comme OBSERVATION DE LIMITE attendue. Cette protection exige
un témoin physiquement/administrativement indépendant, dont le head
est protégé hors du domaine de restauration. Ne pas déployer la fixture.
SQLite EXTRA renforce la synchronisation locale, mais pas la résistance
physique des caches, des volumes et des restaurations de snapshots.

## 10H-E — intégration native
Le point d'injection se limite au protect de 10G; aucune modification des
306 fichiers historiques. Les 39 tests crypto/publication et 13 tests
fencing R2 sont conservés. 30 nouveaux contrôles fonctionnels et 1
observation de limite utilisent de vrais processus, SQLite et GCM.
Sur le vecteur Kristal et sur la capture PostgreSQL native, le processus
repart avec le registre persistant, et les quatre contrôles de perte du
master, perte du témoin, rollback du registre ou rollback du témoin
refusent les octets de l'archive courante. Les fichiers de fixture sont
remis exactement à l'état confirmé avant la relecture et la restauration.
Le parcours gracieux reste ancré et fermé; urgence/perte du témoin
d'autorité 10E : aucune capture ni archive ni réconciliation. La réconciliation
ne contacte aucun fournisseur. Activation interdite.
Pas de données réelles. Les rapports contiennent des faits/empreintes
seulement. Les archives, le coffre, ses credentials et la base du témoin
restent dans le staging jetable et sont nettoyés à la fin.
Redémarrage = processus, pas machine, ni preuve de coupure électrique.

## Matrice
| Gate | Preuve de fixture | Production non qualifiée |
|---|---|---|
| R10H-01 | Registre KEK chiffré et secret maître distinct | HSM/KMS, contrôle d'accès |
| R10H-02 | Relecture par processus neuf, rotation et retraite | Gestion de clés réelle, escrow |
| R10H-03 | Processus et journal MAC distinct, SQLite | Indépendance physique et administrative |
| R10H-04 | CAS, refus de rollback isolé et replay, crash INTENT | Réparation approuvée, rollback conjoint |
| R10H-05 | 4 refus sur vrais octets Kristal, chaîne native | Production, durabilité matérielle |
| R10H-06 | Source gelée, cible non activée, urgence sans capture | Réconciliation et activation réelles |

## Références
- SQLite : https://www.sqlite.org/pragma.html#pragma_synchronous
- NIST SP 800-57 Part 1 Rev. 5 : https://doi.org/10.6028/NIST.SP.800-57pt1r5
Ces références motivent une séparation des responsabilités; aucune certification
de conformité NIST ou de qualification physique n'est revendiquée.
