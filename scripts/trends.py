"""Season trends: how scoring and calling change week by week.

Weeks run Monday-Sunday and are labeled by their Sunday. "Area" means games
with at least one of our area teams. Penalty numbers use games whose box score
has penalty details; scoring numbers use every final.
"""
import datetime as dt
import json
from collections import defaultdict
from pathlib import Path

import config as C

DATA = Path(__file__).resolve().parent.parent / "docs" / "data"


def week_end(d):
    return d + dt.timedelta(days=6 - d.weekday())


def new_bucket():
    return dict(games=0, goals=0, one=0, home_w=0, decided=0, hgoals=0, agoals=0,
                pgames=0, pen=0, pim=0, big=0, maj=0, mis=0, dq=0, hpen=0, apen=0, calls=defaultdict(int))


def add(b, x, box):
    gf = x["ag"] + x["hg"]
    b["games"] += 1; b["goals"] += gf; b["hgoals"] += x["hg"]; b["agoals"] += x["ag"]
    b["one"] += abs(x["ag"] - x["hg"]) <= 1
    if x["ag"] != x["hg"]:
        b["decided"] += 1; b["home_w"] += x["hg"] > x["ag"]
    if box and box.get("status") == "ok":
        b["pgames"] += 1
        b["pen"] += box["a_pen"] + box["h_pen"]; b["pim"] += box["a_pim"] + box["h_pim"]
        b["hpen"] += box["h_pen"]; b["apen"] += box["a_pen"]
        for s in ("a", "h"):
            k = box.get(s + "_kinds")
            if k:
                b["maj"] += k.get("Major", 0); b["mis"] += k.get("Misconduct", 0); b["dq"] += k.get("DQ", 0)
            else:
                b["maj"] += box.get(s + "_major", 0)
            for call, n in box.get(s + "_types", {}).items():
                b["calls"][call] += n


def summarize(b):
    r = lambda v, n, p=2: round(v / n, p) if n else None
    return dict(games=b["games"], gpg=r(b["goals"], b["games"]), one=r(b["one"], b["games"], 3),
                home_w=r(b["home_w"], b["decided"], 3), hgpg=r(b["hgoals"], b["games"]), agpg=r(b["agoals"], b["games"]),
                pgames=b["pgames"], ppg=r(b["pen"], b["pgames"]), pimpg=r(b["pim"], b["pgames"]),
                hppg=r(b["hpen"], b["pgames"]), appg=r(b["apen"], b["pgames"]),
                bigpg=r(b["maj"] + b["mis"] + b["dq"], b["pgames"], 3), maj=b["maj"], mis=b["mis"], dq=b["dq"])


def main():
    games = json.loads((DATA / "games.json").read_text())
    box = json.loads((DATA / "boxscores.json").read_text())
    ranks = json.loads((DATA / "rankings.json").read_text())
    out = {"updated": dt.datetime.now(dt.timezone.utc).isoformat(timespec="minutes"), "genders": {}}
    today = dt.date.today()
    for g in ("B", "G"):
        area = set(ranks["genders"].get(g, {}).get("area", []))
        weeks = defaultdict(lambda: {"all": new_bucket(), "area": new_bucket()})
        season = {"all": new_bucket(), "area": new_bucket()}
        for gid, x in games.items():
            if x["g"] != g or not x.get("final") or x["ag"] is None or not x["a"] or not x["h"]:
                continue
            d = dt.date.fromisoformat(x["date"])
            w = week_end(d)
            scopes = ["all"] + (["area"] if (x["a"] in area or x["h"] in area) else [])
            for sc in scopes:
                add(weeks[w][sc], x, box.get(gid))
                add(season[sc], x, box.get(gid))
        wk_list = []
        for w in sorted(weeks):
            wk_list.append(dict(end=w.isoformat(), partial=w >= today,
                                all=summarize(weeks[w]["all"]), area=summarize(weeks[w]["area"]),
                                calls={k: v for k, v in weeks[w]["all"]["calls"].items()},
                                pgames=weeks[w]["all"]["pgames"]))
        # Calls: season totals, and early vs recent rate per game (first half of the weeks vs the last two full weeks)
        tot = season["all"]["calls"]
        top = sorted(tot, key=lambda c: -tot[c])[:12]
        full = [w for w in wk_list if not w["partial"]]
        half = max(1, len(full) // 2)
        early, recent = full[:half], full[-2:] if len(full) >= 4 else full[half:]
        def rate(ws, c):
            n = sum(w["pgames"] for w in ws)
            return round(sum(w["calls"].get(c, 0) for w in ws) / n, 3) if n else None
        calls = []
        for c in top:
            calls.append(dict(call=c, n=tot[c], pg=round(tot[c] / season["all"]["pgames"], 3) if season["all"]["pgames"] else None,
                              early=rate(early, c), recent=rate(recent, c),
                              weekly=[round(w["calls"].get(c, 0) / w["pgames"], 3) if w["pgames"] else None for w in wk_list]))
        for w in wk_list:
            w.pop("calls")
        out["genders"][g] = dict(weeks=wk_list, season=dict(all=summarize(season["all"]), area=summarize(season["area"])),
                                 calls=calls, early=[w["end"] for w in early], recent=[w["end"] for w in recent])
    (DATA / "trends.json").write_text(json.dumps(out, separators=(",", ":")))
    for g, d in out["genders"].items():
        s = d["season"]["all"]
        print(f"{g}: {s['games']} games, {s['gpg']} goals and {s['ppg']} penalties per game over {len(d['weeks'])} weeks")


if __name__ == "__main__":
    main()
