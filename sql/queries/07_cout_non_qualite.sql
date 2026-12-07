-- 07 · Coût de la non-qualité par poste d'origine
-- Question : quels postes coûtent le plus cher en rebut, quand on tient compte de l'étape où le
--            défaut est trouvé (plus c'est tard, plus c'est cher) ?
-- Techniques : JOIN sur 3 tables, CASE avec paramètres :factor_*, RANK(), cumul en fenêtre.
-- Lecture :
--   - coût d'une pièce rebutée = parts.unit_cost_eur × facteur de l'étape (plant.yaml,
--     costs.detection_stage_factor : au poste ×1 … client ×10) ;
--   - approximation : la pièce est celle du rapport où le défaut est déclaré (pour un défaut
--     trouvé au contrôle, c'est la pièce que contrôlait le contrôleur ce jour-là) ;
--   - cum_pct : comme un Pareto, quelques postes font l'essentiel du coût.

WITH costed AS (
    SELECT
        d.origin_workstation_id AS workstation_id,
        d.detection_stage,
        d.qty * p.unit_cost_eur * CASE d.detection_stage
            WHEN 'au_poste'       THEN :factor_au_poste
            WHEN 'ebavurage'      THEN :factor_ebavurage
            WHEN 'controle_final' THEN :factor_controle_final
            WHEN 'client'         THEN :factor_client
        END AS cost_eur
    FROM defect_counts AS d
    JOIN shift_reports AS r ON r.report_id = d.report_id
    JOIN parts AS p ON p.part_ref = r.part_ref
),
by_ws AS (
    SELECT
        workstation_id,
        SUM(cost_eur)                                                        AS cost_eur,
        SUM(CASE WHEN detection_stage = 'client' THEN cost_eur ELSE 0 END)   AS cost_client_eur
    FROM costed
    GROUP BY workstation_id
)
SELECT
    RANK() OVER (ORDER BY cost_eur DESC)                                          AS rank,
    workstation_id,
    ROUND(cost_eur, 0)                                                            AS cost_eur,
    ROUND(cost_client_eur, 0)                                                     AS cost_client_eur,
    ROUND(100.0 * cost_client_eur / cost_eur, 1)                                  AS client_part_pct,
    ROUND(100.0 * SUM(cost_eur) OVER (ORDER BY cost_eur DESC, workstation_id
                                      ROWS UNBOUNDED PRECEDING)
          / SUM(cost_eur) OVER (), 1)                                            AS cum_pct
FROM by_ws
ORDER BY rank, workstation_id;
