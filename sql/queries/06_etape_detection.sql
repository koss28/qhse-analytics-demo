-- 06 · Où les défauts sont-ils trouvés ?
-- Question : pour chaque poste, quelle part de ses défauts est trouvée sur place, et quelle part
--            s'échappe vers le contrôle final ou le client ?
-- Techniques : agrégats conditionnels (SUM(CASE ...)) = tableau croisé, fenêtre SUM() OVER.
-- Lecture :
--   - une colonne par étape de détection : on « pivote » les lignes en colonnes ;
--   - escaped_pct = part qui a quitté la ligne de fabrication sans être vue (contrôle final +
--     client) : plus elle est haute, plus l'autocontrôle du poste est faible ;
--   - un poste d'ébavurage trouve ses propres défauts à l'étape « ebavurage » (pas « au_poste ») :
--     c'est pourquoi la ligne compte comme « trouvé dans la ligne » au_poste + ebavurage ;
--   - share_of_client_pct = part du poste dans TOUS les retours client de l'usine.

WITH by_stage AS (
    SELECT
        origin_workstation_id                                                   AS workstation_id,
        SUM(qty)                                                                AS total,
        SUM(CASE WHEN detection_stage = 'au_poste'       THEN qty ELSE 0 END)   AS au_poste,
        SUM(CASE WHEN detection_stage = 'ebavurage'      THEN qty ELSE 0 END)   AS ebavurage,
        SUM(CASE WHEN detection_stage = 'controle_final' THEN qty ELSE 0 END)   AS controle_final,
        SUM(CASE WHEN detection_stage = 'client'         THEN qty ELSE 0 END)   AS client
    FROM defect_counts
    GROUP BY origin_workstation_id
)
SELECT
    workstation_id,
    total,
    au_poste,
    ebavurage,
    controle_final,
    client,
    ROUND(100.0 * (controle_final + client) / total, 1)               AS escaped_pct,
    ROUND(100.0 * client / NULLIF(SUM(client) OVER (), 0), 1)          AS share_of_client_pct
FROM by_stage
ORDER BY escaped_pct DESC;
