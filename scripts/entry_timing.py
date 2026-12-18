"""How soon after a game is its box score entered on the site?

Uses the timing log the box score reader keeps (first_try / found, no extra reads).
For each game: was the box score already entered at our first try, and by what
local time the next day we had it. Run: python scripts/entry_timing.py
"""
import datetime as dt
import json
from collections import Counter
from pathlib import Path
from zoneinfo import ZoneInfo

DATA = Path(__file__).resolve().parent.parent / "docs" / "data"
CT = ZoneInfo("America/Chicago")


def local(ts):
    return dt.datetime.strptime(ts, "%Y-%m-%dT%H:%MZ").replace(tzinfo=dt.timezone.utc).astimezone(CT)


def main():
    box = json.loads((DATA / "boxscores.json").read_text())
    games = json.loads((DATA / "games.json").read_text())
    rows = []
    for gid, b in box.items():
        if "first_try" not in b or gid not in games:
            continue
        gd = dt.date.fromisoformat(games[gid]["date"])
        first, found = local(b["first_try"]), (local(b["found"]) if b.get("found") else None)
        rows.append((gd, first, found))
    if not rows:
        print("No timing data yet.")
        return
    print(f"{len(rows)} games with timing data")
    in_first = sum(1 for gd, f, fd in rows if fd and fd == f)
    print(f"Already entered at our first try: {in_first} ({in_first / len(rows):.0%})")
    # Share entered by a given time the morning after the game (only games first tried the next morning or later)
    for hh, mm in ((8, 30), (10, 30), (13, 30), (17, 30)):
        n = have = 0
        for gd, f, fd in rows:
            cut = dt.datetime.combine(gd + dt.timedelta(days=1), dt.time(hh, mm), CT)
            if f > cut:
                continue          # we didn't look by then, so it can't tell us anything
            n += 1
            have += bool(fd and fd <= cut)
        if n:
            print(f"  entered by {hh % 12 or 12}:{mm:02d} {'AM' if hh < 12 else 'PM'} the next day: {have} of {n} ({have / n:.0%})")
    never = sum(1 for gd, f, fd in rows if not fd)
    print(f"Still not entered: {never}")
    print("First-try hour (local):", dict(sorted(Counter(f.hour for gd, f, fd in rows).items())))


if __name__ == "__main__":
    main()
