"""Team Center data: a full profile for every team, plus conference standings.

Reads the files the other steps already write (games, box scores, rankings,
penalties, playoffs) and writes docs/data/team_center.json. Nothing is fetched.

Notes
- Goal clocks count up (time elapsed in the period), so goals can be put in order.
- Goals only count from box scores whose goals add up to the final score (gok).
- Power-play % is estimated: PP goals / the opponent's minor penalties (each minor
  is roughly one power play). Penalty kill % is the same thing from the other side.
"""
import datetime as dt
import json
import random
from collections import defaultdict
from pathlib import Path

DATA = Path(__file__).resolve().parent.parent / "docs" / "data"
PER = {"1st": 1, "2nd": 2, "3rd": 3, "OT": 4, "OT2": 5}
SIMS = 5000


def secs(c):
    try:
        m, s = c.split(":")
        return int(m) * 60 + int(s)
    except Exception:
        return 0


def load(name, default=None):
    p = DATA / name
    return json.loads(p.read_text()) if p.exists() else default


def rec_str(w, l, t):
    return f"{w}-{l}" + (f"-{t}" if t else "")


def main():
    games = load("games.json", {})
    box = load("boxscores.json", {})
    R = load("rankings.json", {})
    P = load("penalties.json", {})
    PO = load("playoffs.json", {}) or {}
    names, conf = R.get("names", {}), R.get("conf", {})
    today = dt.date.today().isoformat()
    out = {"updated": dt.datetime.now(dt.timezone.utc).isoformat(timespec="minutes"), "genders": {}}

    # playoff rows by team
    po = {}
    for key, div in (PO.get("divisions") or {}).items():
        for s_, rows in (div or {}).items():
            for r in rows:
                po[r["id"]] = dict(div=key, sec=s_, seed=r["seed"], lo=r["lo"], hi=r["hi"], reg=r["reg"], secw=r["sec"],
                                   final=r["final"], champ=r["champ"], pw=r.get("pw"), pl=r.get("pl"))

    for g in ("B", "G"):
        RG = R["genders"][g]
        weeks = RG["weeks"]
        latest = {r["id"]: r for r in weeks[-1]["rows"]}
        K = {i: r["k"] for i, r in latest.items()}
        rank = {i: r["rk"] for i, r in latest.items()}
        hist = defaultdict(list)
        for w in weeks:
            for r in w["rows"]:
                hist[r["id"]].append([w["through"], r["rk"], r["k"]])
        pen_rows = {r["id"]: r for r in (P.get("genders", {}).get(g, {}).get("weeks") or [{}])[-1].get("rows", [])}
        up = {(u[0], u[1], u[2]): u for u in RG.get("upcoming", [])}

        played = sorted([dict(gid=k, **x) for k, x in games.items()
                         if x["g"] == g and x.get("final") and x["ag"] is not None and x["a"] and x["h"]], key=lambda x: x["date"])
        future = sorted([dict(gid=k, **x) for k, x in games.items()
                         if x["g"] == g and not x.get("final") and x["a"] and x["h"] and x["date"] >= today], key=lambda x: x["date"])

        T = {}
        def team(t):
            if t not in T:
                T[t] = dict(id=t, res=[], per_f=[0] * 5, per_a=[0] * 5, pg=0, ppg=0, ppga=0, shg=0, shga=0, eng=0, opp_minors=0, own_minors=0,
                            players=defaultdict(lambda: [0, 0, 0, 0, 0]),   # goals, assists, PP points, penalties, PIM
                            flow=dict(first=[0, 0, 0], notfirst=[0, 0, 0], lead2=[0, 0, 0], tied2=[0, 0, 0], trail2=[0, 0, 0], comeback=0, blown=0),
                            flow_games=0)
            return T[t]

        for x in played:
            b = box.get(x["gid"], {})
            for side, t, o in (("a", x["a"], x["h"]), ("h", x["h"], x["a"])):
                gf, ga = (x["ag"], x["hg"]) if side == "a" else (x["hg"], x["ag"])
                res = "W" if gf > ga else "L" if gf < ga else "T"
                tm = team(t)
                tm["res"].append([x["date"], o, side == "h", gf, ga, bool(x.get("ot")), res, x.get("rink"), x["gid"]])
                if b.get("status") == "ok":
                    other = "h" if side == "a" else "a"
                    for num, (n, m) in b.get(side + "_players", {}).items():
                        p_ = tm["players"][num]; p_[3] += n; p_[4] += m
                    kd_o, kd_s = b.get(other + "_kinds") or {}, b.get(side + "_kinds") or {}
                    big_o = sum(kd_o.values()) if kd_o else b.get(other + "_major", 0)
                    big_s = sum(kd_s.values()) if kd_s else b.get(side + "_major", 0)
                    if b.get("gok"):
                        tm["pg"] += 1
                        tm["opp_minors"] += max(0, b[other + "_pen"] - big_o)
                        tm["own_minors"] += max(0, b[side + "_pen"] - big_s)
                        for per, clk, num, assists, tags in b.get(side + "_goals", []):
                            tm["per_f"][PER.get(per, 3) - 1] += 1
                            p_ = tm["players"][num]; p_[0] += 1
                            for an in assists:
                                tm["players"][an][1] += 1
                            if "PP" in tags:
                                tm["ppg"] += 1; p_[2] += 1
                                for an in assists: tm["players"][an][2] += 1
                            if "SH" in tags: tm["shg"] += 1
                            if "EN" in tags: tm["eng"] += 1
                        for per, clk, num, assists, tags in b.get(other + "_goals", []):
                            tm["per_a"][PER.get(per, 3) - 1] += 1
                            if "PP" in tags: tm["ppga"] += 1
                            if "SH" in tags: tm["shga"] += 1
            # Game flow (needs both teams' goals in order)
            if b.get("gok"):
                ev = [(PER.get(e[0], 3), secs(e[1]), "a") for e in b.get("a_goals", [])] + [(PER.get(e[0], 3), secs(e[1]), "h") for e in b.get("h_goals", [])]
                ev.sort()
                for side, t in (("a", x["a"]), ("h", x["h"])):
                    gf, ga = (x["ag"], x["hg"]) if side == "a" else (x["hg"], x["ag"])
                    ri = 0 if gf > ga else 1 if gf < ga else 2
                    fl = team(t)["flow"]; team(t)["flow_games"] += 1
                    if ev:
                        (fl["first"] if ev[0][2] == side else fl["notfirst"])[ri] += 1
                    f2 = sum(1 for e in ev if e[0] <= 2 and e[2] == side); a2 = sum(1 for e in ev if e[0] <= 2 and e[2] != side)
                    (fl["lead2"] if f2 > a2 else fl["trail2"] if f2 < a2 else fl["tied2"])[ri] += 1
                    # trailed at any point and won / led at any point and lost
                    diff, lo, hi = 0, 0, 0
                    for e in ev:
                        diff += 1 if e[2] == side else -1
                        lo, hi = min(lo, diff), max(hi, diff)
                    if ri == 0 and lo < 0: fl["comeback"] += 1
                    if ri == 1 and hi > 0: fl["blown"] += 1

        # Conference standings, with a simulation of the remaining conference games
        confs = defaultdict(list)
        for t in latest:
            if conf.get(t):
                confs[conf[t]].append(t)
        conf_tables = {}
        rng = random.Random(7)
        for cname, ids in confs.items():
            if len(ids) < 3 or cname.lower().startswith("independ"):
                continue
            ids_set = set(ids)
            stand = {t: [0, 0, 0] for t in ids}
            for x in played:
                if x["a"] in ids_set and x["h"] in ids_set:
                    if x["ag"] > x["hg"]: stand[x["a"]][0] += 1; stand[x["h"]][1] += 1
                    elif x["ag"] < x["hg"]: stand[x["h"]][0] += 1; stand[x["a"]][1] += 1
                    else: stand[x["a"]][2] += 1; stand[x["h"]][2] += 1
            rem = [x for x in future if x["a"] in ids_set and x["h"] in ids_set]
            probs = []
            for x in rem:
                u = up.get((x["date"], x["a"], x["h"]))
                ph = u[3] if u and u[3] is not None else K.get(x["h"], 1) / (K.get(x["h"], 1) + K.get(x["a"], 1))
                probs.append(ph)
            title, finish, pts_sum = defaultdict(float), defaultdict(float), defaultdict(float)
            for _ in range(SIMS):
                pts = {t: 2 * stand[t][0] + stand[t][2] for t in ids}
                for x, ph in zip(rem, probs):
                    pts[x["h"] if rng.random() < ph else x["a"]] += 2
                top = max(pts.values())
                leaders = [t for t in ids if pts[t] == top]
                for t in leaders:
                    title[t] += 1 / len(leaders) if len(leaders) > 1 else 1
                order = sorted(ids, key=lambda t: (-pts[t], -K.get(t, 0)))
                for i, t in enumerate(order):
                    finish[t] += i + 1; pts_sum[t] += pts[t]
            rows = []
            for t in ids:
                w, l, tie = stand[t]
                rows.append(dict(id=t, w=w, l=l, t=tie, pts=2 * w + tie, left=sum(1 for x in rem if t in (x["a"], x["h"])),
                                 proj_pts=round(pts_sum[t] / SIMS, 1), title=round(title[t] / SIMS, 3), avg_finish=round(finish[t] / SIMS, 1),
                                 rk=rank.get(t), w_all=latest[t]["w"], l_all=latest[t]["l"], t_all=latest[t]["t"]))
            rows.sort(key=lambda r: (-r["pts"], r["l"], -r["proj_pts"]))
            conf_tables[cname] = dict(rows=rows, remaining=len(rem))

        profiles = {}
        n_rank = len(latest)
        for t, tm in T.items():
            if t not in latest:
                continue
            res = tm["res"]
            def split(f):
                w = sum(1 for r in res if f(r) and r[6] == "W"); l = sum(1 for r in res if f(r) and r[6] == "L"); tt = sum(1 for r in res if f(r) and r[6] == "T")
                return [w, l, tt]
            top_cut = 25 if g == "B" else 10
            ranked = lambda r: rank.get(r[1], 999) <= top_cut
            gp = len(res)
            gf = sum(r[3] for r in res); ga = sum(r[4] for r in res)
            # streak
            streak = ""
            if res:
                last = res[-1][6]; n = 0
                for r in reversed(res):
                    if r[6] != last: break
                    n += 1
                streak = f"{last}{n}"
            def best(kind):
                c = [r for r in res if r[6] == kind and r[1] in K]
                if not c: return None
                r = max(c, key=lambda r: K[r[1]]) if kind == "W" else min(c, key=lambda r: K[r[1]])
                return [r[0], r[1], r[2], r[3], r[4], rank.get(r[1])]
            players = [[num, p[0], p[1], p[0] + p[1], p[2], p[3], p[4]] for num, p in tm["players"].items()]
            scorers = sorted([p for p in players if p[3]], key=lambda p: (-p[3], -p[1], int(p[0]) if p[0].isdigit() else 999))
            team_goals = sum(tm["per_f"])
            top3 = sum(p[1] for p in sorted(players, key=lambda p: -p[1])[:3])
            # road ahead
            fut = [x for x in future if t in (x["a"], x["h"])]
            ahead = []
            for x in fut:
                home = x["h"] == t; o = x["a"] if home else x["h"]
                u = up.get((x["date"], x["a"], x["h"]))
                ph = u[3] if u and u[3] is not None else (K.get(x["h"], 1) / (K.get(x["h"], 1) + K.get(x["a"], 1)))
                p_me = ph if home else 1 - ph
                ahead.append([x["date"], o, home, round(p_me, 3), rank.get(o), ([u[5], u[4]] if home else [u[4], u[5]]) if u and len(u) > 5 and u[4] is not None else None, x.get("time"), x.get("rink")])
            opp_k = [K[a[1]] for a in ahead if a[1] in K]
            pr = pen_rows.get(t, {})
            profiles[t] = dict(
                id=t, conf=conf.get(t), rk=rank.get(t), k=K.get(t), n=n_rank, hist=hist.get(t, []),
                rec=split(lambda r: True), home=split(lambda r: r[2]), away=split(lambda r: not r[2]),
                vs_ranked=split(ranked), one_goal=split(lambda r: abs(r[3] - r[4]) <= 1), ot=split(lambda r: r[5]),
                conf_rec=split(lambda r: conf.get(r[1]) and conf.get(r[1]) == conf.get(t) and not conf.get(t, "").lower().startswith("independ")),
                gp=gp, gf=gf, ga=ga, shutouts=sum(1 for r in res if r[4] == 0), shutout_l=sum(1 for r in res if r[3] == 0),
                last5=[r[6] for r in res[-5:]], last10=split(lambda r: r in res[-10:]), streak=streak,
                best_win=best("W"), worst_loss=best("L"), results=[r[:7] for r in res],
                per_f=tm["per_f"], per_a=tm["per_a"], goal_games=tm["pg"],
                pp=dict(g=tm["ppg"], opp=tm["opp_minors"], ga=tm["ppga"], own=tm["own_minors"], shg=tm["shg"], shga=tm["shga"], eng=tm["eng"]),
                scorers=scorers[:10], depth=round(top3 / team_goals, 3) if team_goals else None, team_goals=team_goals,
                pen_leaders=sorted([p for p in players if p[5]], key=lambda p: (-p[5], -p[6]))[:6],
                disc=dict(ppg=pr.get("ppg"), pimpg=pr.get("pimpg"), take=pr.get("take"), draw=pr.get("draw"), rk=pr.get("rk"),
                          mj=pr.get("mj"), mc=pr.get("mc"), dq=pr.get("dq"), top=pr.get("top"), big=pr.get("big", [])[:8]),
                flow=tm["flow"], flow_games=tm["flow_games"],
                ahead=ahead, sos_left=round(sum(opp_k) / len(opp_k)) if opp_k else None,
                toughest=sorted(ahead, key=lambda a: a[3])[:3], po=po.get(t),
            )
        out["genders"][g] = dict(profiles=profiles, conferences=conf_tables, area=RG.get("area", []), avg_k=round(sum(K.values()) / len(K)) if K else None)
    out["names"] = names
    (DATA / "team_center.json").write_text(json.dumps(out, separators=(",", ":")))
    for g, d in out["genders"].items():
        print(f"{g}: {len(d['profiles'])} team profiles, {len(d['conferences'])} conference tables")


if __name__ == "__main__":
    main()
