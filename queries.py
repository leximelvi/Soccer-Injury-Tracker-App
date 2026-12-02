"""All SQL the app runs lives here, so it's easy to read and reuse.

Every query starts from the same filtered set of absences (the `filtered` CTE),
built from the sidebar filters as a parameterized WHERE clause.
"""

import sqlite3

import pandas as pd

# Same age split as the original 2023/24 analysis
AGE_GROUP_SQL = "CASE WHEN i.age < 27 THEN 'Under 27' ELSE '27 and Older' END"
AGE_GROUPS = ["Under 27", "27 and Older"]

# Injury history, as in the original analysis: did the player have one absence
# that season, or more than one? (f.season_absences comes from the filtered CTE)
HISTORY_SQL = ("CASE WHEN f.season_absences = 1 THEN 'One Injury That Season' "
               "ELSE 'More than One That Season' END")
HISTORIES = ["One Injury That Season", "More than One That Season"]

# How days out are counted (chosen in the sidebar). Whitelisted, never user text.
DAYS_COLUMNS = {
    "match_time": "i.days_specific",   # COVID shutdown removed, sourced dates for combined records
    "calendar": "i.days_calendar",     # Length of Injury in Days, as in the original analysis
}

# Ways to group absences. label SQL, and SQL that sorts the groups in a sensible order.
FACTORS = {
    "Injury Type": ("i.injury_type", "COUNT(*) DESC"),
    "Position": ("i.position_group",
                 "CASE i.position_group WHEN 'Goalkeeper' THEN 1 WHEN 'Defender' THEN 2 "
                 "WHEN 'Midfielder' THEN 3 ELSE 4 END"),
    "Age Group": (AGE_GROUP_SQL, "MIN(i.age)"),
    "Injury History": (HISTORY_SQL, "MIN(f.season_absences)"),
    "Severity": ("COALESCE(NULLIF(i.severity, ''), 'Illness')", "COUNT(*) DESC"),
    "Season": ("i.season", "i.season"),
    "Time Out": ("CASE WHEN f.days < 14 THEN 'Under 2 Weeks' WHEN f.days < 30 THEN '2-4 Weeks' "
                 "WHEN f.days < 60 THEN '1-2 Months' ELSE '2+ Months' END", "MIN(f.days)"),
    "Form Before Injury": ("CASE WHEN i.rating_before IS NULL THEN 'No Rating' "
                           "WHEN i.rating_before < 6.5 THEN 'Below 6.5' "
                           "WHEN i.rating_before < 7 THEN '6.5-6.9' ELSE '7.0 and Above' END",
                           "MIN(COALESCE(i.rating_before, 99))"),
}


def _filtered(filters: dict) -> tuple[str, list]:
    """A CTE named `filtered` with one row per absence that passes the filters,
    plus `days` counted the way the sidebar says."""
    clauses, params = [], []
    for column, values in (
        ("i.season", filters.get("seasons")),
        ("i.team", filters.get("teams")),
        ("i.position_group", filters.get("position_groups")),
        ("i.injury_type", filters.get("injury_types")),
        (AGE_GROUP_SQL, filters.get("age_groups")),
    ):
        if values:
            clauses.append(f"{column} IN ({', '.join('?' * len(values))})")
            params.extend(values)
    if filters.get("histories"):
        clauses.append(f"{HISTORY_SQL.replace('f.', 'h.')} IN ({', '.join('?' * len(filters['histories']))})")
        params.extend(filters["histories"])
    if not filters.get("include_illness", True):
        clauses.append("i.absence_type = 'Injury'")
    if filters.get("exclude_multiple"):
        clauses.append("i.multiple_injuries = 0")
    if filters.get("exclude_covid"):
        clauses.append("i.spans_covid = 0")
    where = ("WHERE " + " AND ".join(clauses)) if clauses else ""
    days = DAYS_COLUMNS[filters.get("days", "match_time")]
    # Counted over the whole table, so filters don't change a player's history
    cte = f"""
        history AS (
            SELECT injury_id,
                   COUNT(*)     OVER (PARTITION BY player_id, season)                     AS season_absences,
                   ROW_NUMBER() OVER (PARTITION BY player_id, season ORDER BY injury_date) AS absence_number
            FROM injuries
        ),
        filtered AS (
            SELECT i.injury_id, {days} AS days, h.season_absences, h.absence_number
            FROM injuries i
            JOIN history h ON h.injury_id = i.injury_id
            {where}
        )"""
    return cte, params


def options(con: sqlite3.Connection) -> dict:
    """Values for the sidebar filters."""
    q = lambda sql: [r[0] for r in con.execute(sql)]
    return {
        "seasons": q("SELECT DISTINCT season FROM injuries ORDER BY season"),
        "teams": q("SELECT DISTINCT team FROM injuries ORDER BY team"),
        "position_groups": ["Goalkeeper", "Defender", "Midfielder", "Forward"],
        "injury_types": q("SELECT injury_type FROM injuries GROUP BY injury_type ORDER BY COUNT(*) DESC"),
        "age_groups": AGE_GROUPS,
        "histories": HISTORIES,
        "players": q("SELECT player_name FROM players ORDER BY player_name"),
    }


def summary(con, filters) -> pd.Series:
    cte, params = _filtered(filters)
    sql = f"""
        WITH {cte},
        ranked AS (
            SELECT days,
                   ROW_NUMBER() OVER (ORDER BY days) AS rn,
                   COUNT(*)     OVER ()              AS n
            FROM filtered
        )
        SELECT COUNT(*)                                         AS absences,
               COUNT(DISTINCT i.player_id)                      AS players,
               ROUND(AVG(f.days), 1)                            AS avg_days,
               (SELECT AVG(days) FROM ranked
                WHERE rn IN ((n + 1) / 2, (n + 2) / 2))         AS median_days,
               ROUND(AVG(i.rating_after - i.rating_before), 2)  AS avg_rating_change,
               COUNT(i.rating_after - i.rating_before)          AS rated
        FROM filtered f
        JOIN injuries i ON i.injury_id = f.injury_id
    """
    return pd.read_sql(sql, con, params=params).iloc[0]


def by_factor(con, filters, factor: str, min_absences: int = 1) -> pd.DataFrame:
    """Days out and rating change for each group of one factor (see FACTORS)."""
    label, order = FACTORS[factor]
    cte, params = _filtered(filters)
    sql = f"""
        WITH {cte},
        grouped AS (
            SELECT {label} AS grp, f.days
            FROM filtered f JOIN injuries i ON i.injury_id = f.injury_id
        ),
        ranked AS (    -- SQLite has no MEDIAN(), so number the rows in each group
            SELECT grp, days,
                   ROW_NUMBER() OVER (PARTITION BY grp ORDER BY days) AS rn,
                   COUNT(*)     OVER (PARTITION BY grp)               AS n
            FROM grouped
        ),
        medians AS (
            SELECT grp, AVG(days) AS median_days
            FROM ranked
            WHERE rn IN ((n + 1) / 2, (n + 2) / 2)
            GROUP BY grp
        )
        SELECT {label}                                            AS grp,
               COUNT(*)                                           AS absences,
               ROUND(AVG(f.days), 1)                              AS avg_days,
               m.median_days,
               COUNT(i.rating_after - i.rating_before)            AS rated,
               ROUND(AVG(CASE WHEN i.rating_after IS NOT NULL THEN i.rating_before END), 2) AS avg_before,
               ROUND(AVG(CASE WHEN i.rating_before IS NOT NULL THEN i.rating_after END), 2) AS avg_after,
               ROUND(AVG(i.rating_after - i.rating_before), 2)    AS avg_rating_change,
               ROUND(100.0 * SUM(i.rating_after < i.rating_before)
                     / NULLIF(COUNT(i.rating_after - i.rating_before), 0)) AS pct_worse
        FROM filtered f
        JOIN injuries i ON i.injury_id = f.injury_id
        JOIN medians  m ON m.grp = {label}
        GROUP BY {label}
        HAVING COUNT(*) >= ?
        ORDER BY {order}
    """
    return pd.read_sql(sql, con, params=params + [min_absences]).rename(columns={"grp": factor})


def type_by_age(con, filters, min_absences: int = 3) -> pd.DataFrame:
    """Average days out for each injury type and age group (for the heatmap)."""
    cte, params = _filtered(filters)
    sql = f"""
        WITH {cte}
        SELECT i.injury_type, {AGE_GROUP_SQL} AS age_group,
               COUNT(*) AS absences, ROUND(AVG(f.days)) AS avg_days
        FROM filtered f JOIN injuries i ON i.injury_id = f.injury_id
        WHERE i.injury_type IN (
            SELECT i2.injury_type FROM filtered f2 JOIN injuries i2 ON i2.injury_id = f2.injury_id
            GROUP BY i2.injury_type HAVING COUNT(*) >= ?)
        GROUP BY i.injury_type, age_group
    """
    return pd.read_sql(sql, con, params=params + [min_absences])


def form_curve(con, filters, injury_types: list[str]) -> pd.DataFrame:
    """Average rating in each of the 3 matches before and after the absence."""
    cte, params = _filtered({**filters, "injury_types": injury_types})
    sql = f"""
        WITH {cte}
        SELECT i.injury_type, m.match_offset,
               ROUND(AVG(m.rating), 2) AS avg_rating,
               COUNT(*)                AS ratings
        FROM filtered f
        JOIN injuries      i ON i.injury_id = f.injury_id
        JOIN match_ratings m ON m.injury_id = f.injury_id
        GROUP BY i.injury_type, m.match_offset
        ORDER BY i.injury_type, m.match_offset
    """
    return pd.read_sql(sql, con, params=params)


def rated_absences(con, filters) -> pd.DataFrame:
    """One row per absence with ratings on both sides."""
    cte, params = _filtered(filters)
    sql = f"""
        WITH {cte}
        SELECT p.player_name, i.team, i.season, i.injury_type, f.days,
               {AGE_GROUP_SQL} AS age_group, {HISTORY_SQL} AS history,
               i.rating_before, i.rating_after,
               ROUND(i.rating_after - i.rating_before, 2) AS rating_change
        FROM filtered f
        JOIN injuries i ON i.injury_id = f.injury_id
        JOIN players  p ON p.player_id = i.player_id
        WHERE i.rating_before IS NOT NULL AND i.rating_after IS NOT NULL
    """
    return pd.read_sql(sql, con, params=params)


def team_seasons(con, filters) -> pd.DataFrame:
    """Absences per team per season. A team with no row for a season isn't in the
    data that season (relegated, promoted, or not collected)."""
    cte, params = _filtered(filters)
    sql = f"""
        WITH {cte}
        SELECT i.team, i.season, COUNT(*) AS absences, COUNT(DISTINCT i.player_id) AS players
        FROM filtered f JOIN injuries i ON i.injury_id = f.injury_id
        GROUP BY i.team, i.season
        ORDER BY i.team, i.season
    """
    return pd.read_sql(sql, con, params=params)


def team_profile(con, filters) -> pd.DataFrame:
    """One row per team: absences per season, average age, players with repeat injuries."""
    cte, params = _filtered(filters)
    sql = f"""
        WITH {cte},
        team_rows AS (
            SELECT i.team, i.season, i.player_id, i.age, f.days, f.season_absences
            FROM filtered f JOIN injuries i ON i.injury_id = f.injury_id
        )
        SELECT team,
               COUNT(DISTINCT season)                                       AS seasons,
               COUNT(*)                                                     AS absences,
               ROUND(1.0 * COUNT(*) / COUNT(DISTINCT season), 1)            AS absences_per_season,
               ROUND(AVG(age), 1)                                           AS avg_age,
               ROUND(AVG(days), 1)                                          AS avg_days,
               COUNT(DISTINCT CASE WHEN season_absences = 1
                                   THEN player_id || '-' || season END)     AS one_injury_player_seasons,
               COUNT(DISTINCT CASE WHEN season_absences > 1
                                   THEN player_id || '-' || season END)     AS repeat_player_seasons
        FROM team_rows
        GROUP BY team
        ORDER BY absences_per_season DESC
    """
    return pd.read_sql(sql, con, params=params)


def team_by_type(con, filters) -> pd.DataFrame:
    cte, params = _filtered(filters)
    sql = f"""
        WITH {cte}
        SELECT i.team, i.injury_type, COUNT(*) AS absences
        FROM filtered f JOIN injuries i ON i.injury_id = f.injury_id
        GROUP BY i.team, i.injury_type
    """
    return pd.read_sql(sql, con, params=params)


def team_impact(con, filters) -> pd.DataFrame:
    """Team points per game in the 3 matches before each absence vs. the matches missed,
    by the injured player's position group."""
    cte, params = _filtered(filters)
    sql = f"""
        WITH {cte}
        SELECT i.position_group,
               COUNT(DISTINCT f.injury_id)                                   AS absences,
               SUM(t.phase = 'Before')                                       AS matches_before,
               SUM(t.phase = 'Missed')                                       AS matches_missed,
               ROUND(AVG(CASE WHEN t.phase = 'Before' THEN t.points END), 2) AS ppg_before,
               ROUND(AVG(CASE WHEN t.phase = 'Missed' THEN t.points END), 2) AS ppg_missed,
               ROUND(AVG(CASE WHEN t.phase = 'Before' THEN t.goal_difference END), 2) AS gd_before,
               ROUND(AVG(CASE WHEN t.phase = 'Missed' THEN t.goal_difference END), 2) AS gd_missed,
               ROUND(100.0 * AVG(CASE WHEN t.phase = 'Before' THEN t.result = 'win' END)) AS win_pct_before,
               ROUND(100.0 * AVG(CASE WHEN t.phase = 'Missed' THEN t.result = 'win' END)) AS win_pct_missed
        FROM filtered f
        JOIN injuries     i ON i.injury_id = f.injury_id
        JOIN team_results t ON t.injury_id = f.injury_id
        GROUP BY i.position_group
        ORDER BY CASE i.position_group WHEN 'Goalkeeper' THEN 1 WHEN 'Defender' THEN 2
                                       WHEN 'Midfielder' THEN 3 ELSE 4 END
    """
    df = pd.read_sql(sql, con, params=params)
    df["ppg_change"] = (df["ppg_missed"] - df["ppg_before"]).round(2)
    return df


def injury_list(con, filters) -> pd.DataFrame:
    cte, params = _filtered(filters)
    sql = f"""
        WITH {cte}
        SELECT p.player_name AS Player, i.team AS Team, i.season AS Season,
               i.position AS Position, i.age AS Age, i.injury_type AS Injury,
               i.injury_reported AS "As Reported", i.severity AS Severity,
               i.injury_date AS Injured, i.return_date AS Returned,
               f.days AS "Days Out",
               ROUND(i.rating_before, 2) AS "Rating Before",
               ROUND(i.rating_after, 2)  AS "Rating After",
               CASE WHEN i.multiple_injuries THEN 'Combined injuries' END AS Flag
        FROM filtered f
        JOIN injuries i ON i.injury_id = f.injury_id
        JOIN players  p ON p.player_id = i.player_id
        ORDER BY i.season, p.player_name, i.injury_date
    """
    return pd.read_sql(sql, con, params=params)


def player_history(con, player_name: str) -> pd.DataFrame:
    sql = """
        SELECT ROW_NUMBER() OVER (ORDER BY i.injury_date) AS "Absence #",
               i.season AS Season, i.team AS Team, i.injury_type AS Injury,
               i.injury_reported AS "As Reported",
               i.injury_date AS Injured, i.return_date AS Returned,
               i.days_calendar AS "Days Out", i.days_specific AS "Days Out (Adjusted)",
               ROUND(i.rating_before, 2) AS "Rating Before",
               ROUND(i.rating_after, 2)  AS "Rating After",
               i.correction_note AS Note
        FROM injuries i
        JOIN players p ON p.player_id = i.player_id
        WHERE p.player_name = ?
        ORDER BY i.injury_date
    """
    return pd.read_sql(sql, con, params=[player_name])
