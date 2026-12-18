# 10E R3 — raccordement à start_api() hérité

Rapport R2 Windows: l'intégralité de la préqualification et la compilation
typecheck passent. Les véritables migrate/seed protégés ont consommé leur
autorisation et terminé; les rôles sont cloisonnés. actual_api échoue avec
Denied, avant attribution de self.ap. Aucun Worker ni scénario de drainage
n'a commencé. Nettoyage PostgreSQL, processus, staging et 540 références OK.

L'appel hérité Native.start_api() commence par self.mode('valid'), avant
self.env('api') puis spawn(). En R2 DurableBatch.mode() ne connaît que
draining et closed; la branche valid tombe systématiquement dans need(False).
Le test R1/R2 de l'adaptateur appelait make('api') directement et ne couvrait
pas cette séquence réelle. R3 accepte valid uniquement comme contrôle de
lecture authentifié, si l'autorité est déjà ACTIVE et le témoin accessible.
Il ne modifie ni phase ni révision, ne crée aucun lancement, ne renouvelle
aucun bail et ne restaure jamais une autorité fermée.

Deux nouveaux tests: exécution de la vraie méthode start_api héritée avec
spawn et HTTP santé simulés, mais enregistrement et décision signée réels;
refus de valid en MAINTENANCE, DRAINING, FROZEN et en perte de témoin même
lorsque la phase mémorisée est ACTIVE. Les 17 tests antérieurs sont conservés.
Diagnostic de capture enrichi avec catégorie d'erreur fermée; aucune sortie
brute ni secret exporté. Noyaux durable.py, service.py, signer.cjs,
probe_gate.cjs, code propriétaire, harnais 10D et mesures de sécurité
inchangés. 19 tests multi-processus (18 fonctionnels, 1 limite attendue).
