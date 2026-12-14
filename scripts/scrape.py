"""Fetch game results and schedule from wisconsinprephockey.net into data files.

Daily run: re-checks the last DAYS_BACK days and loads the next DAYS_AHEAD days.
First run (or --full): loads the whole season.
"""
import argparse, datetime as dt, json, random, re, sys, time
from pathlib import Path
import requests
from bs4 import BeautifulSoup
import config as C

DATA = Path(__file__).resolve().parent.parent / "docs" / "data"
GAMES_FILE = DATA / "games.json"
TEAMS_FILE = DATA / "teams.json"

session = requests.Session()
session.headers["User-Agent"] = C.USER_AGENT

def get(path, pause=None):
    lo, hi = pause or (C.REQUEST_PAUSE_MIN, C.REQUEST_PAUSE_MAX)
    time.sleep(random.uniform(lo, hi))
    r = session.get(path if path.startswith("http") else C.SITE + path, timeout=30)
    if r.status_code in (403, 429, 503):
        # The site is refusing or asking us to slow down: stop right away, never retry around it.
        sys.exit(f"Site answered {r.status_code} - stopping without retrying. Leave it alone until checked.")
    r.raise_for_status()
    return r.text

def team_id(a):
    """Stable id from the team link. Out-of-state teams link to other sites: prefix x."""
    if a is None:
        return None
    href = a.get("href", "")
    m = re.search(r"/show/(\d+)", href)
    tid = m.group(1) if m else a.get_text(strip=True)
    return tid if "wisconsinprephockey" in href or href.startswith("/") else "x" + tid

def clean_name(s):
    return re.sub(r"\s*\(\d+-\d+-\d+\)\s*$", "", " ".join(s.split()))

def clean_rink(text):
    """Trim the address the site stores down to the rink name, e.g.
    '700 North Ave, Hartland, WI 53029, US - Mullett Ice Center - Main Rink' -> 'Mullett Ice Center - Main Rink',
    'Ozaukee Ice Center, Pioneer Road, Mequon, WI, USA' -> 'Ozaukee Ice Center'."""
    t = re.sub(r"^[\s-]+|[\s-]+$", "", (text or "").strip())
    if re.match(r"^\d", t) and " - " in t:
        t = t.split(" - ", 1)[1]
    else:
        t = t.split(",")[0]
    parts = []
    for part in re.split(r"\s+-\s+", t):
        part = part.strip(" -")
        if part and part not in parts:
            parts.append(part)
    return " - ".join(parts) or None

def parse_day(html, gender):
    """Return (actual_date, games). The site shows the nearest game day when a date has
    no games, so the real date is read from the page title."""
    soup = BeautifulSoup(html, "html.parser")
    m = re.search(r"(\d+)/(\d+)/(\d{4})", soup.title.get_text() if soup.title else "")
    if not m:
        return None, []
    day = dt.date(int(m.group(3)), int(m.group(1)), int(m.group(2)))
    games = []
    for tr in soup.select("tr[id^=game_list_row_]"):
        tds = tr.find_all("td", recursive=False)
        if len(tds) < 4:
            continue
        ta, ha = tds[0].select_one("a.teamName"), tds[2].select_one("a.teamName")
        img = tr.select_one("td.nowrap img")
        status = img.get("alt", "") if img else (tds[5].get_text(strip=True) if len(tds) > 5 else "")
        vs, hs = tds[1].get_text(strip=True), tds[3].get_text(strip=True)
        # Start time shows in the status column until the game is final; keep it when we see it
        tm = re.search(r"\b(\d{1,2}:\d{2})\s*([AP])\.?M", tr.get_text(" ", strip=True), re.I)
        loc_td = tr.select_one("td.location, td[class*=location]") or (tds[4] if len(tds) > 5 else None)
        rink = loc_td.get_text(" ", strip=True) if loc_td else ""
        if re.search(r"final|^\d+$|:\d\d|postponed|cancel", rink, re.I):
            rink = ""
        games.append(dict(
            id=tr["id"].replace("game_list_row_", ""), g=gender, date=day.isoformat(),
            a=team_id(ta), a_name=clean_name(tds[0].get_text(" ")),
            h=team_id(ha), h_name=clean_name(tds[2].get_text(" ")),
            ag=int(vs) if vs.isdigit() else None, hg=int(hs) if hs.isdigit() else None,
            ot=bool(re.search(r"OT", status, re.I)), final=bool(re.search(r"final", status, re.I)),
            time=(tm.group(1) + " " + tm.group(2).upper() + "M") if tm else None, rink=clean_rink(rink),
        ))
    return day, games

def parse_standings(html):
    """Map team id -> (name, conference) from a standings page."""
    soup = BeautifulSoup(html, "html.parser")
    out = {}
    for table in soup.find_all("table"):
        title = ""
        prev = table.find_previous(["h1", "h2", "h3", "h4"])
        if prev:
            title = prev.get_text(" ", strip=True)
        for a in table.select("a[href*='/page/show/']"):
            name = a.get_text(strip=True)
            tid = team_id(a)
            if tid and name and (tid not in out or len(name) > len(out[tid][0])):
                out[tid] = (name, title.split(" - ")[0].strip())
    return out

def dedupe(games):
    """The site sometimes lists one game twice (often games against Minnesota teams).
    Same league, date, away and home team = one game. Keep the final copy (else the one
    with a start time, else the lowest id) and carry over a start time or rink from the others."""
    groups = {}
    for gid, x in games.items():
        if x.get("a") and x.get("h"):
            groups.setdefault((x["g"], x["date"], x["a"], x["h"]), []).append(gid)
    dropped = 0
    for ids in groups.values():
        if len(ids) < 2:
            continue
        ids.sort(key=lambda i: (not (games[i].get("final") and games[i].get("ag") is not None), not games[i].get("time"), int(i)))
        keep = games[ids[0]]
        for i in ids[1:]:
            for k in ("time", "rink"):
                if not keep.get(k) and games[i].get(k):
                    keep[k] = games[i][k]
            del games[i]; dropped += 1
    return dropped


def main():
    if C.CONTACT_EMAIL == "not-set":
        sys.exit("Add your email as a repository secret named CONTACT_EMAIL first (see README).")
    ap = argparse.ArgumentParser()
    ap.add_argument("--full", action="store_true", help="reload the whole season")
    ap.add_argument("--from", dest="date_from", help="one-off: re-read only these dates (YYYY-MM-DD), e.g. to fill in rinks")
    ap.add_argument("--to", dest="date_to")
    args = ap.parse_args()
    DATA.mkdir(parents=True, exist_ok=True)
    games = json.loads(GAMES_FILE.read_text()) if GAMES_FILE.exists() else {}
    full = args.full or not games
    first = dt.date.fromisoformat(C.SEASON_FIRST_DAY)
    last = dt.date.fromisoformat(C.SEASON_LAST_DAY)
    today = dt.date.today()
    start = first if full else max(first, today - dt.timedelta(days=C.DAYS_BACK))
    ahead = C.DAYS_AHEAD if today.weekday() == C.SCHEDULE_DAY else 0
    end = last if full else min(last, today + dt.timedelta(days=ahead))
    one_off = bool(args.date_from)
    if one_off:
        start = max(first, dt.date.fromisoformat(args.date_from))
        end = min(last, dt.date.fromisoformat(args.date_to or args.date_from))  # future dates allowed (schedule)

    teams, warnings = {}, []
    for g, (li, ss, page) in C.LEAGUES.items():
        try:
            if one_off:
                raise LookupError("skipped")  # standings aren't needed for a date re-read
            for tid, (name, conf) in parse_standings(get(f"/standings/show/{page}?subseason={ss}")).items():
                teams[tid] = dict(name=name, conf=conf, g=g)
        except LookupError:
            pass
        except Exception as e:
            warnings.append(f"standings {g}: {e}")
        seen_days = set()
        d = start
        while d <= end:
            try:
                real, rows = parse_day(get(f"/schedule/day/league_instance/{li}/{d.year}/{d.month}/{d.day}?subseason={ss}"), g)
            except Exception as e:
                warnings.append(f"{g} {d}: {e}")
                real, rows = None, []
            if real and real not in seen_days:
                seen_days.add(real)
                for row in rows:
                    old = games.get(row["id"], {})
                    for k in ("time", "rink"):  # a final game no longer shows its start time
                        if not row.get(k) and old.get(k):
                            row[k] = old[k]
                    games[row["id"]] = row
            d += dt.timedelta(days=1)

    d = dedupe(games)
    if d:
        print(f"Dropped {d} duplicate listing(s) of the same game")
    GAMES_FILE.write_text(json.dumps(games, indent=0, sort_keys=True))
    if teams:
        TEAMS_FILE.write_text(json.dumps(teams, indent=0, sort_keys=True))
    scored = sum(1 for x in games.values() if x["ag"] is not None and x["hg"] is not None)
    print(f"{len(games)} games stored ({scored} with scores); checked {start} to {end}; "
          f"{sum(1 for x in games.values() if x.get('time'))} with a start time, {sum(1 for x in games.values() if x.get('rink'))} with a rink")
    for w in warnings:
        print("WARNING:", w)
    if len(warnings) > 10:
        sys.exit("Too many failed requests - check the site layout or the season settings.")

if __name__ == "__main__":
    main()
