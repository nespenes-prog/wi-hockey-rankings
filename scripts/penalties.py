"""Fetch penalty details from each completed game's box score.

Each game page is fetched once. A game whose penalty details aren't entered yet is
re-checked once a day for BOX_RECHECK_DAYS days, then left alone. At most
BOX_MAX_PER_RUN pages are fetched per run, newest games first, so the first
backfill of the season is spread over several mornings.
"""
import datetime as dt, difflib, json, re, sys
from pathlib import Path
from bs4 import BeautifulSoup
import config as C
from scrape import get, DATA

GAMES_FILE = DATA / "games.json"
BOX_FILE = DATA / "boxscores.json"
PARSER_VERSION = 9  # bump when the reader improves; older games get re-read once, last in line
TOTALS_RE = re.compile(r"(\d+)\s+minutes?\s+on\s+(\d+)\s+infractions?", re.I)
TYPE_RE = re.compile(r"[-–]\s*(Double Minor|Minor|Major|Gross Misconduct|Game Misconduct|Misconduct|Match)\b", re.I)

def norm(s):
    return re.sub(r"[^a-z0-9]", "", (s or "").lower())

def which_team(label, a_name, h_name):
    """Return 'a' or 'h' for a (possibly shortened) team label, or None."""
    lab = norm(re.sub(r"(\.\.\.|…)$", "", (label or "").strip()))
    if not lab:
        return None
    na, nh = norm(a_name), norm(h_name)
    hits = [s for s, n in (("a", na), ("h", nh)) if n.startswith(lab) or lab.startswith(n)]
    if len(hits) == 1:
        return hits[0]
    ra, rh = difflib.SequenceMatcher(None, lab, na).ratio(), difflib.SequenceMatcher(None, lab, nh).ratio()
    if max(ra, rh) >= 0.6 and abs(ra - rh) > 0.1:
        return "a" if ra > rh else "h"
    return None

def period_name(text):
    """'1st Period' -> '1st', 'OT1 Period' / 'Overtime' -> 'OT', 'OT2 Period' -> 'OT2'; None if not a heading.
    WIAA: an 8-minute 5-on-5 first overtime, then a 5-minute 3-on-3 second overtime, then it's a tie."""
    t = (text or "").strip().lower()
    m = re.match(r"(?:ot|overtime)\s*(\d)", t) or re.match(r"(\d)(?:st|nd|rd|th)?\s*(?:ot|overtime)\b", t) \
        or re.match(r"overtime\s*period\s*(\d)", t)
    if m:
        return "OT" if m.group(1) == "1" else "OT2"
    m = re.match(r"(1st|2nd|3rd|\d+th)\b.*period|period\s*(\d)", t)
    if m:
        n = m.group(1) or {"1": "1st", "2": "2nd", "3": "3rd"}.get(m.group(2), m.group(2) + "th")
        return n if n in ("1st", "2nd", "3rd") else ("OT" if n == "4th" else "OT2")   # 4th = OT1, 5th = OT2
    if re.match(r"(ot|overtime)\b", t):
        return "OT"
    if re.match(r"(so|shootout)\b", t):
        return "SO"
    return None

def fix_ot(r, g):
    """Overtime is sudden death: if a box score files every goal under the 3rd period,
    the winner's last goal listed is the overtime winner."""
    if r.get("status") != "ok" or not g.get("ot") or g["ag"] is None or abs(g["ag"] - g["hg"]) != 1:
        return
    w = "a" if g["ag"] > g["hg"] else "h"
    gl = r.get(w + "_goals") or []
    if gl and len(gl) == (g["ag"] if w == "a" else g["hg"]) and gl[-1][0] == "3rd" \
            and not any(e[0] in ("OT", "OT2") for e in (r.get("a_goals") or []) + (r.get("h_goals") or [])):
        gl[-1][0] = "OT"


PP_RE = re.compile(r"^(\d+)\s*for\s*(\d+)\b", re.I)


def _cell_texts(tr):
    return [c.get_text(" ", strip=True) for c in tr.find_all(["td", "th"])]


def game_totals(soup, out, team_of):
    """The GAME TOTALS block: power plays ("1 for 2 (50.0%)") and shots by period.
    Stored as <side>_pp = [goals, chances] and <side>_sog = [shots per period, None where the site shows "-"]."""
    rows = [tr for tr in soup.find_all("tr") if not tr.find("tr")]
    for tr in rows:
        cells = _cell_texts(tr)
        for i, c in enumerate(cells):
            m = PP_RE.match(c)
            if not m:
                continue
            label = next((x for x in reversed(cells[:i]) if x and not re.fullmatch(r"[-\d.%() ]+", x)), "")
            side = team_of(label) if label else None
            if side and (side + "_pp") not in out:
                out[side + "_pp"] = [int(m.group(1)), int(m.group(2))]
    # shots: a header row starting with SHOTS, then one row per team
    for i, tr in enumerate(rows):
        head = _cell_texts(tr)
        if not head or head[0].strip().lower() != "shots":
            continue
        pers = []
        for h in head[1:]:
            if re.fullmatch(r"\d|ot\d?|so", h.strip(), re.I): pers.append(h.strip().upper())
            else: break
        if not pers:
            continue
        for tr2 in rows[i + 1:i + 3]:
            cells = _cell_texts(tr2)
            if len(cells) < 1 + len(pers):
                continue
            side = team_of(cells[0])
            vals = []
            for v in cells[1:1 + len(pers)]:
                v = v.strip()
                vals.append(int(v) if v.isdigit() else None)
            if side and (side + "_sog") not in out:
                out[side + "_sog"] = vals
                out["sog_periods"] = pers
        break


def parse_box(html, a_name, h_name):
    soup = BeautifulSoup(html, "html.parser")
    totals = []
    for tr in soup.find_all("tr"):
        if tr.find("tr"):
            continue  # only the innermost rows
        m = TOTALS_RE.search(tr.get_text(" ", strip=True))
        if not m:
            continue
        cells = tr.find_all(["td", "th"])
        label = cells[0].get_text(" ", strip=True) if cells else ""
        totals.append((label, int(m.group(1)), int(m.group(2))))
    if len(totals) < 2:  # not in a table: read the page text in order
        totals = [("", int(m.group(1)), int(m.group(2))) for m in TOTALS_RE.finditer(soup.get_text(" "))]
    if len(totals) < 2:
        return dict(status="missing", reason="no penalty totals")
    totals = totals[:2]
    side = [which_team(t[0], a_name, h_name) for t in totals]
    if side.count(None) == 1 and side.count("a") + side.count("h") == 1:
        side = [s or ("h" if "a" in side else "a") for s in side]  # one label matched: the other is the other team
    if sorted(s for s in side if s) != ["a", "h"]:
        side = ["a", "h"]  # fall back to page order: visitor first, like the scoreboard
    out = dict(status="ok", v=PARSER_VERSION)
    for (label, mins, count), s in zip(totals, side):
        out[s + "_pim"], out[s + "_pen"] = mins, count
        out[s + "_types"] = {}
        out[s + "_major"] = 0
        out[s + "_players"] = {}   # jersey number -> [penalties, minutes]; names are not stored
        out[s + "_kinds"] = {"Major": 0, "Misconduct": 0, "DQ": 0}  # DQ = game misconduct, match or gross misconduct
        out[s + "_big"] = []
        out[s + "_pens"] = []   # every penalty: [period, clock, minutes] - for checking power-play counts (coincidentals, 5-on-3s)
        out[s + "_goals"] = []  # each goal: [period, clock, scorer #, [assist #s], tags like PP/SH/EN]  # each major/misconduct/DQ: [period, clock, jersey, call, kind], for finding video

    # Penalty summary lines. The site lists them as
    #   <li class="scoring_info"><ul><li class="team_name">Team</li><li class="play_details">#17 Name Tripping - Minor (2:00)</li></ul></li>
    # (table rows are handled too, in case the layout changes).
    lines = []  # (team label, details cell, period, clock)
    per = ""
    for li in soup.select("li.interval_row, li.scoring_info"):
        if "interval_row" in (li.get("class") or []):
            name = period_name(li.get_text(" ", strip=True))
            if not name and per == "3rd":
                name = "OT"    # an unrecognized heading after the 3rd period is overtime
            elif not name and per == "OT":
                name = "OT2"
            per = name or per
            continue
        t, d, c = li.select_one(".team_name"), li.select_one(".play_details"), li.select_one(".game_clock")
        if t and d:
            lines.append((t.get_text(" ", strip=True), d, per, c.get_text(strip=True) if c else ""))
    if not lines:
        per = ""
        for tr in soup.find_all("tr"):
            th = tr.find("th")
            if th and period_name(th.get_text(" ", strip=True)):
                per = period_name(th.get_text(" ", strip=True)); continue
            cells = tr.find_all("td")
            d = next((c for c in cells if TYPE_RE.search(c.get_text(" ", strip=True)) and "(" in c.get_text()), None)
            if d:
                t = next((c.get_text(" ", strip=True) for c in cells if c is not d and which_team(c.get_text(" ", strip=True), a_name, h_name)), "")
                clk = next((c.get_text(strip=True) for c in cells if re.fullmatch(r"\d{1,2}:\d{2}", c.get_text(strip=True))), "")
                lines.append((t, d, per, clk))
    # Some sites label a team differently from the schedule (a school's short name, say),
    # so a label we can't match is given to the other team when that's the only way it can go.
    known = {lab: s for (lab, _, _), s in zip(totals, side) if lab}
    def team_of(label):
        if label in known:
            return known[label]
        t = which_team(label, a_name, h_name)
        if t:
            return t
        labels = {l for l, *_ in lines}
        unknown = [l for l in labels if l not in known and not which_team(l, a_name, h_name)]
        matched = {known.get(l) or which_team(l, a_name, h_name) for l in labels} - {None}
        if len(unknown) == 1 and len(matched) == 1:
            return "h" if matched == {"a"} else "a"
        return None
    for label, desc_cell, per, clk in lines:
        if not (TYPE_RE.search(desc_cell.get_text(" ", strip=True)) and "(" in desc_cell.get_text()):
            # a goal, not a penalty: keep jersey numbers only (scorer first, then assists), never names
            team = team_of(label)
            full = desc_cell.get_text(" ", strip=True)
            nums = re.findall(r"#\s*(\d+)", full)
            if team and nums and not re.search(r"\(\d{1,2}:\d{2}\)", full):
                tags = [t for t, pat in (("PP", r"\b(PPG?|power ?play)\b"), ("SH", r"\b(SHG?|short[- ]?handed)\b"), ("EN", r"\b(ENG?|empty[- ]?net)\b"))
                        if re.search(pat, full, re.I)]
                out[team + "_goals"].append([per, clk, nums[0], nums[1:3], tags])
            continue
        team = team_of(label)
        if not team:
            continue
        full = desc_cell.get_text(" ", strip=True)
        num = re.search(r"#\s*(\d+)", full)
        mins = re.search(r"\((\d+):(\d+)\)", full)
        out[team + "_pens"].append([per, clk, int(mins.group(1)) if mins else 0])
        if num:
            p = out[team + "_players"].setdefault(num.group(1), [0, 0])
            p[0] += 1
            p[1] += int(mins.group(1)) if mins else 0
        for a in desc_cell.find_all("a"):
            a.extract()  # drop the player's name
        text = re.sub(r"#\d+", "", desc_cell.get_text(" ", strip=True))
        m = re.search(r"([A-Za-z][A-Za-z'/ \-]*?)\s*[-–]\s*(Double Minor|Minor|Major|Gross Misconduct|Game Misconduct|Misconduct|Match)\b", text, re.I)
        if not m:
            continue
        call, kind = m.group(1).strip().title(), m.group(2).title()
        if call:
            out[team + "_types"][call] = out[team + "_types"].get(call, 0) + 1
        if kind in ("Major", "Game Misconduct", "Misconduct", "Gross Misconduct", "Match"):
            out[team + "_major"] += 1
            out[team + "_kinds"]["Major" if kind == "Major" else "Misconduct" if kind == "Misconduct" else "DQ"] += 1
            out[team + "_big"].append([per, clk, num.group(1) if num else "", call, kind])

    # A zero-zero game with no player stats table is "not entered", not "clean"
    if out["a_pen"] == 0 and out["h_pen"] == 0 and "PIM" not in soup.get_text():
        return dict(status="missing", reason="zero penalties and no player stats")
    game_totals(soup, out, team_of)
    return out

def main():
    games = json.loads(GAMES_FILE.read_text())
    box = json.loads(BOX_FILE.read_text()) if BOX_FILE.exists() else {}
    today = dt.date.today()
    todo, redo = [], []
    for gid, g in games.items():
        if g["ag"] is None or g["hg"] is None or not g.get("final") or not g["a"] or not g["h"]:
            continue
        b = box.get(gid)
        if b and b["status"] == "ok":
            v = b.get("v", 1)
            if v < 3 or (v < 5 and (b.get("a_major", 0) + b.get("h_major", 0)) > 0) \
                    or (C.GOALS_BACKFILL and "gok" not in b) \
                    or (b.get("v", 0) < 6 and b.get("status") == "ok" and not b.get("gok")) \
                    or (v < 7 and g.get("ot")) \
                    or (v < 9 and b.get("status") == "ok"):   # v7: overtime periods; v8: power plays and shots; v9: penalty times
                redo.append(g)
            continue
        gday = dt.date.fromisoformat(g["date"])
        mn_game = g["a"].startswith("x") or g["h"].startswith("x")
        if b and b["status"] == "missing":
            if b.get("checked") == today.isoformat():
                # Already tried today. Recent games (last 2 days) get another look by a later run, at least 2 hours on,
                # since many box scores are entered later in the morning; older ones wait until tomorrow.
                last = b.get("last_try") or (b.get("first_try") if b.get("tries", 0) == 1 else None)
                if not last or (today - gday).days > 2:
                    continue
                age = dt.datetime.now(dt.timezone.utc) - dt.datetime.strptime(last, "%Y-%m-%dT%H:%MZ").replace(tzinfo=dt.timezone.utc)
                if age < dt.timedelta(hours=2):
                    continue
            if (today - gday).days > C.BOX_RECHECK_DAYS and not (mn_game and not b.get("mn_tried")):
                continue
        todo.append(g)
    todo.sort(key=lambda g: g["date"], reverse=True)
    todo += sorted(redo, key=lambda g: g["date"], reverse=True)  # re-reads go after new games
    batch = todo[:C.BOX_MAX_PER_RUN]
    ok = miss = err = done = mn_found = goals_ok = 0
    stopped = None
    try:
        for g in batch:
            try:
                html = get(f"/game/show/{g['id']}?subseason={C.LEAGUES[g['g']][1]}", pause=(C.BOX_PAUSE_MIN, C.BOX_PAUSE_MAX))
                r = parse_box(html, g["a_name"], g["h_name"])
                if r["status"] == "missing" and (g["a"].startswith("x") or g["h"].startswith("x")):
                    # Try the same game number on Minnesota Hockey Hub
                    try:
                        r2 = parse_box(get(f"{C.MN_SITE}/game/show/{g['id']}", pause=(C.BOX_PAUSE_MIN, C.BOX_PAUSE_MAX)), g["a_name"], g["h_name"])
                    except SystemExit:
                        raise
                    except Exception as e:
                        r2 = dict(status="missing", reason=f"Minnesota page: {e}")
                    if r2["status"] == "ok":
                        r2["source"] = "mn"; mn_found += 1
                    else:
                        r2["reason"] = r.get("reason", "") + "; not on Minnesota Hockey Hub either"
                    r2["mn_tried"] = True
                    r = r2
            except SystemExit as e:
                stopped = str(e)
                break
            except Exception as e:
                if "404" in str(e):  # game page removed (cancelled or re-entered game): don't count as an error
                    box[g["id"]] = dict(status="missing", reason="game page not found", checked=today.isoformat(), mn_tried=True)
                    done += 1; miss += 1
                    continue
                err += 1
                print(f"WARNING: box score {g['id']}: {e}")
                if err > 10:
                    stopped = "Too many failed box score pages - check the page layout."
                    break
                continue
            fix_ot(r, g)
            r["checked"] = today.isoformat()
            # Timing log (no extra reads): when we first tried this game's box score, and when we first found it entered.
            # Older games that were already read before this existed get no timing (they'd skew it).
            prev = box.get(g["id"], {})
            now = dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%dT%H:%MZ")
            r["last_try"] = now
            if not prev or "first_try" in prev:
                r["first_try"] = prev.get("first_try", now)
                r["tries"] = prev.get("tries", 0) + 1
                if r["status"] == "ok":
                    r["found"] = prev.get("found", now)
            if r["status"] == "ok":
                # Goals only count when they add up to the final score (guards against misreading the page)
                r["gok"] = len(r.get("a_goals", [])) == g["ag"] and len(r.get("h_goals", [])) == g["hg"]
                goals_ok += r["gok"]
            box[g["id"]] = r
            done += 1
            ok += r["status"] == "ok"; miss += r["status"] == "missing"
    finally:
        # Save whatever was read, even if the run stopped early
        BOX_FILE.write_text(json.dumps(box, sort_keys=True, separators=(",", ":")))
    have = sum(1 for b in box.values() if b["status"] == "ok")
    print(f"Box scores: read {done} this run ({ok} with penalties, {goals_ok} with goals matching the score, {mn_found} of them from Minnesota Hockey Hub, {miss} not entered yet, {err} errors); "
          f"{len(todo) - done} still waiting; {have} games with penalty data in total")
    v8 = [b for b in box.values() if b.get("status") == "ok" and b.get("v", 0) >= 9]
    pp = [b for b in v8 if "a_pp" in b and "h_pp" in b]
    sog = [b for b in v8 if all(x is not None for x in (b.get("a_sog") or [None]) + (b.get("h_sog") or [None]))]
    off = [b for b in pp if b.get("gok") and any(b[s + "_pp"][0] != sum(1 for e in b[s + "_goals"] if "PP" in e[4]) for s in "ah")]
    print(f"Game totals (v9): {len(v8)} box scores read so far; {len(pp)} with power plays, {len(sog)} with shots for every period; "
          f"{len(off)} where the power-play goals don't match the goal labels")
    if stopped:
        sys.exit(stopped)

if __name__ == "__main__":
    main()
