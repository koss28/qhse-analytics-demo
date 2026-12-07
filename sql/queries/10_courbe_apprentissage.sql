-- 10 · Courbe d'apprentissage des nouveaux opérateurs
-- Question : un opérateur embauché pendant la période fait-il plus de rebut au début, et en
--            combien de semaines rejoint-il ses collègues du même poste ?
-- Techniques : sous-requête scalaire, julianday() pour l'ancienneté, MIN() à 2 arguments,
--              agrégats conditionnels, MAX() OVER (PARTITION BY) pour la référence.
-- Lecture :
--   - nouveau = opérateur embauché après le premier jour des données ; on suit son poste
--     habituel (default_workstation_id) à partir de sa date d'embauche ;
--   - week = semaine depuis l'embauche (1, 2, …) ; la dernière classe regroupe 21 et plus
--     (le scénario 5 double le rebut 4 semaines puis l'excès baisse de moitié toutes les 4 semaines) ;
--   - rebut trouvé au poste seulement (detection_stage = 'au_poste') : c'est ce que voit
--     l'opérateur lui-même sur son rapport ;
--   - colleagues_pct = même poste, mêmes semaines, autres opérateurs ;
--   - vs_stable = taux de la semaine / taux du nouveau à partir de la semaine 21 (1 = stabilisé).

WITH newcomers AS (
    SELECT employee_id, hire_date, default_workstation_id AS workstation_id
    FROM employees
    WHERE role = 'operateur'
      AND hire_date > (SELECT MIN(date) FROM shift_reports)
),
reports AS (
    SELECT
        n.employee_id                                                         AS newcomer_id,
        MIN(CAST((julianday(r.date) - julianday(n.hire_date)) / 7 AS INTEGER) + 1, 21) AS week,
        r.employee_id = n.employee_id                                         AS is_newcomer,
        r.qty_produced,
        COALESCE((SELECT SUM(d.qty) FROM defect_counts AS d
                  WHERE d.report_id = r.report_id AND d.detection_stage = 'au_poste'), 0) AS scrap
    FROM shift_reports AS r
    JOIN newcomers AS n
      ON r.workstation_id = n.workstation_id AND r.date >= n.hire_date
),
weekly AS (
    SELECT
        newcomer_id,
        week,
        SUM(CASE WHEN is_newcomer THEN qty_produced END)                         AS qty_newcomer,
        100.0 * SUM(CASE WHEN is_newcomer THEN scrap END)
              / SUM(CASE WHEN is_newcomer THEN qty_produced END)                 AS newcomer_pct,
        100.0 * SUM(CASE WHEN NOT is_newcomer THEN scrap END)
              / SUM(CASE WHEN NOT is_newcomer THEN qty_produced END)             AS colleagues_pct
    FROM reports
    GROUP BY newcomer_id, week
)
SELECT
    newcomer_id,
    CASE WHEN week = 21 THEN '21+' ELSE CAST(week AS TEXT) END                AS week_label,
    week,
    qty_newcomer,
    ROUND(newcomer_pct, 3)                                                    AS newcomer_pct,
    ROUND(colleagues_pct, 3)                                                  AS colleagues_pct,
    ROUND(newcomer_pct / MAX(CASE WHEN week = 21 THEN newcomer_pct END)
                         OVER (PARTITION BY newcomer_id), 2)                  AS vs_stable
FROM weekly
WHERE qty_newcomer > 0
ORDER BY newcomer_id, week;
