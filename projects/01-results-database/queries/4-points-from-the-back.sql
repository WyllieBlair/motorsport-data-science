-- Which drivers most often reach the top ten from outside it on the grid?
-- Since 2010, when points were first given to the top ten. At least 50 such starts.
SELECT d.name AS driver,
       COUNT(*) AS starts_outside_top_ten,
       SUM(x.classified AND x.position <= 10) AS top_ten_finishes,
       ROUND(100.0 * AVG(x.classified AND x.position <= 10), 1) AS success_pct
FROM results x
JOIN races r USING (race_id)
JOIN drivers d USING (driver_id)
WHERE x.session = 'race' AND r.year >= 2010 AND (x.grid > 10 OR x.grid = 0)
GROUP BY d.driver_id
HAVING COUNT(*) >= 50
ORDER BY success_pct DESC
LIMIT 10;
