CREATE TABLE circuits (
    circuit_id TEXT PRIMARY KEY,
    name       TEXT NOT NULL,
    locality   TEXT NOT NULL,
    country    TEXT NOT NULL
);

CREATE TABLE races (
    race_id    INTEGER PRIMARY KEY,
    year       INTEGER NOT NULL,
    round      INTEGER NOT NULL,
    name       TEXT NOT NULL,
    date       TEXT NOT NULL,
    circuit_id TEXT NOT NULL REFERENCES circuits,
    UNIQUE (year, round)
);

CREATE TABLE drivers (
    driver_id   TEXT PRIMARY KEY,
    name        TEXT NOT NULL,
    nationality TEXT
);

CREATE TABLE constructors (
    constructor_id TEXT PRIMARY KEY,
    name           TEXT NOT NULL,
    nationality    TEXT
);

-- One row per driver per car. In the 1950s drivers could share a car, or drive
-- several in one race, so a driver can appear more than once in a race.
CREATE TABLE results (
    result_id      INTEGER PRIMARY KEY,
    race_id        INTEGER NOT NULL REFERENCES races,
    session        TEXT NOT NULL CHECK (session IN ('race', 'sprint')),
    driver_id      TEXT NOT NULL REFERENCES drivers,
    constructor_id TEXT NOT NULL REFERENCES constructors,
    car_number     TEXT,
    grid           INTEGER,           -- 0 is a pit lane start, NULL is unknown
    position       INTEGER NOT NULL,  -- order in the results, also given to cars that retired
    classified     INTEGER NOT NULL CHECK (classified IN (0, 1)),
    points         REAL NOT NULL CHECK (points >= 0),
    laps           INTEGER NOT NULL,
    status         TEXT NOT NULL
);
CREATE INDEX results_by_race ON results (race_id, session, position);
CREATE INDEX results_by_driver ON results (driver_id);

CREATE TABLE qualifying (
    race_id        INTEGER NOT NULL REFERENCES races,
    driver_id      TEXT NOT NULL REFERENCES drivers,
    constructor_id TEXT NOT NULL REFERENCES constructors,
    position       INTEGER NOT NULL,
    q1             REAL,  -- seconds
    q2             REAL,
    q3             REAL,
    PRIMARY KEY (race_id, driver_id)
);

-- Race laps since 1996, and pit stops since 2011.
CREATE TABLE lap_times (
    race_id   INTEGER NOT NULL REFERENCES races,
    driver_id TEXT NOT NULL REFERENCES drivers,
    lap       INTEGER NOT NULL CHECK (lap > 0),
    position  INTEGER,
    seconds   REAL NOT NULL CHECK (seconds > 0),
    PRIMARY KEY (race_id, driver_id, lap)
) WITHOUT ROWID;

CREATE TABLE pit_stops (
    race_id   INTEGER NOT NULL REFERENCES races,
    driver_id TEXT NOT NULL REFERENCES drivers,
    stop      INTEGER NOT NULL,
    lap       INTEGER NOT NULL,
    seconds   REAL NOT NULL,  -- time in the pit lane, which includes any red flag wait
    PRIMARY KEY (race_id, driver_id, stop)
) WITHOUT ROWID;

-- The official final tables, kept to check the results against.
CREATE TABLE driver_standings (
    year      INTEGER NOT NULL,
    driver_id TEXT NOT NULL REFERENCES drivers,
    position  INTEGER,  -- NULL if the driver was excluded
    points    REAL NOT NULL,
    wins      INTEGER NOT NULL,
    PRIMARY KEY (year, driver_id)
);

CREATE TABLE constructor_standings (
    year           INTEGER NOT NULL,
    constructor_id TEXT NOT NULL REFERENCES constructors,
    position       INTEGER,
    points         REAL NOT NULL,
    wins           INTEGER NOT NULL,
    PRIMARY KEY (year, constructor_id)
);

-- Until 1990 only a driver's best scores counted. A season is split into parts,
-- and the best "counted" scores from each part are added up.
CREATE TABLE scoring_rules (
    year        INTEGER NOT NULL,
    first_round INTEGER NOT NULL,
    last_round  INTEGER NOT NULL,
    counted     INTEGER NOT NULL,
    PRIMARY KEY (year, first_round)
);

-- Championship points by driver and season, under the rules of the time.
CREATE VIEW season_points AS
WITH by_session AS (
    -- A driver who scored with two shared cars in one race kept only the better score.
    SELECT race_id, driver_id, MAX(points) AS points
    FROM results
    GROUP BY race_id, session, driver_id
), by_race AS (
    SELECT r.year, r.round, x.driver_id, SUM(x.points) AS points
    FROM by_session x JOIN races r USING (race_id)
    GROUP BY r.year, r.round, x.driver_id
), ranked AS (
    SELECT b.*, s.counted,
           ROW_NUMBER() OVER (
               PARTITION BY b.year, b.driver_id, s.first_round ORDER BY b.points DESC
           ) AS nth
    FROM by_race b
    LEFT JOIN scoring_rules s ON s.year = b.year AND b.round BETWEEN s.first_round AND s.last_round
)
SELECT year, driver_id,
       SUM(points) AS total_points,
       SUM(CASE WHEN counted IS NULL OR nth <= counted THEN points ELSE 0 END) AS counted_points
FROM ranked
GROUP BY year, driver_id;

-- Championship points by constructor. Until 1978 only a team's best car in each
-- race counted, towards the same number of scores as for drivers.
CREATE VIEW constructor_points AS
WITH scored AS (
    SELECT r.year, r.round, r.name, x.constructor_id,
           -- Until 1961 constructors had their own scale and no point for fastest lap.
           CASE WHEN r.year > 1961 OR x.points = 0 THEN x.points
                ELSE CASE x.position WHEN 1 THEN 8 WHEN 2 THEN 6 WHEN 3 THEN 4 WHEN 4 THEN 3
                                     WHEN 5 THEN 2 WHEN 6 THEN r.year >= 1960 ELSE 0 END
           END AS points
    FROM results x JOIN races r USING (race_id)
), by_race AS (
    SELECT year, round, constructor_id,
           CASE WHEN year < 1979 THEN MAX(points) ELSE SUM(points) END AS points
    FROM scored
    WHERE year >= 1958 AND name <> 'Indianapolis 500'
    GROUP BY year, round, constructor_id
), ranked AS (
    SELECT b.*, s.counted,
           ROW_NUMBER() OVER (
               PARTITION BY b.year, b.constructor_id, s.first_round ORDER BY b.points DESC
           ) AS nth
    FROM by_race b
    LEFT JOIN scoring_rules s ON s.year = b.year AND b.year < 1979
                             AND b.round BETWEEN s.first_round AND s.last_round
)
SELECT year, constructor_id,
       SUM(points) AS total_points,
       SUM(CASE WHEN counted IS NULL OR nth <= counted THEN points ELSE 0 END) AS counted_points
FROM ranked
GROUP BY year, constructor_id;
