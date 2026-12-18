# Batch 10G R2 (Windows PowerShell 7)
Docker Desktop Linux et Node/Prisma installés comme en 10F. Aucune installation
de dépendances ni modification des sources. Les ZIP générés ne contiennent
que des preuves filtrées; pas de clé, archive chiffrée ou contenu de sauvegarde.
Ne pas utiliser sur une base réelle. Aucun déploiement existant n'est touché.

    & {
        $ErrorActionPreference = 'Stop'
        $zip = "$HOME\Downloads\Kristal_Operations_Lot10G_Secure_Publication_Batch_R2_20261216.zip"
        $dest = "C:\mycode\kOA_Digital_Ecosystem\Kristal_Konnaxion-Orgo_Operations\Lot_10G_Secure_Publication_R2"
        if (-not (Test-Path -LiteralPath $zip -PathType Leaf)) { throw "ZIP 10G absent de Telechargements." }
        if (-not (Test-Path -LiteralPath "$dest\qualify.py" -PathType Leaf)) {
            Expand-Archive -LiteralPath $zip -DestinationPath $dest
        }
        py -3 -B "$dest\base10f\owner_check.py"
        if ($LASTEXITCODE -ne 0) { throw "Controle proprietaire bloque. Fournir le ZIP de divergences." }
        docker info --format '{{.ServerVersion}}'
        if ($LASTEXITCODE -ne 0) { throw "Docker Linux non disponible." }
        docker compose version --short
        if ($LASTEXITCODE -ne 0) { throw "Docker Compose non disponible." }
        py -3 -B "$dest\qualify.py"
        Write-Host "Code de sortie : $LASTEXITCODE"
    }

Rapport : Kristal_Operations_Lot10G_Result_*.zip dans Téléchargements.
Attendu : KRISTAL_SECURE_PUBLICATION_FIXTURE_PASS_PRODUCTION_BLOCKED.
Le rapport indique séparément le flush de répertoire non qualifié sous Windows,
les clés éphémères et la limite de perte d'alimentation. Aucune R10G de production
n'est déclarée acquise. Voir DESIGN_10G.md.

R2 : reprise bornée du finish scope après 55000 explicite. Voir REVISION_10G_R2.md.
