-- What share of cars that started were classified as finishers?
SELECT r.year / 10 * 10 AS decade,
       COUNT(*) AS starts,
       ROUND(100.0 * AVG(x.classified), 1) AS classified_pct
FROM results x
JOIN races r USING (race_id)
WHERE x.session = 'race'
  AND x.status NOT IN ('Did not start', 'Did not qualify', 'Did not prequalify', 'Withdrew')
GROUP BY decade
ORDER BY decade;
