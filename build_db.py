"""Build the SQLite database from the cleaned CSVs.

The CSVs come from 'All Seasons Data Clean Up.ipynb'.
Run:  python build_db.py
The app also runs this automatically if the database file is missing.
"""

from pathlib import Path
import sqlite3
import unicodedata

import pandas as pd

ROOT = Path(__file__).parent
INJURIES_CSV = ROOT / "data" / "injuries_clean.csv"
RESULTS_CSV = ROOT / "data" / "team_results.csv"
DB_PATH = ROOT / "data" / "injuries.db"
SCHEMA_PATH = ROOT / "schema.sql"

# The same player sometimes appears with different capitalization across
# seasons. Map each variant to one standard spelling.
NAME_FIXES = {
    "Donny Van De Beek": "Donny van de Beek",
}

# CSV column -> match offset relative to the injury
RATING_COLUMNS = {
    "3 Matches Before Injury Player Rating": -3,
    "2 Matches Before Injury Player Rating": -2,
    "1 Match Before Injury Player Rating": -1,
    "1 Match After Injury Player Rating": 1,
    "2 Matches After Injury Player Rating": 2,
    "3 Matches After Injury Player Rating": 3,
}

# CSV column -> injuries table column
INJURY_COLUMNS = {
    "injury_id": "injury_id",
    "player_id": "player_id",
    "Team Name": "team",
    "Season": "season",
    "Position": "position",
    "Position Group": "position_group",
    "Age": "age",
    "FIFA Rating": "fifa_rating",
    "Injury": "injury_type",
    "Injury (as reported)": "injury_reported",
    "Severity": "severity",
    "Absence Type": "absence_type",
    "Multiple Injuries": "multiple_injuries",
    "Still Injured at Season End": "still_out",
    "Spans COVID Shutdown": "spans_covid",
    "Date of Injury": "injury_date",
    "Date of Return": "return_date",
    "Length of Injury in Days": "days_calendar",
    "Days Out (excl. COVID shutdown)": "days_excl_covid",
    "Days Out (specific injury)": "days_specific",
    "Average Rating Before Injury": "rating_before",
    "Average Rating After Injury": "rating_after",
    "Correction Note": "correction_note",
}


def _insert(con, table: str, df: pd.DataFrame) -> None:
    df = df.astype(object).where(df.notna(), None)  # NaN -> SQL NULL
    cols = ", ".join(df.columns)
    marks = ", ".join("?" * len(df.columns))
    con.executemany(f"INSERT INTO {table} ({cols}) VALUES ({marks})", df.itertuples(index=False))


def _name_key(name: str) -> str:
    """Compare names ignoring capitalization, accents and extra spaces."""
    plain = unicodedata.normalize("NFKD", name).encode("ascii", "ignore").decode()
    return " ".join(plain.casefold().split())


def standardize_names(names: pd.Series) -> pd.Series:
    """Apply NAME_FIXES, then stop if two spellings of one player remain."""
    names = names.str.strip().replace(NAME_FIXES)
    spellings = names.groupby(names.map(_name_key)).unique()
    clashes = spellings[spellings.map(len) > 1]
    if not clashes.empty:
        found = "; ".join(" / ".join(v) for v in clashes)
        raise ValueError(f"Same player spelled more than one way: {found}. Add them to NAME_FIXES.")
    return names


def build_database(db_path: Path = DB_PATH) -> None:
    df = pd.read_csv(INJURIES_CSV)
    df["Name"] = standardize_names(df["Name"])
    results = pd.read_csv(RESULTS_CSV)

    con = sqlite3.connect(db_path)
    con.executescript(SCHEMA_PATH.read_text())

    players = pd.DataFrame({"player_name": sorted(df["Name"].unique())})
    players["player_id"] = players.index + 1
    _insert(con, "players", players[["player_id", "player_name"]])

    df = df.merge(players, left_on="Name", right_on="player_name")
    for col in ["Multiple Injuries", "Still Injured at Season End", "Spans COVID Shutdown"]:
        df[col] = df[col].astype(int)
    injuries = df[list(INJURY_COLUMNS)].rename(columns=INJURY_COLUMNS)
    _insert(con, "injuries", injuries)

    ratings = df.melt(id_vars="injury_id", value_vars=list(RATING_COLUMNS),
                      var_name="column", value_name="rating").dropna(subset=["rating"])
    ratings["match_offset"] = ratings["column"].map(RATING_COLUMNS)
    _insert(con, "match_ratings", ratings[["injury_id", "match_offset", "rating"]])

    results.columns = ["injury_id", "phase", "match_number", "result", "points", "goal_difference"]
    _insert(con, "team_results", results)

    con.commit()
    con.close()


if __name__ == "__main__":
    build_database()
    with sqlite3.connect(DB_PATH) as con:
        for table in ("players", "injuries", "match_ratings", "team_results"):
            n = con.execute(f"SELECT COUNT(*) FROM {table}").fetchone()[0]
            print(f"{table:14} {n:>5} rows")
