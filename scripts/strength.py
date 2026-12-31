"""Data check: works out the on-ice strength for every goal from the penalty times, and compares it
with what the box score says (the power play / shorthanded labels and the "X for Y" power plays).

Writes docs/data/data_check.json for the Team Center's Data check tab. Nothing is fetched or changed.

Rules used (WIAA / NFHS):
- 17-minute periods; OT1 is 8 minutes 5-on-5; OT2 is 5 minutes 3-on-3 (a penalty there makes it 4-on-3).
- Minors 2:00 and doubles 4:00 (two minors back to back); majors 5:00. 10-minute misconducts and game
  misconducts don't change the strength (any major that comes with them still counts).
- Coincidental penalties (same time, same length, both teams) cancel out: no change in strength.
- A team never goes below 3 skaters; a third penalty waits until one of the first two ends.
- A power-play goal ends the minor that has the least time left (the current half of a double minor).
  Majors run the full 5:00.
- Our power-play chances: one per penalty that puts the other team up a skater, plus one more for every
  power-play goal scored during a major (the "1 for 2" rule).
Things the box score can't tell us: pulled goalies (extra attacker), delayed penalties, penalty shots.
"""
import json
from collections import Counter
from pathlib import Path

DATA = Path(__file__).resolve().parent.parent / "docs" / "data"
PER_START = {"1st": 0, "2nd": 1020, "3rd": 2040, "OT": 3060, "OT2": 3540}
PER_LEN = {"1st": 1020, "2nd": 1020, "3rd": 1020, "OT": 480, "OT2": 300}


def tsec(per, clk):
    if per not in PER_START:
        return None
    try:
        m, s = clk.split(":")
        return PER_START[per] + int(m) * 60 + int(s)
    except Exception:
        return None


def simulate(b):
    """Returns (goals, chances) where goals = [[t, side, label, computed, strength text], ...]."""
    # a penalty with no minutes listed is taken as a minor
    pens = {s: [(tsec(p[0], p[1]), p[2] or 2) for p in b.get(s + "_pens", []) if p[2] in (0, 2, 4, 5)] for s in "ah"}
    pens = {s: [p for p in v if p[0] is not None] for s, v in pens.items()}
    # cancel coincidentals: equal penalties at the same time; if one side's is longer (a double minor
    # against a minor), only the difference is served
    for t in set(p[0] for p in pens["a"]) & set(p[0] for p in pens["h"]):
        for m in (5, 4, 2):
            while (t, m) in pens["a"] and (t, m) in pens["h"]:
                pens["a"].remove((t, m)); pens["h"].remove((t, m))
        for s, o in (("a", "h"), ("h", "a")):
            while (t, 4) in pens[s] and (t, 2) in pens[o]:
                pens[s].remove((t, 4)); pens[o].remove((t, 2)); pens[s].append((t, 2))
    events = []
    for s in "ah":
        for t, m in pens[s]:
            events.append((t, 0, "pen", s, m))
    goals = []
    for s in "ah":
        for e in b.get(s + "_goals", []):
            t = tsec(e[0], e[1])
            if t is not None:
                lab = "PP" if "PP" in e[4] else "SH" if "SH" in e[4] else "EN" if "EN" in e[4] else "EV"
                events.append((t, 1, "goal", s, lab))
    events.sort(key=lambda x: (x[0], x[1]))
    # serving: per side, list of [segments_left(list of seconds), is_major, start, end]
    serving = {"a": [], "h": []}
    waiting = {"a": [], "h": []}
    chances = {"a": 0, "h": 0}   # chances for side s = penalties by the other side
    majors_open = {"a": [], "h": []}   # (start, end) of majors by side

    def advance(now):
        for s in "ah":
            keep = []
            for p in serving[s]:
                while p["segs"] and p["start"] + p["segs"][0] <= now:
                    p["start"] += p["segs"].pop(0)
                if p["segs"]:
                    keep.append(p)
            serving[s] = keep
            while waiting[s] and len(serving[s]) < 2:
                w = waiting[s].pop(0); w["start"] = max(w["start"], now); serving[s].append(w)

    def skaters(now):
        ot2 = now >= PER_START["OT2"]
        na, nh = len(serving["a"]), len(serving["h"])
        if ot2:
            d = na - nh
            return (3, 3 + min(d, 2)) if d > 0 else (3 + min(-d, 2), 3) if d < 0 else (3, 3)
        return 5 - min(na, 2), 5 - min(nh, 2)

    out_goals = []
    for t, _, kind, s, x in events:
        advance(t)
        o = "h" if s == "a" else "a"
        if kind == "pen":
            m = x
            segs = [120, 120] if m == 4 else [300] if m == 5 else [120]
            p = {"segs": segs, "start": t, "major": m == 5}
            if len(serving[s]) < 2:
                serving[s].append(p)
            else:
                waiting[s].append(p)
            chances[o] += 1
            if m == 5:
                majors_open[s].append((t, t + 300))
        else:
            sa, sh = skaters(t)
            mine, theirs = (sa, sh) if s == "a" else (sh, sa)
            comp = "PP" if mine > theirs else "SH" if mine < theirs else "EV"
            out_goals.append([t, s, x, comp, f"{mine}v{theirs}"])
            if mine > theirs:
                # end the opponent's minor with the least time left; a goal during a major adds a chance
                mins_ = [p for p in serving[o] if not p["major"]]
                if mins_:
                    p = min(mins_, key=lambda p: p["start"] + p["segs"][0] - t)
                    p["segs"].pop(0); p["start"] = t
                    if not p["segs"]:
                        serving[o].remove(p)
                    advance(t)
                elif any(a_ <= t < b_ for a_, b_ in majors_open[o]):
                    chances[s] += 1
    return out_goals, chances


def main():
    box = json.loads((DATA / "boxscores.json").read_text())
    games = json.loads((DATA / "games.json").read_text())
    names = json.loads((DATA / "rankings.json").read_text()).get("names", {})
    rows, tot = [], Counter()
    for gid, b in box.items():
        g = games.get(gid)
        if not g or b.get("status") != "ok" or b.get("v", 0) < 9 or "a_pens" not in b:
            continue
        goals, ours = simulate(b)
        tot["games"] += 1
        issues = []
        glist = []
        for t, s, lab, comp, txt in goals:
            ok = lab == "EN" or lab == comp
            tot["goals"] += 1; tot["goals_match"] += ok
            per = next(p for p in ("OT2", "OT", "3rd", "2nd", "1st") if t >= PER_START[p])
            clk = t - PER_START[per]
            glist.append([per, f"{clk // 60}:{clk % 60:02d}", s, lab, txt, ok])
        if any(p[2] == 0 for side in "ah" for p in b.get(side + "_pens", [])):
            issues.append("penalty_minutes_missing")
        bad_goals = [x for x in glist if not x[5]]
        if bad_goals:
            issues.append("goal_strength")
        site = {s: b.get(s + "_pp") for s in "ah"}
        for s in "ah":
            o = "h" if s == "a" else "a"
            if not site[s]:
                continue
            g_, ch = site[s]
            tot["sides"] += 1
            if ch == ours[s]:
                tot["chances_match"] += 1
            else:
                issues.append("chances")
            if g_ > ch:
                issues.append("more_goals_than_chances")
            labeled = sum(1 for e in b.get(s + "_goals", []) if "PP" in e[4])
            if b.get("gok") and labeled != g_:
                issues.append("pp_goals_vs_labels")
        if site["a"] and site["h"] and site["a"][1] == 0 and site["h"][1] == 0 and (b.get("a_pen", 0) + b.get("h_pen", 0)) > 0:
            issues.append("power_plays_not_entered")
        for s in "ah":
            sog = b.get(s + "_sog")
            if sog and any(v is None for v in sog):
                issues.append("shots_missing")
            if sog:
                byp = Counter(e[0] for e in b.get(s + "_goals", []))
                if any(v is not None and i < 3 and v < byp.get(("1st", "2nd", "3rd")[i], 0) for i, v in enumerate(sog)):
                    issues.append("fewer_shots_than_goals")
        issues = sorted(set(issues))
        for i in issues:
            tot["issue_" + i] += 1
        if issues:
            rows.append(dict(
                gid=gid, date=g["date"], g=g["g"], a=g["a_name"], h=g["h_name"], ag=g["ag"], hg=g["hg"], ot=bool(g.get("ot")),
                issues=issues, site_pp=[site["a"], site["h"]], our_ch=[ours["a"], ours["h"]],
                pens=[b.get("a_pen"), b.get("h_pen")], sog=[b.get("a_sog"), b.get("h_sog")],
                goals=glist, ptimes=[b.get("a_pens"), b.get("h_pens")]))
    rows.sort(key=lambda r: r["date"], reverse=True)
    left = sum(1 for b in box.values() if b.get("status") == "ok" and b.get("v", 0) < 9)
    out = dict(updated=games and max(x["date"] for x in games.values() if x.get("final")), totals=dict(tot), left=left, games=rows)
    (DATA / "data_check.json").write_text(json.dumps(out, separators=(",", ":")))
    gm = tot["goals_match"] / tot["goals"] if tot["goals"] else 0
    cm = tot["chances_match"] / tot["sides"] if tot["sides"] else 0
    print(f"Data check: {tot['games']} games; goal strength matches the box score labels {gm:.1%} of {tot['goals']} goals; "
          f"our power-play chances match the site's {cm:.1%} of {tot['sides']} team-games; {len(rows)} games flagged; {left} still to re-read")


if __name__ == "__main__":
    main()
