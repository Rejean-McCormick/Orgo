# Kristal Operations — Lot 10C-3 R2
Candidat expérimental de fencing restreint. Aucun installateur. Ne pas exécuter fence.sql sur une base réelle. Docker Desktop Linux actif, image locale postgres:16, Python 3. `py -3 -B qualify.py` sur Windows. `--workspace` et `--out` permettent de désigner explicitement des chemins (par défaut C:\mycode et Downloads). `--preflight` ne lance pas Docker. Le rapport ZIP ne contient que des faits filtrés. Verdict natif attendu: SCOPED_FENCING_FIXTURE_PASS_PRODUCTION_BLOCKED. Voir DESIGN_10C3.md. Les preuves Linux ne remplacent pas les essais natifs.

R2: visibilité des backends limitée à l’exécuteur, contrôle natif supplémentaire et diagnostics filtrés. Voir le rapport Windows R1 inclus.
