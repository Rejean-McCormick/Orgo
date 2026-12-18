# Orgo — Kristal Operations : preuve locale et clôture du pilote R3

Date de preuve : **17 décembre 2026**. Cette note additive constitue un complément d'état daté, non une modification de contrat, ni une autorisation de production. Les documents de référence historiques, verrouillés par les pilotes, restent inchangés. Le ZIP de preuve est conservé sous `C:\mycode\kOA_Digital_Ecosystem\Kristal_Konnaxion-Orgo_Operations\Kristal_Operations_Lot14_Result_c52049251d29.zip` (SHA-256 `1a854a6e67320cb5417cc2234ac6a97c6693555ed2f884b3e893eb55e9b7a018`).

**Statut adopté :** pilot R3 dans `scripts/operations/kristal-pilot-r3` (lot 12 actualisé via lot 14 R3); l'ancien `kristal-pilot` R2 reste historique et intact. Cette note complète [IMPLEMENTATION_STATUS.md](IMPLEMENTATION_STATUS.md), [TARGET_ARCHITECTURE.md](TARGET_ARCHITECTURE.md), [LOCAL_VALIDATION.md](LOCAL_VALIDATION.md), [ARCHITECTURE_TO_CODE.md](ARCHITECTURE_TO_CODE.md) et [COMPLETION_DECISIONS.md](COMPLETION_DECISIONS.md). Elle actualise seulement l'état factuel de la qualification locale, pas les exigences normatives du déploiement.

- Windows lot 14 R3, reçu propriétaire `ORGO_CURRENT_LOCAL_PILOT_PASS_PRODUCTION_BLOCKED`, 57/57 PASS, 223,053 s. 340 pins du pack et 553 références de l'instantané (551 strictes, deux exceptions Education historiques gelées); avant/après identiques, recontrôle avant adoption PASS.
- Prisma courant comparé, compilation et architecture PASS, API réelle (authentification et lecture HTTP), Worker réel, trois migrations dont tandem Education. 79 tables métier plus historique Prisma, trois séquences, 40 types, cinq fonctions; 80 tables conservées, ligne Education synthétique inchangée.
- Drainage local, fencing indépendant et capture sous identité de lecture, Kristal v9 (118 544 octets), 15/15 Diag, reconstruction authentifiée, pg_restore natif, égalité de restauration, cible fermée sans ACL historiques, volume de fixture arrêté conservé, relecture fraîche PASS.
- Orgo possède admission, fencing, capture, autorité et restauration de ses données. Koali ne fournit qu'une délégation de commandes et des reçus. Ne pas généraliser ce pilote à un déploiement protégé réel.
- Aucune qualification des fonctionnalités Education complètes, de Worlds, de vraies identités ou effets externes, ni des médias externes Orgo. La ligne Education de fixture ne contient pas de données réelles. Pas de preuve de garde physique ni d'activation cible; gates opérationnelles complètes non qualifiées. Les migrations et fichiers métier existants ne sont pas modifiés.

## Utilisation locale (synthétique exclusivement)

De préférence, Koali Control Panel, onglet Kristal Recovery. Le pilote autonome opère sur une nouvelle fixture avec Docker local; jamais sur l'instance en service. PowerShell :

```powershell
$data = Join-Path $env:LOCALAPPDATA "OrgoKristalPilot12R3"
New-Item -ItemType Directory -Path $data -Force | Out-Null
py -3 -B "C:\mycode\Orgo\Orgo\scripts\operations\kristal-pilot-r3\pilot.py" --workspace "C:\mycode" --data-root $data --accept-test-data-only
```

Voir `scripts/operations/kristal-pilot-r3/README.md` et `REVISION_R3.md`. Le guide de préparation peut conserver des formulations antérieures au test natif; le reçu du 17 décembre prévaut pour l'état daté R3. Ne pas démarrer le volume arrêté ni supprimer les ressources d'une autre instance. Une divergence de référence doit être examinée; pas de rebaseline automatique. Résumé transversal : `C:\mycode\kOA_Digital_Ecosystem\Kristal_Konnaxion-Orgo_Operations\CLOTURE_LOCALE_20261217.md`.
