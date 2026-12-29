-- How many times do cars stop, and how long do they spend in the pit lane?
-- A minute or more means a repair or a red flag, so those are left out.
WITH stops AS (
    SELECT race_id, driver_id, COUNT(*) AS stops, SUM(seconds) AS seconds
    FROM pit_stops
    WHERE seconds < 60
    GROUP BY race_id, driver_id
)
SELECT r.year,
       ROUND(AVG(COALESCE(s.stops, 0)), 2) AS stops_per_car,
       ROUND(SUM(s.seconds) / SUM(s.stops), 1) AS seconds_per_stop
FROM results x
JOIN races r USING (race_id)
LEFT JOIN stops s ON s.race_id = x.race_id AND s.driver_id = x.driver_id
WHERE x.session = 'race' AND x.classified
  AND x.race_id IN (SELECT race_id FROM pit_stops)
GROUP BY r.year
ORDER BY r.year;
