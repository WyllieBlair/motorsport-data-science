-- One store for OpenF1 timing. Every row belongs to a session, and a session is replaced whole.
CREATE TABLE IF NOT EXISTS sessions (
    session_key INTEGER PRIMARY KEY,
    year        INTEGER NOT NULL,
    circuit     TEXT NOT NULL,
    kind        TEXT NOT NULL CHECK (kind IN ('Race', 'Qualifying')),
    started     REAL NOT NULL,  -- seconds since 1970, UTC
    UNIQUE (year, circuit, kind)
);

-- What each answer from the source looked like, so an unchanged one is never loaded twice.
CREATE TABLE IF NOT EXISTS loads (
    session_key INTEGER NOT NULL REFERENCES sessions ON DELETE CASCADE,
    endpoint    TEXT NOT NULL,
    fingerprint TEXT,           -- SHA-256 of the answer, NULL if the source has none
    rows        INTEGER NOT NULL,
    PRIMARY KEY (session_key, endpoint)
);

CREATE TABLE IF NOT EXISTS drivers (
    session_key INTEGER NOT NULL REFERENCES sessions ON DELETE CASCADE,
    number      INTEGER NOT NULL,
    code        TEXT NOT NULL,
    name        TEXT,
    team        TEXT,
    PRIMARY KEY (session_key, number)
);

CREATE TABLE IF NOT EXISTS laps (
    session_key INTEGER NOT NULL,
    number      INTEGER NOT NULL,
    lap         INTEGER NOT NULL CHECK (lap > 0),
    started     REAL,
    seconds     REAL CHECK (seconds > 0),
    pit_out     INTEGER NOT NULL CHECK (pit_out IN (0, 1)),
    PRIMARY KEY (session_key, number, lap),
    FOREIGN KEY (session_key, number) REFERENCES drivers ON DELETE CASCADE
);

CREATE TABLE IF NOT EXISTS stints (
    session_key  INTEGER NOT NULL,
    number       INTEGER NOT NULL,
    stint        INTEGER NOT NULL,
    first_lap    INTEGER NOT NULL,
    last_lap     INTEGER NOT NULL,
    compound     TEXT,
    age_at_start INTEGER,
    PRIMARY KEY (session_key, number, stint),
    FOREIGN KEY (session_key, number) REFERENCES drivers ON DELETE CASCADE
);

CREATE TABLE IF NOT EXISTS pit_visits (
    session_key  INTEGER NOT NULL,
    number       INTEGER NOT NULL,
    lap          INTEGER NOT NULL,
    lane_seconds REAL,
    new_tyres    INTEGER NOT NULL CHECK (new_tyres IN (0, 1)),  -- 0 is a trip through, not a stop
    PRIMARY KEY (session_key, number, lap),
    FOREIGN KEY (session_key, number) REFERENCES drivers ON DELETE CASCADE
);

CREATE TABLE IF NOT EXISTS messages (
    session_key INTEGER NOT NULL REFERENCES sessions ON DELETE CASCADE,
    place       INTEGER NOT NULL,  -- order in the source
    time        REAL NOT NULL,
    lap         INTEGER,
    flag        TEXT,
    scope       TEXT,
    sector      INTEGER,
    text        TEXT,
    PRIMARY KEY (session_key, place)
);

-- Car data for the fastest timed lap of each qualifying session.
CREATE TABLE IF NOT EXISTS telemetry (
    session_key INTEGER NOT NULL,
    number      INTEGER NOT NULL,
    lap         INTEGER NOT NULL,
    time        REAL NOT NULL,  -- seconds from the start of the lap
    speed       REAL NOT NULL CHECK (speed >= 0),
    throttle    REAL,
    brake       REAL,
    gear        INTEGER,
    rpm         REAL,
    PRIMARY KEY (session_key, number, lap, time),
    FOREIGN KEY (session_key, number) REFERENCES drivers ON DELETE CASCADE
);

-- What the automatic checks found. "Hold" keeps a session out of forecasts.
CREATE TABLE IF NOT EXISTS faults (
    session_key INTEGER NOT NULL REFERENCES sessions ON DELETE CASCADE,
    fault       TEXT NOT NULL,
    number      INTEGER,
    lap         INTEGER,
    detail      TEXT NOT NULL,
    hold        INTEGER NOT NULL CHECK (hold IN (0, 1))
);
CREATE INDEX IF NOT EXISTS faults_by_session ON faults (session_key, fault);

-- Pit visits that changed the tyres, with the lap before and after for each car.
CREATE VIEW IF NOT EXISTS stops AS
SELECT s.year, s.circuit, p.session_key, d.code, p.lap, p.lane_seconds,
       ROW_NUMBER() OVER (PARTITION BY p.session_key, p.number ORDER BY p.lap) AS stop
FROM pit_visits p JOIN sessions s USING (session_key) JOIN drivers d USING (session_key, number)
WHERE p.new_tyres = 1 AND s.kind = 'Race';
