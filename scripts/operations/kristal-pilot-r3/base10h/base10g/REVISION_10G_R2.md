# R2 — Reprise bornée du fencing après un refus explicite 55000

Rapport R1 (inclus dans proofs/) : 39 tests sécurité réussis, 58 contrôles
gracieux réussis, chiffrement réel, rotation, import Manager, restauration et
réconciliation vérifiés. L'urgence s'arrête lors de fixture_api / finish :
SQLSTATE 55000, fence termination incomplete. Ce n'est pas une erreur observée
du chiffrement. Le SQL historique fence.sql appelle pg_terminate_backend(pid,5000)
et lève cette erreur si la terminaison n'est pas confirmée. Une session sortant
entre l'énumération et la terminaison ou une expiration du délai sont possibles;
la cause exacte n'est pas établie par le rapport.

R2 conserve tous les fichiers hérités (base10f) et toutes les primitives 10G
(chiffrement, rotation, publication, réconciliation) byte pour byte.
Le nouveau module fence_resume.py remplace temporairement uniquement le
coordonnateur Python fence_pair dans la qualification native, puis restaure
la référence originale. Aucun SQL, rôle, mot de passe ou privilège n'est modifié.

- Fermer une seule fois (close), dans une transaction distincte déjà validée.
- Vérifier CLOSING, NOLOGIN, absence de CONNECT, même instance et même requête.
- Appeler le finish d'origine. Refaire au plus deux fois (trois appels au total)
  uniquement si l'erreur explicite du même rôle/action est SQLSTATE 55000,
  fence termination incomplete. Revérifier fermeture et refus de connexion
  avant reprise. Les observations avant/après et chaque tentative sont incluses
  dans le rapport. Aucun changement de date d'expiration ou d'autorisation.
- Aucun retry du close, d'une erreur de transport ou d'un refus d'autorité.
- Le succès exige encore une réponse FENCED de l'exécuteur d'origine, statut
  SQL FENCED, NOLOGIN, aucun CONNECT, zéro session, refus de connexion,
  audit exact à quatre événements et aucune transaction préparée.
- L'épuisement des tentatives reste un échec; pas d'activation ni de capture.
- Une réussite R2 n'est pas une preuve que la course se reproduit en natif.
  Les treize nouveaux tests utilisent un exécuteur simulé et vérifient la
  politique de reprise, dont le cas où la première terminaison échoue et
  où les sessions ont entre-temps disparu. R2 réexécute les deux parcours
  natifs sur conteneurs jetables; ne réutilise aucun PASS R1 comme remplacement.

Référence PostgreSQL 16 : https://www.postgresql.org/docs/16/functions-admin.html
Les durées restent des observations, pas des garanties de production.
