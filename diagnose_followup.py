#!/usr/bin/env python3
"""
Work Package 1, follow-up checks.

The main diagnostic says the residual opposition effect is under 0.10 after
the possession adjustment. Two things have to be true before that can be
reported as a finding rather than a number.

  1. Is the residual actually distinguishable from zero? A correlation of
     0.06 on 200 players is not evidence of a small effect, it is evidence
     of no detectable effect. Report the per-position n and the standard
     error so the difference is visible.

  2. Does opponent strength carry ANY information that possession does not?
     Partial correlation of opponent strength with the RAW percentile,
     holding possession constant. If that collapses too, opposition is not
     an independent confound here - it is mostly a restatement of what kind
     of team the player is at, which possession already encodes.
"""

import sys
import numpy as np
import pandas as pd
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from diagnose_opposition import (
    ATTACK, DEFENCE, MIN_PER_POSITION, corr, mean_percentiles,
    opponent_strength_per_player, team_strength,
)

RAW, MODEL = Path("raw"), Path("model")


def partial_corr(x, y, z) -> float:
    """corr(x, y) holding z constant."""
    ok = x.notna() & y.notna() & z.notna()
    if ok.sum() < 10:
        return np.nan
    x, y, z = x[ok], y[ok], z[ok]
    rxy, rxz, ryz = (float(np.corrcoef(a, b)[0, 1]) for a, b in ((x, y), (x, z), (y, z)))
    den = np.sqrt((1 - rxz ** 2) * (1 - ryz ** 2))
    return float((rxy - rxz * ryz) / den) if den > 1e-12 else np.nan


def main() -> None:
    pm = pd.read_csv(RAW / "player_match_stats.csv")
    dim = pd.read_csv(MODEL / "dim_player_season.csv")
    fact = pd.read_csv(MODEL / "fact_player_metrics.csv")

    tm, ts = team_strength(pm)
    opp = opponent_strength_per_player(pm, tm, ts)
    d = (dim.merge(opp, on="player_season_key", how="left")
            .merge(mean_percentiles(fact, DEFENCE, "def"), on="player_season_key", how="left")
            .merge(mean_percentiles(fact, ATTACK, "att"), on="player_season_key", how="left"))
    d = d[d["opp_strength"].notna()]
    d = d.merge(ts[["league", "team", "strength"]].rename(columns={"strength": "own_strength"}),
                on=["league", "team"], how="left")

    print("=" * 74)
    print("CHECK 1 - is the residual distinguishable from zero?")
    print("=" * 74)
    print("\nStandard error of a correlation is roughly 1/sqrt(n-3). A residual")
    print("smaller than about twice that cannot be told apart from noise.\n")
    print(f"  {'position':<10}{'n':>5}{'se':>8}{'def raw':>10}{'def padj':>10}"
          f"{'att raw':>10}{'att padj':>10}   verdict")
    print("  " + "-" * 72)

    for pos, g in d.groupby("position"):
        if len(g) < MIN_PER_POSITION:
            continue
        se = 1 / np.sqrt(max(len(g) - 3, 1))
        dr = corr(g["opp_strength"], g["def_raw"])
        dp = corr(g["opp_strength"], g["def_padj"])
        ar = corr(g["opp_strength"], g["att_raw"])
        ap = corr(g["opp_strength"], g["att_padj"])
        biggest = max(abs(v) for v in (dp, ap) if not np.isnan(v))
        verdict = "inside noise" if biggest < 2 * se else "detectable"
        print(f"  {pos:<10}{len(g):>5}{se:>8.3f}{dr:>+10.3f}{dp:>+10.3f}"
              f"{ar:>+10.3f}{ap:>+10.3f}   {verdict}")

    print("\n" + "=" * 74)
    print("CHECK 2 - does opponent strength add anything beyond possession?")
    print("=" * 74)
    print("\nPartial correlation with the RAW percentile, holding possession")
    print("constant. If opposition were a separate confound this would survive.\n")

    print(f"  {'position':<10}{'n':>5}{'def plain':>12}{'def | poss':>13}"
          f"{'att plain':>12}{'att | poss':>13}")
    print("  " + "-" * 65)
    for pos, g in d.groupby("position"):
        if len(g) < MIN_PER_POSITION:
            continue
        print(f"  {pos:<10}{len(g):>5}"
              f"{corr(g['opp_strength'], g['def_raw']):>+12.3f}"
              f"{partial_corr(g['opp_strength'], g['def_raw'], g['possession']):>+13.3f}"
              f"{corr(g['opp_strength'], g['att_raw']):>+12.3f}"
              f"{partial_corr(g['opp_strength'], g['att_raw'], g['possession']):>+13.3f}")

    print("\n" + "=" * 74)
    print("CHECK 3 - what is opponent strength actually made of?")
    print("=" * 74 + "\n")
    pairs = [
        ("own team strength", "team possession", "own_strength", "possession"),
        ("own team strength", "opponent strength faced", "own_strength", "opp_strength"),
        ("team possession", "opponent strength faced", "possession", "opp_strength"),
    ]
    for na, nb, ca, cb in pairs:
        print(f"  {na:<22} vs  {nb:<26} {corr(d[ca], d[cb]):>+7.3f}")

    print("\n  If own team strength predicts both possession and opponent")
    print("  strength at similar magnitudes, then 'who you played' is largely")
    print("  'who you played for' restated, and the possession adjustment is")
    print("  already standing in for it.")


if __name__ == "__main__":
    main()
