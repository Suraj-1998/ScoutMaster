## Opponent strength: tested, not corrected

The possession adjustment corrects for one way a team contaminates a player's
score. After publication a reader raised a second: a player at a weaker club
also faces harder opponents every week, and that is a different confound
wearing similar clothes.

It is a fair objection, so rather than argue about it I measured it. The
answer was not the one I expected, and no second correction was applied.

### How opponent strength was measured

No external league table was used. Everything comes from the match data
already in the pipeline.

Goals are summed per team per match from the player rows. Each match contains
exactly two teams, so the opponent and the goals conceded both fall out
without a separate fixture list. Team strength is goal difference per match,
z-scored **within league**, because a goal difference of +1.2 means something
different in the WSL than in Liga F.

Each player's opponent profile is then the **minutes-weighted** mean strength
of the teams she actually faced, so twenty minutes against Barcelona does not
count the same as a full ninety.

Scripts: `diagnose_opposition.py`, `diagnose_followup.py`.
Data: 23,454 player-match rows, 771 matches, 62 teams, five competitions,
836 player-seasons above the 900-minute threshold.

### Result 1 - the effect is real before adjustment

Correlations are computed inside each position group and then averaged, so
that four groups sitting at different points on both axes cannot manufacture
a relationship that does not exist within any of them.

| Metric group | Raw percentile | Possession-adjusted | Removed |
|---|---|---|---|
| Defensive | +0.153 | +0.060 | 61% |
| Attacking | -0.164 | -0.068 | 58% |

The signs are what theory predicts before any correction is applied: face
stronger opponents and defensive volume rises while attacking volume falls.
That the measure behaves correctly on the raw scores is the first evidence
that it is measuring what it claims to.

### Result 2 - what remains is mostly inside the noise

The standard error of a correlation is approximately 1/sqrt(n-3), so a
residual smaller than roughly twice that cannot be distinguished from zero.

| Position | n | Std. error | Defence (adj) | Attack (adj) | Verdict |
|---|---|---|---|---|---|
| DF | 328 | 0.055 | -0.004 | -0.109 | inside noise |
| FW | 197 | 0.072 | -0.020 | -0.100 | inside noise |
| GK | 68 | 0.124 | +0.241 | +0.099 | inside noise |
| MF | 243 | 0.065 | +0.022 | **-0.164** | **detectable** |

Three of four groups fall inside their own error bars. Midfielders' attacking
output is the exception and is reported here rather than omitted. The
goalkeeper figure looks large but rests on 68 players; it is underpowered, not
evidence.

### Result 3 - opponent strength adds almost nothing beyond possession

Partial correlation against the **raw** percentile, holding possession
constant. If opposition were an independent confound, this would survive.

| Position | Defence, plain | Defence \| possession | Attack, plain | Attack \| possession |
|---|---|---|---|---|
| DF | +0.126 | +0.092 | -0.229 | **-0.007** |
| FW | +0.084 | +0.020 | -0.215 | -0.048 |
| GK | +0.266 | +0.098 | +0.049 | -0.037 |
| MF | +0.136 | +0.048 | -0.263 | -0.090 |

It does not survive.

### Why - the schedule leaves it no room to vary

| Quantity | Standard deviation |
|---|---|
| Team strength | 0.986 |
| Average opponent strength faced | **0.149** |
| Own team strength vs team possession | +0.815 (correlation) |

Average opponent strength varies about six times less than team strength
itself. Within a single league it is tighter still, between 0.06 and 0.19.

The reason is structural rather than footballing. In a round-robin season
every team plays every other team, so one club's fixture list is nearly
identical to another's. The only sources of variation are that a team cannot
play itself, that schedules are not perfectly balanced, and that individual
players miss matches. There is almost no variance available for opponent
strength to act as a confound.

Meanwhile own team strength predicts possession at +0.815. Possession is not a
rough stand-in for team context here; it is a far better one than opponent
strength, which in this dataset is close to a constant.

### Decision

**No opposition adjustment was built.** It would correct a quantity with
almost no room to vary, and because possession and opponent strength overlap
(-0.314 within position groups), applying both corrections independently would
count a shared signal twice and make the scores less accurate, not more.

### Limitations

**Own goals are invisible.** `pull_statsbomb.py` counts goals from shot events
with outcome `Goal`, which an own goal is not. A small number of derived
scorelines will differ from the official result by one. At season level this
is noise, but it is a known inaccuracy in the strength measure rather than an
assumption.

**A self-exclusion artefact is present by construction.** A team cannot play
itself, so strong sides face a mechanically weaker average opponent and weak
sides a stronger one. The correlation between own team strength and opponent
strength faced is -0.337, close to what that artefact alone would produce,
which is part of why opponent strength carries so little independent
information.

**One residual survives.** Midfielders' attacking percentile still correlates
at -0.164 after adjustment, against an error floor of about 0.13. It halves to
-0.090 under partial correlation, but it is not zero and it is not claimed to
be.

**The finding is scoped to a balanced league season.** Opponent strength is a
genuine confound in cup competitions, in comparisons across different leagues,
over partial seasons, and for players who transfer mid-year. The conclusion
here is about what a round-robin schedule permits, not a claim that opposition
never matters.
