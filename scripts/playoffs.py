"""Playoff picture: simulate the WIAA tournament from current ratings.

Each simulation first draws every team's "true" strength around its rating,
then plays out every remaining scheduled regular-season game with those
strengths and re-rates the league, so seeds come from season-end ratings;
teams with fewer games get a wider spread, so early-season odds stay humble.
Seeds are projected from our ratings (WIAA coaches set the real seeds at the
seeding meeting). Each sectional is a single-elimination bracket with the top
seeds getting byes: regional semifinal, regional final, sectional semifinal,
sectional final. The four sectional winners in a division meet at state,
seeded 1v4 and 2v3. Win chance in any game = K_a / (K_a + K_b).
"""
import datetime as dt
import json
import random
from collections import defaultdict
from pathlib import Path

import math

import config as C
from build import krach, record
from summaries import krach_fast

DATA = Path(__file__).resolve().parent.parent / "docs" / "data"
SECT = json.loads((Path(__file__).resolve().parent / "sectionals.json").read_text())
SIMS = 10000        # tournament only (no regular-season games left)
SEASON_SIMS = 2000  # when the rest of the regular season is played out too (each run re-rates every team)
ORDER16 = [1, 16, 8, 9, 5, 12, 4, 13, 6, 11, 3, 14, 7, 10, 2, 15]  # standard 16-team bracket


def play(a, b, K, rng):
    if a is None: return b
    if b is None: return a
    return a if rng.random() < K[a] / (K[a] + K[b]) else b


def sectional(seeded, K, rng, hit):
    """seeded: team ids in seed order. Records how far each team got in hit[t][round]."""
    slots = [seeded[s - 1] if s <= len(seeded) else None for s in ORDER16]
    rnd = 0
    while len(slots) > 1:
        slots = [play(slots[i], slots[i + 1], K, rng) for i in range(0, len(slots), 2)]
        rnd += 1
        for t in slots:
            if t is not None:
                hit[t][rnd] += 1   # 1 = won regional semi (or bye), 2 = won regional, 3 = won sectional semi, 4 = won sectional
    return slots[0]


def main():
    games = list(json.loads((DATA / "games.json").read_text()).values())
    for x in games:
        if not x.get("final"):
            x["ag"] = x["hg"] = None
    out = {"dates": SECT.get("dates"), "hosts": SECT.get("hosts"), "updated": dt.datetime.now(dt.timezone.utc).isoformat(timespec="minutes"), "divisions": {}, "sims": {}}
    rng = random.Random(2027)
    today = dt.date.today().isoformat()
    for g, keys in (("B", ("B1", "B2")), ("G", ("G",))):
        keys = [k for k in keys if SECT.get(k)]
        for k in ("B1", "B2", "G"):
            if k not in keys and k[0] == g:
                out["divisions"][k] = None
        if not keys:
            continue
        played = [x for x in games if x["g"] == g and x["ag"] is not None and x["a"] and x["h"]]
        K, _ = krach(played)
        secs_all = {k: SECT[k] for k in keys}
        for k in keys:
            for t in {t for ids in secs_all[k].values() for t in ids}:
                K.setdefault(t, C.GHOST_RATING)
        gp = defaultdict(int)
        for x in played:
            gp[x["a"]] += 1; gp[x["h"]] += 1
        remaining = [x for x in games if x["g"] == g and x["ag"] is None and x["a"] and x["h"] and x["date"] >= today]
        for x in remaining:
            for t in (x["a"], x["h"]):
                K.setdefault(t, C.GHOST_RATING)
        sd = {t: 2.0 / math.sqrt(gp[t] + 2) for t in K}   # spread of log-rating; shrinks as games are played
        n_sims = SEASON_SIMS if remaining else SIMS
        hit = defaultdict(lambda: defaultdict(int))
        seedcount = defaultdict(lambda: defaultdict(int))
        seedsum = defaultdict(float)
        wins = defaultdict(float); losses = defaultdict(float)
        for _ in range(n_sims):
            Ks = {t: K[t] * math.exp(rng.gauss(0, sd[t])) for t in K}
            if remaining:   # play out the rest of the regular season, then re-rate (once for both divisions)
                sim = []
                for x in remaining:
                    a_wins = rng.random() < Ks[x["a"]] / (Ks[x["a"]] + Ks[x["h"]])
                    sim.append(dict(a=x["a"], h=x["h"], ag=1 if a_wins else 0, hg=0 if a_wins else 1))
                    wins[x["a"] if a_wins else x["h"]] += 1; losses[x["h"] if a_wins else x["a"]] += 1
                Kend = krach_fast(played + sim, K, tol=1e-4)
            else:
                Kend = Ks
            for k in keys:
                secs = secs_all[k]
                winners = []
                for s_ in sorted(secs, key=int):
                    order = sorted(secs[s_], key=lambda t: -Kend.get(t, 0))   # seeds from season-end ratings
                    for i, t in enumerate(order):
                        seedcount[t][i + 1] += 1; seedsum[t] += i + 1
                    winners.append(sectional(order, Ks, rng, hit))         # games decided by true strength
                st = sorted(winners, key=lambda t: -Kend.get(t, 0))  # state is seeded after sectionals
                f1, f2 = play(st[0], st[3], Ks, rng), play(st[1], st[2], Ks, rng)
                hit[f1][5] += 1; hit[f2][5] += 1
                hit[play(f1, f2, Ks, rng)][6] += 1
        S_ = n_sims
        for k in keys:
            secs = secs_all[k]
            seeds = {s_: sorted(ids, key=lambda t: (seedsum[t], -K[t])) for s_, ids in secs.items()}   # by average projected seed
            div = {}
            for s_, ids in seeds.items():
                rows = []
                for i, t in enumerate(ids):
                    w, l, tie = record(played, t)
                    h, sc = hit[t], seedcount[t]
                    cum, lo_hi = 0, []
                    for q in sorted(sc):  # middle 80% of seeds
                        cum += sc[q]
                        if not lo_hi and cum >= 0.1 * S_: lo_hi.append(q)
                        if len(lo_hi) == 1 and cum >= 0.9 * S_: lo_hi.append(q); break
                    rows.append(dict(id=t, seed=i + 1, lo=lo_hi[0], hi=lo_hi[-1], top=round(sc.get(1, 0) / S_, 3),
                                     k=round(K[t]), gp=gp[t], w=w, l=l, t=tie, n=len(ids),
                                     pw=round(w + wins[t] / S_), pl=round(l + losses[t] / S_), left=sum(1 for x in remaining if t in (x["a"], x["h"])),
                                     p=[round(h[r] / S_, 3) for r in (1, 2, 3, 4)],  # reach: won reg. semi/bye, won regional, won sect. semi, won sectional
                                     reg=round(h[2] / S_, 3), sec=round(h[4] / S_, 3), final=round(h[5] / S_, 3), champ=round(h[6] / S_, 3)))
                div[s_] = rows
            out["divisions"][k] = div
            out["sims"][k] = dict(n=S_, remaining=len(remaining))
    (DATA / "playoffs.json").write_text(json.dumps(out, separators=(",", ":")))
    for key, div in out["divisions"].items():
        if not div: print(f"{key}: no sectional assignments yet"); continue
        fav = sorted((r for rows in div.values() for r in rows), key=lambda r: -r["champ"])[:3]
        print(f"{key}: state favorites " + ", ".join(f"{r['id']} {r['champ']:.0%}" for r in fav))


if __name__ == "__main__":
    main()
