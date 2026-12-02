"""Soccer Injury Tracker: a Streamlit app backed by a SQLite database.

Run locally:  streamlit run app.py
"""

import sqlite3

import pandas as pd
import plotly.express as px
import streamlit as st

import queries as q
from build_db import DB_PATH, build_database

BLUE = "#1f5fa8"
LIGHT_BLUE = "#8db8e8"
GREEN = "#0f6b4f"
RED = "#c0392b"
GREY = "#9aa0a6"

st.set_page_config(page_title="Soccer Injury Tracker", page_icon="⚽", layout="wide")


@st.cache_resource
def get_connection() -> sqlite3.Connection:
    if not DB_PATH.exists():
        build_database()
    return sqlite3.connect(DB_PATH, check_same_thread=False)


def signed(v) -> str:
    return "n/a" if v is None or v != v else f"{v:+.2f}"


def change_colors(values) -> list[str]:
    return [GREEN if v >= 0 else RED for v in values.fillna(0)]


con = get_connection()
opts = q.options(con)

# ---------------------------------------------------------------- sidebar
st.sidebar.header("Filters")
st.sidebar.caption("Leave a filter empty to include everything.")
st.sidebar.write("**Season**")
seasons = [season for season in opts["seasons"] if st.sidebar.checkbox(season, value=True)]
if not seasons:
    st.warning("Tick at least one season in the sidebar.")
    st.stop()
filters = {
    "seasons": seasons,
    "teams": st.sidebar.multiselect("Team", opts["teams"]),
    "position_groups": st.sidebar.multiselect("Position", opts["position_groups"]),
    "age_groups": st.sidebar.multiselect("Age Group", opts["age_groups"]),
    "histories": st.sidebar.multiselect(
        "Injury History", opts["histories"],
        help="Whether the player had one absence that season or more than one."),
    "injury_types": st.sidebar.multiselect("Injury Type", opts["injury_types"]),
}
st.sidebar.subheader("Which Absences")
filters["include_illness"] = st.sidebar.checkbox("Include Illnesses (Incl. COVID)", value=True)
filters["exclude_multiple"] = st.sidebar.checkbox(
    "Leave Out Records That Combine Several Injuries", value=False,
    help="5 records in the raw data cover back-to-back injuries. Their days out already use "
         "sourced dates for the injury in the label, but their ratings span all of them.")
filters["exclude_covid"] = st.sidebar.checkbox(
    "Leave Out Absences During the COVID Shutdown", value=False,
    help="The Premier League stopped from March 13 to June 17, 2020. 30 absences overlap it.")
days_choice = st.sidebar.radio(
    "Count Days Out As",
    ["Time That Could Be Played", "Calendar Days"],
    help="'Time That Could Be Played' removes the COVID shutdown and uses sourced dates for "
         "combined-injury records. 'Calendar Days' is Length of Injury in Days from the original data.")
filters["days"] = "match_time" if days_choice == "Time That Could Be Played" else "calendar"

st.sidebar.divider()
st.sidebar.caption(
    "**Rating change** = a player's average match rating in the 3 games after returning, "
    "minus the 3 games before. Negative means they came back playing worse."
)

# ---------------------------------------------------------------- header
st.title("⚽ Soccer Injury Tracker")
st.write(
    "How long are Premier League players out with each injury, do they come back at the "
    "same level, and how much does the team miss them? Data: 8 clubs, 2019/20 to 2023/24. "
    "Start with **Key Findings**, then use the filters on the left to explore."
)

s = q.summary(con, filters)
if s["absences"] == 0:
    st.warning("No absences match these filters. Try removing one.")
    st.stop()

c1, c2, c3, c4, c5 = st.columns(5)
c1.metric("Absences", int(s["absences"]))
c2.metric("Players", int(s["players"]))
c3.metric("Median Days Out", f"{s['median_days']:.0f}")
c4.metric("Average Days Out", f"{s['avg_days']:.0f}",
          help="A few very long injuries pull the average up, so the median is the typical case.")
c5.metric("Avg. Rating Change", signed(s["avg_rating_change"]),
          help=f"Based on the {int(s['rated'])} absences with ratings both before and after.")

tabs = st.tabs(["⭐ Key Findings", "Injury Types", "Teams", "Age & Injury History", "Injury Length",
                "Form Before & After", "Compare Factors", "Player Lookup", "All Absences"])
(tab_key, tab_types, tab_teams, tab_age, tab_length, tab_form, tab_factors,
 tab_player, tab_data) = tabs
small = filters["injury_types"] or s["absences"] < 30

# ---------------------------------------------------------------- key findings
with tab_key:
    st.caption("Across all 5 seasons and 8 clubs. The sidebar filters don't change this tab; "
               "use the other tabs to dig in.")
    everything = {"seasons": opts["seasons"]}
    types_all = q.by_factor(con, everything, "Injury Type").set_index("Injury Type")
    rated_all = q.rated_absences(con, everything)
    form_all = q.by_factor(con, everything, "Form Before Injury").set_index("Form Before Injury")
    team_all = q.team_impact(con, everything).set_index("position_group")
    knee, hamstring = types_all.loc["Knee Injury"], types_all.loc["Hamstring Injury"]
    rho_days = rated_all["days"].corr(rated_all["rating_change"], method="spearman")
    rho_form = rated_all["rating_before"].corr(rated_all["rating_change"], method="spearman")
    young_one = rated_all[(rated_all["age_group"] == "Under 27")
                          & (rated_all["history"] == "One Injury That Season")]
    young_one_r = young_one["rating_before"].corr(young_one["rating_after"])
    gk = team_all.loc["Goalkeeper"]
    others = team_all.drop("Goalkeeper")["ppg_change"].abs().max()

    c1, c2 = st.columns(2)
    with c1, st.container(border=True):
        st.markdown("#### 1. Knee Injuries Are the Most Costly")
        st.metric("Rating After a Knee Injury", f"{knee['avg_after']:.2f}",
                  f"{knee['avg_after'] - knee['avg_before']:+.2f} vs. before", delta_color="normal")
        st.write(f"Players were out a median of **{knee['median_days']:.0f} days** with a knee injury, "
                 f"vs. {hamstring['median_days']:.0f} for a hamstring injury, and "
                 f"**{knee['pct_worse']:.0f}%** came back with a lower rating. *Injury Types tab*")
    with c2, st.container(border=True):
        st.markdown("#### 2. Form Before the Injury Matters More than Time Out")
        st.metric("Rating Change for Players Rated 7.0+ Before",
                  f"{form_all.loc['7.0 and Above', 'avg_rating_change']:+.2f}")
        st.write(f"How long a player was out barely relates to the change in rating "
                 f"(correlation {rho_days:+.2f}). Their form before the injury relates far more "
                 f"({rho_form:+.2f}): players in top form usually come back lower, and players in poor "
                 f"form higher, partly just regression to the mean. *Form Before & After tab*")
    c3, c4 = st.columns(2)
    with c3, st.container(border=True):
        st.markdown("#### 3. Teams Miss Their Goalkeeper Most")
        st.metric("Team Points per Game Without the Goalkeeper", f"{gk['ppg_missed']:.2f}",
                  f"{gk['ppg_change']:+.2f} vs. before", delta_color="normal")
        st.write(f"For defenders, midfielders, and forwards, points per game changed by "
                 f"{others:.2f} or less, since those positions have more backups. Based on "
                 f"{int(gk['matches_missed'])} matches without the goalkeeper. *Teams tab*")
    with c4, st.container(border=True):
        st.markdown("#### 4. One Finding from 2023/24 Didn't Hold Up")
        st.metric("Under 27, One Injury: Before vs. After Correlation", f"{young_one_r:.2f}",
                  f"{young_one_r - 0.63:+.2f} vs. 0.63 in 2023/24", delta_color="off")
        st.write("In the 2023/24 season, young players with one injury returned at the level they "
                 "left. Across five seasons, that pattern mostly disappears: it most likely came from a "
                 "small sample (14 absences). The knee finding, however, held. *Age & Injury History tab*")

    left, right = st.columns(2)
    with left:
        top = types_all[types_all["rated"] >= 20].reset_index()
        long = top.melt(id_vars=["Injury Type"], value_vars=["avg_before", "avg_after"],
                        var_name="when", value_name="rating")
        long["when"] = long["when"].map({"avg_before": "Before Injury", "avg_after": "After Injury"})
        fig = px.bar(long, x="Injury Type", y="rating", color="when", barmode="group",
                     color_discrete_map={"Before Injury": BLUE, "After Injury": GREEN},
                     labels={"rating": "Average Rating", "Injury Type": "", "when": ""},
                     title="Ratings Before and After, Most Common Injuries")
        fig.update_yaxes(range=[6.0, 6.6])
        fig.update_layout(legend=dict(orientation="h", y=1.12), height=380)
        st.plotly_chart(fig, use_container_width=True)
    with right:
        t = team_all.reset_index()
        long = t.melt(id_vars="position_group", value_vars=["ppg_before", "ppg_missed"],
                      var_name="phase", value_name="ppg")
        long["phase"] = long["phase"].map({"ppg_before": "3 Matches Before", "ppg_missed": "Matches Missed"})
        fig = px.bar(long, x="position_group", y="ppg", color="phase", barmode="group",
                     color_discrete_map={"3 Matches Before": BLUE, "Matches Missed": GREEN},
                     labels={"position_group": "Injured Player's Position", "ppg": "Team Points per Game",
                             "phase": ""},
                     title="Team Points per Game, Before vs. Without the Player")
        fig.update_yaxes(range=[0.8, 1.6])
        fig.update_layout(legend=dict(orientation="h", y=1.12), height=380)
        st.plotly_chart(fig, use_container_width=True)

# ---------------------------------------------------------------- injury types
with tab_types:
    all_types = q.by_factor(con, filters, "Injury Type")
    by_age = q.type_by_age(con, filters, min_absences=1)
    left, right = st.columns(2)
    with left:
        fig = px.treemap(all_types, path=["Injury Type"], values="absences",
                         color="absences", color_continuous_scale="Blues",
                         title="How Often Each Injury Happens")
        fig.update_traces(texttemplate="%{label}<br>%{value}")
        fig.update_layout(coloraxis_showscale=False, margin=dict(t=50, l=0, r=0, b=0))
        st.plotly_chart(fig, use_container_width=True)
    with right:
        top = all_types.head(10)["Injury Type"].tolist()
        age_counts = by_age[by_age["injury_type"].isin(top)]
        fig = px.bar(age_counts, x="absences", y="injury_type", color="age_group", barmode="group",
                     orientation="h", category_orders={"injury_type": top, "age_group": q.AGE_GROUPS},
                     color_discrete_map={"Under 27": BLUE, "27 and Older": GREEN},
                     labels={"absences": "Absences", "injury_type": "", "age_group": ""},
                     title="Most Common Injuries by Age Group")
        fig.update_layout(legend=dict(orientation="h", y=1.08))
        st.plotly_chart(fig, use_container_width=True)

    types = q.by_factor(con, filters, "Injury Type", min_absences=1 if small else 5)
    if types.empty:
        st.info("Not enough absences of any one type for these filters.")
    else:
        left, right = st.columns(2)
        with left:
            long = types.melt(id_vars=["Injury Type", "absences"], value_vars=["median_days", "avg_days"],
                              var_name="measure", value_name="days")
            long["measure"] = long["measure"].map({"median_days": "Median", "avg_days": "Average"})
            fig = px.bar(
                long, x="days", y="Injury Type", color="measure", barmode="group", orientation="h",
                hover_data=["absences"],
                color_discrete_map={"Median": BLUE, "Average": LIGHT_BLUE},
                category_orders={"Injury Type": types.sort_values("median_days", ascending=False)["Injury Type"].tolist()},
                labels={"days": "Days Out", "Injury Type": "", "measure": ""},
                title="How Long Players Are Out",
            )
            fig.update_layout(legend=dict(orientation="h", y=1.08), height=120 + 28 * len(types))
            st.plotly_chart(fig, use_container_width=True)
        with right:
            t = types.dropna(subset=["avg_rating_change"]).sort_values("avg_rating_change")
            fig = px.bar(
                t, x="avg_rating_change", y="Injury Type", orientation="h",
                hover_data=["rated", "pct_worse"],
                labels={"avg_rating_change": "Average Rating Change", "Injury Type": "",
                        "rated": "Absences with Ratings", "pct_worse": "% Came Back Worse"},
                title="Do Players Come Back Better or Worse?",
            )
            fig.update_traces(marker_color=change_colors(t["avg_rating_change"]))
            fig.update_layout(height=120 + 28 * len(types))
            st.plotly_chart(fig, use_container_width=True)

        st.subheader("Player Ratings Before and After, by Injury Type")
        rated_types = types[types["rated"] >= (1 if small else 5)]
        long = rated_types.melt(id_vars=["Injury Type", "rated"], value_vars=["avg_before", "avg_after"],
                                var_name="when", value_name="rating")
        long["when"] = long["when"].map({"avg_before": "Before Injury", "avg_after": "After Injury"})
        fig = px.bar(long, x="Injury Type", y="rating", color="when", barmode="group", text="rating",
                     hover_data=["rated"],
                     color_discrete_map={"Before Injury": BLUE, "After Injury": GREEN},
                     labels={"rating": "Average Rating (3 Matches)", "Injury Type": "", "when": "",
                             "rated": "Absences with Ratings"})
        fig.update_traces(texttemplate="%{text:.2f}")
        fig.update_yaxes(range=[5.5, 7.2])
        fig.update_layout(legend=dict(orientation="h", y=1.1))
        st.plotly_chart(fig, use_container_width=True)
        if s["rated"]:
            worse = q.rated_absences(con, filters)
            n_worse = int((worse["rating_change"] < 0).sum())
            st.write(f"Overall, players came back with the same or a better rating in **{len(worse) - n_worse}** "
                     f"of {len(worse)} returns, and worse in **{n_worse}**.")
        st.caption("Small selection: averages from 1 or 2 absences can be misleading." if small else
                   "Injury types with fewer than 5 absences are hidden to avoid misleading averages. "
                   "Pick a type in the sidebar to see it anyway.")

# ---------------------------------------------------------------- age & injury history
with tab_age:
    st.write("Does a player's rating before an injury predict their rating after? My original "
             "2023/24 analysis split players by age (under 27 vs. 27 and older) and by whether they "
             "had one injury that season or more than one.")
    rated = q.rated_absences(con, filters)
    if len(rated) < 3:
        st.info("Not enough absences with ratings for these filters.")
    else:
        groups = (rated.groupby(["age_group", "history"])
                       .apply(lambda g: pd.Series({
                           "Absences": len(g),
                           "Avg. Before": round(g["rating_before"].mean(), 2),
                           "Avg. After": round(g["rating_after"].mean(), 2),
                           "Avg. Change": round(g["rating_change"].mean(), 2),
                           "Correlation (Before vs. After)":
                               round(g["rating_before"].corr(g["rating_after"]), 2) if len(g) >= 3 else None,
                       }), include_groups=False)
                       .reset_index()
                       .rename(columns={"age_group": "Age Group", "history": "Injury History"}))
        fig = px.scatter(rated, x="rating_before", y="rating_after", color="injury_type",
                         facet_col="history", facet_row="age_group",
                         category_orders={"history": q.HISTORIES, "age_group": q.AGE_GROUPS},
                         hover_data=["player_name", "season"], height=650,
                         labels={"rating_before": "Avg. Rating Before", "rating_after": "Avg. Rating After",
                                 "injury_type": "Injury", "history": "", "age_group": "",
                                 "player_name": "Player", "season": "Season"})
        fig.for_each_annotation(lambda a: a.update(text=a.text.split("=")[-1]))
        lo, hi = rated[["rating_before", "rating_after"]].min().min(), rated[["rating_before", "rating_after"]].max().max()
        fig.add_shape(type="line", x0=lo, y0=lo, x1=hi, y1=hi, line=dict(dash="dash", color=GREY),
                      row="all", col="all")
        st.plotly_chart(fig, use_container_width=True)
        st.caption("Each dot is one absence. On the dashed line, the player's rating didn't change. "
                   "A correlation near 1 means the rating before the injury predicts the rating after well.")
        st.dataframe(groups, hide_index=True, use_container_width=True)
        st.info("In the 2023/24 season alone, under-27 players with one injury had a correlation of 0.63, "
                "far higher than any other group. Across all five seasons it drops to about 0.26, so that "
                "pattern was most likely due to the small sample (14 absences). Untick every season except "
                "2023/24 in the sidebar to see the original result.")

    st.subheader("Days Out by Injury Type and Age")
    grid = q.type_by_age(con, filters, min_absences=1 if small else 5)
    if not grid.empty:
        pivot = grid.pivot(index="injury_type", columns="age_group", values="avg_days")
        pivot = pivot.reindex(columns=[a for a in q.AGE_GROUPS if a in pivot.columns])
        counts = grid.pivot(index="injury_type", columns="age_group", values="absences").reindex_like(pivot)
        pivot = pivot.loc[pivot.mean(axis=1).sort_values(ascending=False).index]
        counts = counts.loc[pivot.index]
        fig = px.imshow(pivot, text_auto=".0f", aspect="auto", color_continuous_scale="Blues",
                        labels={"x": "Age Group", "y": "", "color": "Avg. Days Out"})
        fig.update_traces(customdata=counts.values,
                          hovertemplate="%{y}, %{x}<br>Avg. days out: %{z:.0f}<br>Absences: %{customdata}")
        fig.update_layout(height=140 + 30 * len(pivot))
        st.plotly_chart(fig, use_container_width=True)
        st.caption("Average days out. Blank squares have no absences. Hover to see how many absences "
                   "each square is based on: averages from 1 or 2 are not reliable.")

# ---------------------------------------------------------------- injury length
with tab_length:
    st.write("Does a longer time out mean a bigger drop in form when a player returns?")
    lengths = q.by_factor(con, filters, "Time Out")
    points = q.rated_absences(con, filters)

    left, right = st.columns(2)
    with left:
        fig = px.bar(
            lengths, x="Time Out", y="avg_rating_change", text="avg_rating_change",
            hover_data=["absences", "rated", "pct_worse"],
            labels={"avg_rating_change": "Average Rating Change", "rated": "Absences with Ratings",
                    "pct_worse": "% Came Back Worse"},
            title="Rating Change by Time Out",
        )
        fig.update_traces(texttemplate="%{text:+.2f}", marker_color=change_colors(lengths["avg_rating_change"]))
        st.plotly_chart(fig, use_container_width=True)
    with right:
        if len(points) >= 2:
            fig = px.scatter(
                points, x="days", y="rating_change", color="injury_type",
                hover_data=["player_name", "season"], log_x=True,
                labels={"days": "Days Out (Log Scale)", "rating_change": "Rating Change",
                        "injury_type": "Injury", "player_name": "Player", "season": "Season"},
                title="Every Absence: Days Out vs. Rating Change",
            )
            fig.add_hline(y=0, line_dash="dash", line_color=GREY)
            st.plotly_chart(fig, use_container_width=True)

    if len(points) >= 10:
        r = points["days"].rank().corr(points["rating_change"].rank())  # Spearman
        strength = ("almost no" if abs(r) < 0.1 else "a weak" if abs(r) < 0.3
                    else "a moderate" if abs(r) < 0.5 else "a strong")
        st.info(f"Across these {len(points)} absences there is **{strength} relationship** between "
                f"days out and rating change (Spearman correlation {r:+.2f}).")
    st.caption("Longer absences are more likely to have no ratings after the return, often because the "
               "season ended first. Those absences can't be included in the rating averages.")

# ---------------------------------------------------------------- form before & after
with tab_form:
    st.write("Average match rating in the 3 games before and after each absence.")
    default = [t for t in ["Knee Injury", "Hamstring Injury", "Ankle Injury"] if t in opts["injury_types"]]
    chosen = st.multiselect("Compare Injury Types", opts["injury_types"], default=default)
    if chosen:
        curve = q.form_curve(con, filters, chosen)
        if curve.empty:
            st.info("No ratings for these injury types with the current filters.")
        else:
            order = ["3 Before", "2 Before", "1 Before", "1 After", "2 After", "3 After"]
            curve["match"] = curve["match_offset"].map(dict(zip([-3, -2, -1, 1, 2, 3], order)))
            fig = px.line(
                curve, x="match", y="avg_rating", color="injury_type", markers=True,
                hover_data=["ratings"], category_orders={"match": order},
                labels={"match": "Match", "avg_rating": "Average Rating", "injury_type": "Injury"},
            )
            fig.add_vline(x=2.5, line_dash="dash", line_color=GREY,
                          annotation_text="Absence", annotation_position="top")
            st.plotly_chart(fig, use_container_width=True)

    st.subheader("Form Before the Injury Predicts the Change")
    form = q.by_factor(con, filters, "Form Before Injury")
    form = form[form["Form Before Injury"] != "No Rating"]
    if not form.empty:
        left, right = st.columns([3, 2])
        with left:
            fig = px.bar(
                form, x="Form Before Injury", y="avg_rating_change", text="avg_rating_change",
                hover_data=["rated", "pct_worse"],
                labels={"Form Before Injury": "Average Rating in the 3 Matches Before",
                        "avg_rating_change": "Average Rating Change", "rated": "Absences with Ratings",
                        "pct_worse": "% Came Back Worse"},
            )
            fig.update_traces(texttemplate="%{text:+.2f}", marker_color=change_colors(form["avg_rating_change"]))
            st.plotly_chart(fig, use_container_width=True)
        with right:
            st.write(
                "Players who were in great form before getting hurt usually come back lower, and players "
                "in poor form usually come back higher. Part of this is **regression to the mean**: an "
                "unusually good (or bad) 3-match run tends to be followed by something closer to normal, "
                "injury or not. So a drop after an injury isn't always caused by the injury. Compare "
                "injury types within the same form group before drawing conclusions."
            )

# ---------------------------------------------------------------- team impact
with tab_teams:
    st.write("Not every club is in the data every season (clubs move up and down divisions), "
             "so compare teams by absences **per season**.")
    seasons_df = q.team_seasons(con, filters)
    profile = q.team_profile(con, filters)
    left, right = st.columns(2)
    with left:
        grid = seasons_df.pivot(index="team", columns="season", values="absences")
        grid = grid.loc[profile["team"]] if set(profile["team"]) == set(grid.index) else grid
        fig = px.imshow(grid, text_auto=".0f", aspect="auto", color_continuous_scale="Blues",
                        labels={"x": "Season", "y": "", "color": "Absences"},
                        title="Absences per Team and Season")
        fig.update_layout(coloraxis_showscale=False)
        st.plotly_chart(fig, use_container_width=True)
        st.caption("Blank squares: the club isn't in the data that season.")
    with right:
        fig = px.scatter(profile, x="avg_age", y="absences_per_season", size="absences", color="team",
                         hover_data=["seasons", "avg_days"], size_max=45,
                         labels={"avg_age": "Average Age of Injured Players",
                                 "absences_per_season": "Absences per Season", "team": "Team",
                                 "seasons": "Seasons in Data", "avg_days": "Avg. Days Out"},
                         title="Injuries vs. Age of Injured Players")
        st.plotly_chart(fig, use_container_width=True)

    left, right = st.columns(2)
    with left:
        long = profile.melt(id_vars="team", value_vars=["one_injury_player_seasons", "repeat_player_seasons"],
                            var_name="history", value_name="count")
        long["history"] = long["history"].map({"one_injury_player_seasons": "One Injury That Season",
                                               "repeat_player_seasons": "More than One That Season"})
        fig = px.bar(long, x="count", y="team", color="history", orientation="h", barmode="stack",
                     category_orders={"team": profile["team"].tolist()},
                     color_discrete_map={"One Injury That Season": LIGHT_BLUE,
                                         "More than One That Season": BLUE},
                     labels={"count": "Injured Players (Counted Once per Season)", "team": "", "history": ""},
                     title="Players with One Injury vs. Repeat Injuries")
        fig.update_layout(legend=dict(orientation="h", y=1.1))
        st.plotly_chart(fig, use_container_width=True)
    with right:
        tt = q.team_by_type(con, filters)
        top = all_types.head(8)["Injury Type"].tolist()
        tt = tt[tt["injury_type"].isin(top)].pivot(index="team", columns="injury_type", values="absences")
        tt = tt.reindex(columns=[t for t in top if t in tt.columns]).fillna(0)
        fig = px.imshow(tt, text_auto=".0f", aspect="auto", color_continuous_scale="Blues",
                        labels={"x": "", "y": "", "color": "Absences"},
                        title="Most Common Injuries by Team")
        fig.update_layout(coloraxis_showscale=False)
        st.plotly_chart(fig, use_container_width=True)

    st.subheader("How Much Does the Team Miss Them?")
    st.write("How did the team do in the matches the player missed, compared with the 3 matches "
             "before the absence? Split by the injured player's position.")
    team = q.team_impact(con, filters)
    if team.empty:
        st.info("No team results for these filters.")
    else:
        long = team.melt(id_vars=["position_group", "matches_before", "matches_missed"],
                         value_vars=["ppg_before", "ppg_missed"], var_name="phase", value_name="ppg")
        long["phase"] = long["phase"].map({"ppg_before": "3 Matches Before", "ppg_missed": "Matches Missed"})
        fig = px.bar(
            long, x="position_group", y="ppg", color="phase", barmode="group", text="ppg",
            hover_data=["matches_before", "matches_missed"],
            color_discrete_map={"3 Matches Before": BLUE, "Matches Missed": GREEN},
            labels={"position_group": "Injured Player's Position", "ppg": "Team Points per Game",
                    "phase": "", "matches_before": "Matches Before", "matches_missed": "Matches Missed"},
            title="Team Points per Game, Before vs. While the Player Was Out",
        )
        fig.update_traces(texttemplate="%{text:.2f}")
        fig.update_layout(legend=dict(orientation="h", y=1.08))
        st.plotly_chart(fig, use_container_width=True)

        st.dataframe(
            team[["position_group", "absences", "matches_missed", "ppg_before", "ppg_missed", "ppg_change",
                  "gd_before", "gd_missed", "win_pct_before", "win_pct_missed"]].rename(columns={
                "position_group": "Position", "absences": "Absences", "matches_missed": "Matches Missed",
                "ppg_before": "Pts/Game Before", "ppg_missed": "Pts/Game Missed", "ppg_change": "Change",
                "gd_before": "Goal Diff. Before", "gd_missed": "Goal Diff. Missed",
                "win_pct_before": "Win % Before", "win_pct_missed": "Win % Missed"}),
            hide_index=True, use_container_width=True)
        st.caption(
            "A team has one starting goalkeeper and several players in every other position, so losing "
            "a goalkeeper is the hardest to cover. Goalkeeper absences are rare, though, so that group is "
            "small. Results also depend on the opponents, which this data doesn't include."
        )

# ---------------------------------------------------------------- compare factors
with tab_factors:
    st.write("Pick a factor to see how days out and the rating change vary across it.")
    factor = st.selectbox("Group Absences By", [f for f in q.FACTORS if f != "Injury Type"])
    table = q.by_factor(con, filters, factor)
    left, right = st.columns(2)
    with left:
        fig = px.bar(table, x=factor, y="median_days", text="median_days", hover_data=["absences", "avg_days"],
                     labels={"median_days": "Median Days Out", "avg_days": "Average Days Out"},
                     title=f"Median Days Out by {factor}")
        fig.update_traces(marker_color=BLUE, texttemplate="%{text:.0f}")
        st.plotly_chart(fig, use_container_width=True)
    with right:
        t = table.dropna(subset=["avg_rating_change"])
        fig = px.bar(t, x=factor, y="avg_rating_change", text="avg_rating_change",
                     hover_data=["rated", "pct_worse"],
                     labels={"avg_rating_change": "Average Rating Change", "rated": "Absences with Ratings",
                             "pct_worse": "% Came Back Worse"},
                     title=f"Rating Change by {factor}")
        fig.update_traces(texttemplate="%{text:+.2f}", marker_color=change_colors(t["avg_rating_change"]))
        st.plotly_chart(fig, use_container_width=True)


# ---------------------------------------------------------------- player lookup
with tab_player:
    player = st.selectbox("Choose a Player", opts["players"], index=None, placeholder="Start Typing a Name")
    if player:
        history = q.player_history(con, player)
        st.subheader(f"{player}: {len(history)} absence{'' if len(history) == 1 else 's'}")
        if history[["Rating Before", "Rating After"]].notna().any().any() and len(history) > 1:
            long = history.melt(id_vars=["Absence #", "Season", "Injury"],
                                value_vars=["Rating Before", "Rating After"], var_name="when",
                                value_name="rating")
            long["when"] = long["when"].map({"Rating Before": "Before Injury", "Rating After": "After Injury"})
            fig = px.line(long, x="Absence #", y="rating", color="when", markers=True,
                          hover_data=["Season", "Injury"],
                          color_discrete_map={"Before Injury": BLUE, "After Injury": GREEN},
                          labels={"rating": "Average Rating (3 Matches)", "when": ""},
                          title="Average rating before and after each absence")
            fig.update_xaxes(dtick=1)
            st.plotly_chart(fig, use_container_width=True)
        st.dataframe(history, hide_index=True, use_container_width=True)

# ---------------------------------------------------------------- all absences
with tab_data:
    table = q.injury_list(con, filters)
    st.dataframe(table, hide_index=True, use_container_width=True)
    st.download_button("Download as CSV", table.to_csv(index=False),
                       file_name="injuries_filtered.csv", mime="text/csv")

st.divider()
st.caption("Built by Alexandra Melville · Python, SQL (SQLite), Streamlit, Plotly · "
           "Data: Premier League player injuries, Kaggle, cleaned in 'All Seasons Data Clean Up.ipynb'")
