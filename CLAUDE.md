# LUC Volleyball Dashboard — Project Rules

## Attack Efficiency Formula

**Always use (Kills − Errors − Blocks) / Attempts** for attack efficiency. Never use (K−E)/A.

In DataVolley/Volleymetrics coding, an attack evaluated with `/` means the opponent scored a block kill on that attack (confirmed by the opponent's `B#` action in the same rally). These blocked attacks must be subtracted from the numerator alongside errors.

```
Efficiency = (K − E − B) / A
```

Where:
- `K` = kills (`#` evaluation)
- `E` = errors (`=` evaluation — into net, out of bounds)
- `B` = blocked (`/` evaluation — opponent scored a block kill)
- `A` = total attempts

In `aggregate.py` this is implemented in `derive()` using `ev.get('/', 0)` for skill `'A'`.
In JavaScript, use `ev['/']||0` (from evals) or `cv.blocked||0` / `c.bk||0` (from pre-aggregated fields).

### Where this applies
Every surface that shows attack efficiency: KPI tickers, combo tables, rotation tables, setter breakdown, shot charts, zone courts, call-attack tables, player heatmaps, and any inline derived formula.

---

## Always Show Blocks (BLK) Alongside K / E / Att

Whenever a table or row displays Kills (K), Errors (E), and Attempts (Att) together, it must also show Blocked (BLK) as a separate column between E and Att. This applies to:

- Match overview Attacking table: `K | E | BLK | ATT | EFF% | K%`
- Rotation attack tables: `K | E | BLK | A | Eff% | K%`
- Setter breakdown per-combo columns: `K | E | BLK | ATT | EFF%`
- Setter breakdown TOTAL column: `K | E | BLK | ATT | EFF%`
- Any group/team subtotal row that has a K/E/Att/Eff% pattern

---

## Name spelling fixes

DVW rosters sometimes misspell names. `NAME_FIXES` in aggregate.py (`fix_names()`, run right after loading
volleyball_data.json) corrects every roster and action, so all pages and the portal use the fixed spelling.
Current: Stainslaw -> Stanislaw (#9 Chacinski), Kally -> Kelly (#3 Matt Kelly, user: always Kelly, Dec 30, 2026).
Backup: `archive/before-matt-kelly-name-2026-12-30/`. When renaming a current player, also rename his key in
`private/player_passwords.json` so he keeps the same portal password (his portal file id changes with the name).

---

## Other teams' dashboards: log changes, rebuild only when asked (user rule, Dec 16, 2026; replaces the Nov 29 rule)

Do NOT patch the Volley App engine or rebuild UCLA / other teams with each change (saves tokens). Instead, every time
the coach dashboard (`dashboard_template.html`, `parse_dvw.py`, `aggregate.py`) changes, add an entry to
`../Volley App/PENDING_CHANGES.md` (date, what changed, files / functions, where the change lives in LUC so it can be
copied). When the user asks for the other teams to be rebuilt, apply every pending entry to `../Volley App/engine/`
at once (same patch; "Loyola" text becomes `${htm(TEAM.name)}`, team-specific choices become profile settings),
run `python3 tools/update_all_teams.py` in `../Volley App` ONE time (Loyola check + code sync + rebuild every team),
then mark those entries done. Note: until then the code-sync step will report the pending lines as missing; that is
expected.
Changes to `players.html` / the portal stay Loyola-only until the portal is in the engine.

## Pass scale default = 3-point (Nov 29, 2026)

Every page opens on the 3-point pass scale (coaches' choice); 4-point stays a button. Coach dashboard / scout_app:
`let rcvPassScale = '3'` + `paintPassScaleBtns()` at init (static S&R / Reports toggles), player portal:
`F.scale: '3'` in players.html. Engine: team profile `display.pass_scale` (default "3").

Scouting is always 4-point (user, Dec 30, 2026: the downloaded opponent files grade passes on it): # 4, + 3, ! 2, - 1,
/ 0.5 (overpass), error 0. `SC_PASS_SCALE` / `SC_PASS_KEY` are passed to `passAvgFromEvals()` / `passAvgColor()` by the
player report, serve plan and Pass & Hit (page + PDFs), so the 3/4-point buttons don't change them. Color cutoffs there
are 3.0 / 2.0. Loyola's own passing stays on `rcvPassScale`. Backup: `archive/before-scout-4pt-passing-2026-12-30/`.

---

## Data Pipeline

```
parse_dvw.py → volleyball_data.json → aggregate.py → dashboard_data.json
                                                    ↓
                             dashboard_template.html (with __DASHBOARD_DATA__ placeholder)
                                                    ↓
                                          dashboard.html (final file)
```

`aggregate.py` also writes `dashboard_sets.json` (per-set match data for the Reports tab's Set filter).
The page fetches it on demand, so it must be committed and pushed alongside `dashboard.html`.

After any change to `aggregate.py` or `parse_dvw.py`, rebuild with:
```bash
python3 aggregate.py volleyball_data.json dashboard_data.json
python3 -c "
with open('dashboard_template.html') as f: t = f.read()
with open('dashboard_data.json') as f: data = f.read()
open('dashboard.html','w').write(t.replace('__DASHBOARD_DATA__', data))
"
```

### Season folders (`seasons.json`) and the upload page (`upload.py`)
- `seasons.json` = which folders in `Volleyball DVW Files` get read: `{folder, season (label), type, scout}`.
  `rebuild.py` reads it (its built-in `FOLDER_MAP` is only the fallback). "Spring 27" -> season "Spring 2027" and
  "Spring 2027 Scout" were added Nov 23, 2026. `LUC_DVW_ROOT` env var overrides the DVW folder (used for tests).
- Upload page: double-click `Upload DVW.command` (runs `python3 upload.py`) -> http://127.0.0.1:8765 opens. The page
  is `upload_page.html` (token placeholder `__TOKEN__`). Stdlib only, listens on 127.0.0.1, every API call needs the
  random per-start token + Host/Origin checks; `/preview/` serves only dashboard.html, dashboard_sets.json,
  players.html, scout_app.html, player_data/*.json (never private/).
- Flow: drop .dvw -> staged in a temp dir -> `inspect()` parses it with `parse_dvw.parse_dvw` (teams, date, type,
  suggested folder via `season_from_date()`: Jan-Jul = Spring YYYY, Aug - Dec 19 = Fall YYYY+1, Dec 20+ = Spring
  YYYY+1) and `check()` flags: Loyola file in a scout folder / opponent file in a Loyola folder, date vs folder
  season, a match whose file name doesn't say "vs" / VM (would count as a practice), same file already in the folder
  (identical = nothing to add; different = replace or skip), same match already on the dashboard (same date + loosely
  matched opponent, `same_team()`, read from dashboard_data.json `sessions` / `scout_index`), same-date practice.
- Save: new folders appended to seasons.json; files copied in; a replaced file's old copy goes to
  `Volleyball DVW Files/_replaced/<stamp>/<folder>/` and its old session is removed from volleyball_data.json
  (`drop_sessions()`, copy in `volleyball_data.backup.json`, git-ignored) because the parser skips files already in
  the dataset (Loyola key = season + file, scout = opponent + date). Then `rebuild.py` runs (with `--no-push` if the
  box is unticked), log streamed to the page; per-file outcome read from the parse lines (`Parsing X ...`,
  `[skip] X`). Stale `.git/*.lock` files older than 10 s are removed before a push.
- Downloads watcher (Nov 27, 2026): double-click `Watch Downloads.command` (runs `python3 watch_downloads.py`). Polls
  ~/Downloads every 3 s for finished .dvw files (size unchanged for a full check; .crdownload/.download/.part
  ignored), waits 8 s after the last new one, then handles the batch with upload.py's own code: `stage_file()` +
  `inspect()` (folder suggestion, warnings), and `run_job()` (save + rebuild, NO push unless `--push`). Clean files
  are filed (copied into the season folder, then the Downloads copy is removed once the filed copy's sha matches =
  a move; nothing is left in Downloads). Duplicates go to `Volleyball DVW Files/_duplicates/<folder>/`: an exact copy
  of a filed file (state 'identical') or the same match already on the dashboard under another name (`res['dup_of']`
  / `res['dup_msg']`, set by `check()`, and no other warning). A different version of a same-named file, errors and
  other warnings stay in Downloads and are listed in `watch_downloads.log` + a Mac notification. (Before Nov 27 the
  watcher moved filed downloads into `Downloads/DVW filed/`; that folder only holds copies and can be deleted.) Only files downloaded after the first start are handled (`.watch_downloads.json` keeps `since`,
  `seen`, `done`; `--since-days N` for older ones; `--once` for tests; `--no-rebuild`). upload.py's `run_job()` now
  holds a shared lock file `.rebuild.lock` (stale after 30 min) so the page and the watcher never rebuild at the same
  time. Hudl's Acceptable Use Policy forbids bots / automated access to VolleyMetrics, so downloading stays a manual
  click; everything after the download is automatic.
- Standard file names (Nov 27, 2026): new match / scouting files coming through the upload page or the watcher are
  saved as "LOY vs UCLA (3-23).dvw" (`STANDARD_NAMES` in upload.py; "/" can't be in a file name, so month-day).
  `apply_standard_name()` runs in `inspect()`: our team first; in a scouting file a team we've played (from the
  dashboard's match sessions) first, else the home team; abbreviations from `team_abbr.json` ("ours": "LOY", teams =
  full name -> code, loose match; VolleyMetrics download names "&date id HOME-AWAY(VM)" add new codes automatically
  via `learn_abbr()`; otherwise initials / first letters). Same name already in the folder: same match (same teams +
  set scores) keeps the name (identical / different version as before); a different match that day gets " (2)".
  The staged file is re-read under the new name and the original name is kept if date / type / teams (and, for
  scouting, the opponent label) would change. Practices and files without two different teams keep their names.
  Saved renames are logged in `Volleyball DVW Files/_file_names.csv` (saved_as, folder, original_name, saved_on) so
  the VolleyMetrics match id isn't lost. parse_dvw.py reads standard names like VM names: `STD_NAME` /
  `std_name_month_day()` -> opponent from the teams in the file (not the name), date = month/day from the name +
  year from the file (`date_with_month_day()`, no DD/MM vs MM/DD ambiguity). No existing file matches the pattern,
  so existing sessions are unchanged; files already filed are never renamed. Same parser change is in the Volley App
  engine.
- Scouting groups (Nov 27, 2026, aggregate.py scout block): every scout file is listed under EACH team in it that
  Loyola has played in a match (teams from Loyola's match files; loose key `_team_key()` drops university / college /
  men's / volleyball, so "Lewis", "Lewis Mens Volleyball" and "Lewis University (Men's)" are one team), as a shallow
  copy with `opponent` = the school name (`_label`: a "University / College" name if any, then the most common) and
  `_opp_side` fixed to that team's side (`_opp_fixed`, skipped by `resolve_opp_sides()`). A file with no team Loyola
  has played keeps the old label (file name / away team) and side detection. `scout_index` has one entry per
  (file, team). Old labels like LW / UCSD / Pepp / MCK merged into school names; teams Loyola never played (Central
  State, Park, Ottawa, NJIT, ...) no longer get their own entry. Harness picks the UC San Diego group (`SC_OPP`).
- On hold (user will bring it back): once Loyola posts its spring 2027 schedule, list every match (date, time CT,
  opponent, site) for the user to confirm; then gather every opponent's schedule the same way (confirm too); only
  then build a daily email ("matches to download" = opponents who played the day before). As of Nov 27, 2026 only the
  fall dates (Oct 24 at PFW, Nov 1 and Nov 14 at Lewis) and Jan 16, 2027 vs UCLA in Anaheim (7 PM PT, from UCLA's
  schedule) were confirmed. Use only schedule pages, never VolleyMetrics / Hudl.
- Duplicates removed Nov 23, 2026 (found by identical serve order = same match, even when coded twice):
  16 Loyola sessions + 8 scout sessions taken out of volleyball_data.json (pre-cleanup copy:
  `volleyball_data.backup.json`). Kept the VolleyMetrics "&date id TEAM-TEAM(VM)" version each time. Removed:
  Spring 2026 `LMV vs UH(1).dvw` + `LMV vs UCLA.dvw` (in-house copies of the Jan 9 UH / Jan 19 UCLA VM files; their
  files were already gone), Spring 2025 `...LUC-LU(VM)-2.dvw` + `1-8-25.mp4.dvw`, Fall 2026 `Lewis1.dvw`, 11 "Unknown
  Season" copies (Jan10PSU, PSU, PFW, quincy, the PEPP/OSU/QU VM copies, `& 2025-03-26 LMV-LMV`, 6233, `OSU Vs.
  Loyola`, `BSU vs Loyola (2)`), and scout copies `STA vs LEW` (x2), Quincy, UCSD5, LW4, MCK4, MCK5, and the second
  Pepp2 (re-added with a flipped date). Their files in read folders were moved to `Volleyball DVW Files/_duplicates/`
  (MISC is not read, left alone). 27 unique "Unknown Season" sessions remain (2024 VM matches, fall 2024 exhibitions,
  old MISC files).
- Scout dedup (parse_dvw `merge_session`) now also skips a file already read from the same folder (folder + file
  name from `filepath`): `parse_date` picks the non-future reading of an ambiguous date like 01/11/2026, so the
  same file could get a new date (Nov 1 once that passed) and slip past the opponent + date check.
- Same-match rule for scouting files (Dec 30, 2026, replaces opponent + date): `same_scout_match()` in parse_dvw.py = same
  two teams + same serve order (ratio >= 0.7; known duplicates 1.0, different matches 0.37 at most), any date. Two
  matches on one date both count. upload.py `same_as_filed()` uses it too. It let in UM vs WIND, NKU2, NKU4, MCK2, Man2.
- `fit_date_to_season()`: a "Spring YYYY" file dated Jun-Nov whose day/month swap to Jan-May is swapped (NKU1, Pepp1,
  UCLA vs MCK were stored as Jul 2 / Oct 1).
- Publishing: "Watch Downloads.command" now starts the watcher with `--push` (rebuild + publish). `rebuild.py` also
  pushes commits an earlier run could not push. The scheduled "auto: dashboard update" run (not on this Mac; where it
  runs is unknown) commits without pushing. The watcher publishes whatever is in the folder, so make template edits in
  a scratch copy, not here. An edited file under the same name is still ignored (user, Dec 29, 2026).
- Opponent names can hold an apostrophe ("Windsor University (Men's)"): never put a name inside an inline onclick
  string; use a data attribute (`data-opp`). Backup for all of this: `archive/before-update-fixes-2026-12-30/`.
- Scouting folders now carry the plain season label ("Spring 2026 Scout" folder -> season "Spring 2026") so the
  scouting Season filter has one entry per season (the old "Spring 2026 Scout" label only existed on duplicates).
- Known, not fixed: all 71 Spring 2025 sessions are typed "match", including 44 Loyola-vs-Loyola practice files.

### Design: editorial "sports page" (live since Nov 18, 2026)
`dashboard_template.html` / `dashboard.html` and `players.html` use the editorial design: light paper
background, ink text, maroon accent, Source Serif 4 + IBM Plex Sans (Google Fonts, system fallbacks),
efficiency shown as .340 via `fmtEff3()` / `fmtEffPct3()`, ASCII-only text (no special symbols: use "-" and
"," not em dashes or middle dots). `dashboard-v2.html` / `players-v2.html` are now just redirects to the live
pages; `dashboard_template_v2.html` is retired (a stub).
- Number colors: numbers are plain ink. Only notably high/low values get color, via `var(--hi)` (green) /
  `var(--lo)` (red): efficiency through `effTone(v, n, base)` = at least .100 above/below the comparison
  average (default `EFF_BASE`, the dataset's Loyola efficiency) with 10+ attempts. No yellow/orange/gold on
  numbers; CSS neutralises old inline `var(--green)/var(--red)/var(--gold)` text colors. players.html uses
  classes `hi` / `lo` the same way.
- Scouting back row is split into `Dball` (X8/V8, zone 1/9) and `BIC` (XP family, zone 5-8) in
  `atk_zone_cat()` (aggregate.py) and the page's `SC_CATS`.
- Rollback: the old dark (v1) files are in `archive/v1/` (git-ignored, local only) and in git history.
  To go back: copy `archive/v1/dashboard_template.html` -> `dashboard_template.html` and
  `archive/v1/players.html` -> `players.html`, rebuild, push.
- Verification harness: `node "../Volley App/tools/harness/render_all.js" dashboard_template.html dashboard_data.json <outdir>`
  (needs Node.js; the master copy lives in the Volley App, run it from this folder)
  (renders every tab / report / PDF and flags JS errors, dark leftovers, efficiency shown as %, junk text).

### Points Added (weighted by position)
Basic values only (each touch vs the average touch of that skill; no situation-adjusted mode). Setting =
attack result off his sets vs the average attack off a set (`T.setVal`) + set errors. Each player's score =
Σ position weight × category points, weights in `PA_WEIGHTS` (aggregate.py → `DATA.pa_weights`, rows = 100%).
Competition = practice drill results from `private/competition.csv` (Date, Number, Player, Wins, Losses;
git-ignored) → (W − L) / 2, counted on dates of the sessions in view. Reports card: "Overall team" and
"By position" views. Same scoring on the coach Player tab and the player portal.
- Competition from the coaches' Wins Leaderboard (`COMP_6V6` / `load_competition_6v6()` in aggregate.py ->
  `DATA.competition_6v6`): `private/wins_leaderboard.xlsx` (git-ignored, read with a stdlib xlsx reader), tab
  "6 v 6" = season 6v6 points by position group. Competition = (points - group average) / 2, spread over the
  practice dates he attended (practice files he appears in) and counted on those in view. Fall 2027 exception:
  #2 Ben Winokur and #13 Thomas Vesty missed practices, so their points are scaled to a full schedule
  (points x practices held / attended) and left out of the group averages (`COMP_6V6['scale']`). Sheet names /
  nicknames map to the roster via `COMP_6V6['aliases']`. A note under the Reports Points Added table (and on
  the Player tab / portal PA card) explains it for that season only; competition.csv is the fallback for
  other seasons. Next season: update `COMP_6V6` (season, scale list) or switch to win % from "6 v 6 2.0".
- Match competition (`compute_match_competition()` -> `DATA.competition_match` = {season: {pnum: {session_id:
  {set: [won_share, lost_share]}}}}): set winner from the final score of each set (`set_scores` = last point
  line per set, parse_dvw; match sessions backfilled; short sets to 15 count as full sets); each player gets his
  share of the set's rallies (in Loyola's lineup on that rally); someone who touched the ball in a set but was
  never in the lineup (the libero) gets the whole set. Match Competition = (sets won - sets lost) / 2 (50%
  baseline) over the match sessions / set in view. Practice + match Competition are ADDED when both are in view
  (`paCompetition(pn, season, dates, sids, setN)`; portal: `payload.compm`).
  Set rows are [won, lost, 1 if he played that set as the libero]. Virtual players (Jake Read 2.0 = 7L) get the
  sets #7 played as the libero and a copy of #7's practice 6v6 competition (`copy_of`).

### Scouting (opponent files)
`resolve_opp_sides()` in aggregate.py decides which side of each scout file is the scouted team: roster
overlap with that opponent's other files first, then name matching (handles abbreviations like UCSD, NKU,
LW, MCK, Pepp). `opponent_stats` skills count the scouted team only. `opp_rotation_stats[opp].setting` =
one row per attacked set `[file_idx, rot, setter, hitter, phase, pass_zone, passer, set_zone, combo, cat,
eval, won]` (phase = pass grade or 'T'; set_zone = E end zone = where the setter set from) + `ph`
(Pass & Hit per file). The page (`buildScoutSetting`) slices it by setter / rotation / pass quality.
Opponent rotations use the SAME numbering as Loyola (R1 = setter in zone 1, R2 = zone 6, R3 = zone 5,
R4 = zone 4, R5 = zone 3, R6 = zone 2): `get_opp_rotation()` finds the setter's zone from that side's lineup
on each action (`file_setters()` = the file's main setter(s); with two setters on court the back-row one sets),
then maps it through `SETTER_ZONE_TO_ROT`. Sanity check: D-balls (X8/V8) land in R4-R6, X6 in R1-R3.
- Rotation cards read 1 2 3 on top, 4 5 6 on the bottom (`ROT_ORDER = [1,2,3,4,5,6]`, Rotation 6 bottom-right).
- `opp_rotation_stats[opp].starts` (`compute_scout_starts()`): `sets` = `[file_idx, set, 'S'/'R' (served or
  received first), start_rot, won, starting six, pts_for, pts_against]`, `subs` = `[file_idx, set, out, in,
  pts_for, pts_against]`. Shown by `buildScoutStarts()` as "Set Starts and Substitutions" (starting rotation
  by serve/receive, next set after losing vs winning, in-set subs). file_idx matches `setting.files`.
  A "true rotation switch" between sets = the first server changed (receiving first in Rk = serving first in
  R(k+1), 6 wraps to 1) AND the starting rotation changed; serve R1 -> receive R6 is not a switch.
  `starts.pos` = `{jersey: OH/MB/OPP/S/L/DS/Serve}` from `compute_scout_positions()`: scout files carry no
  positions, so it's a best guess: libero flag, main setter, then attack codes/start zones (`POS_CODES`)
  combined 50/50 with lineup slot relative to the setter on every rally (opposite = 3 spots away; the
  middle pair vs outside pair is picked by that team's hitting, else Loyola's order S, OH, MB, OPP, OH, MB =
  middle one rotation ahead of the setter, outside one behind). DS = passes/digs but rarely attacks,
  Serve = mostly comes in to serve. Shown as tags in the subs table.
  Subs table: a sub that just reverses an earlier one in the same set (same player straight back in) is
  folded into the original row ("Comes back" column: back in X of N, after about N points); a different
  player coming back in, or a sub that stays in, still gets its own row.
- Scouting set types use the same list as the Loyola reports (`VALID_COMBOS`: X5 V5 X6 V6 XP X8 X1 X2 X7);
  every other code (PP, V8, XM, XR, ...) counts as "Other" via `scCombo()`. The "where the ball was set"
  bars (Left/Quick/Right/D-ball/BIC/Dump) are location-based and still include those codes.
  `scColorKey()` = the plain-English color key (colors -> play calls via `SC_CAT_CODES`, descriptions in
  `SC_CAT_DESC`), shown above the rotation boxes and in the setting breakdown; set-type rows carry the swatch.
- Serve type everywhere serving / passing shows up in the Team report: vs jump spin / vs float / total
  (`serve_group()` in aggregate.py: technique Q = spin, M / H = float). Team strip SO% / FBSO% / In-Sys
  (`team.by.spin|float`), rotation cards' Receiving table (`rotations[r].rcv.by`), setting breakdown pass tables
  (setting rows add r[12] = serve group, '' = transition), the pass-zone matrix (three side by side) and
  opponent Pass & Hit (`buildScoutPassHit()`, now built from `players.atk` rows; atk rows add r[13] = serve group).

- Team report PDF: "Export team report to PDF" (`exportScoutTeamPDF()`) feeds sections to the shared `_writePdf()`
  (each section fits one page; consecutive short ones merge; very wide ones print sideways): overview KPIs +
  rotation tables (`_stRotTables()`), setting
  breakdown (`buildScoutSetting(name, true)` returns the pieces), where they passed / set from, pass-to-set
  grids, Pass & Hit. Uses the page's current Season and setting-breakdown filters. As many pages as needed.

- Red zone ("Situation" filter `scout-rz-filter`, `scRZ()`): rallies where, before the rally, the leading
  team has 20+ points (10+ in set 5) and the teams are within 3. Score comes from the point lines in the file
  (`pts_h` / `pts_a` = score before the rally, parse_dvw; scout sessions backfilled) via `in_red_zone()` in
  aggregate.py. Flags: setting.sets r[13], players.atk r[14], players.srv r[9], players.oth r[8]; team strip /
  rotation numbers from `opp_rotation_stats[opp].rz` (compute_scout_rotation_stats(rz_only=True)); subs use
  their own score (`scRZsub`). Applies to Team report, Player scouting, Setter locations and all PDFs; set starts
  and set-to-set changes are set-level, so they are not filtered (noted on the cards).

### Reports red zone filter (Dec 16, 2026, user request)
Reports tab, match mode: "Situation" select (`rpt-rz`: All rallies / Red zone only) next to the Set filter, same
definition as scouting (`in_red_zone()`: leader at 20+, 10+ in set 5, within 3; user confirmed). aggregate.py's
per-set block also writes red zone slices to `dashboard_sets.json`: `rz` = whole match, `<set>rz` = that set (missing =
no red zone rallies); the `rz` entry also carries `pts_added` / `pass_hit` (keyed by set). Page: `rptRZ`,
`rptSliceKey()` picks the slice in `withRptSet()`; Points Added / Hitter adjusted / Pass & Hit read
`rptSessField(s, f)`; Points Added leaves out Competition in red zone; `#rpt-rz-banner` says RED ZONE ONLY; PDF filter
line "Situation". Trend charts are not filtered. Matches with no red zone rally (blowouts, the 44 Spring 2025
practice files typed match) simply drop out. Harness views rpt_rz_* (checks red zone < all and sets sum to the
match). Same in the engine. Pre-change copies: `archive/before-red-zone-reports-2026-12-16/`.

### Scouting match checklist (Nov 27, 2026)
"Matches" picker in the scouting detail header (`scFilesPicker()`, next to the Team report / Player scouting /
Setter locations switch): checklist of the opponent's files in the Season filter, grouped by season (All / None,
season checkbox + "only"), labeled "1/14 vs Roosevelt University" (vs = they were home, at = away). State `scFiles` =
null (all) or a Set of file indexes in `setting.files` order; reset when another opponent is opened; `scFilesOpen` /
`scFilesScroll` keep the panel open while ticking. `scFileOk(fi, files)` (season AND checklist) replaced every
section's season check (set starts, setting breakdown, Pass & Hit, player scouting, setter locations).
Team strip, rotation cards, setters table and the team PDF use `scAgg(name)`: precomputed totals when nothing is
filtered, otherwise summed from per-file raw counts `opp_rotation_stats[opp].pf` / `pf_rz` (aggregate.py `_pf_raw()`;
percentages worked out on the page like compute_scout_rotation_stats does). So the Season filter now also changes the
team strip / rotation cards (before, those always showed every season). `setting.files` entries carry `side` and
`vs`. PDFs list the matches used. Harness: 'scout files consistency' (all files summed == precomputed, normal + red
zone) and views scout_UCSD_files2 / _players / _setmap / _none, pdf_scout_team_files2. Same in the engine template.

### Scouting serve plan (4th report, Nov 29, 2026)
Fourth view in the scouting switch: Team report | Player scouting | Setter locations | Serve plan (`scoutView` =
'serve', `#scout-view-serve`, `buildScoutServePlan(name)`; code block "SCOUTING: SERVE PLAN" before `_stRotTables`).
Coach dashboard and player portal (scout_app.html). Built only from their serve-receive rows
(`opp_rotation_stats[opp].players.oth` R rows), so no aggregate.py change; follows the Season, Matches checklist
(`scFileOk`) and red zone (`scRZ()`, r[8]) filters.
- Score (`svpStats`): first-ball sideout after his pass (kill on their first attack), pulled toward the team rate
  (+10 serves at the team rate), minus half his pass-error (ace) rate. Lower = better target.
- Per rotation: target = passer + serve type (jump spin Q / float M,H via `svpGroup`) with 5+ serves and the lowest
  score; zone = where that passer passed worst (3+ passes); backup = 2nd; avoid = worst (3+ candidates). Court
  `svpCourt()` = their court from our side, net at the bottom (`SVP_ROWS` 1 6 5 / 9 8 7 / 2 3 4).
- Top strip: pass avg vs spin / vs float / total + plan (lead with spin or float). "Who to serve" chart =
  passers with 10+ passes, sideout vs spin / vs float (`svpPasserChart`). "Our servers" (`svpOurServers`, coach
  only: returns null when `window.SCOUT_APP`) = our latest season's SQ / SM servers with 15+ serves of that type,
  ace % / error %; the "Best servers" line on each card is hidden in the portal too.
- PDF "Export serve plan to PDF" (`exportServePlanPDF`) = ONE portrait page via `_writePdf()`: `svpParts(name, true)`
  = compact strip and charts (top 5 passers, top 6 servers, thin bars) so the six rotation cards get the room.
- Harness views: scout_UCSD_serve, _serve_files2, _serve_rz, _serve_portal (fails if "Our servers" shows with
  SCOUT_APP), pdf_serve_plan. Mockup: `Volley App/mockups/serve_plan_lewis.html`. Same in the engine template.

### Team report: Attack Combinations and Scouted Files removed (Dec 29, 2026, user request)
The Team report page ends with the Setting Breakdown / Pass & Hit. Display only: `scout_index` and
`opponent_stats[opp]` combos stay in the data, and the Matches picker still lists the files. Neither section was in the PDF.
Backup: `archive/before-team-report-combos-files-removed-2026-12-29/`.

### Scouting set starts and subs (5th report, Dec 29, 2026, user request)
Shown as "The Dan Friend Dance" (user, Dec 30, 2026: Loyola's dashboard and players' page only, other teams' versions keep "Set starts and subs";
tab, PDF button and PDF title; data and code names unchanged).
Fifth view in the scouting switch: "Set starts and subs" (`scoutView` = 'starts', `#scout-view-starts`,
`buildScoutStartsTab(name)`), coach dashboard and player portal. Three cards
(`buildScoutStarts()`: Starting Rotation, Next Set, Substitutions During a Set), same filters as the other views. PDF "Export set
starts and subs to PDF" (`exportScoutStartsPDF`); `_stStartsPdf(name)` = the print version.
Taken out of the Team report and its PDF the same day (user request): it lives only in this view.
Backups: `archive/before-set-starts-tab-2026-12-29/`, `archive/before-team-report-starts-removed-2026-12-29/`.

### Serves after the other team's timeout (Dec 30, 2026, user request)
Fourth card in The Dan Friend Dance and its PDF (`_stTimeoutCard()`): the scouted team's serve right after a timeout called by the
OTHER team (user: only those) - Error / Heat / Short %, with counts, by serve type, plus all their serves to compare.
- ESTIMATE, labeled so on the page: no DVW file here has timeout lines (`*T` / `aT`; all 66 scouting files and all match files checked).
  `compute_scout_timeouts()` in aggregate.py reads the raw .dvw video clock (field 13, seconds): a 90-150 s pause before a serve by the
  scouted team after they won 2+ points in a row = the other team's timeout. Normal pause = about 22 s. In that window about 80% of the pauses follow a
  2+ run (31% of normal serves do); after a single point about half looked like other delays, so those are left out.
  First pause at 15 points in sets 1-4 = media timeout, left out.
- Error = eval `=`. Short = coded zone 2/3/4 or landing y < 67.6 (`TO_SHORT_Y`: 1 m / about 3 ft past the 10-foot line at 63.2). Heat = the rest.
- Data: `opp_rotation_stats[opp].starts.tos` = `[fi, set, server, type, eval, end, coded_end, red zone, pf, pa, pause]`, `to_files` = matches with a
  readable clock (all of them so far; others are named on the card). Raw files are found by season folder + name under `Volleyball DVW Files`.
Backup: `archive/before-after-timeout-serves-2026-12-30/`.

### Scouting list (Dec 29, 2026, user request)
"Scouting list" picker in the scouting detail header (`slPicker()`, next to Matches): which opponent players are scouted, one
list per opponent, everyone on it to start. Applies to all five views and their PDFs; Player scouting's own checklist offers
only listed players and never changes the list. Coach dashboard only (`window.SCOUT_APP` never reads or shows it).
- State `slOff[opp]` = jerseys taken OFF (so a new player in a new match is on the list), saved in localStorage
  `luc_scouting_list_v1` = that browser only. Test with `slOk(name, pn)`; `slLimited(name)`; `slBanner()` = the note under the header.
- Team totals count only listed players (user): attacks / sets -> the hitter; receives, SO%, FBSO% and the serve plan -> the
  passer; "Where the pass went from each passing zone" -> the passer; Setter locations -> the setter; subs -> either player.
  Starting rotations and set to set changes stay whole team (lineup facts) and say so on the card.
- Team strip / rotation cards: `scAgg()` adds up `slPf()` = per-player counts `pf[..].own` / `pf_rz[..].own` (aggregate.py
  `compute_scout_rotation_stats`: `a` [hitter, rot, att, k, e, bk], `r` [passer, rot, serve group, rcv, in system, first-ball
  kills, sideouts], `s` [hitter, rot, category, sets]). All players summed = the whole-team counts exactly.
Backup: `archive/before-scouting-list-2026-12-29/`.

### Opponent Pass & Hit lives in the player reports (Dec 30, 2026, user request)
NOT its own section any more, on the Team report page or in the scouting PDFs. `spPassHitTable()` shows it in each player's card
and PDF block: vs jump spin / vs float / total, passed & hit next to didn't pass, pass average (4-point scale) and Eff change.
Shown for anyone with at least 1 passed & hit swing. Follows the player-tab rotation / set type filters. `buildScoutPassHit()` (one
table for the whole team) is only used by the full offline report, which has no player reports.
Backup: `archive/before-pass-hit-in-player-reports-2026-12-30/`.

### Opponent setters' player reports show set distribution (Dec 30, 2026, user request)
- Position S only (`B.pos[pn] === 'S'`): `spSetTable()` with `spSetSitRows()` (All, FBSO, in system, #, +, !, out of system, transition) and
  `spSetRotRows()` (each rotation: all, in system, medium, out of system, transition). Columns = share of Left / Quick / Right / D-ball / BIC /
  Dump, then Eff. HIS OWN sets that were attacked (`setting.sets`), so the count is lower than the SETS tile. Season / files / red zone /
  scouting list and the player-tab filters apply; the table split by rotation (or situation) ignores that one filter.
- PDF (`.pbs`): these replace his attack by rotation / pass, passing and Pass & Hit tables (his attack total + top 5 set types and serving
  stay), so two players still fit per page. With note boxes: smaller charts, his three boxes stacked on the right.
- Dashboard card: setting tables on top; full attack tables only when he has 30+ attacks, one line otherwise.
- Player and setter map pages have 5px side padding in the PDF window so the serving chart is not cut at the edge.

### Scouting report PDF (Dec 29, 2026, user request)
"Export scouting report to PDF" in the scouting detail header (every view) = `exportScoutReportPDF()`: one PDF (and its on-screen
print preview) with the Team report, Player scouting and Setter locations, NOTHING else (user: no serve plan, no set starts and
subs). Players = those checked in Player scouting, or everyone on the scouting list when none are checked; setter maps = as set
in Setter locations. All filters and the Scouting list apply. Team pages are fitted by `_writePdf()`; player and map pages are
handed over ready-made as `tail` (`_spPdfPages()`, `_smPdfPages()`, `SP_PDF_CSS`, `SM_PDF_CSS`, shared with the single-tab PDFs,
which are unchanged). Backup: `archive/before-scouting-report-pdf-2026-12-29/`.
Front page (user, Dec 30, 2026) = the six rotation boxes of the Team report page, all on one page: `_srRotPage()` + `SR_ROT_CSS`,
handed to `_writePdf()` as `lead` (a ready-made page before a copy's fitted ones). Same numbers as `rotCard()`, so change both
together. In the note-box PDF each rotation has its own small Coach notes box (user) instead of one box for the page. In the full
report it opens the Total and the Red zone part, after the contents page. The single-tab Team report PDF does not have it.
Backup: `archive/before-rotation-front-page-2026-12-30/`.
The header button opens a menu (`srMenu()`, `srToggle()`) with three choices (user, Dec 29, 2026):
- Plain PDF = `exportScoutReportPDF()`, as above.
- PDF with note boxes = `exportScoutReportPDF(true)`: same content, blank Coach notes box on every page (players also get
  Tendencies and How we defend him). Always TWO players per page (user, Dec 30, 2026), so in this version the charts, table rows and
  boxes are smaller (`.pbn`); the plain PDF is unchanged. Backup: `archive/before-two-players-per-page-2026-12-30/`. Never pre-fill the notes. A browser cannot print typeable fields, so
  `_pdfFillScript()` draws each page as a picture and writes a small PDF with real text fields itself (no library); the
  print window then shows a Download button and "Print blank copy". Page text in that file cannot be selected. The page is
  enlarged with CSS zoom, NOT an SVG viewBox: Safari misplaces positioned boxes in a scaled SVG.
- Full report for offline use = `exportScoutFullPDF()`: contents page, then 10 copies (`SR_COPIES`): Total and Red zone, each
  with all passes, in system, out of system, FBSO, transition. Team report + Setter locations ONLY, no players (user). Rotation
  totals, receiving and Pass & Hit cannot be split by pass type, so they are only in the two all-pass copies. Empty copies are
  listed as no data. It sets the filters for each copy and puts them back after. Lewis = 43 pages.
- Backup: `archive/before-scouting-report-options-2026-12-29/`.

### Setting breakdown page of the scouting PDFs (Dec 30, 2026, user: the text was too small)
- Keep table text at about 10px on the 720px page, like the other report pages (it was 5 to 8). In the PDF only (`asParts`),
  `buildScoutSetting()` uses compact cards (`cardS`, `.stset`, `.stsum`): title + filters on one line, no frame.
- Team PDF sections can carry `nb` (Coach notes height, 104 here instead of 200) and `min` (smallest text scale): below `min`,
  `__runFit()` puts the rest on a "(continued)" page instead of shrinking. No current opponent needs it.
- "Where they passed and set from" uses the same compact cards. Its section has `solo` so it is never merged with the next page (merged, the
  text shrinks), and its short bars print 14 instead of 14% (the header says %), because the labels ran into each other.
- Scouting PDF tables have class `stt` so number headers sit over their numbers (`.data-table th` was left aligned in print).

### Scouting player tab ("Player scouting" view)
The scouting detail has a "Team report | Player scouting" switch (`scoutView`, `setScoutView()`). Player
scouting = a checklist of the opponent's players (`scoutPF.checked`), filters (rotation, set type, first ball /
transition, serve type, plus the page's Season filter) and one card per checked player (`spCard()`): attack
stats, attack by rotation / set type / pass before the set, serving by type, passing by zone (attempts, pass
rating on the dashboard's `rcvPassScale`, error %) split all serves / vs jump spin / vs float, Pass & Hit
(`spPassHitTable()`: his first-ball attacks off a set after his own pass vs when someone else passed, same
rules as the Reports card; atk rows carry passer + rally won), and two charts (`spCourt()`).
"Export checked to PDF (2 per page)" = `exportScoutPlayersPDF()`.
- Passing table "Where he passed" = three rows for the players (user, Dec 29, 2026): Left side (zone 5) / Middle (6) /
  Right side (1). `SP_RLANES`: left = 5+7+4, middle = 6+8+3, right = 1+9+2, computed from the passes themselves, so the
  rows add up to the Total. Same table on the card, in the PDF and in the portal's scouting. Serve plan / setter
  locations still use the full zones. Backup: `archive/before-three-pass-zones-2026-12-29/`.
- Team report "Set distribution by where the pass went" and "Where the pass went from each passing zone" (user, Dec 29,
  2026): where the setter set from = left / middle / right, each split on the net / off the net (`SC_SET_SPOTS`: left 4 |
  5+7, middle 3 | 6+8, right 2 | 1+9). `.sc-cross` CSS keeps the three grids side by side with no scrolling at 1440px.
  Backup: `archive/before-set-zones-three-2026-12-29/`.
- Rotation numbers in the Team report (user, Dec 30, 2026): "Rotation Breakdown - All Attacks" (page cards + PDF
  `_stRotTables()`) counts every attack; "By Rotation - Attacks Off a Set" (`buildScoutSetting()`) counts only attacks right
  after a set, so its totals are lower. Both take set percentages from the same sets (`scRotSets()`, setting.sets, dumps
  included), NOT from `rotations[r].set.by_zone` (that one credits a set to the team's next attack in the rally).
  Backup: `archive/before-rotation-labels-2026-12-30/`.
- Data: `opp_rotation_stats[opp].players` from `compute_scout_players()` (see its docstring for row layouts).
- Third view "Setter locations" (`buildScoutSetterMap()`, state `scoutMap`): their half court as the 9 DVW
  zones (seen from Loyola's side, net at the bottom: 1 6 5 / 9 8 7 / 2 3 4), each zone = the set distribution
  (Left / Quick / Right / D-ball / BIC / Dump) of sets made FROM that zone, sets + share, Eff off those sets;
  box shade = how often he sets from there. Setter checklist; Show = each setter / checked setters combined /
  whole team (`mode: 'team'`, every set by any setter, checklist ignored); rotation and pass
  filters; `exportSetterMapPDF()` = one full page per map. Set zone = `set_zone_of()` in aggregate.py (exact
  set spot `xy_s`, else code: code[9] for '~~~3' style, code[10] for '~~~24C' style). This also fixed
  setting.sets set_zone (r[7]) for ~1,600 sets that had read the wrong character.
- Lines are drawn from the exact court spots VolleyMetrics clicked: `parse_dvw.py` stores DVW fields 4/5/6 as
  `xy_s` / `xy_m` / `xy_e` (int 'yyxx', x = v % 100, y = v // 100) and the coded landing zone as `vm_end`.
  Every attack / serve is stored from the hitter's (server's) side: net y=50, far baseline ~89.5, sidelines
  ~11.5 / 88.5, his left = small x. Charts turn the court 180 degrees (x -> 100-x, y down the page): their side
  on top, Loyola's at the bottom. `xy_m` on attacks = where the ball met the block / crossed the net (blocked
  lines stop there). Check: 99.2% of in-court attack lines and 99.6% of serve lines land in the coded zone.
- Existing scout sessions in volleyball_data.json were backfilled with these fields; new files get them from the
  parser. Loyola's own charts were NOT changed (user's choice) and still use the old zone fields.

### X6 / X8 auto-correction (always on)
X6 is impossible in R4-R6 and X8 in R1-R3, so `swap_right_side()` (aggregate.py) swaps every such code
(X6 in R4-R6 -> X8, X8 in R1-R3 -> X6, start zone adjusted) for Loyola AND opponents, with no cap.
The high versions get the same rule (V6 in R4-R6 -> V8, V8 in R1-R3 -> V6). In scouting, an attack with no
X8/V8 code that only starts in zone 1/9 counts as Right (not D-ball) in R1-R3 (`atk_zone_cat(action, rot)`),
so D-balls never show in Rotation 1-3.
It uses the same rotation the pages show: match files = coded setter zone (lineup as fallback, via
`fix_right_side_typos()`), scout files = setter's lineup position. Fixes are listed in `combo_fixes`
and printed when aggregate.py runs. Rotation boxes are labeled "Rotation 1" ... "Rotation 6".

### Player tab red zone lines (Jan 1, 2027, user request)
Under each stat of a coach-dashboard player profile, a small `.pl-rz` line shows the same stat from red zone rallies only
(same definition and slices as the Reports filter). `plRedZone()` -> `plRzRun()` swaps the `rz` / `<set>rz` slices of
`dashboard_sets.json` into DATA and runs the tab's own functions, so a new stat needs no separate formula; `Z` / `ZA` /
`zl()` / `zt()` in renderPlayerDetail draw the lines. The file loads when the Player tab opens (`plRzLoad()`). Matches
only (practice files have no score): Practices shows none, Both counts matches only. Points Added uses the season's
touch values and no Competition. Left out: Competition, rank and #1 in Skill rankings, trend charts, and the one-page
player PDF (the lines would shrink its text by about a fifth). Not in the player portal. Harness view `player_<n>_rz`.
Backup: `archive/before-player-red-zone-2027-01-01/`.

### Player tab session checklist
The Player tab's session filter is a checklist (Nov 27, 2026), not a single-session dropdown: `plSessions` = null
(all sessions in view) or a Set of session ids; `plSessList` = the player's sessions for the Matches / Practices /
Both chip. Panel `#pl-sess-panel` (reuses the Reports player picker's `.pp-*` styles): All / None, a Matches and a
Practices group (group checkbox + "only"), one checkbox per session. Ticking every session goes back to null. The
whole header redraws on each tick, so `plSessOpen` / `plSessScroll` keep the panel open and scrolled. Header line
shows "X of N matches, Y of M practices selected"; the Set filter lists sets from the selected matches; the player
PDF filter line lists the sessions. The same change is in the Volley App engine template (keep them in sync).
Harness view `player_<n>_sessmix` checks a mixed selection.

### Player tab skill rankings (coach dashboard only, Nov 27, 2026)
Section "Skill rankings" (`rankSec` in renderPlayerDetail, id `pl-sec-rank`, nav "Rankings", right after Overview;
in the player PDF it's one more block on the single page). Rows: Overall = the header's Points Added rank (same
list: teammates at his position with 10+ touches), then every skill with a Points Added weight of 5%+ for his
position (`paWeightsFor(group)`), ordered by weight: Attacking = eff (K-E-BLK)/Att, Passing = pass avg on the current
pass scale, Serving = ace % minus error %, Blocking = block pts per set (stuff 1, touch 0.5, same as the tile),
Defense = digs per set (D attempts minus dig errors / sets played), Setting = eff of attacks off his sets
(`plSetterEval().raw`), Competition = Points Added competition points. Columns: Rank ("#2 of 6", ties share a rank,
#1 green / last red when 3+), His, #1 (number only), position average (pooled over real teammates; virtual players
like 7L are ranked but never in averages). Everyone with attempts in the sessions in view is ranked (no minimum, user's
choice). Never shows who is above / below. NOT in the player portal (players.html). Same patch in the engine template.

### Player tab for setters (coach dashboard only, Nov 29, 2026)
- Order for SETTERS: Overview, Rankings, Setting, Setting by rotation, then Attacking cut to ONE line (K E BLK Att
  Eff K%, shown when he has any attack). Other positions keep the full Attacking card first.
- (Nov 30: these setter sections show actual numbers; weighted setting eff is in Skill rankings only.)
- At a glance KPI tile for setters = "Setter Eff" = actual eff off his sets (`SE.raw`) + set count (user, Nov 30:
  no adjusted number in the KPI tiles; it used to be "Setter Adjusted Eff" = SE.adj). Setter EOE tile unchanged.
- Setting card (anyone with the Setting section, so liberos who set too): tiles, then "By set call" = attacks off his
  sets by set code (CALL_ORDER X5 V5 X6 V6 XP X8 X1 X2 X7, "Other / no call", Total): K E BLK Att Eff K% Share,
  "All S Eff" = every setter on that call in the same sessions / filter (eff colored via `effTone` vs that). Pass
  buttons = the Reports Setter Breakdown buckets (`plCallBkt`, `plCallBktToggle()`, `plCallKeys()`; All and FBSO
  stand alone, pass grades + Transition combine; 3-pt scale "2-point" = + and !). Data `plSetCallData(sids, setN,
  keys)`: matches = `match_rot_stats.setter_atk[setter].OVR[bucket]` (same numbers as the Reports Setter Breakdown,
  harness view `player_16_setcalls` checks every bucket), practices = `setter_tab` (b = blocked). Set filter uses
  SETS_DATA. By situation / By hitter tables unchanged below it.
- "Setting by rotation" card (`pl-sec-setrot`, nav "Rotations"): six tables (Rotation 1-6, setter in Z1/Z6/...),
  calls he set in that rotation + Other + Total, Share / K / E / BLK / A / Eff. `plSetRotData()` from
  `match_rot_stats.setter_rot[num][rot].c` (matches only, all sets; pass buttons don't apply). Practices-only view
  shows a note. Not in the player portal. Same patch in the engine template.

### Player tab weighted grading (coach dashboard only, Nov 30, 2026; one skill at a time)
The user is re-weighting skills for the coach Player tab's SKILL RANKINGS ONLY (user, Nov 30: "the only place I want
the weighted numbers is the skill rankings; the rest of the report shows actual numbers"). Every other section of
the Player tab, every other tab, the portal and Points Added show the plain numbers. In Skill rankings a weighted
skill is ranked on the weighted number and shows "before" (plain number + plain rank, `plBefore()`, SK entry
`before: pn => ...`). Config `PL_WEIGHTS` (engine: profile `metrics.player_tab_weights`, passed by `public()`).
- Pass: `plPassW(ev)` = each pass counts by its grade's weight: # 20%, + 20%, ! 20% (3-pt: 2-point), - 10%, / 20%,
  = 30%; points on the selected pass scale. Rankings Passing row only (avg = weighted over the pooled passes).
  Check: Owen Smith #19, Fall 2027 matches = 1.90 (before 2.00), #3 of 3 liberos either way.
- Setters (SETTERS group only): weighted eff = 30% eff after a 3-pt pass + 35% after a 2-pt pass (+ and !) + 5%
  after a 1-pt pass + 30% transition, over the situations he has sets in (other first ball 'o' not weighted).
  `PL_WEIGHTS.set` {'3','2','1','T'}, `plSetRows()` / `plSetEff()` (SR / SRby in renderPlayerDetail). Rankings
  Setting row only; before = his Raw Eff (`plSetterEval().raw`, same number as the Setting section). Situation =
  pass before our first set after our reception; later sets / rallies we served = transition. Data: aggregate.py
  `compute_match_rotation_stats(..., with_q=True)` -> `setter_q` rows [rot, hitter, code, situation, k, e, bk, a]
  (session['setter_q'] for matches + practices, per set in dashboard_sets match_rot_stats.setter_q).
  Check (Fall 2027 matches): #16 .418 (before .441), #20 .391 (.392), #13 .349 (.352).
- Serving (Nov 30, user formula): Serve Score = (1.1 x ERR + SRM x SR - 2.5 x ACE) / ATT with SRM = 0.3 x ATT and
  SR = average serve rating (per serve: error 5, receiving team's pass # 4, + 3, ! 3, - 2, / 1.5, ace 1); SRM
  cancels, so = 1.1 x err rate + 0.3 x avg SR - 2.5 x ace rate. LOWER IS BETTER: SK entry `low: true` ->
  `rankLow`, #1 column = min. Before = ace % minus error % (old ranking, higher better, `bfmt`). Page:
  `plServeScore(q)`, `A.srvq` summed in plAggregate from player_session `srv_q` = [serves, aces, errors, rating
  points]. aggregate.py `serve_ratings(actions, side)`: pass = first reception by the other side after the serve
  and before the next serve (matches and practices); no pass coded -> from the serve code (+ 2, ! 3, - 4, / 1.5,
  else 3); attached per session and per set (luc_player_store); never copied to virtual players.
  Check (Fall 2027 matches): #27 Klein 0.817 (#1 of 4 middles, before #2), #22 Anderson 0.841, #24 DesLauriers
  0.880, #2 Winokur 1.102, #16 Smits Van Oyen 1.187. Rankings only; nothing else on the page changed.
- Attacking by position (Nov 30, Skill rankings Attacking row only; before = plain (K - E - BLK) / Att, rank on
  the weighted): `PL_WEIGHTS.atk` = OUTSIDES 3-pt pass 10%, 2-pt 25%, 1-pt 15%, BIC 25%, transition 25%; MIDDLES
  3-pt 30%, 2-pt 40%, transition 30%; OPPOSITES 3-pt 10%, 2-pt 20%, 1-pt 20%, D-ball 25%, transition 25%. User
  answers: BIC (XP + VP) / D-ball (X8 + V8) are their own bucket in ANY situation (first ball or transition) for the
  position that has that weight; middles' attacks after a 1-pt pass (and everyone's after another grade 'o') are
  left out of the weighted number. Setters / liberos keep the plain Attacking row. `plAtkW(atkq, group)`,
  `plAtkHow(group)`; plAggregate sums player_session `atk_q` = {'phase|class': [k, e, bk, a]} from aggregate.py
  `attack_situations()` (phase = our reception grade for our first attack after it, else 'T', rallies cut at
  each serve like Points Added; class bic / db / x; sessions + per set, all attacks counted). Check (Fall 2027
  matches): #27 Klein .676 (before .635), #2 Winokur .502 (.346, #2 of 4 before #4: only 4 attacks after a
  2-pt pass carry 40%), #22 Anderson .273 (.403), #24 DesLauriers .436 (.429), #9 Chacinski .330 (.423).
- Serve Score everywhere (Nov 30, user: "the go to number"): last, bold column of every serving table on the coach
  dashboard, 2 decimals, lower = better, header tooltip explains it: S&R tab serve tables (all / float / topspin,
  `srvQOf(ps, sKey)` -> srv_q / srv_qt.Q / srv_qt.M), Reports Serve & Receive sheet (players, group and team
  totals; also Team = Opponent and per set), Reports Match overview Serving (SRV SCORE), Rotation overview (end of
  the serving group, from `rotation_srv[rot].sr`), Team tab season / period table (after Srv Err%, `bucketSrvQ`),
  Player tab Serving card. Helpers `addSrvQ()`, `fmtSrvScore()`. Data: aggregate.py `serve_ratings()` returns
  {'' (all), 'Q', 'M'} per server -> `attach_srv()` (srv_q + srv_qt) on player_session, per-set store and opponent
  store; `add_srv()` sums into player_season; `rotation_srv` entries carry 'sr' (rating points). Check: team Fall
  2027 matches 0.98 in both the Serve & Receive sheet and the rotation overview total. Not added: KPI cards and
  scouting (opponent) serving (ask before adding).
- History: the weighted numbers were first shown across the whole Player tab (tiles, Passing card, setter tables)
  and taken back out the same day; harness views outside the rankings section are identical to before the weighting.

### Coaches' weighting cheat sheet (coach dashboard only, Nov 30, 2026)
"Weighting cheat sheet" button in the Player tab header (next to "Export player report") -> `exportWeightCheatSheet()`
opens ONE printable Letter portrait page (`_wcsHtml(dateStr)`, auto print like the other print windows, `window.__noPrint`
skips it): 1. share of each player's score by position (`DATA.pa_weights`, bold = 5%+ = a Skill rankings row, maroon =
biggest), 2. how each ranked skill is measured: Attacking by position (`PL_WEIGHTS.atk`), Passing by grade
(`PL_WEIGHTS.pass`, 3-pt / 4-pt points, "counts as" vs a #), Setting (`PL_WEIGHTS.set`), Serve Score formula + serve
rating table, Not weighted (blocking, defense, competition), plus a "how ranks work" footer. Built from the live
settings, so a weight change shows up on the sheet automatically. `fitPage()` shrinks it (CSS zoom) only if taller than
980px (measured 904px). Engine: same code, title = `TEAM_PROGRAM` (engine-only line `const prog = TEAM_PROGRAM;`).
Harness view `pdf_weight_cheatsheet`. If the serve rating points in aggregate.py `serve_ratings()` change, update the
sheet's `srvRows` too (they're text there).

### Coach-only virtual players (Jake Read 2.0)
`VIRTUAL_PLAYERS` in `aggregate.py` adds `7L` = "Jake Read 2.0", a libero-only copy of #7 (Fall 2027 only):
only R/RM/RQ/D/F/E skills (and R/D/E/X Points Added touches) are copied, he's in the LIBEROS group, and
`DATA.virtual_players` tells the dashboard to show his rows but leave him out of EVERY team and
position-group total (JS helper `isVirt(pnum)`). Any new code that sums players into a team/group total
must skip `isVirt(...)` players. The player portal never creates a login for virtual players.
The real #7 Jake Read stays an outside hitter with all his data.

### Player portal (players.html)
`build_player_portal.py` (run automatically by `rebuild.py`, or by hand after the rebuild above) writes one
locked file per current-roster player to `player_data/<id>.json` plus `player_data/roster.json`.
`players.html` contains NO stats; a player picks their name, enters their password, and only their own file is
unlocked in the browser. Hitters see only their own numbers (attack-by-setter shows setter names only);
setters additionally get their full distribution by hitter, and their Rotation tab shows the team's attack by
rotation on balls they set (`match_rot_stats.setter_rot` from `aggregate.py`) instead of their own attacks.
- Passwords: `private/player_passwords.json` + `private/Player Passwords.csv`. `private/` is git-ignored —
  **never commit or push it, never paste passwords into code or the repo.**
- New roster players get a password automatically; existing ones never change.
  Reset one: `python3 build_player_portal.py --reset "Player Name"`.
- Push `players.html` and `player_data/` alongside `dashboard.html`.
- Sections follow what the player really does (`roleTotals()` / `does(skill)` in players.html: his season totals,
  matches + practices, all sessions; needs 30 attacks / passes / serves, 15 blocks / digs / free balls). No
  "Attack" tabs or "Expected vs Actual" (own swings) for setters / liberos, no Reception or Pass & Hit for
  non-passers, no block card for players who barely block; KPI tiles and Trend by Month columns follow the same
  rule (empty months dropped, setters get a Sets column). Rotation tables say they are matches only.
- Practices in the portal's pass-quality filters (Setter Breakdown / Attack by Setter phases): practice files have
  no rally markers, so aggregate.py cuts them into rallies (`practice_rallies()`: new rally at each serve and
  after each rally-ending action) and runs the same setter -> hitter -> bucket logic as matches. The result goes
  to `portal_extra.json` (`setter_atk_q`, git-ignored, NOT in dashboard_data so dashboard.html stays small);
  build_player_portal.py uses it instead of the bucket-less `setter_attacks` for practices. The coach
  dashboard's Reports setter breakdown still uses match data only (match_rot_stats).
- Sections by role (`does()` in players.html): a skill shows once he has 30 touches in the chosen season (15 for
  blocks / digs / free balls), except serving (everyone) and passing (outsides + liberos), which show from the first
  touch (user, Jan 1, 2027: new seasons start small). Backup: `archive/before-early-season-passing-2027-01-01/`.
- Portal PDF printouts (`exportPortalPDF`, Nov 30, 2026: "more readable"): bigger base text (tables 11.5px, headers
  9px, titles / KPIs up too) and no squeezing: a report prints at 90%+ of that size (`MIN_S`) and continues on the
  next page(s) as "Report (cont.)" when it doesn't fit; small reports are capped at 130% (`MAX_S`, was 220%);
  reports share a page only at 95%+; a report's last 1-2 small blocks stay with it if everything fits at 85%+;
  a page turns sideways when upright would shrink the text. Coach dashboard Player tab report PDF NOT changed
  (user: only the players' site). Advanced always prints on ONE page (`ONE_PAGE`); `.note` / `.foot-note` wrap at
  600px in the printout (a long explanation line used to stretch the Points Added card so wide that Advanced went
  sideways and split). Checked on 8 players (OH, L, S, OPP, MB): Advanced = one upright page each.
  Test without passwords: a copy of build_player_portal.py with encrypt() = identity writing to /tmp, then the
  portal script in node with a stub DOM capturing the window.open() document (see the Nov 30 session).
- Opponent scouting in the portal ("My stats | Opponent scouting" switch): the coach dashboard's whole scouting
  section (Team report, Player scouting, Setter locations, Red zone, PDFs) runs in an iframe.
  `build_player_portal.py` writes `player_data/scouting.json` (scouting-only copy of dashboard_data via
  `build_scouting()`: opponent_stats, opp_rotation_stats, scout_index + `eff_base`; every other key empty),
  locked with a random shared key in `private/scout_key.txt` (never commit); that key is put in every player's
  own locked file (`payload.scout_key`). It also copies `dashboard_template.html` -> `scout_app.html` (code
  only, no data). players.html `openScouting()` unlocks the data, fills `__DASHBOARD_DATA__` and sets
  `window.SCOUT_APP` -> the template's `scoutAppInit()` (instead of `init()`) shows only the scout tab and the
  `html.scout-app` CSS hides the coach gate, header and nav. Push `scout_app.html` too.

## Print windows: no extra blank page in Safari (Dec 20, 2026)
Every print window (`_writePdf`, `_playerPdfHtml`, `_wcsHtml`, `exportScoutPlayersPDF`, `exportSetterMapPDF`,
players.html `exportPortalPDF`) has `@media print{html{min-width:750px}}` (745px for the cheat sheet, .35in margins)
next to its `@page` rule. Why: Safari/WebKit prints a 720px-wide page at 1.25+ px per pt, so a Letter page holds only
~945px and the 960px sheets ran ~15px over -> every page got a trailing (blank / footer-only) page. The wider print
layout makes WebKit shrink ~4% more so each sheet fits; Chrome is unchanged (its page is 758px wide, renders are
pixel-identical). `.pg:last-child` -> `.pg:last-of-type` (the closing <script> made :last-child never match).
Do NOT make the sheets taller than 720x960 or remove these rules. Test: Swift WKWebView print tool (Dec 20 session)
counts pages: before 2/2/16/12/2/4 (player, reports, scout players, team, serve plan, setter map), after 1/1/8/6/1/2.
Backup: `archive/before-pdf-blank-page-2026-12-20/`.

## Publishing and rollback (user rules, Dec 16, 2026)
- Publish every change when it is done (replaces "push only after he has seen it"): make the change, rebuild, run
  the checks, then commit and push without waiting for his review, and tell him what changed.
- EXCEPTION: when he asks for an example / preview / "what it would look like" first, do NOT push. Build it locally,
  show him (preview: double-click "Upload DVW.command", then http://127.0.0.1:8765/preview/dashboard.html, or
  screenshots), and push only after he says go.
- Always keep a version to go back to: before changing files, copy them to `archive/before-<change>-<date>/`
  (git-ignored, local) and commit + push each change as its own commit (so `git revert <commit>` undoes it).
  Tell him where the backup is.

To push to GitHub (must be done from terminal, not sandbox — git lock issues):
```bash
cd "/Users/thomasshaffer/Desktop/Volleystation Files/DVW Project/LUC Volleyball"
rm -f .git/HEAD.lock .git/index.lock
git add -A && git commit -m "..." && git push
```

---

## DVW / Volleymetrics Attack Code Format

VM format: `code[8]='~'`, then:
- `code[9]` = start zone (digit)
- `code[10]` = start sub-zone (digit 1–9, 3×3 grid within zone)
- `code[11]` = direction letter (A/B/C/D)
- `code[12]` = height letter
- `code[13]` = end zone (digit)

Sub-zone letters (A–D) apply to serve landing zones (2×2 quadrant grid).

**Correction (verified Nov 2026 against the court coordinates):** in VM attack codes `code[10]` is the END
(landing) zone 1-9 (zones 7/8/9 included), `code[11]` its sub-zone letter, `code[12]` the attack type
(H hard / T tip / P soft) and `code[13]` the NUMBER OF BLOCKERS (0-4), not the end zone. The layout above is
what the Loyola charts still use (left unchanged on purpose). New code should use `vm_end` / `xy_*` instead.

Evaluation codes for attacks: `#`=kill, `=`=error (out/net), `/`=blocked, `+`=positive/in-play, `-`=negative/in-play.

---

## Zones

- Zones 1–6 = standard court zones (front row 4/3/2, back row 5/6/1)
- Zones 7/8/9 = exist on LUC's side only (back-row attack starts, serve origins) — **do NOT appear in ZONE_DST** (attacks never land in extended zones)
