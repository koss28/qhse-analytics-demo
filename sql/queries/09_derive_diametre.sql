-- 09 · Dérive du diamètre d1 sur un poste (moyenne mobile)
-- Question : le diamètre d1 mesuré en autocontrôle dérive-t-il avant de sortir de la tolérance ?
-- Techniques : JOIN mesures -> rapports -> pièces, GROUP BY jour, AVG() OVER (ROWS n PRECEDING).
-- Lecture :
--   - :workstation_id = poste suivi (M07 par défaut, scénario d'usure d'outil) ;
--   - autocontrôle seulement : mesure faite par l'opérateur du poste (origin = poste du rapport) ;
--   - dev_um = écart moyen du jour au nominal, en micromètres (1 mm = 1000 µm) ;
--   - avg5_um = moyenne mobile sur 5 jours de production : elle monte avant les pannes ;
--   - tol_high_um = limite haute de tolérance : alarm = 1 quand la moyenne mobile en dépasse
--     la moitié (signal précoce, bien avant les pièces hors tolérance).

WITH daily AS (
    SELECT
        r.date,
        COUNT(*)                                      AS n,
        AVG((m.d1 - p.d1_nominal) * 1000)             AS dev_um,
        AVG(p.d1_tol_high * 1000)                     AS tol_high_um
    FROM measurements AS m
    JOIN shift_reports AS r ON r.report_id = m.report_id
    JOIN parts AS p ON p.part_ref = r.part_ref
    WHERE r.workstation_id = :workstation_id
      AND m.origin_workstation_id = :workstation_id
    GROUP BY r.date
),
smoothed AS (
    SELECT
        date,
        n,
        dev_um,
        AVG(dev_um) OVER (ORDER BY date ROWS 4 PRECEDING) AS avg5_um,
        tol_high_um
    FROM daily
)
SELECT
    date,
    n,
    ROUND(dev_um, 1)                                   AS dev_um,
    ROUND(avg5_um, 1)                                  AS avg5_um,
    ROUND(tol_high_um, 1)                              AS tol_high_um,
    CASE WHEN avg5_um > tol_high_um / 2 THEN 1 ELSE 0 END AS alarm
FROM smoothed
ORDER BY date;
