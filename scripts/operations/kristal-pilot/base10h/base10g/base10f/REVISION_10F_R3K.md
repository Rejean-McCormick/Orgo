# 10F R3K — Convergence KSM, candidate de référence isolée

Les deux rapports de divergence et les cinq sources relevées le 16 décembre sont inclus dans preuves/. SHA-256 vérifié membre par membre. 537 références inchangées; 3 modifiées et 2 nouvelles. Le jeu historique reste exactement 540 (base10e R3 et ses preuves intacts); pins_10f_ksm.json fixe le jeu candidat de **542 références**. KSM_CONVERGENCE.json décrit l'écart explicite. Aucun fichier propriétaire installé ou modifié par ce pack.

## Revue du delta
- interaction-kernel/http-bridge.ts: exception HTTP locale conditionnelle strictement délimitée par hostname, port, route, absence de userinfo, query et fragment. La classe conserve le refus des redirects. Cette exception reste HTTP en clair, potentiellement active même si NODE_ENV=production: la confidentialité, l'identité du destinataire et la sécurité production ne sont pas qualifiées.
- konnaxion.adapter.ts: routes et requêtes KSM filtrées par organisation et paramètres de tâche/release; validation de reçu; cache local. Les routes invalides peuvent être traitées comme liste vide dans le parcours legacy (ksmRoutesSafe); le cache inclut le token en mémoire. Ni rotation des secrets, ni politique de fallback, ni contrôle du service distant ne sont certifiés ici.
- worker.ts: unité optionnelle runUnit(requireWorker, ...) activable par KSM_IK_ROUTES_FILE; les erreurs DrainClosing/AdmissionDenied/UNCERTAIN sont propagées; pas de retrait des contrôles hérités de drainage. 
- ksm-routes.ts: loader et validation structurée du contrat de fixture KSM. 
- ksm-impact.service.ts: filtrage métier et organisation, publication via Commands/OperationsService, requireWorker avant chaque commande. Ne constitue pas en soi une barrière transactionnelle absolue ni une preuve de delivery/idempotence du fournisseur.
- Aucun changement de migration, code de drain ou modèle de données épinglé.

## Périmètre 10F
Le jeu candidat est seulement une référence de staging pour la qualification native à venir; aucune extension de qualification à KSM activé. Le contrôle avant/après utilise 542 références et le manifest du Kristal est lié au nouveau jeu exact. Les preuves historiques 10E sont validées comme historiques à 540 références. Le harnais source et le protocole R3 CHECK challenge_kind restent inchangés. Le précontrôle est maintenu; une nouvelle divergence refuse la qualification.

L'environnement des processus de fixture est nettoyé et refuse explicitement les paramètres KSM et Konnaxion/insecure HTTP listés. Après compilation du vrai runtime et vérification du graphe, le probe ksm_fixture_gate.cjs charge les modules compilés, teste registre absent, no-op publication avec objets DB/Commands interdits, refus sans route, refus legacy non configuré, refus de démo mal étiquetée, validation des endpoints et absence de fetch. Aucun trafic réel et aucune écriture KSM. Le probe doit passer sous Windows avant la fixture PostgreSQL. L'architecture statique propriétaire est réellement exécutée sous Linux. La compilation TypeScript complète, le probe compilé et PostgreSQL restent à confirmer avec les dépendances du poste.

Limites: KSM actif non qualifié, aucune production certifiée; clés, témoin réellement indépendant, stockage durable et réconciliation des fournisseurs réels restent ouverts.
