#!/usr/bin/env python3
"""
Work Package 1 - does opponent strength still predict a player's score after
the possession adjustment?

THE QUESTION

calibrate_adjustment.py tuned the possession correction until a player's score
stopped carrying information about how much possession her team has. Zinnawa
raised the obvious follow-up: possession is not the only thing a weak team
does differently. A player at a bottom-half club also faces harder opponents,
week in week out, and that is a separate confound wearing similar clothes.

This script measures three things and changes nothing:

  1. Does average opponent strength predict a player's RAW percentile?
     (It should. Weak teams face strong opponents and defend more.)

  2. Does it still predict the POSSESSION-ADJUSTED percentile?
     If the correlation collapses, the possession adjustment was already
     absorbing most of the opposition effect and a second correction would
     be double-counting. If it survives, there is a real residual.

  3. How much do possession and opponent strength overlap in the first place?
     This is the number that decides whether the two corrections can be
     stacked at all.

TEAM STRENGTH

Derived from the data already pulled, not from an external table. Goals are
summed per team per match from the player rows; each match has exactly two
teams, so the opponent and the goals conceded both fall out. Strength is
goal difference per match, z-scored WITHIN league, because a goal difference
of +1.2 means something different in the WSL than in Liga F.

KNOWN LIMITATIONS, stated rather than hidden

  Own goals are invisible. pull_statsbomb.py counts goals from Shot events
  with outcome 'Goal', and an own goal is not one of those. A handful of
  derived scorelines will be off by one. At season level this is noise.

  A team cannot play itself, so a strong team's opponent list mechanically
  excludes the strongest team in it. That pushes average opponent strength
  down for strong sides and up for weak ones, independently of anything
  real. The size of that artefact is reported below so it can be judged.

Run:  python diagnose_opposition.py
In:   raw/player_match_stats.csv, model/dim_player_season.csv,
      model/fact_player_metrics.csv
"""

import sys
from pathlib import Path

import numpy as np
import pandas as pd

RAW = Path("raw")
MODEL = Path("model")
MIN_PER_POSITION = 15      # same floor calibrate_adjustment.py uses

# adjustment mapping, lifted from METRIC_META in build_model_v2.py so this
# script does not need dim_metric.csv
DEFENCE = {
    "pressures_90", "counterpress_90", "interceptions_90", "clearances_90",
    "blocks_90", "duels_90", "recoveries_90", "gk_actions_90", "gk_sweeper_90",
}
ATTACK = {
    "passes_90", "progressive_passes_90", "passes_into_third_90",
    "crosses_90", "through_balls_90", "key_passes_90", "assists_90",
    "shots_90", "goals_90", "xg_90", "carries_90", "progressive_carries_90",
}


def corr(a: pd.Series, b: pd.Series) -> float:
    ok = a.notna() & b.notna()
    if ok.sum() < 10:
        return np.nan
    return float(np.corrcoef(a[ok], b[ok])[0, 1])


def corr_within_position(df: pd.DataFrame, xcol: str, ycol: str) -> float:
    """Correlate inside each position group, then average.

    Position groups have different possession and opponent profiles, so a
    pooled correlation can report a relationship that is really just the
    four groups sitting at different places on both axes.
    """
    cs = [corr(g[xcol], g[ycol])
          for _, g in df.groupby("position") if len(g) >= MIN_PER_POSITION]
    return float(np.nanmean(cs)) if cs else np.nan


def team_strength(pm: pd.DataFrame) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Returns (team-match results, team-season strength z-scored in league)."""
    tm = (pm.groupby(["match_id", "team", "league"], as_index=False)["goals"]
            .sum().rename(columns={"goals": "scored"}))
    tm["match_goals"] = tm.groupby("match_id")["scored"].transform("sum")
    tm["conceded"] = tm["match_goals"] - tm["scored"]
    tm["gd"] = tm["scored"] - tm["conceded"]
    tm["points"] = np.select([tm["gd"] > 0, tm["gd"] == 0], [3, 1], default=0)

    ts = (tm.groupby(["league", "team"], as_index=False)
            .agg(gd_per_match=("gd", "mean"),
                 points_per_match=("points", "mean"),
                 played=("match_id", "size")))
    g = ts.groupby("league")["gd_per_match"]
    ts["strength"] = (ts["gd_per_match"] - g.transform("mean")) / g.transform("std")
    return tm, ts


def opponent_strength_per_player(pm: pd.DataFrame, tm: pd.DataFrame,
                                 ts: pd.DataFrame) -> pd.DataFrame:
    """Minutes-weighted mean opponent strength for each player-season."""
    sides = tm[["match_id", "team"]]
    pairs = sides.merge(sides, on="match_id", suffixes=("", "_opp"))
    pairs = pairs[pairs["team"] != pairs["team_opp"]]

    x = pm.merge(pairs, on=["match_id", "team"], how="inner")
    x = x.merge(ts[["league", "team", "strength"]]
                .rename(columns={"team": "team_opp", "strength": "opp_strength"}),
                on=["league", "team_opp"], how="left")

    x["w"] = x["minutes"].fillna(0.0)
    x["ws"] = x["opp_strength"] * x["w"]
    agg = (x.groupby(["player_id", "league"], as_index=False)
             .agg(ws=("ws", "sum"), w=("w", "sum")))
    agg["opp_strength"] = np.where(agg["w"] > 0, agg["ws"] / agg["w"].replace(0, np.nan), np.nan)
    agg["player_season_key"] = (agg["player_id"].astype(int).astype(str)
                                + "_" + agg["league"].astype(str))
    return agg[["player_season_key", "opp_strength"]]


def mean_percentiles(fact: pd.DataFrame, keys: set[str], label: str) -> pd.DataFrame:
    """Mean raw and adjusted percentile per player, over one metric group."""
    sub = fact[fact["metric_key"].isin(keys)]
    out = (sub.groupby("player_season_key", as_index=False)
              .agg(**{f"{label}_raw": ("percentile", "mean"),
                      f"{label}_padj": ("percentile_padj", "mean")}))
    return out


def main() -> None:
    for f in (RAW / "player_match_stats.csv", MODEL / "dim_player_season.csv",
              MODEL / "fact_player_metrics.csv"):
        if not f.exists():
            sys.exit(f"{f} not found")

    pm = pd.read_csv(RAW / "player_match_stats.csv")
    dim = pd.read_csv(MODEL / "dim_player_season.csv")
    fact = pd.read_csv(MODEL / "fact_player_metrics.csv")

    tm, ts = team_strength(pm)
    opp = opponent_strength_per_player(pm, tm, ts)

    d = (dim.merge(opp, on="player_season_key", how="left")
            .merge(mean_percentiles(fact, DEFENCE, "def"), on="player_season_key", how="left")
            .merge(mean_percentiles(fact, ATTACK, "att"), on="player_season_key", how="left"))
    d = d[d["opp_strength"].notna()]

    # ---- context -----------------------------------------------------------
    print("=" * 74)
    print("WORK PACKAGE 1 - opponent strength as a residual confound")
    print("=" * 74)
    print(f"\n{len(pm)} player-match rows, {pm['match_id'].nunique()} matches, "
          f"{ts['team'].nunique()} teams across {ts['league'].nunique()} leagues")
    print(f"{len(d)} player-seasons at 900+ minutes with an opponent profile")
    print(f"\nmatches per team: {ts['played'].min()} to {ts['played'].max()} "
          f"(median {ts['played'].median():.0f})")
    print("team strength = goal difference per match, z-scored within league")

    print("\nStrongest and weakest teams by that measure:")
    for _, r in ts.nlargest(3, "strength").iterrows():
        print(f"   {r['team'][:32]:<34} {r['league']:<11} "
              f"{r['strength']:>+6.2f}  ({r['gd_per_match']:>+5.2f} gd/match)")
    print("   ...")
    for _, r in ts.nsmallest(3, "strength").iterrows():
        print(f"   {r['team'][:32]:<34} {r['league']:<11} "
              f"{r['strength']:>+6.2f}  ({r['gd_per_match']:>+5.2f} gd/match)")

    # ---- the five rows -----------------------------------------------------
    rows = []
    for side, label in (("defence", "def"), ("attack", "att")):
        for kind, suffix in (("unadjusted", "raw"), ("possession-adjusted", "padj")):
            c = corr_within_position(d, "opp_strength", f"{label}_{suffix}")
            rows.append((f"opponent strength  vs  {side} percentile ({kind})", c))

    overlap = corr_within_position(d, "possession", "opp_strength")
    rows.append(("team possession    vs  opponent strength faced", overlap))

    print("\n" + "=" * 74)
    print("CORRELATIONS  (within position group, then averaged across groups)")
    print("=" * 74 + "\n")
    for name, c in rows:
        bar = "" if np.isnan(c) else ("#" * int(round(abs(c) * 40)))
        print(f"  {name:<54} {c:>+7.3f}  {bar}")

    # ---- the artefact ------------------------------------------------------
    own = (d.merge(dim[["player_season_key", "team"]].drop_duplicates(),
                   on="player_season_key", how="left", suffixes=("", "_d"))
             .merge(ts[["league", "team", "strength"]]
                    .rename(columns={"strength": "own_strength"}),
                    on=["league", "team"], how="left"))
    art = corr(own["own_strength"], own["opp_strength"])

    print("\n" + "-" * 74)
    print("CONTROL: own team strength  vs  opponent strength faced"
          f"        {art:>+7.3f}")
    print("-" * 74)
    print("A team cannot play itself, so this is negative by construction.")
    print("Anything beyond that is scheduling imbalance. The stronger this is,")
    print("the more 'opponent strength' is just 'own team strength' inverted,")
    print("and the less it can be treated as an independent correction.")

    # ---- reading ------------------------------------------------------------
    def_raw, def_padj = rows[0][1], rows[1][1]
    att_raw, att_padj = rows[2][1], rows[3][1]

    print("\n" + "=" * 74)
    print("READING")
    print("=" * 74)
    for side, before, after in (("Defence", def_raw, def_padj),
                                ("Attack", att_raw, att_padj)):
        shrink = (1 - abs(after) / abs(before)) * 100 if before and abs(before) > 1e-9 else np.nan
        print(f"\n  {side}: {before:+.3f} raw -> {after:+.3f} adjusted "
              f"({shrink:.0f}% of the association removed)")
        if abs(after) < 0.10:
            print("    Residual under 0.10. The possession adjustment has already")
            print("    absorbed this. A separate opposition correction would be")
            print("    correcting something that is no longer there.")
        elif abs(after) < 0.20:
            print("    Residual between 0.10 and 0.20. Real but small, and inside")
            print("    the range where some of it is genuine: good clubs buy good")
            print("    players, so strength and ability are not independent.")
        else:
            print("    Residual above 0.20. Worth a correction on its own terms,")
            print("    but only after the overlap figure below is accounted for.")

    print(f"\n  Overlap between possession and opponent strength: {overlap:+.3f}")
    if not np.isnan(overlap) and abs(overlap) > 0.5:
        print("    These two are largely the same signal. Correcting for both")
        print("    independently would count the same effect twice.")
    elif not np.isnan(overlap) and abs(overlap) > 0.25:
        print("    Substantially entangled. Any opposition correction has to be")
        print("    fitted alongside the possession one, not stacked on top of it.")
    else:
        print("    Weakly related, so they can be treated as separate effects.")

    pd.DataFrame(rows, columns=["comparison", "correlation"]).to_csv(
        "opposition_diagnostic.csv", index=False)
    print("\nWritten: opposition_diagnostic.csv")


if __name__ == "__main__":
    main()
