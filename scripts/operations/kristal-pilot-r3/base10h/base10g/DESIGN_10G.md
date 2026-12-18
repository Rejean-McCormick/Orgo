# Lot 10G — sécurisation de la conservation et publication locale candidate

## Périmètre
Référence immuable : paquet 10F R3K (284 empreintes), rapport Windows 132 PASS,
542 pins après convergence KSM. Aucun fichier propriétaire n'est installé ou modifié.
Le profil protégé reste expérimental. Le conteneur et les archives ne contiennent
que des données synthétiques.

## Décisions candidates
- 10G-A : enveloppe extérieure au ZIP Kristal v9, sans changer le contrat logique,
  le codec native-blob ni Manager/Diag. AES-256-GCM, tag 128 bits, nonce 96 bits,
  DEK aléatoire de 256 bits par objet, KEK de 256 bits distincte. Une opération
  GCM enveloppe le DEK; une autre protège le ZIP. AAD avec séparation de domaines,
  en-tête canonique lié au checkpoint, à l'état et à l'engagement d'artefact,
  aux versions et à l'empreinte du ZIP attendus hors de l'enveloppe. Liaison du
  DEK enveloppé aux données par l'AAD. Pas de déchiffrement remis avant vérification
  de final(). Taille maximale du ZIP 32 MiB pour limiter la mémoire de cette fixture.
- 10G-B : interface candidate Keyring en mémoire, un seul KEK ACTIVE, ancien
  DECRYPT_ONLY, puis RETIRED (refus logique). Rotation = nouvel objet immuable,
  nouveau KEK et nouveau DEK, ré-encryption complète, lectures vérifiées avant
  retrait de l'ancienne autorisation. Aucun secret dans les ZIP de rapports,
  arguments CLI, variables d'environnement ou logs. La clé passe par pipe privé
  au moteur Node déjà installé; pas de package npm/Python ajouté.
  Pas de destruction certifiée, pas de coffre réel, pas de récupération de clés
  après disparition du processus, ni d'autorité externe de rotation.
  Nonces aléatoires; pas de budget d'utilisation/collision garanti en production.
- 10G-C : écriture d'un fichier temporaire dans le même répertoire, flush et fsync
  du fichier, publication sans remplacement par création d'un lien physique
  atomique candidat (os.link). Pas de fallback vers un écrasement ou une copie.
  Synchro du répertoire POSIX lorsqu'elle réussit; Windows : absence de preuve
  de flush de répertoire signalée séparément. Relecture intégrale et
  authentification obligatoires. L'objet est immuable par protocole, PAS par ACL
  ou protection matériel; l'en-tête et la longueur restent visibles.
- 10G-D : tuer réellement des processus de test via os._exit avant/pendant/après
  la publication; vérifier absence d'objet final avant lien, intégralité et
  authentification après lien, gestion des temporaires sans toucher au final,
  refus de remplacement et concurrence. Ne pas confondre interruption de
  processus et panne électrique/rollback de stockage. La reprise du
  publisher se fait pendant que le custodian de fixture (processus parent)
  reste vivant. Aucun secret ni archive de production n'est utilisé.
- 10G-E : refaire le parcours 10F complet sur deux conteneurs isolés. Dans le
  chemin gracieux avec preuve d'autorité FROZEN, remplacer uniquement le transport
  du ZIP entre Manager archive et Manager import. Supprimer le ZIP original et
  le dossier auteur avant import depuis la relecture chiffrée sous la nouvelle clé.
  Matérialiser temporairement le ZIP déchiffré, l'importer, le supprimer, vérifier
  les engagements et les octets indépendamment, Diag 15 niveaux, restaurer le dump
  reconstruit et comparer la source, réconcilier la cible fermée. L'arrêt
  d'urgence refuse tout archivage, publication ou réconciliation comme en 10F.

## Publication : modèle et limites
Une publication lisible correspond à un seul fichier *.kops; un fichier .partial
n'est jamais une publication. Le consommateur doit posséder des faits attendus
indépendants et vérifier l'enveloppe complète (pas uniquement l'en-tête).
Un échec après création du lien peut laisser un final complet mais non confirmé;
ne jamais supprimer automatiquement ou réécrire celui-ci. Inspection et
authentification sont requises. Dans la fixture, les orphelins sont supprimés
uniquement après constat du code de sortie du processus et identification
exacte de son temporaire. Tests sur stockage local supportant les liens physiques.
Pas de preuve de durabilité face aux pertes d'alimentation, au stockage réseau,
aux caches matériels, aux rollbacks de volume ni à un écrivain hostile.
Sur Windows le DACL de la racine est hérité; aucune ACL de production qualifiée.
Le répertoire est jetable et privé au harnais. Le chiffrement ne couvre pas les
fichiers de travail en clair nécessaires à Kit/Manager/Diag/PostgreSQL, la RAM,
les caches ou les fichiers supprimés (effacement sécurisé non démontré).
Un redémarrage du custodian détruit l'accès dans cette fixture, ce qui est un
blocage de production et non une stratégie de rétention. Les enveloppes ne
sont pas un format Kristal enregistré. Les recettes de publication et le statut
actif sont des faits locaux, pas une preuve anti-rollback indépendante.

## Matrice de qualification
| Gate | Preuve requise | Non démontré |
|---|---|---|
| R10G-01 | vecteur connu AES-GCM, roundtrip, alter/nonce/tag/wrap, mauvaise clé, autre checkpoint | audit cryptographique indépendant |
| R10G-02 | rotation et refus après retraite, nouvelles clés aléatoires | KMS, récupération durable, séparation physique des clés |
| R10G-03 | fsync fichier, link sans écrasement, relecture | flush répertoire Windows, alimentation et stockage réel |
| R10G-04 | trois interruptions de processus, concurrence et reprise locale | crash machine, compromission hôte |
| R10G-05 | vrais Kit/Manager/Diag, restaurer uniquement depuis objet protégé | enregistrement du format de production |
| R10G-06 | répétition native 10F : capture seulement après gel, pas d'activation cible | toutes gates propriétaire, KSM actif, fournisseurs réels |

Toutes les gates restent ouvertes en périmètre de production.
Statuts : KRISTAL_SECURE_PUBLICATION_PREFLIGHT_PASS_NATIVE_NOT_RUN ;
KRISTAL_SECURE_PUBLICATION_FIXTURE_PASS_PRODUCTION_BLOCKED ; BLOCKED_OR_INCOMPLETE.

## Références techniques
- https://nodejs.org/docs/latest-v22.x/api/crypto.html (GCM, setAAD, setAuthTag, final)
- https://learn.microsoft.com/en-us/windows/win32/fileio/hard-links-and-junctions (liens NTFS)
- https://docs.python.org/3/library/os.html (link, fsync)
