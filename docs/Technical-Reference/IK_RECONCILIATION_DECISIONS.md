# Décisions reçues de Konnaxion

Complément à `INTERACTION_KERNEL.md` et à l’inventaire HTTP. L’authentification et les permissions existantes restent requises.

## Compatibilité et ordre de déploiement

Vérifier d’abord sur un environnement jetable tous les récepteurs Orgo et l’accès au nouveau parcours de lecture. Installer les récepteurs avant de permettre la génération v2 chez Konnaxion. Ne pas mélanger plusieurs versions du récepteur pendant la bascule. Arrêter les anciens travailleurs avant la reprise des émissions. Ne pas revenir à un ancien récepteur tant que des clés v2 peuvent arriver. Une restauration doit préserver les registres, les signaux et les lignes d’émission. Ne pas supprimer, reconstruire ou renommer les clés pour résoudre un conflit.

Le service contrôle les nouvelles clés par la provenance de la décision. La référence du signal porte le même suffixe. Les deux formats partagent un verrou transactionnel sur la référence historique. Une réadmission de la même opération sous un autre format produit un conflit. Un changement de principal ou d’autorisations peut aussi entraîner un conflit, comme dans `Commands.run`.

## Consultation du reçu

`GET /api/v3/ik/receipts/{signalId}` utilise l’authentification de la frontière HTTP, le contexte du World, les droits `signals:read` et `work:read`, les contrôles de visibilité Work et les en-têtes `Idempotency-Key` et `X-IK-Acceptance-ID` d’origine. Le service compare le reçu enregistré chez Orgo et la charge du signal. La réponse reste au format HTTP habituel, avec le reçu IK dans `data`. Un reçu initial identique signale une attente. Cette lecture ne crée aucune commande.

Un résultat définitif est calculé à partir des transitions irréversibles de Work, sans écrire de nouvel événement. Il faut une instance terminée de la version acceptée, exclusivement des créations de tâches et au plus une création de dossier, de 1 à 100 tâches liées avec date de clôture et, si présent, un dossier archivé sans tâche supplémentaire. La réussite exige toutes les tâches terminées avec succès. Une tâche échouée ou annulée donne un échec une fois toutes les conditions réunies. L’identifiant du reçu final est stable. Le champ `data.acceptance_id` relie les reçus.

Tout autre workflow conserve son acceptation pour rapprochement spécifique. Une publication d’impact, la fin d’une orchestration ou un dossier résolu mais réouvrable ne suffisent pas. Les événements d’issue du profil ne sont pas émis par cette lecture. Vérifier les règles métier des workflows candidats avec les propriétaires avant activation.
