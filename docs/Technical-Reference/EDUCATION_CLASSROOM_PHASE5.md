# Education — classe, équipes et ateliers (phase 5)

## Contrat d'exécution

Orgo Work conserve une Case et exactement une Task par étape requise, avec un
owner_user_id actif. Le rôle pédagogique peut avoir un ou plusieurs membres.
Le premier membre de chaque équipe est l'owner natif; il n'a pas plus de
droits Education que ses équipiers. Une équipe partage les indices, la remise,
les décisions de validation et les défis de ce rôle. Cela ne constitue pas
une évaluation individuelle de chacun. Maximum 40 comptes distincts sur une
séance; un élève ne détient qu'un rôle à la fois. Le plan, les jointeurs et les
permissions de Work ne sont pas dupliqués. Les trois autres domaines
secondaires restent facultatifs.

Création POST education/sessions: `assignments` (role → UUID du responsable)
reste obligatoire; `teams` (role → liste ordonnée UUID) est optionnel et
rétrocompatible. Toutes les équipes doivent correspondre aux rôles, et leur
premier UUID à assignments. Roster privé, aucune donnée d'identité de
camarade dans la projection enfant. L'empreinte préadmission couvre également
les équipes. Les séances antérieures sans teams se lisent comme des équipes
unitaires, sans migration supplémentaire.

Action `reteam`: {action, revision, role, members, reviewed_transfer:true}.
Enseignant de la séance, révision courante, appartenance World et activité
des nouveaux comptes obligatoires. Le transfert actif du responsable utilise
Work.assign, donc work:assign est exigé par Work pour les tâches non
terminales; ce droit ne doit pas être attribué aux élèves. Les tâches
terminées gardent l'ancien owner et les observations déjà revues. Une
remise en attente repasse en révision; les défis en cours sont annulés
(rééligibles après les conditions normales), les demandes d'aide des
membres retirés sont annulées. Une absence dans un autre rôle n'empêche pas
de corriger l'équipe actuelle; les mutations enseignantes ordinaires
restent soumises à la vérification du roster complet. Journal révisionné
privé limité à 100 changements, évènements génériques sans contenu
pédagogique. Un ancien membre ne peut plus ouvrir ni agir sur la session.
Une réaffectation ne fait évidemment pas oublier des indices déjà vus;
l'enseignant doit en apprécier la pertinence pédagogique.

## Connexion

La limite habituelle reste 10 requêtes/minute/IP. Uniquement en mode
ORGO_EDUCATION_RUNTIME=local-qualification, option explicite
ORGO_EDU_CLASSROOM_AUTH_LIMIT=10..60, avec un compartiment dédié à l'essai;
les essais login local sont également bornés à 5 par minute/IP + organisation
+ courriel (empreinte, pas de courriel brut dans la clé). Pas de confiance
aux en-têtes fournis par le client, ni de suppression du contrôle
d'identité. Le démarrage et la complétion OIDC restent bornés. Garder
l'auto-login administrateur désactivé pour le pilote. Le réglage n'est pas
une politique d'authentification production; fournisseur, reverse proxy,
topologie, protection contre les abus et charge doivent être vérifiés
avant tout usage réel.

## Portail et ateliers

La page Education utilise une session Orgo HttpOnly, sans stockage du jeton
en JS; reprise par fragment UUID non autorisant; mise à jour de la projection
active toutes les 12 s lorsqu'elle est visible. Toute perte de lecture efface
le contenu privé affiché. Le partage de l'indice reste suivi d'une validation
enseignante du passage dans Work. Les URL d'ateliers sont configurées par
l'opérateur du web (ORGO_EDU_KARACTER_URL, ORGO_EDU_KHORUS_URL,
ORGO_EDU_KONSTELLATION_URL). HTTPS, ou HTTP localhost seulement pour la
qualification. Konstellation : chemin /kristals-publics uniquement.
Pas d'URL dérivée de la mission, d'autorisation implicite ni de transfert
d'indices ou de données d'identité. Kolor reste une application desktop :
lancer le studio sur le poste et utiliser son export Ékole. Tous les outils
ont leur alternative sans logiciel. Les productions candidates sont
vérifiées, mais restent déclaratives et sans note automatique.

## Qualification

RUN_PHASE5 préserve les 17 scénarios, 7 gates E2E et les 92 observations du
catalogue; ajoute des tests réels de collaboration et réaffectation,
30 connexions HTTP distinctes (vagues de 5 sur PGlite) et protection
du compte. Le test navigateur est explicite et utilise une vraie instance
Next et les sessions fictives du serveur API du test. RUN_NATIVE_PG
utilise un conteneur PostgreSQL neuf, indépendant des bases du propriétaire.
Exécuter le test du fournisseur OIDC réel et la revue pédagogique avant
de passer à un régime de classe. Les résultats de phase 4 ne valent pas
preuve de réussite de ces modifications.
