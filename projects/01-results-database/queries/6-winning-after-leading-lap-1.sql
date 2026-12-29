-- How often does the driver who leads the first lap go on to win?
SELECT r.year / 10 * 10 AS decade,
       COUNT(*) AS races,
       ROUND(100.0 * AVG(x.position = 1), 1) AS percent_won
FROM lap_times l
JOIN races r USING (race_id)
JOIN results x ON x.race_id = l.race_id AND x.driver_id = l.driver_id AND x.session = 'race'
WHERE l.lap = 1 AND l.position = 1
GROUP BY decade
ORDER BY decade;
