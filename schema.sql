-- Soccer Injury Tracker database (SQLite)
--
-- players        one row per player
-- injuries       one row per absence (injury or illness); team, age and position
--                are stored here because they can change from season to season
-- match_ratings  the player's rating in the 3 matches before and after each absence
--                (match_offset -3, -2, -1, 1, 2, 3)
-- team_results   the team's result in the 3 matches before each absence and the
--                up to 3 matches the player missed

DROP TABLE IF EXISTS team_results;
DROP TABLE IF EXISTS match_ratings;
DROP TABLE IF EXISTS injuries;
DROP TABLE IF EXISTS players;

CREATE TABLE players (
    player_id   INTEGER PRIMARY KEY,
    player_name TEXT NOT NULL UNIQUE COLLATE NOCASE
);

CREATE TABLE injuries (
    injury_id         INTEGER PRIMARY KEY,
    player_id         INTEGER NOT NULL REFERENCES players(player_id),
    team              TEXT    NOT NULL,
    season            TEXT    NOT NULL,           -- e.g. '2023/24'
    position          TEXT    NOT NULL,
    position_group    TEXT    NOT NULL,           -- Goalkeeper / Defender / Midfielder / Forward
    age               INTEGER NOT NULL,
    fifa_rating       INTEGER,
    injury_type       TEXT    NOT NULL,           -- cleaned category
    injury_reported   TEXT    NOT NULL,           -- raw label
    severity          TEXT,                       -- Major / Minor (blank for illnesses)
    absence_type      TEXT    NOT NULL CHECK (absence_type IN ('Injury', 'Illness')),
    multiple_injuries INTEGER NOT NULL,           -- 1 = record combines several injuries
    still_out         INTEGER NOT NULL,           -- 1 = still out at season end
    spans_covid       INTEGER NOT NULL,           -- 1 = overlaps the 2020 shutdown
    injury_date       TEXT    NOT NULL,           -- YYYY-MM-DD
    return_date       TEXT    NOT NULL,           -- YYYY-MM-DD
    days_calendar     INTEGER NOT NULL,           -- Length of Injury in Days
    days_excl_covid   INTEGER NOT NULL,           -- shutdown days removed
    days_specific     INTEGER NOT NULL,           -- sourced dates for combined records
    rating_before     REAL,                       -- average of the 3 matches before
    rating_after      REAL,                       -- average of the 3 matches after
    correction_note   TEXT
);

CREATE TABLE match_ratings (
    injury_id    INTEGER NOT NULL REFERENCES injuries(injury_id),
    match_offset INTEGER NOT NULL CHECK (match_offset IN (-3, -2, -1, 1, 2, 3)),
    rating       REAL    NOT NULL,
    PRIMARY KEY (injury_id, match_offset)
);

CREATE TABLE team_results (
    injury_id       INTEGER NOT NULL REFERENCES injuries(injury_id),
    phase           TEXT    NOT NULL CHECK (phase IN ('Before', 'Missed')),
    match_number    INTEGER NOT NULL,
    result          TEXT    NOT NULL CHECK (result IN ('win', 'draw', 'lose')),
    points          INTEGER NOT NULL,
    goal_difference INTEGER,
    PRIMARY KEY (injury_id, phase, match_number)
);

CREATE INDEX idx_injuries_player ON injuries(player_id);
CREATE INDEX idx_injuries_type   ON injuries(injury_type);
CREATE INDEX idx_injuries_season ON injuries(season);
