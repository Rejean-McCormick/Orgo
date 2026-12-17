# Exécution 10F R3K (Windows PowerShell 7)

Docker Desktop Linux actif. Téléchargez le ZIP dans Téléchargements; aucun arrêt massif de processus nécessaire. Le script utilise des conteneurs et un staging jetables, sans données réelles ni modifications des dépôts.

```powershell
& {
    $ErrorActionPreference = 'Stop'
    $zip = "$HOME\Downloads\Kristal_Operations_Lot10F_Reconciliation_Conservation_Batch_R3K_20261216.zip"
    $dest = "C:\mycode\kOA_Digital_Ecosystem\Kristal_Konnaxion-Orgo_Operations\Lot_10F_R3K"
    if (-not (Test-Path -LiteralPath $zip -PathType Leaf)) { throw "ZIP 10F absent de Telechargements." }
    if (-not (Test-Path -LiteralPath "$dest\qualify.py" -PathType Leaf)) {
        Expand-Archive -LiteralPath $zip -DestinationPath $dest
    }
    py -3 -B "$dest\owner_check.py"
    if ($LASTEXITCODE -ne 0) { throw "Divergences ou controle proprietaire incomplet. Fournir le ZIP de divergences." }
    docker info --format '{{.ServerVersion}}'
    if ($LASTEXITCODE -ne 0) { throw "Docker Linux non disponible." }
    docker compose version --short
    if ($LASTEXITCODE -ne 0) { throw "Docker Compose non disponible." }
    py -3 -B "$dest\qualify.py"
    Write-Host "Code de sortie : $LASTEXITCODE"
}
```

Rapport : `Kristal_Operations_Lot10F_Result_*.zip` dans Téléchargements. Attendu : `KRISTAL_RECONCILIATION_FIXTURE_PASS_PRODUCTION_BLOCKED`. Préqualification Linux incluse, y compris échec natif attendu sans Docker. Les manifestes internes ont été recalculés après ajout de ces preuves; leur nombre est donc supérieur à celui dans le rapport de préqualification inclus.

L'exécuteur SQL et la réconciliation restent expérimentaux. Pas de mise en production, pas d'activation automatique, pas de réessai de fournisseur. Voir DESIGN_10F.md.

R3 : le contrôle préalable doit réussir avant Docker. Si des fichiers propriétaires divergent, ne pas les restaurer : examiner le ZIP local puis le transmettre pour revue. Voir REVISION_10F_R3.md.

R3K : 542 pins candidats après revue KSM (540 historiques inchangés). Le contrôle de divergence reste obligatoire. KSM actif et son exception HTTP ne sont pas qualifiés. Voir REVISION_10F_R3K.md.
