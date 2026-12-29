-- How often does the car starting first win, and has that changed?
SELECT r.year / 10 * 10 AS decade,
       COUNT(DISTINCT r.race_id) AS races,
       ROUND(100.0 * COUNT(DISTINCT CASE WHEN x.grid = 1 THEN r.race_id END)
             / COUNT(DISTINCT r.race_id), 1) AS won_from_first_pct,
       ROUND(100.0 * COUNT(DISTINCT CASE WHEN x.grid BETWEEN 1 AND 3 THEN r.race_id END)
             / COUNT(DISTINCT r.race_id), 1) AS won_from_top_three_pct
FROM results x
JOIN races r USING (race_id)
WHERE x.session = 'race' AND x.position = 1
GROUP BY decade
ORDER BY decade;
