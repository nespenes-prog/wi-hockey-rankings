"""Opponent-adjusted penalty ratings ("Most Penalized") with weekly history.

Expected penalties a team takes in a game = league average * its Taking rating *
the opponent's Drawing rating. 100 = average for both. Every team starts as if it
had played PEN_PRIOR_GAMES average games, so one wild night can't dominate.
"""
import datetime as dt, json
from collections import defaultdict
import config as C
from scrape import DATA

def fit(games):
    """games: list of (team, opp, penalties_taken). Returns avg, take, draw."""
    teams = sorted({t for t, o, _ in games} | {o for t, o, _ in games})
    avg = sum(p for _, _, p in games) / len(games)
    take = {t: 1.0 for t in teams}; draw = {t: 1.0 for t in teams}
    k = C.PEN_PRIOR_GAMES
    for _ in range(300):
        tk = defaultdict(float); te = defaultdict(float); dk = defaultdict(float); de = defaultdict(float)
        for t, o, p in games:
            tk[t] += p; te[t] += avg * draw[o]
            dk[o] += p; de[o] += avg * take[t]
        nt = {t: (tk[t] + k * avg) / (te[t] + k * avg) for t in teams}
        nd = {t: (dk[t] + k * avg) / (de[t] + k * avg) for t in teams}
        done = max(max(abs(nt[t] - take[t]), abs(nd[t] - draw[t])) for t in teams) < 1e-9
        take, draw = nt, nd
        if done: break
    return avg, take, draw

def main():
    games = json.loads((DATA / "games.json").read_text())
    for x in games.values():  # a score only counts once the site marks the game final
        if not x.get("final"):
            x["ag"] = x["hg"] = None
    box = json.loads((DATA / "boxscores.json").read_text()) if (DATA / "boxscores.json").exists() else {}
    teams = json.loads((DATA / "teams.json").read_text()) if (DATA / "teams.json").exists() else {}
    out = dict(updated=dt.datetime.now(dt.timezone.utc).isoformat(timespec="minutes"), genders={})
    for g in C.LEAGUES:
        ranked = {tid for tid, t in teams.items() if t.get("g") == g}
        rows = []  # (date, team, opp, pen, pim, major, types, kinds or None if not split yet)
        big = defaultdict(list)  # team -> majors/misconducts/DQs with when and where, for finding video
        players = defaultdict(dict)  # team -> jersey -> [penalties, minutes]
        scoring = defaultdict(lambda: dict(gd=0, pp=0, sh=0, en=0, ppa=0, sha=0, p={}))
        played = 0
        for gid, x in games.items():
            if x["g"] != g or x["ag"] is None or not x["a"] or not x["h"]:
                continue
            played += 1
            b = box.get(gid)
            if not b or b.get("status") != "ok":
                continue
            d = dt.date.fromisoformat(x["date"])
            split = b.get("v", 1) >= 4
            rows.append((d, x["a"], x["h"], b["a_pen"], b["a_pim"], b.get("a_major", 0), b.get("a_types", {}), b.get("a_kinds") if split else None))
            rows.append((d, x["h"], x["a"], b["h_pen"], b["h_pim"], b.get("h_major", 0), b.get("h_types", {}), b.get("h_kinds") if split else None))
            for side, t, o, home in (("a", x["a"], x["h"], False), ("h", x["h"], x["a"], True)):
                for per, clk, num, call, kind in b.get(side + "_big", []):
                    big[t].append([x["date"], o, home, per, clk, num, call, kind, x.get("time"), x.get("rink"), gid])
            for side, t in (("a", x["a"]), ("h", x["h"])):
                for num, (n, m) in b.get(side + "_players", {}).items():
                    pl = players[t].setdefault(num, [0, 0]); pl[0] += n; pl[1] += m
            if b.get("gok"):   # goals that add up to the final score: scorers by jersey number, special teams
                for side, t, o in (("a", x["a"], x["h"]), ("h", x["h"], x["a"])):
                    sc = scoring[t]; sc["gd"] += 1
                    for per, clk, num, assists, tags in b.get(side + "_goals", []):
                        p_ = sc["p"].setdefault(num, [0, 0]); p_[0] += 1
                        for an in assists:
                            q_ = sc["p"].setdefault(an, [0, 0]); q_[1] += 1
                        for tg in tags:
                            sc[tg.lower()] += 1
                            if tg == "PP": scoring[o]["ppa"] += 1
                            if tg == "SH": scoring[o]["sha"] += 1
        if not rows:
            out["genders"][g] = dict(weeks=[], coverage=[0, played]); continue
        first, latest = min(r[0] for r in rows), max(r[0] for r in rows)
        cuts, sun = [], first + dt.timedelta(days=(6 - first.weekday()) % 7)
        while sun < latest:
            cuts.append(sun); sun += dt.timedelta(days=7)
        cuts.append(latest)
        weeks, prev = [], {}
        for c in cuts:
            rs = [r for r in rows if r[0] <= c]
            avg, take, draw = fit([(r[1], r[2], r[3]) for r in rs])
            agg = defaultdict(lambda: dict(gp=0, pen=0, pim=0, maj=0, drawn=0, mj=0, mc=0, dq=0, unsorted=0, types=defaultdict(int)))
            for d, t, o, pen, pim, maj, types, kinds in rs:
                a = agg[t]; a["gp"] += 1; a["pen"] += pen; a["pim"] += pim; a["maj"] += maj
                if kinds is None:
                    a["unsorted"] += maj  # read before majors/misconducts/DQs were counted separately
                else:
                    a["mj"] += kinds.get("Major", 0); a["mc"] += kinds.get("Misconduct", 0); a["dq"] += kinds.get("DQ", 0)
                for k, v in types.items(): a["types"][k] += v
                agg[o]["drawn"] += pen
            out_rows = []
            for t, a in agg.items():
                if t.startswith("x") or (ranked and t not in ranked):
                    continue
                top = sorted(a["types"].items(), key=lambda kv: (-kv[1], kv[0]))[:5]
                out_rows.append(dict(id=t, gp=a["gp"], ppg=round(a["pen"] / a["gp"], 2), pimpg=round(a["pim"] / a["gp"], 1),
                                     maj=a["maj"], mj=a["mj"], mc=a["mc"], dq=a["dq"], unsorted=a["unsorted"], dpg=round(a["drawn"] / a["gp"], 2),
                                     take=round(take[t] * 100), draw=round(draw[t] * 100), top=top))
            out_rows.sort(key=lambda r: (-r["take"], -r["ppg"]))
            for i, r in enumerate(out_rows):
                r["rk"] = i + 1
                r["chg"] = (prev[r["id"]] - r["rk"]) if r["id"] in prev else None
            prev = {r["id"]: r["rk"] for r in out_rows}
            weeks.append(dict(through=c.isoformat(), live=(c == latest and c.weekday() != 6), avg=round(avg, 2), rows=out_rows))
        # Season penalty leaders (by jersey number) and projected penalties, on the latest week only
        avg, take, draw = fit([(r[1], r[2], r[3]) for r in rows])
        today = dt.date.today()
        upcoming = defaultdict(list)
        for x in sorted(games.values(), key=lambda x: x["date"]):
            if x["g"] != g or x["ag"] is not None or not x["a"] or not x["h"] or dt.date.fromisoformat(x["date"]) < today:
                continue
            for t, o, home in ((x["a"], x["h"], False), (x["h"], x["a"], True)):
                if len(upcoming[t]) < 6:
                    upcoming[t].append([x["date"], o, home,
                                        round(avg * take.get(t, 1.0) * draw.get(o, 1.0), 1),
                                        round(avg * take.get(o, 1.0) * draw.get(t, 1.0), 1)])
        # Every game this season for each team, newest first: penalties both ways, expected, or why there's no data
        played_list = defaultdict(list)
        for gid, x in games.items():
            if x["g"] != g or not x["a"] or not x["h"]:
                continue
            gday = dt.date.fromisoformat(x["date"])
            if x["ag"] is None and not (today - dt.timedelta(days=14) <= gday < today):
                continue  # future game, or an old one that was never played
            b = box.get(gid)
            for side, t, o, home in (("a", x["a"], x["h"], False), ("h", x["h"], x["a"], True)):
                ef, ea = round(avg * take.get(t, 1.0) * draw.get(o, 1.0), 1), round(avg * take.get(o, 1.0) * draw.get(t, 1.0), 1)
                mine, theirs = (x["ag"], x["hg"]) if side == "a" else (x["hg"], x["ag"])
                if x["ag"] is None:
                    state, pf, pa, pim = "pending", None, None, None
                elif b and b.get("status") == "ok":
                    other = "h" if side == "a" else "a"
                    state, pf, pa, pim = "ok", b[side + "_pen"], b[other + "_pen"], b[side + "_pim"]
                else:
                    state, pf, pa, pim = "missing", None, None, None
                played_list[t].append([x["date"], o, home, mine, theirs, state, pf, pa, pim, ef, ea])
        for r in weeks[-1]["rows"]:
            r["games"] = sorted(played_list.get(r["id"], []), key=lambda e: e[0], reverse=True)
            pl = sorted(players.get(r["id"], {}).items(), key=lambda kv: (-kv[1][1], -kv[1][0], int(kv[0])))[:5]
            r["leaders"] = [[num, n, m] for num, (n, m) in pl]
            sc = scoring.get(r["id"])
            if sc and sc["gd"]:
                top = sorted(sc["p"].items(), key=lambda kv: (-(kv[1][0] + kv[1][1]), -kv[1][0], int(kv[0]) if kv[0].isdigit() else 999))[:6]
                r["scoring"] = dict(gd=sc["gd"], pp=sc["pp"], sh=sc["sh"], en=sc["en"], ppa=sc["ppa"], sha=sc["sha"], top=[[num, g_, a_] for num, (g_, a_) in top])
            r["next"] = upcoming.get(r["id"], [])
            r["big"] = sorted(big.get(r["id"], []), key=lambda e: (e[0], e[10], e[3], e[4]), reverse=True)
        with_data = len({gid for gid, b in box.items() if b.get("status") == "ok" and games.get(gid, {}).get("g") == g})
        out["genders"][g] = dict(weeks=weeks, coverage=[with_data, played])
    (DATA / "penalties.json").write_text(json.dumps(out, separators=(",", ":")))
    for g, v in out["genders"].items():
        print(f"{g}: penalty data for {v['coverage'][0]} of {v['coverage'][1]} completed games")

if __name__ == "__main__":
    main()
