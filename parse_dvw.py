#!/usr/bin/env python3
"""
DVW Parser for Loyola University Chicago Volleyball Analytics Dashboard
Parses DataVolley 2.0 .dvw files into structured JSON.

Schema is intentionally forward-compatible: fields that aren't yet coded
in older files (setter calls, rotation, zones) will simply be null/empty
and will populate automatically as future files grow richer.

Usage:
    # Parse one folder of Loyola practice/match files:
    python3 parse_dvw.py "Fall 2025/*.dvw" --season "Fall 2025"

    # Parse scout files (opponent data):
    python3 parse_dvw.py "Spring 2026 Scout/*.dvw" --scout

    # All above write to volleyball_data.json by default (cumulative/deduplicated).
"""

import re
import sys
import json
import os
import glob
import difflib
import argparse
from datetime import datetime
from collections import Counter

# ─── Lookups ───────────────────────────────────────────────────────────────────

SKILLS = {
    'S': 'Serve',
    'R': 'Reception',
    'E': 'Set',
    'A': 'Attack',
    'B': 'Block',
    'D': 'Dig',
    'F': 'Freeball',
    'O': 'Freeball',
}

EVALUATIONS = {
    '#': 'Perfect',
    '+': 'Positive',
    '/': 'Half',
    '-': 'Negative',
    '=': 'Error',
    '!': 'Overpass',
    '~': 'Unknown',
}

EVAL_SCORE = {
    '#': 3, '+': 2, '/': 1, '-': 0, '=': -1, '!': None, '~': None,
}

# Setter call codes → labels (from [3SETTERCALL] section, also hard-coded as fallback)
DEFAULT_SETTER_CALLS = {
    'K1': 'Front Quick',
    'K2': 'Back Quick',
    'K7': 'Shoot/Gap',
    'KC': 'Quick in 3',
    'KM': 'Shifted to 2',
    'KP': 'Shifted to 4',
    'KE': 'No First Tempo',
    'KD': 'Slide',
}

# ─── Filename → date inference ─────────────────────────────────────────────────

def infer_date_from_filename(filename, season_label):
    """
    Try to extract a date from common filename patterns:
      YYYY-MM-DD ...     → ISO date (highest priority; used by Volleymetrics exports)
      M-D.dvw            → use season year for context
      M-D-YY.dvw         → explicit 2-digit year
      M-DD-YY.dvw        → same
      M-DD-YY(AM).dvw    → same, with suffix
      LUC vs TEAM.dvw    → no date in name; rely on file content
      TeamN.dvw          → scout file; rely on file content
    Returns ISO date string or None.
    """
    stem = os.path.splitext(filename)[0]

    # ISO date anywhere in filename (e.g. "&2026-05-03 765748 CSULB-LUC(VM).dvw")
    iso_m = re.search(r'(\d{4})-(\d{2})-(\d{2})', stem)
    if iso_m:
        try:
            return datetime(int(iso_m.group(1)), int(iso_m.group(2)), int(iso_m.group(3))).strftime('%Y-%m-%d')
        except ValueError:
            pass

    # Strip suffixes like (AM), (1), (2)
    stem_clean = re.sub(r'\s*\(.*\)\s*$', '', stem).strip()

    # Pattern: M-D-YY  or  MM-DD-YY
    m = re.fullmatch(r'(\d{1,2})-(\d{1,2})-(\d{2})', stem_clean)
    if m:
        month, day, yy = int(m.group(1)), int(m.group(2)), int(m.group(3))
        year = 2000 + yy
        try:
            return datetime(year, month, day).strftime('%Y-%m-%d')
        except ValueError:
            pass

    # Pattern: M-D  (no year — infer from season_label)
    m = re.fullmatch(r'(\d{1,2})-(\d{1,2})', stem_clean)
    if m and season_label:
        month, day = int(m.group(1)), int(m.group(2))
        year_m = re.search(r'(\d{4})', season_label)
        if year_m:
            year = int(year_m.group(1))
            # Spring = Jan–May; Fall = Aug–Dec. If month doesn't match season,
            # the year might be off by one (e.g. "Spring 2026" with Dec 28 = 2025).
            is_spring = 'spring' in season_label.lower()
            is_fall = 'fall' in season_label.lower()
            if is_spring and month >= 8:
                year -= 1   # Dec/Jan in a "Spring 20XX" season = prior year
            if is_fall and month <= 5:
                year += 1   # shouldn't happen, but safety net
            try:
                return datetime(year, month, day).strftime('%Y-%m-%d')
            except ValueError:
                pass

    return None


def infer_session_type(filename, is_scout=False):
    """Classify a file as practice, match, or scout based on its name."""
    if is_scout:
        return 'scout'
    if re.search(r'\bvs\b', filename, re.IGNORECASE):
        return 'match'
    # Volleymetrics export pattern: "&YYYY-MM-DD 765748 TEAM-TEAM(VM).dvw"
    # Detected by "(VM)" suffix or 6-digit numeric ID between date and team names
    if re.search(r'\(VM\)', filename, re.IGNORECASE):
        return 'match'
    if re.search(r'\d{4}-\d{2}-\d{2}\s+\d{5,7}\s+', filename):
        return 'match'
    # Scout-style short names: "NKU1", "Pepp3", "UCSD2" etc.
    if re.match(r'^[A-Za-z]{2,6}\d?\.dvw$', filename):
        return 'scout'
    return 'practice'


# Standard file name given by the upload page / Downloads watcher: "LOY vs UCLA (3-23).dvw", a second match
# between the same teams on the same day gets " (2)". The teams and the year are read from the file itself.
STD_NAME = re.compile(r'^(.+?) vs (.+?) \((\d{1,2})-(\d{1,2})\)(?: \((\d+)\))?$', re.IGNORECASE)


def std_name_month_day(filename):
    """(month, day) from a standard file name, or None."""
    m = STD_NAME.match(os.path.splitext(os.path.basename(filename))[0].strip())
    if not m:
        return None
    mo, d = int(m.group(3)), int(m.group(4))
    return (mo, d) if 1 <= mo <= 12 and 1 <= d <= 31 else None


def date_with_month_day(raw, month_day, season_label=None):
    """The date inside the file read so that it matches the month/day in the file name (picks between
    DD/MM/YYYY and MM/DD/YYYY); if neither fits, the name's month/day with the file's (or season's) year."""
    years = []
    for fmt in ('%d/%m/%Y', '%m/%d/%Y'):
        try:
            dt = datetime.strptime((raw or '').strip(), fmt)
        except ValueError:
            continue
        if (dt.month, dt.day) == month_day:
            return dt.strftime('%Y-%m-%d')
        years.append(dt.year)
    if not years and season_label:
        y = re.search(r'(\d{4})', season_label)
        if y:
            yr = int(y.group(1))
            years.append(yr - 1 if 'spring' in season_label.lower() and month_day[0] >= 8 else yr)
    for yr in years:
        try:
            return datetime(yr, month_day[0], month_day[1]).strftime('%Y-%m-%d')
        except ValueError:
            pass
    return None


def infer_opponent_from_filename(filename):
    """
    Extract opponent team abbreviation from scout/match filenames.
    'NKU3.dvw' → 'NKU'
    'LUC vs DU.dvw' → 'DU'
    'LMV vs UCLA.dvw' → 'UCLA'
    """
    stem = os.path.splitext(filename)[0].strip()
    # "X vs Y" pattern
    m = re.search(r'\bvs\s+(.+)$', stem, re.IGNORECASE)
    if m:
        return m.group(1).strip()
    # Scout style: letters + optional digit  (NKU1, UCSD3, Pepp2, Quincy)
    m = re.match(r'^([A-Za-z]+)\d*$', stem)
    if m:
        return m.group(1).strip()
    return None


def infer_coding_version(season_label):
    """
    Return a coding detail level string based on the season.
    Older seasons have sparser coding (fewer zones, no setter calls).
    This lets the dashboard show/hide fields appropriately.
    """
    if not season_label:
        return 'basic'
    label = season_label.lower()
    if 'fall 2025' in label or 'spring 2025' in label:
        return 'basic'       # Early seasons — limited zone/setter coding
    if 'fall 2026' in label:
        return 'standard'    # Improving — more zones added
    if 'spring 2026' in label:
        return 'standard'    # Current season — richer coding
    return 'basic'


# ─── Section parsers ───────────────────────────────────────────────────────────

def parse_date(raw):
    """Parse date string — tries DD/MM/YYYY (DataVolley standard) then MM/DD/YYYY (Volleymetrics export).
    If the first successful parse yields a future date, the alternate format is tried instead."""
    raw = raw.strip()
    today = datetime.today().strftime('%Y-%m-%d')
    candidates = []
    for fmt in ('%d/%m/%Y', '%m/%d/%Y'):
        try:
            candidates.append(datetime.strptime(raw, fmt).strftime('%Y-%m-%d'))
        except ValueError:
            pass
    if not candidates:
        return raw or None
    # Prefer any candidate that is not in the future; fall back to first if all are future
    for c in candidates:
        if c <= today:
            return c
    return candidates[0]


def fit_date_to_season(d, season_label):
    """A "Spring YYYY" file dated June-November whose day and month swap to January-May was read the wrong way round
    (02/07/2026 = Feb 7, not July 2): return the swapped date. Anything else is returned unchanged."""
    m = re.match(r'(\d{4})-(\d{2})-(\d{2})$', d or '')
    if m and (season_label or '').startswith('Spring ' + m.group(1)) and 6 <= int(m.group(2)) <= 11 and 1 <= int(m.group(3)) <= 5:
        return '%s-%s-%s' % (m.group(1), m.group(3), m.group(2))
    return d


def parse_players(lines):
    """Parse [3PLAYERS-H] or [3PLAYERS-V] block → dict keyed by player number.
    Also captures starting positions per set: parts[3..6] = set 1-4 starting position (1-6, or '*'=libero, ''=bench).
    """
    players = {}
    for line in lines:
        parts = line.split(';')
        if len(parts) < 11:
            continue
        try:
            number = int(parts[1])
        except ValueError:
            continue
        last  = parts[9].strip()
        first = parts[10].strip()
        role     = parts[12].strip() if len(parts) > 12 else ''
        pos_code = parts[13].strip() if len(parts) > 13 else ''
        # Starting positions per set (sets 1-4 in parts[3..6])
        start_pos = {}
        for si in range(4):
            raw = parts[3 + si].strip() if len(parts) > 3 + si else ''
            if raw and raw != '*':
                try:
                    start_pos[si + 1] = int(raw)  # set number → court position (1-6)
                except ValueError:
                    pass
        players[str(number)] = {
            'number':        number,
            'last_name':     last,
            'first_name':    first,
            'name':          f"{first} {last}".strip(),
            'is_libero':     role == 'L',
            'position_code': pos_code,   # 1=Libero, 2=Outside, 3=Opposite, 4=Middle, 5=Setter (confirmed 2026-09-11)
            'start_pos':     start_pos,  # {set_num: court_position}
        }
    return players


def build_set_lineup(players, set_num):
    """Return [jersey_pos1, jersey_pos2, ..., jersey_pos6] for a given set number.
    Returns None if fewer than 6 starters have starting position data for that set.
    """
    pos_to_jersey = {}
    for jersey_str, p in players.items():
        pos = p.get('start_pos', {}).get(set_num)
        if pos and 1 <= pos <= 6:
            pos_to_jersey[pos] = int(jersey_str) if jersey_str.isdigit() else None
    if len(pos_to_jersey) < 6:
        return None
    return [pos_to_jersey.get(i) for i in range(1, 7)]


def derive_opp_rotation(opp_lineup_now, opp_start_lineup):
    """Given the current away-team lineup and the set-start lineup,
    compute the rotation number (1-6) by finding how many times they've rotated.
    The player in position 1 (opp_lineup_now[0]) tells us which starting position
    is now at position 1, from which we derive rotation count.
    Returns None if data is insufficient.
    """
    if not opp_lineup_now or not opp_start_lineup or len(opp_start_lineup) < 6:
        return None
    p1 = opp_lineup_now[0]
    if p1 is None:
        return None
    try:
        j = opp_start_lineup.index(p1)
    except ValueError:
        return None
    return (6 - j) % 6 + 1


def parse_attack_combos(lines):
    """Parse [3ATTACKCOMBINATION] block → dict keyed by combo code."""
    combos = {}
    for line in lines:
        parts = line.split(';')
        if len(parts) < 5:
            continue
        code = parts[0].strip()
        name = parts[4].strip()
        if code:
            combos[code] = name
    return combos


def parse_setter_calls(lines):
    """Parse [3SETTERCALL] block → dict keyed by call code."""
    calls = dict(DEFAULT_SETTER_CALLS)
    for line in lines:
        parts = line.split(';')
        if len(parts) < 3:
            continue
        code = parts[0].strip()
        name = parts[2].strip()
        if code and name:
            calls[code] = name
    return calls


def parse_scout_code(code):
    """
    Parse a DataVolley 2.0 scout action code.

    Fixed positions (0-indexed in code string):
      0     : team side (* = home, a = away)
      1-2   : player number (2-digit, zero-padded)
      3     : skill (S R E A B D F O)
      4     : technique
      5     : evaluation (# + / - = ! ~)
      6-7   : combination code (2 chars) or ~~
      8+    : zone / direction info (variable; grows richer with coding detail)

    Returns a dict. Unknown/empty fields are None.
    Future fields (rotation, setter_call_code) are present as None placeholders.
    """
    if len(code) < 4:
        return None

    result = {
        'team_side':     'home' if code[0] == '*' else 'away',
        'player_num':    code[1:3],
        'skill_code':    code[3] if len(code) > 3 else '~',
        'technique':     code[4] if len(code) > 4 else '~',
        'evaluation':    code[5] if len(code) > 5 else '~',
        'combo_code':    None,
        'start_zone':    None,   # main zone attack was called from (1-9)
        'start_subzone': None,   # sub-zone digit within start zone (VM format)
        'end_zone':      None,   # main zone where ball landed (1-9)
        'end_subzone':   None,   # sub-zone letter within end zone (A-D, VM format)
        'direction':     None,   # attack direction (A/B/C/D in VM; H/B/C in older)
        'num_blockers':  None,
    }

    # Combination code (chars 6-7)
    if len(code) > 7:
        combo = code[6:8]
        result['combo_code'] = None if '~' in combo else combo

    # Parse zone / direction info from the remainder (char 8+)
    rest = code[8:] if len(code) > 8 else ''
    rest_stripped = rest.replace('~', '')

    # Volleymetrics (VM) zone encoding: code[8]='~', code[9:11] are two digits.
    # Different skill types use different layouts after code[8]:
    #
    #   Serve/Reception: ~[origin_digit][end_digit][sub_letter]~~~...
    #     code[9]  = serve origin zone digit (9=back-right, 7=back-left, 6/8=back-mid)
    #     code[10] = end zone digit → maps to main zone via VM_ZONE_MAP
    #     code[11] = sub-zone letter (A-D) within end zone
    #
    #   Attack:          ~[sz][ss][dir][ht][ez]~...
    #     code[9]  = start zone (main zone 1-9)
    #     code[10] = start sub-zone digit (position within zone)
    #     code[11] = direction letter (A=angle, B=line, C=cross, D=deep)
    #     code[12] = height/tempo letter
    #     code[13] = end zone digit (where ball lands on opponent court)

    # Maps VM end-zone second digit → main zone (1=back-right, 5=back-left, 6=back-mid)
    _VM_ZONE_MAP = {'1':'1','9':'1','2':'1', '5':'5','7':'5','4':'5', '3':'6','6':'6','8':'6'}
    # Maps VM serve-origin first digit → approximate server position on their side
    _SRV_ORIGIN_MAP = {'9':'1','1':'1','2':'1', '7':'5','5':'5','4':'5', '6':'6','3':'6','8':'6'}

    skill = result.get('skill_code', '')
    if (len(code) > 10 and code[8] == '~'
            and code[9].isdigit() and code[10].isdigit()):
        # ── VM format ────────────────────────────────────────────────────────
        if skill in ('S', 'R'):
            # Serve/reception: origin + end zone + sub-zone letter
            result['start_zone'] = _SRV_ORIGIN_MAP.get(code[9], code[9])
            result['end_zone']   = _VM_ZONE_MAP.get(code[10], code[10])
            if len(code) > 11 and code[11].isalpha():
                result['end_subzone'] = code[11]   # letter A-D
        elif (skill == 'A' and len(code) > 13
              and code[11].isalpha() and code[12].isalpha()
              and code[13].isdigit()):
            # Attack: full 5-char zone block
            result['start_zone']    = code[9]
            result['start_subzone'] = code[10]     # digit within start zone
            result['direction']     = code[11]     # true direction (A/B/C/D)
            # code[12] = height/tempo — not stored separately
            result['end_zone']      = code[13]
        else:
            # Other skill in VM format (blocks, digs, etc.) — generic fallback
            dir_match = re.search(r'([A-Z])(\d)', rest_stripped)
            if dir_match:
                result['direction'] = dir_match.group(1)
                result['end_zone']  = dir_match.group(2)
                pre_dir = rest_stripped[:dir_match.start()]
                zones = re.findall(r'\d', pre_dir)
                if zones:
                    result['start_zone']   = zones[0]
                    result['num_blockers'] = int(zones[1]) if len(zones) > 1 else None
    else:
        # ── Non-VM (practice/internal) format ────────────────────────────────
        # Direction + end zone: uppercase letter followed immediately by digit
        dir_match = re.search(r'([A-Z])(\d)', rest_stripped)
        if dir_match:
            result['direction'] = dir_match.group(1)
            result['end_zone']  = dir_match.group(2)
            pre_dir = rest_stripped[:dir_match.start()]
            zones = re.findall(r'\d', pre_dir)
            if zones:
                result['start_zone']   = zones[0]
                result['num_blockers'] = int(zones[1]) if len(zones) > 1 else None
        else:
            # Trailing digit = end zone (simple serve/reception codes)
            zone_match = re.search(r'(\d+)$', rest_stripped)
            if zone_match:
                result['end_zone'] = zone_match.group(1)

    return result


# ─── Main file parser ──────────────────────────────────────────────────────────

def _dv_coord(fields, i):
    """DVW court coordinate (fields 4/5/6 = start / mid / end click): 4-digit 'yyxx' on a 100 x 101 grid,
    '-1-1' or blank when missing. Returned as the raw int (x = v % 100, y = v // 100) or None.
    In VolleyMetrics files every skill is stored from the acting team's view (hitter/server near y=0-50,
    net at y=50, far baseline ~y=89.5, sidelines ~x=11.5 / 88.5)."""
    if len(fields) <= i:
        return None
    v = fields[i].strip()
    return int(v) if v.isdigit() else None


def parse_dvw(filepath, season=None, session_type=None, is_scout=False):
    """
    Parse a single .dvw file into a session dict.

    The returned dict follows the canonical schema; fields not yet present
    in the file's coding level are null (not absent), keeping the schema stable
    across all seasons.
    """
    with open(filepath, 'r', encoding='utf-8', errors='replace') as f:
        content = f.read()

    filename    = os.path.basename(filepath)
    parent_dir  = os.path.basename(os.path.dirname(filepath))

    # ── Season label ────────────────────────────────────────────────────────
    season_label = season
    if not season_label:
        if re.search(r'(fall|spring)\s*\d{4}', parent_dir, re.IGNORECASE):
            season_label = parent_dir.strip()
    if not season_label:
        season_label = 'Unknown Season'

    # ── Session type ────────────────────────────────────────────────────────
    # Always run infer_session_type first so VM match files are never
    # mis-classified as practice even when --type practice is passed.
    inferred_type = infer_session_type(filename, is_scout=is_scout)
    if session_type and inferred_type != 'match':
        inferred_type = session_type

    # ── Opponent (for match/scout files) ────────────────────────────────────
    std_md = std_name_month_day(filename)     # standard name: opponent comes from the teams in the file
    opponent = infer_opponent_from_filename(filename) if inferred_type in ('match', 'scout') and not std_md else None
    # If filename gave no opponent but we have team names, derive from teams section
    # (Volleymetrics filenames don't follow the "vs" convention)

    # ── Coding detail level ─────────────────────────────────────────────────
    coding_version = infer_coding_version(season_label)

    # ── Split file into named sections ──────────────────────────────────────
    sections = {}
    current_section = None
    current_lines   = []

    for raw_line in content.splitlines():
        line = raw_line.strip()
        if line.startswith('[3') and line.endswith(']'):
            if current_section:
                sections[current_section] = current_lines
            current_section = line[1:-1]
            current_lines   = []
        elif current_section and line:
            current_lines.append(line)
    if current_section:
        sections[current_section] = current_lines

    # ── [3MATCH] ────────────────────────────────────────────────────────────
    match_date = None
    match_time = None
    team_name  = 'Loyola University Chicago'

    # ISO date in filename takes highest priority (unambiguous; used by Volleymetrics exports
    # whose section date may use MM/DD vs DD/MM ambiguously).
    filename_iso_date = infer_date_from_filename(filename, season_label) if re.search(r'\d{4}-\d{2}-\d{2}', filename) else None

    match_lines = sections.get('3MATCH', [])
    if match_lines:
        parts = match_lines[0].split(';')
        if parts and parts[0].strip():
            match_date = parse_date(parts[0])
        if len(parts) > 1 and parts[1].strip():
            match_time = parts[1].strip()
        # Season from file content only used as fallback
        if len(parts) > 3 and not season_label:
            season_label = parts[3].strip() or season_label

    # ISO date from filename overrides ambiguous section date
    if filename_iso_date:
        match_date = filename_iso_date
    elif std_md:
        raw_d = match_lines[0].split(';')[0] if match_lines else ''
        match_date = date_with_month_day(raw_d, std_md, season_label) or match_date
    elif not match_date:
        match_date = infer_date_from_filename(filename, season_label)
    match_date = fit_date_to_season(match_date, season_label)

    # ── [3TEAMS] ────────────────────────────────────────────────────────────
    team_lines = sections.get('3TEAMS', [])
    if team_lines and not is_scout:
        parts = team_lines[0].split(';')
        if len(parts) > 1 and parts[1].strip():
            team_name = parts[1].strip()

    home_team = None
    away_team = None
    if team_lines and len(team_lines) >= 2:
        hp = team_lines[0].split(';')
        ap = team_lines[1].split(';')
        home_team = hp[1].strip() if len(hp) > 1 else None
        away_team = ap[1].strip() if len(ap) > 1 else None

    # ── Which side is LUC on? ────────────────────────────────────────────
    # Practice files: LUC is always home. Match files from Volleymetrics may
    # have LUC as the visitor. Detect by checking team names.
    LUC_KEYWORDS = ('loyola', 'luc')
    luc_side = 'home'  # default (all practice files)
    if home_team and any(k in home_team.lower() for k in LUC_KEYWORDS):
        luc_side = 'home'
    elif away_team and any(k in away_team.lower() for k in LUC_KEYWORDS):
        luc_side = 'away'

    # ── [3PLAYERS] ──────────────────────────────────────────────────────────
    home_players = parse_players(sections.get('3PLAYERS-H', []))
    away_players = parse_players(sections.get('3PLAYERS-V', []))
    # Canonical roster: LUC's side (for backward compat, fallback to whichever exists)
    players = (home_players if luc_side == 'home' else away_players) or home_players or away_players

    # ── [3ATTACKCOMBINATION] ────────────────────────────────────────────────
    attack_combos = parse_attack_combos(sections.get('3ATTACKCOMBINATION', []))

    # ── [3SETTERCALL] ───────────────────────────────────────────────────────
    setter_calls = parse_setter_calls(sections.get('3SETTERCALL', []))

    # ── [3SCOUT] ────────────────────────────────────────────────────────────
    actions          = []
    scout_lines      = sections.get('3SCOUT', [])
    current_rally_seq = 0   # increments each time a rally-end marker ('p') is seen
    current_away_zone = None  # tracks LUC rotation for away Volleymetrics matches via az{N} codes
    # Score BEFORE each rally (home, away), from the point lines '*p08:05' / 'ap08:05' (= score after
    # that rally, home:away). Reset to 0:0 whenever the set number changes.
    cur_score, cur_score_set = (0, 0), None
    set_scores = {}          # final score of each set (home, away) = the last point line seen in that set

    for idx, line in enumerate(scout_lines):
        if not line or line[0] not in ('*', 'a'):
            continue

        fields   = line.split(';')
        code_str = fields[0]

        # ── Away-team zone marker: 'az{N}' or 'az{N}>LUp' ───────────────
        # Volleymetrics does not update fields[10] (away rotation) in match files
        # where LUC is the visitor. Instead it emits 'az{N}' codes at the start
        # of each rally to indicate LUC's current serving zone / rotation.
        # Carry this value forward to cover rallies where the home team serves.
        if len(code_str) >= 3 and code_str[0] == 'a' and code_str[1] == 'z' and code_str[2].isdigit():
            try:
                current_away_zone = int(code_str[2])
            except:
                pass
            continue

        if len(code_str) < 4:
            continue

        # ── Rally-end / substitution marker: '*p__:__' or 'ap__:__' ─────
        # These have 'p' at char 1 and a ':' in chars 2-5.  They are NOT
        # skill actions, but they mark the boundary between rallies.
        if code_str[1] == 'p' and len(code_str) >= 5 and ':' in code_str[2:6]:
            current_rally_seq += 1
            try:
                h_, a_ = code_str[2:].split(':')[:2]
                cur_score = (int(h_[:2]), int(a_[:2]))
                if len(fields) > 8 and fields[8].strip().isdigit():
                    cur_score_set = int(fields[8].strip())
                if cur_score_set is not None:
                    set_scores[str(cur_score_set)] = list(cur_score)
            except Exception:
                pass
            continue

        parsed = parse_scout_code(code_str)
        if not parsed:
            continue

        skill_code = parsed['skill_code']
        if skill_code not in SKILLS:
            continue

        # ── Timestamp: try fields[7] then fields[8] ──────────────────────
        timestamp = None
        for ts_idx in (7, 8):
            if len(fields) > ts_idx:
                candidate = fields[ts_idx].strip()
                if candidate and len(candidate) == 8 and candidate[2] == '.' and candidate[5] == '.':
                    timestamp = candidate.replace('.', ':')
                    break

        # ── Side flags (fields 1-2): used for setter_call_code in future ─
        side_flag_1 = fields[1].strip() if len(fields) > 1 else None
        side_flag_2 = fields[2].strip() if len(fields) > 2 else None

        # ── Player lookup ────────────────────────────────────────────────
        player_num     = parsed['player_num']
        player_num_int = int(player_num) if player_num.isdigit() else None
        player_num_str = str(player_num_int) if player_num_int is not None else player_num

        # Use each side's own roster (critical when LUC is the visitor)
        action_side  = parsed['team_side']  # 'home' or 'away'
        side_players = home_players if action_side == 'home' else away_players
        player_info  = side_players.get(player_num_str, {
            'number':    player_num_int,
            'name':      f"#{player_num}",
            'last_name': f"#{player_num}",
            'first_name': '',
            'is_libero':  False,
            'position_code': '',
        })

        eval_code  = parsed['evaluation']
        combo_code = parsed['combo_code']

        # ── Rotation / set / lineup from DVW fields ───────────────────────
        # Actual field layout (verified against raw Volleymetrics DVW files):
        #   [8]  = set number (1-5)
        #   [9]  = home rotation (1-6)
        #   [10] = away rotation (1-6) — NOTE: Volleymetrics always writes 1 here
        #            for away team; use az{N} zone codes instead for away matches
        #   [12] = action sequence counter (unique per event)
        #   [14..19] = home lineup (player nums at positions 1-6)
        #   [20..25] = away lineup
        set_num    = None
        rot_h      = None
        rot_v      = None
        action_seq = None
        luc_lineup = None

        if len(fields) > 8:
            try: set_num = int(fields[8].strip())
            except: pass
        if set_num is not None and set_num != cur_score_set:
            cur_score, cur_score_set = (0, 0), set_num      # new set starts at 0:0
        rally_score = cur_score
        if len(fields) > 9:
            try: rot_h = int(fields[9].strip())
            except: pass
        if len(fields) > 10:
            try: rot_v = int(fields[10].strip())
            except: pass
        if len(fields) > 12:
            s = fields[12].strip()
            try: action_seq = int(s) if s else None
            except: action_seq = s or None

        # For away Volleymetrics matches, use the az{N} zone code (carried forward)
        # because fields[10] (away rotation) is never updated by Volleymetrics.
        if luc_side == 'home':
            luc_rot = rot_h
        elif current_away_zone is not None:
            luc_rot = current_away_zone
        else:
            luc_rot = rot_v  # fallback (may be 1 for Volleymetrics away matches)

        # Lineup: positions 1-6 as player jersey numbers (both LUC side and opponent side)
        lu_start  = 14 if luc_side == 'home' else 20
        opp_start = 20 if luc_side == 'home' else 14
        opp_lineup = None
        if len(fields) > lu_start + 5:
            try:
                nums = [int(fields[lu_start + i].strip()) for i in range(6)
                        if fields[lu_start + i].strip().isdigit()]
                if len(nums) == 6:
                    luc_lineup = nums
            except:
                pass
        if len(fields) > opp_start + 5:
            try:
                nums = [int(fields[opp_start + i].strip()) for i in range(6)
                        if fields[opp_start + i].strip().isdigit()]
                if len(nums) == 6:
                    opp_lineup = nums
            except:
                pass
        # Derive opponent rotation from opp_lineup + per-set start lineup
        # For scout files (luc_side='home'): opponent is the away team (opp_lineup = away lineup).
        # rot_h gives home team rotation; for away-team opponent we derive from opp_lineup.
        opp_rot = None
        if set_num and opp_lineup:
            # Use prebuilt opp set lineups (filled in below after the loop, or carry forward)
            # We store opp_lineup raw; aggregate.py will compute opp_rot from set start lineups.
            pass

        # ── Result code: chars 15-16 of code_str ('+1'/'-1'/'00') ────────
        # '+1' = home won rally, '-1' = away won rally, '00' = rally continues
        result_raw = code_str[15:17] if len(code_str) >= 17 else None
        if result_raw and result_raw in ('+1', '-1', '+2', '-2', '00'):
            if luc_side == 'home':
                luc_won_rally = True if result_raw in ('+1', '+2') else (False if result_raw in ('-1', '-2') else None)
            else:
                luc_won_rally = True if result_raw in ('-1', '-2') else (False if result_raw in ('+1', '+2') else None)
        else:
            luc_won_rally = None   # rally continues or unknown

        action = {
            # Identity
            'seq':          idx + 1,
            'team_side':    parsed['team_side'],
            'player_num':   player_num_str,
            'player_name':  player_info.get('name', ''),
            'player_last':  player_info.get('last_name', ''),
            'player_first': player_info.get('first_name', ''),
            'is_libero':    player_info.get('is_libero', False),
            # Skill
            'skill_code':   skill_code,
            'skill_name':   SKILLS.get(skill_code, skill_code),
            'technique':    parsed['technique'],
            # Quality
            'evaluation':      eval_code,
            'evaluation_name': EVALUATIONS.get(eval_code, eval_code),
            'eval_score':      EVAL_SCORE.get(eval_code),
            # Attack detail
            'combo_code':    combo_code,
            'combo_name':    attack_combos.get(combo_code) if combo_code else None,
            'start_zone':    parsed.get('start_zone'),
            'start_subzone': parsed.get('start_subzone'),
            'end_zone':      parsed.get('end_zone'),
            'end_subzone':   parsed.get('end_subzone'),
            'direction':     parsed.get('direction'),
            'num_blockers':  parsed.get('num_blockers'),
            # Score before this rally (home, away) - scouting Red zone filter
            'pts_h':         rally_score[0],
            'pts_a':         rally_score[1],
            # Exact court spots (scouting player charts only; see _dv_coord)
            'xy_s':          _dv_coord(fields, 4),
            'xy_m':          _dv_coord(fields, 5),
            'xy_e':          _dv_coord(fields, 6),
            # Coded landing zone + sub-zone as written in VM codes (code[10] + code[11]), e.g. '6C'
            'vm_end':        (code_str[10] + (code_str[11] if len(code_str) > 11 and code_str[11].isalpha() else ''))
                             if (len(code_str) > 10 and code_str[8:9] == '~' and code_str[10].isdigit()) else None,
            # Setter call (K-code from setter's combo_code field)
            'setter_call_code': combo_code if skill_code == 'E' else None,
            'setter_call_name': setter_calls.get(combo_code, DEFAULT_SETTER_CALLS.get(combo_code)) if (skill_code == 'E' and combo_code) else None,
            # Rotation / set / rally context
            'set_number':   set_num,
            'rotation':     luc_rot,
            'rot_h':        rot_h,
            'rot_v':        rot_v,               # away rotation field (setter zone) when the file updates it
            'az_zone':      current_away_zone,   # last 'az{N}' marker = away team's setter zone
            'luc_lineup':   luc_lineup,
            'opp_lineup':   opp_lineup,
            'rally_seq':    current_rally_seq,  # rally counter (increments on p-markers)
            'action_seq':   action_seq,          # raw DVW action sequence number
            'luc_won_rally': luc_won_rally,      # True/False/None (None = rally ongoing)
            # Raw flags for future decoding
            '_flag1': side_flag_1 or None,
            '_flag2': side_flag_2 or None,
            # Timing
            'timestamp': timestamp,
            # Rally id = action sequence number (fixed from prior bug where fields[12] was used)
            'rally_id': action_seq,
        }

        actions.append(action)

    # NOTE: We keep ALL actions (both LUC and opponent) in match files so that
    # aggregate.py can compute opponent stats (opp_stats). The aggregation layer
    # filters to loyola_side when computing per-player stats.

    # ── Derive opponent from team names if filename didn't supply it ─────────
    if not opponent and inferred_type in ('match', 'scout'):
        if luc_side == 'home' and away_team:
            opponent = away_team
        elif luc_side == 'away' and home_team:
            opponent = home_team

    # ── Per-set starting lineups for both teams (used by aggregate.py for opp rotation) ──
    home_set_lineups = {}
    away_set_lineups = {}
    for sn in range(1, 6):
        hl = build_set_lineup(home_players, sn)
        al = build_set_lineup(away_players, sn)
        if hl:
            home_set_lineups[sn] = hl
        if al:
            away_set_lineups[sn] = al

    session = {
        # Identity
        'file':            filename,
        'filepath':        filepath,
        'season':          season_label,
        'coding_version':  coding_version,
        'date':            match_date,
        'time':            match_time,
        'type':            inferred_type,   # practice | match | scout
        'is_scout':        is_scout or inferred_type == 'scout',
        # Team info
        'team':            team_name,
        'home_team':       home_team,
        'away_team':       away_team,
        'opponent':        opponent,
        'luc_side':        luc_side,        # 'home' or 'away'
        # Per-set starting lineups for both teams (list of 6 jersey ints, ordered by position 1-6)
        'home_set_lineups': home_set_lineups,  # {set_num: [pos1..pos6]}
        'set_scores':      set_scores,          # {set: [home, away]} final score from the point lines
        'away_set_lineups': away_set_lineups,
        # Counts
        'player_count':    len(players),
        'action_count':    len(actions),
        # Lookup tables (embedded so each session is self-contained)
        'players':         players,
        'home_players':    home_players,
        'away_players':    away_players,
        'attack_combos':   attack_combos,
        'setter_calls':    setter_calls,
        # Actions
        'actions': actions,
    }

    return session


# ─── Dataset accumulation ──────────────────────────────────────────────────────

def load_dataset(path):
    if os.path.exists(path):
        with open(path, 'r', encoding='utf-8') as f:
            return json.load(f)
    return {
        'schema_version': '1.1',
        'generated':      datetime.utcnow().isoformat() + 'Z',
        'loyola_team':    'Loyola University Chicago',
        'sessions':       [],
        'scout_sessions': [],
        'players':        {},    # merged roster across all Loyola sessions
    }


def _team_norm(t):
    t = re.sub(r"\(.*?\)|\b(men'?s|women'?s|university|college|of|the)\b", ' ', (t or '').lower())
    return re.sub(r'[^a-z0-9]', '', t)


def _same_team(a, b):
    a, b = _team_norm(a), _team_norm(b)
    return bool(a and b) and (a == b or (min(len(a), len(b)) >= 4 and (a in b or b in a)))


def same_scout_match(a, b):
    """True when two parsed scouting files are the same match: same two teams and the same serve order (who served,
    in order). Known duplicates score 1.0, even when coded twice; different matches between the same two teams
    0.37 at most (Dec 30, 2026). With too few serves to compare, same teams + same date counts as the same match."""
    straight = _same_team(a.get('home_team'), b.get('home_team')) and _same_team(a.get('away_team'), b.get('away_team'))
    flipped = _same_team(a.get('home_team'), b.get('away_team')) and _same_team(a.get('away_team'), b.get('home_team'))
    if not (straight or flipped):
        return False
    other = {'home': 'away', 'away': 'home'}
    def serves(s, flip):
        return [(other.get(x.get('team_side')) if flip else x.get('team_side'), str(x.get('player_num')))
                for x in s.get('actions', []) if x.get('skill_code') == 'S']
    sa, sb = serves(a, False), serves(b, not straight)
    if min(len(sa), len(sb)) < 20:
        return a.get('date') == b.get('date')
    return difflib.SequenceMatcher(None, sa, sb, autojunk=False).ratio() >= 0.7


def merge_session(dataset, session, is_scout=False):
    """
    Add a parsed session to the dataset.

    Duplicate detection:
      - For Loyola files: deduplicate by (date + session_type) or filename.
      - For scout files: same file from the same folder, or the same match under another name
        (same_scout_match: same teams + same serve order). Two matches on one date both count.
    """
    target_list = dataset['scout_sessions'] if is_scout else dataset['sessions']

    if is_scout:
        # Same file from the same folder already in the dataset -> skip. Needed because a date written like
        # 01/11/2026 can read as Jan 11 or Nov 1 (parse_date prefers the reading that isn't in the future), so
        # the same file can get a different date later on and slip past the opponent + date check below.
        def _folder_file(s):
            return (os.path.basename(os.path.dirname(s.get('filepath') or '')), s.get('file'))
        fk = _folder_file(session)
        if fk[1] and any(_folder_file(s) == fk for s in target_list):
            print(f"  [skip] {session['file']} ({fk[0]}) already in dataset", file=sys.stderr)
            return False
        # The same match already in the dataset under another file name -> skip
        twin = next((s for s in target_list if same_scout_match(s, session)), None)
        if twin:
            print(f"  [skip-dup] {session['file']} (same match as {twin.get('file')})", file=sys.stderr)
            return False
    else:
        # Dedup by (season + filename) — same filename can appear across different seasons
        existing_keys = {(s['season'], s['file']) for s in target_list}
        key = (session['season'], session['file'])
        if key in existing_keys:
            print(f"  [skip] {session['file']} ({session['season']}) already in dataset", file=sys.stderr)
            return False

    # Merge Loyola player roster into top-level players dict
    if not is_scout:
        for num, info in session.get('players', {}).items():
            existing = dataset['players'].get(num, {})
            # Keep most complete version (prefer entries with a real name)
            if not existing.get('name') or info.get('name', '').startswith('#') is False:
                dataset['players'][num] = info

    target_list.append(session)
    return True


def save_dataset(dataset, path):
    dataset['generated'] = datetime.utcnow().isoformat() + 'Z'
    with open(path, 'w', encoding='utf-8') as f:
        json.dump(dataset, f, indent=2, ensure_ascii=False)


# ─── CLI ──────────────────────────────────────────────────────────────────────

def main():
    ap = argparse.ArgumentParser(
        description='Parse .dvw files into structured JSON for the volleyball dashboard.'
    )
    ap.add_argument('files', nargs='+',
                    help='.dvw file(s) or glob patterns (e.g. "Fall 2025/*.dvw")')
    ap.add_argument('--season',  help='Season label override (e.g. "Spring 2026")')
    ap.add_argument('--type', dest='session_type', choices=['practice', 'match', 'scout'],
                    help='Session type override')
    ap.add_argument('--scout', action='store_true',
                    help='Mark all files in this batch as opponent scouting data')
    ap.add_argument('--dataset', default='volleyball_data.json',
                    help='Accumulated dataset JSON file (default: volleyball_data.json)')
    ap.add_argument('--summary', action='store_true',
                    help='Print a human-readable summary for each parsed file')
    ap.add_argument('--no-save', action='store_true',
                    help='Parse without writing to dataset (dry run)')
    args = ap.parse_args()

    # Expand globs
    all_files = []
    for pattern in args.files:
        expanded = sorted(glob.glob(pattern))
        all_files.extend(expanded if expanded else [pattern])

    dataset = load_dataset(args.dataset)
    added = skipped = errors = 0

    for dvw_path in all_files:
        if not os.path.exists(dvw_path):
            print(f"  [missing] {dvw_path}", file=sys.stderr)
            errors += 1
            continue

        fname = os.path.basename(dvw_path)
        print(f"  Parsing {fname} ...", file=sys.stderr, end=' ')

        try:
            session = parse_dvw(
                dvw_path,
                season=args.season,
                session_type=args.session_type,
                is_scout=args.scout,
            )
        except Exception as e:
            print(f"ERROR: {e}", file=sys.stderr)
            errors += 1
            continue

        if args.summary:
            _print_summary(session)
        else:
            is_scout_flag = args.scout or session.get('is_scout', False)
            label = f"[{session['type']}] {session['date'] or '?'}"
            if session.get('opponent'):
                label += f" vs {session['opponent']}"
            print(f"{label} — {session['action_count']} actions", file=sys.stderr)

        if not args.no_save:
            is_scout_flag = args.scout or session.get('is_scout', False)
            if merge_session(dataset, session, is_scout=is_scout_flag):
                added += 1
            else:
                skipped += 1

    if not args.no_save:
        if added > 0:
            save_dataset(dataset, args.dataset)
        total_s = len(dataset['sessions'])
        total_sc = len(dataset['scout_sessions'])
        print(
            f"\nDone — added {added}, skipped {skipped}, errors {errors}",
            file=sys.stderr,
        )
        print(
            f"Dataset: {total_s} Loyola sessions, {total_sc} scout sessions → {args.dataset}",
            file=sys.stderr,
        )
    else:
        print(f"\n[dry-run] Parsed {len(all_files)} files, {errors} errors", file=sys.stderr)


def _print_summary(session):
    actions = session['actions']
    skill_counts = Counter(a['skill_name'] for a in actions)
    eval_counts  = Counter(a['evaluation_name'] for a in actions)
    attacks = [a for a in actions if a['skill_code'] == 'A']

    print(f"\n{'─'*60}", file=sys.stderr)
    print(f"  {session['file']} | {session['date']} | {session['season']} | {session['type']}", file=sys.stderr)
    print(f"  Players: {session['player_count']}  Actions: {session['action_count']}  Coding: {session['coding_version']}", file=sys.stderr)
    skill_str = ' | '.join(f"{k}:{v}" for k, v in sorted(skill_counts.items(), key=lambda x: -x[1]))
    print(f"  Skills : {skill_str}", file=sys.stderr)
    eval_str = ' | '.join(f"{k}:{v}" for k, v in sorted(eval_counts.items(), key=lambda x: -x[1]))
    print(f"  Evals  : {eval_str}", file=sys.stderr)
    if attacks:
        top = Counter(a['player_name'] for a in attacks).most_common(5)
        atk_str = ' | '.join(f"{n}:{c}" for n, c in top)
        print(f"  Atk top: {atk_str}", file=sys.stderr)


if __name__ == '__main__':
    main()
