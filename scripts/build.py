"""Turn stored games into ratings, weekly history and predictions for the web page."""
import datetime as dt, json, math
from collections import defaultdict
from pathlib import Path
import config as C
from summaries import summarize

DATA = Path(__file__).resolve().parent.parent / "docs" / "data"

def krach(games):
    teams = sorted({t for x in games for t in (x["a"], x["h"])})
    W = defaultdict(float); N = defaultdict(lambda: defaultdict(float))
    for x in games:
        a, h = x["a"], x["h"]
        if x["ag"] > x["hg"]: W[a] += 1
        elif x["hg"] > x["ag"]: W[h] += 1
        else: W[a] += .5; W[h] += .5
        N[a][h] += 1; N[h][a] += 1
    K = {t: 100.0 for t in teams}
    for _ in range(3000):
        new = {t: (W[t] + .5) / (sum(n / (K[t] + K[o]) for o, n in N[t].items()) + 1 / (K[t] + C.GHOST_RATING)) for t in teams}
        done = max(abs(new[t] - K[t]) / K[t] for t in teams) < 1e-10
        K = new
        if done: break
    sos = {t: sum(K[o] * n for o, n in N[t].items()) / sum(N[t].values()) for t in teams}
    return K, sos

def goal_rating(games):
    teams = sorted({t for x in games for t in (x["a"], x["h"])})
    R = {t: 0.0 for t in teams}
    for _ in range(1000):
        acc = defaultdict(float); cnt = defaultdict(int)
        for x in games:
            m = max(-C.GOAL_CAP, min(C.GOAL_CAP, x["hg"] - x["ag"]))
            acc[x["h"]] += m + R[x["a"]]; cnt[x["h"]] += 1
            acc[x["a"]] += -m + R[x["h"]]; cnt[x["a"]] += 1
        new = {t: acc[t] / (cnt[t] + C.GOAL_RIDGE) for t in teams}
        mean = sum(new.values()) / len(new)
        new = {t: v - mean for t, v in new.items()}
        done = max(abs(new[t] - R[t]) for t in teams) < 1e-9
        R = new
        if done: break
    return R

def goal_win(xa, xh):
    """Chance the home team wins if goals are Poisson with these means; a tie counts as half."""
    import math
    pa = [math.exp(-xa) * xa ** k / math.factorial(k) for k in range(16)]
    ph = [math.exp(-xh) * xh ** k / math.factorial(k) for k in range(16)]
    win = sum(ph[h] * pa[a] for h in range(16) for a in range(h))
    tie = sum(ph[k] * pa[k] for k in range(16))
    return win + tie / 2


def score_model(games):
    """Attack and defense strengths so that expected goals = avg * attack(team) * defense(opponent).
    Each team is pulled toward average by SCORE_PRIOR_GAMES imaginary average games."""
    teams = sorted({t for x in games for t in (x["a"], x["h"])})
    sides = [(x["a"], x["h"], min(x["ag"], C.SCORE_GOAL_CAP)) for x in games] + \
            [(x["h"], x["a"], min(x["hg"], C.SCORE_GOAL_CAP)) for x in games]
    avg = sum(g for _, _, g in sides) / len(sides)
    att = {t: 1.0 for t in teams}; dfn = {t: 1.0 for t in teams}
    k = C.SCORE_PRIOR_GAMES
    for _ in range(300):
        gf = defaultdict(float); ef = defaultdict(float); ga = defaultdict(float); ea = defaultdict(float)
        for t, o, g in sides:
            gf[t] += g; ef[t] += avg * dfn[o]
            ga[o] += g; ea[o] += avg * att[t]
        new_att = {t: (gf[t] + k * avg) / (ef[t] + k * avg) for t in teams}
        new_dfn = {t: (ga[t] + k * avg) / (ea[t] + k * avg) for t in teams}
        done = max(max(abs(new_att[t] - att[t]), abs(new_dfn[t] - dfn[t])) for t in teams) < 1e-9
        att, dfn = new_att, new_dfn
        if done: break
    return avg, att, dfn

def record(games, t):
    w = l = tie = 0
    for x in games:
        if t not in (x["a"], x["h"]): continue
        mine, theirs = (x["ag"], x["hg"]) if x["a"] == t else (x["hg"], x["ag"])
        w += mine > theirs; l += mine < theirs; tie += mine == theirs
    return w, l, tie

def main():
    games = list(json.loads((DATA / "games.json").read_text()).values())
    for x in games:  # a score only counts once the site marks the game final (not mid-game or half-entered)
        if not x.get("final"):
            x["ag"] = x["hg"] = None
    teams = json.loads((DATA / "teams.json").read_text()) if (DATA / "teams.json").exists() else {}
    today = dt.date.today()
    names = {}
    for x in games:
        names.setdefault(x["a"], x["a_name"]); names.setdefault(x["h"], x["h_name"])
    for tid, t in teams.items():
        names[tid] = t["name"]

    out = dict(updated=dt.datetime.now(dt.timezone.utc).isoformat(timespec="minutes"),
               source="wisconsinprephockey.net", genders={}, warnings=[])
    for g in C.LEAGUES:
        area_by_conf = {tid for tid, t in teams.items() if t.get("g") == g and t.get("conf", "").strip() in C.AREA_CONFERENCES[g]}
        area = area_by_conf or set(C.AREA_TEAM_IDS[g])
        ranked_ok = {tid for tid, t in teams.items() if t.get("g") == g} or None  # Wisconsin teams
        played = [x for x in games if x["g"] == g and x["a"] and x["h"] and x["ag"] is not None and x["hg"] is not None]
        if not played:
            out["genders"][g] = dict(weeks=[], results=[], upcoming=[], area=sorted(area)); continue
        first = min(dt.date.fromisoformat(x["date"]) for x in played)
        latest = max(dt.date.fromisoformat(x["date"]) for x in played)
        cuts, sun = [], first + dt.timedelta(days=(6 - first.weekday()) % 7)
        # Every Sunday that has passed closes a week, even with no games since; "Latest" is only added
        # when there are results after the last Sunday.
        today = dt.date.today()
        while sun < today and sun <= dt.date.fromisoformat(C.SEASON_LAST_DAY):
            cuts.append(sun); sun += dt.timedelta(days=7)
        if not cuts or latest > cuts[-1]:
            cuts.append(latest)
        weeks, prev = [], {}
        for c in cuts:
            gs = [x for x in played if dt.date.fromisoformat(x["date"]) <= c]
            K, sos = krach(gs); R = goal_rating(gs)
            rows = []
            for t in K:
                if t.startswith("x") or (ranked_ok is not None and t not in ranked_ok): continue
                w, l, tie = record(gs, t)
                rows.append(dict(id=t, k=round(K[t]), sos=round(sos[t]), gr=round(R[t], 2), w=w, l=l, t=tie))
            rows.sort(key=lambda r: -r["k"])
            arank = 0
            for i, r in enumerate(rows):
                r["rk"] = i + 1
                if r["id"] in area: arank += 1; r["ark"] = arank
                r["chg"] = (prev[r["id"]] - r["rk"]) if r["id"] in prev else None
            prev = {r["id"]: r["rk"] for r in rows}
            ranked_ids = {r["id"] for r in rows}
            before = [x for x in played if dt.date.fromisoformat(x["date"]) <= cuts[cuts.index(c) - 1]] if cuts.index(c) else []
            wk = dict(through=c.isoformat(), live=(c == latest and c != cuts[-2 if len(cuts) > 1 else -1] and c.weekday() != 6) if c == cuts[-1] else False, rows=rows)
            if c == cuts[-1] and not wk["live"]:
                wk["latest"] = latest.isoformat()   # last week is also the latest data; results through this date
            if before:
                wk["sum"] = summarize(before, gs, ranked_ids, names)
                wk["sum"]["since"] = cuts[cuts.index(c) - 1].isoformat()
            if c == cuts[-1]:  # the most recent game day on its own ("last night")
                prior = [x for x in played if dt.date.fromisoformat(x["date"]) < latest]
                if prior:
                    wk["night"] = summarize(prior, gs, ranked_ids, names)
                    wk["night"]["date"] = latest.isoformat()
            weeks.append(wk)
        K, _ = krach(played)
        avg, att, dfn = score_model(played)
        def xg(t, o):  # expected goals for t against o; unplayed teams count as average
            return round(avg * att.get(t, 1.0) * dfn.get(o, 1.0), 1)
        results = sorted(([x["date"], x["a"], x["h"], x["ag"], x["hg"], int(x["ot"])] for x in played), reverse=True)
        upcoming = []
        for x in sorted((x for x in games if x["g"] == g and x["ag"] is None and dt.date.fromisoformat(x["date"]) >= today), key=lambda x: x["date"]):
            # every upcoming game statewide (pages filter by team), so holiday tournaments etc. get projections too
            a, h = x["a"] or "?", x["h"] or "?"
            tbd = a == "?" or h == "?" or "TBD" in (x["a_name"] + x["h_name"]).upper()
            ka, kh = K.get(a, C.GHOST_RATING), K.get(h, C.GHOST_RATING)  # unplayed teams count as average
            # Win chance: half KRACH (who's been winning), half the goal model (by how much), so the chance
            # agrees with the projected score. The rankings themselves stay pure KRACH.
            ph = None if tbd else round(0.5 * kh / (ka + kh) + 0.5 * goal_win(avg * att.get(a, 1.0) * dfn.get(h, 1.0), avg * att.get(h, 1.0) * dfn.get(a, 1.0)), 3)
            upcoming.append([x["date"], a, h, ph, None if tbd else xg(a, h), None if tbd else xg(h, a)])
            names.setdefault(a, x["a_name"]); names.setdefault(h, x["h_name"])
        # Games already played (date before today) with no score posted yet, last 14 days
        pending = sorted(([x["date"], x["a"] or "?", x["h"] or "?"] for x in games
                          if x["g"] == g and x["ag"] is None and x["a"] and x["h"]
                          and 0 < (today - dt.date.fromisoformat(x["date"])).days <= 14), reverse=True)
        unknown = sorted({names.get(t, t) for x in played for t in (x["a"], x["h"]) if not t.startswith("x") and ranked_ok is not None and t not in ranked_ok})
        if unknown:
            out["warnings"].append(f"{g}: teams not in standings (not ranked): " + ", ".join(unknown))
        out["genders"][g] = dict(weeks=weeks, results=results, upcoming=upcoming, pending=pending, area=sorted(area))
    out["names"] = {t: n for t, n in names.items() if t}
    out["conf"] = {tid: t.get("conf", "") for tid, t in teams.items()}
    out["div"] = {tid: (2 if tid in C.DIVISION2_TEAM_IDS else 1) for tid, t in teams.items() if t.get("g") == "B"}
    (DATA / "rankings.json").write_text(json.dumps(out, separators=(",", ":")))
    for w in out["warnings"]:
        print("WARNING:", w)
    for g, v in out["genders"].items():
        if v["weeks"]:
            top = [r for r in v["weeks"][-1]["rows"] if r["id"] in v["area"]][:3]
            print(g, "top area:", ", ".join(f"#{r['rk']} {out['names'][r['id']]}" for r in top))

if __name__ == "__main__":
    main()
