-- 03 · Évolution mensuelle du taux de rebut
-- Question : le rebut de l'atelier augmente-t-il ou baisse-t-il d'un mois à l'autre ?
-- Techniques : substr() sur les dates, CTE, LAG() OVER, moyenne mobile AVG() OVER (ROWS ...).
-- Lecture :
--   - month = 'AAAA-MM' de la date du rapport où le défaut est déclaré ;
--   - taux = rebut / pièces passées sur les postes de fabrication (hors contrôle) :
--     c'est un taux moyen PAR OPÉRATION, comparable d'un mois à l'autre ;
--   - delta_pts = écart avec le mois précédent (LAG) ; avg_3m = moyenne mobile sur 3 mois,
--     qui lisse le bruit : regarder la tendance, pas un mois isolé.

WITH produced AS (
    SELECT substr(r.date, 1, 7) AS month, SUM(r.qty_produced) AS qty_produced
    FROM shift_reports AS r
    JOIN workstations AS w ON w.workstation_id = r.workstation_id
    WHERE w.ws_type <> 'controle'
    GROUP BY month
),
scrap AS (
    SELECT substr(r.date, 1, 7) AS month, SUM(d.qty) AS qty_scrap
    FROM defect_counts AS d
    JOIN shift_reports AS r ON r.report_id = d.report_id
    GROUP BY month
),
monthly AS (
    SELECT
        p.month,
        p.qty_produced,
        COALESCE(s.qty_scrap, 0)                            AS qty_scrap,
        100.0 * COALESCE(s.qty_scrap, 0) / p.qty_produced   AS scrap_pct
    FROM produced AS p
    LEFT JOIN scrap AS s ON s.month = p.month
)
SELECT
    month,
    qty_produced,
    qty_scrap,
    ROUND(scrap_pct, 3)                                                       AS scrap_pct,
    ROUND(scrap_pct - LAG(scrap_pct) OVER (ORDER BY month), 3)                AS delta_pts,
    ROUND(AVG(scrap_pct) OVER (ORDER BY month ROWS 2 PRECEDING), 3)           AS avg_3m
FROM monthly
ORDER BY month;
