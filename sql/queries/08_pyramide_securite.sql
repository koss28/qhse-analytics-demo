-- 08 · Pyramide de sécurité (Bird) par année
-- Question : pour chaque accident avec arrêt, combien d'événements plus légers sont déclarés ?
--            Une base de pyramide trop étroite = des presqu'accidents non remontés.
-- Techniques : substr() pour l'année, CASE pour l'ordre des niveaux, fenêtres PARTITION BY.
-- Lecture :
--   - level 1 = le plus grave (accident avec arrêt) … level 5 = situation dangereuse ;
--   - pct_year = part du niveau dans l'année (PARTITION BY year = un total par année) ;
--   - per_lost_time = nombre d'événements du niveau pour 1 accident avec arrêt ;
--   - days_lost = journées perdues (accidents avec arrêt seulement).

WITH counted AS (
    SELECT
        substr(occurred_at, 1, 4) AS year,
        kind,
        CASE kind
            WHEN 'accident_arret'       THEN 1
            WHEN 'accident_sans_arret'  THEN 2
            WHEN 'soins'                THEN 3
            WHEN 'presqu_accident'      THEN 4
            WHEN 'situation_dangereuse' THEN 5
        END                          AS level,
        COUNT(*)                     AS n,
        COALESCE(SUM(days_lost), 0)  AS days_lost
    FROM safety_events
    GROUP BY year, kind
)
SELECT
    year,
    level,
    kind,
    n,
    ROUND(100.0 * n / SUM(n) OVER (PARTITION BY year), 1)                       AS pct_year,
    ROUND(1.0 * n / NULLIF(MAX(CASE WHEN level = 1 THEN n END)
                           OVER (PARTITION BY year), 0), 1)                     AS per_lost_time,
    days_lost
FROM counted
ORDER BY year, level;
