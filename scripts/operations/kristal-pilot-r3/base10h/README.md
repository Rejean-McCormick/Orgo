# Batch 10H (PowerShell 7)
Docker Desktop Linux, Node et dépendances Orgo déjà installés.
La qualification ne modifie aucun dépôt ni déploiement réel.
Le fichier qualify.py produit Kristal_Operations_Lot10H_Result_*.zip
dans Téléchargements. Le verdict attendu est
KRISTAL_PERSISTENT_CUSTODY_FIXTURE_PASS_PRODUCTION_BLOCKED.

    & {
        $ErrorActionPreference = 'Stop'
        $zip = "$HOME\Downloads\Kristal_Operations_Lot10H_Persistent_Custody_Batch_20261217.zip"
        $dest = "C:\mycode\kOA_Digital_Ecosystem\Kristal_Konnaxion-Orgo_Operations\Lot_10H"
        if (-not (Test-Path -LiteralPath $zip -PathType Leaf)) { throw "ZIP 10H absent." }
        if (-not (Test-Path "$dest\qualify.py")) { Expand-Archive -LiteralPath $zip -DestinationPath $dest }
        if (-not (Test-Path "$dest\custodian.py")) { throw "Pack 10H incomplet." }
        py -3 -B "$dest\base10g\base10f\owner_check.py"
        if ($LASTEXITCODE -ne 0) { throw "Controle proprietaire bloque. Transmettre les divergences." }
        docker info --format '{{.ServerVersion}}'
        if ($LASTEXITCODE -ne 0) { throw "Docker Linux non disponible." }
        docker compose version --short
        if ($LASTEXITCODE -ne 0) { throw "Docker Compose non disponible." }
        py -3 -B "$dest\qualify.py"
        Write-Host "Code de sortie : $LASTEXITCODE"
    }

Attention : ne pas utiliser ce coffre avec des données réelles. Clés de
fixture, same host, journal local, pas de KMS ni de témoin physiquement
indépendant. La résistance aux coupures électriques n'est pas qualifiée.
Le rapport comporte une observation de limite obligatoire sur rollback conjoint.
