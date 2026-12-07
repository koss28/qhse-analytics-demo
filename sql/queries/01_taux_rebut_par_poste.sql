-- 01 · Taux de rebut par poste
-- Question : quels postes fabriquent le plus de pièces défectueuses, en proportion de leur production ?
-- Techniques : CTE (WITH), GROUP BY, LEFT JOIN, COALESCE, NULLIF.
-- Lecture :
--   - le rebut est compté au poste QUI A FAIT le défaut (origin_workstation_id), quelle que soit
--     l'étape qui l'a trouvé (au poste, ébavurage, contrôle final, client) ;
--   - les postes de contrôle (C01, C02) ne fabriquent pas : ils sont exclus ;
--   - LEFT JOIN + COALESCE : un poste sans aucun défaut apparaît quand même, avec 0.

WITH produced AS (
    SELECT workstation_id, SUM(qty_produced) AS qty_produced
    FROM shift_reports
    GROUP BY workstation_id
),
scrap AS (
    SELECT origin_workstation_id AS workstation_id, SUM(qty) AS qty_scrap
    FROM defect_counts
    GROUP BY origin_workstation_id
)
SELECT
    w.workstation_id,
    w.name,
    w.ws_type,
    p.qty_produced,
    COALESCE(s.qty_scrap, 0)                                                AS qty_scrap,
    ROUND(100.0 * COALESCE(s.qty_scrap, 0) / NULLIF(p.qty_produced, 0), 3) AS scrap_pct
FROM workstations AS w
JOIN produced AS p ON p.workstation_id = w.workstation_id
LEFT JOIN scrap AS s ON s.workstation_id = w.workstation_id
WHERE w.ws_type <> 'controle'
ORDER BY scrap_pct DESC;
