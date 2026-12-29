-- At which circuits does the starting order matter most?
-- Since 2010, at circuits with at least eight races.
SELECT c.name AS circuit,
       COUNT(DISTINCT r.race_id) AS races,
       ROUND(AVG(ABS(x.position - x.grid)), 2) AS average_places_moved,
       ROUND(100.0 * SUM(x.position = 1 AND x.grid <= 2) / COUNT(DISTINCT r.race_id), 0)
           AS won_from_front_row_pct
FROM results x
JOIN races r USING (race_id)
JOIN circuits c USING (circuit_id)
WHERE x.session = 'race' AND r.year >= 2010 AND x.classified AND x.grid > 0
GROUP BY c.circuit_id
HAVING COUNT(DISTINCT r.race_id) >= 8
ORDER BY average_places_moved;
