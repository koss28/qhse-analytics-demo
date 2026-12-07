-- 05 · Fiabilité des machines : MTBF et MTTR
-- Question : quelles machines tombent le plus souvent en panne et combien de temps dure la réparation ?
-- Techniques : julianday() pour les durées, CTE, NULLIF contre la division par zéro, RANK().
-- Lecture :
--   - MTBF (Mean Time Between Failures) = heures de marche / nombre de pannes :
--     plus il est PETIT, plus la machine casse souvent ;
--   - MTTR (Mean Time To Repair) = durée moyenne d'une panne (start_at -> end_at) en minutes ;
--   - julianday() convertit les deux dates en UTC : la DIFFÉRENCE reste juste (voir schema.sql) ;
--   - heures de marche = temps d'ouverture des équipes - arrêts déclarés.

WITH running AS (
    SELECT
        workstation_id,
        SUM(CASE shift
                WHEN 'matin'      THEN :minutes_matin
                WHEN 'apres_midi' THEN :minutes_apres_midi
                WHEN 'journee'    THEN :minutes_journee
            END - downtime_min) / 60.0 AS running_h
    FROM shift_reports
    GROUP BY workstation_id
),
failures AS (
    SELECT
        workstation_id,
        COUNT(*)                                                       AS n_pannes,
        AVG((julianday(end_at) - julianday(start_at)) * 24 * 60)       AS mttr_min
    FROM maintenance_events
    WHERE kind = 'panne' AND end_at IS NOT NULL
    GROUP BY workstation_id
)
SELECT
    RANK() OVER (ORDER BY r.running_h / f.n_pannes)    AS rank_fragile,
    f.workstation_id,
    w.name,
    w.commissioning_year,
    f.n_pannes,
    ROUND(r.running_h, 0)                              AS running_h,
    ROUND(r.running_h / NULLIF(f.n_pannes, 0), 1)      AS mtbf_h,
    ROUND(f.mttr_min, 0)                               AS mttr_min
FROM failures AS f
JOIN running AS r ON r.workstation_id = f.workstation_id
JOIN workstations AS w ON w.workstation_id = f.workstation_id
ORDER BY rank_fragile;
