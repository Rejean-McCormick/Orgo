# 10E R2 — collecte structurée des résultats

Rapport Windows R1 : BLOCKED_OR_INCOMPLETE, code interne unittest 0,
16 noms reconnus sur 17. Premier nom absent du collecteur:
test_activation_and_binding_refusals. La cause exacte du format de sortie
n'est pas démontrée; le collecteur regex de la R1 était fragile. Aucun
parcours PostgreSQL commencé. Les 540 empreintes initiales et finales sont
intactes. Le ZIP original du rapport Windows est inclus.

R2 remplace exclusivement la collecte des résultats du runner par un
unittest.TestResult écrivant un rapport JSON exclusif, avec inventaire exact
des noms des 17 tests, statut et durée. Le code de sortie 0 ne suffit pas :
refus de tout résultat manquant, doublon, inconnu, malformé, sauté, en échec
ou incomplet. Dix tests supplémentaires qualifient le collecteur. Les sorties
brutes ne sont pas exploitées ni exportées, notamment les préfixes ANSI.
Le rapport indique revision=R2. Aucun changement aux sources de l'autorité,
au signataire, au témoin, au harnais natif et aux 17 scénarios multi-processus.

Le verdict natif reste DURABLE_AUTHORITY_FIXTURE_PASS_PRODUCTION_BLOCKED.
