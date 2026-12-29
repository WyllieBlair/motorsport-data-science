-- Which titles would have gone to someone else if every score had counted?
WITH champions AS (
    SELECT year, driver_id FROM driver_standings WHERE position = 1
), most_points AS (
    SELECT year, driver_id, total_points,
           RANK() OVER (PARTITION BY year ORDER BY total_points DESC) AS place
    FROM season_points
)
SELECT m.year,
       c.name AS champion,
       s.counted_points AS champion_counted,
       s.total_points AS champion_total,
       d.name AS most_points_scored_by,
       o.counted_points AS their_counted,
       m.total_points AS their_total
FROM most_points m
JOIN champions w ON w.year = m.year
JOIN season_points s ON s.year = w.year AND s.driver_id = w.driver_id
JOIN season_points o ON o.year = m.year AND o.driver_id = m.driver_id
JOIN drivers c ON c.driver_id = w.driver_id
JOIN drivers d ON d.driver_id = m.driver_id
WHERE m.place = 1 AND m.total_points > s.total_points
ORDER BY m.year;
