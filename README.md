# ⚽ Soccer Injury Tracker

**[Open the live app](https://soccer-injury-tracker.streamlit.app/)**

<img width="1475" height="804" alt="Screenshot 2026-12-02 at 3 49 02 PM" src="https://github.com/user-attachments/assets/938e4ab4-14ab-4231-86f3-664fd4093c21" />

An interactive Python app, backed by a SQL database, that shows how long Premier League players are out with each type of injury, whether they come back at the same level, and how much their team misses them.

## Why I built it

When a key player gets hurt, managers, fans, and fantasy players all ask the same thing: *will they be the same player when they come back?* My [earlier injury analysis](https://github.com/leximelvi/Injury-Analysis-Project) looked at one season. This project cleans **all five seasons** in the data (2019/20 to 2023/24, 8 clubs, 644 absences) and turns the analysis into a tool anyone can explore.

## What the data shows

- **Knee injuries are the costliest common injury.** The typical (median) knee injury kept a player out about **48 days**, compared with **28** for hamstring injuries. Major injuries (surgery, tears, fractures) had a median of **91 days**.
- **Knee injuries are also the common injury most likely to leave players worse.** Ratings dropped by about **0.15** on average after returning, and **58%** of players came back with a lower rating.
- **How long a player was out barely predicts a drop in form** (Spearman correlation −0.07 across 494 absences with ratings on both sides).
- **Form before the injury predicts the change far better** (Spearman −0.56). Players averaging 7.0 or higher before getting hurt came back **0.65 lower** on average, while players below 6.5 came back higher. Much of this is regression to the mean, so a post-injury drop isn't always caused by the injury.
- **Testing my 2023/24 findings on five seasons:** the knee result holds (ratings fell from 6.50 to 6.35 on average across 50 knee injuries). The strong link I found for under-27 players with one injury (correlation 0.63) doesn't: across all seasons it's 0.26, in line with the other groups, so it was most likely due to the small 2023/24 sample (14 absences).
- **Newcastle and Man United had the most absences per season** (about 24 each), and Brentford the fewest (about 11), though Brentford's injuries lasted longest on average.
- **Losing the goalkeeper hurts the team most.** Teams averaged **1.35 points per game** in the 3 matches before a goalkeeper's absence and **1.07** in the matches they missed. For defenders, midfielders, and forwards, the difference was 0.05 points or less, since those positions have more backups. The goalkeeper sample is small (20 absences, 41 missed matches).

## What you can do in the app

- Filter by season, team, position, age group (under 27 / 27 and older), injury history (one injury that season or more than one), and injury type
- Include or leave out illnesses, combined-injury records, and absences during the COVID shutdown
- Count days out as calendar days or as time that could be played (COVID shutdown removed)
- See how often each injury happens, overall and by age group
- Compare median and average days out, and ratings before vs. after, across injury types
- Compare teams: absences per season, age of injured players, repeat injuries, and most common injuries
- Check whether a player's rating before an injury predicts their rating after, split by age group and injury history (the core question of my original analysis)
- See the "form curve": average rating in the 3 matches before and after an absence
- See how the team's results changed while the player was out, by position
- Compare factors side by side (position, age, injury history, severity, season, time out, pre-injury form), plus a heatmap of days out by injury type and age
- Look up any player's injury history, with a chart of their rating before and after each absence
- Browse or download the filtered data

## How it's built

```
Raw Kaggle CSV → All Seasons Data Clean Up.ipynb → cleaned CSVs → build_db.py → SQLite → queries.py (SQL) → app.py (Streamlit + Plotly)
```

**Cleaning** ([All Seasons Data Clean Up.ipynb](All%20Seasons%20Data%20Clean%20Up.ipynb)) follows my original one-season notebook and extends it:

- Over 100 raw injury labels mapped to consistent categories in an editable lookup table ([`data/injury_label_map.csv`](data/injury_label_map.csv)), with a severity flag so details like "surgery" aren't lost
- Non-injury absences (fitness, quarantine) and duplicate records removed
- Hand-checked corrections, each with a source link ([`data/corrections.csv`](data/corrections.csv))
- The COVID shutdown (March 13 to June 17, 2020) removed from time out
- For records that combine several injuries, sourced start and end dates for the injury in the label ([`data/specific_injury_dates.csv`](data/specific_injury_dates.csv))
- A check that the 2023/24 rows match my original cleaned data exactly

**The database** has four related tables:

| Table | One row per | Why it's separate |
|---|---|---|
| `players` | player | Names are stored once |
| `injuries` | absence | Team, age, and position are stored per absence because they change between seasons |
| `match_ratings` | player rating in one match | Lets the app compare form match by match around each absence |
| `team_results` | team match before or during an absence | Lets the app measure how the team did without the player |

Every chart comes from a parameterized SQL query in `queries.py`, using CTEs, `JOIN`, `GROUP BY`, `HAVING`, `CASE`, and window functions (`ROW_NUMBER() OVER (PARTITION BY ...)` to calculate medians, which SQLite doesn't have built in).

**How I worked:** I built this with AI assistance (Claude) for the app and database code. The research question, data-cleaning decisions, choice of what to analyze, and checks of the results against my original 2023/24 analysis are my own.

## How to run it

```bash
git clone https://github.com/leximelvi/Soccer-Injury-Tracker-App.git
cd Soccer-Injury-Tracker-App
pip install -r requirements.txt
streamlit run app.py
```

The app builds the database from the cleaned CSVs the first time it runs. To rebuild the data from scratch, run the notebook, then `python build_db.py`.

## Roadmap

Following the full data cycle: acquisition → cleaning → visualization → modeling → deployment.

- [x] Clean five seasons of data, with sourced corrections
- [x] SQL database with related tables
- [x] Interactive app with filters, charts, team impact, and player lookup
- [x] Deploy on Streamlit Community Cloud
- [ ] Add more clubs and leagues
- [ ] Model: predict days out and rating change from injury type, position, age, pre-injury form, and injury history
- [ ] Partner with a local high school or college team to log their injuries in the app
- [ ] Ask questions in plain English ("Which injuries kept midfielders out longest?") with an LLM that writes the SQL

## Tools

Python · pandas · SQL (SQLite) · Streamlit · Plotly · Jupyter

---
**Alexandra Melville** · [GitHub](https://github.com/leximelvi)
