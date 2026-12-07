-- 02 · Pareto des défauts
-- Question : quels codes de défaut représentent l'essentiel du rebut (règle des 80/20) ?
-- Techniques : JOIN, GROUP BY, fonctions de fenêtre SUM() OVER (), RANK() OVER.
-- Lecture :
--   - SUM(qty) OVER () = total de toutes les lignes, sans regrouper : on garde le détail ;
--   - SUM(qty) OVER (ORDER BY ... ROWS UNBOUNDED PRECEDING) = cumul ligne après ligne ;
--   - in_top_80 = 1 pour les codes à traiter en premier (cumul avant la ligne < 80 %).

WITH by_code AS (
    SELECT
        d.defect_code,
        t.label,
        t.category,
        SUM(d.qty) AS qty
    FROM defect_counts AS d
    JOIN defect_types AS t ON t.code = d.defect_code
    GROUP BY d.defect_code, t.label, t.category
),
pareto AS (
    SELECT
        RANK() OVER (ORDER BY qty DESC)                                AS rank,
        defect_code,
        label,
        category,
        qty,
        100.0 * qty / SUM(qty) OVER ()                                 AS pct,
        100.0 * SUM(qty) OVER (ORDER BY qty DESC, defect_code
                               ROWS UNBOUNDED PRECEDING) / SUM(qty) OVER () AS cum_pct
    FROM by_code
)
SELECT
    rank,
    defect_code,
    label,
    category,
    qty,
    ROUND(pct, 1)                         AS pct,
    ROUND(cum_pct, 1)                     AS cum_pct,
    CASE WHEN cum_pct - pct < 80 THEN 1 ELSE 0 END AS in_top_80
FROM pareto
ORDER BY rank, defect_code;
