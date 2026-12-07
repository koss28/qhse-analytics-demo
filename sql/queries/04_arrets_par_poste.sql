-- 04 · Arrêts machine par poste
-- Question : où perd-on le plus de temps de production, et combien cela coûte-t-il ?
-- Techniques : CASE avec paramètres nommés, CTE, LEFT JOIN, agrégats conditionnels.
-- Lecture :
--   - downtime_min vient des rapports « Fin de poste » (toutes causes, pannes comprises) ;
--   - downtime_pct = arrêts / temps d'ouverture (durée des équipes, paramètres :minutes_*) ;
--   - cost_eur = heures d'arrêt × :downtime_eur_per_hour (plant.yaml, costs) ;
--   - n_pannes vient de maintenance_events : beaucoup d'arrêts SANS panne = réglages, attentes.

WITH stops AS (
    SELECT
        workstation_id,
        COUNT(*)            AS n_reports,
        SUM(downtime_min)   AS downtime_min,
        SUM(CASE shift
                WHEN 'matin'      THEN :minutes_matin
                WHEN 'apres_midi' THEN :minutes_apres_midi
                WHEN 'journee'    THEN :minutes_journee
            END)            AS opening_min
    FROM shift_reports
    GROUP BY workstation_id
),
breakdowns AS (
    SELECT
        workstation_id,
        SUM(CASE WHEN kind = 'panne'     THEN 1 ELSE 0 END) AS n_pannes,
        SUM(CASE WHEN kind = 'preventif' THEN 1 ELSE 0 END) AS n_preventifs
    FROM maintenance_events
    GROUP BY workstation_id
)
SELECT
    s.workstation_id,
    w.name,
    s.n_reports,
    ROUND(s.downtime_min / 60.0, 1)                                    AS downtime_h,
    ROUND(100.0 * s.downtime_min / s.opening_min, 2)                   AS downtime_pct,
    ROUND(s.downtime_min / 60.0 * :downtime_eur_per_hour, 0)          AS cost_eur,
    COALESCE(b.n_pannes, 0)                                            AS n_pannes,
    COALESCE(b.n_preventifs, 0)                                        AS n_preventifs
FROM stops AS s
JOIN workstations AS w ON w.workstation_id = s.workstation_id
LEFT JOIN breakdowns AS b ON b.workstation_id = s.workstation_id
ORDER BY downtime_h DESC;
