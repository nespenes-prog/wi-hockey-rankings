"""Plain-English summaries of why teams moved between two ranking snapshots.

For a period (one night, or one week) we compare ratings fit on the games before
the period with ratings fit after it. For each team we also fit two "what if"
versions to split its change into:
  own    - its own new games only (everyone else frozen)
  league - everyone else's new games only (its own games left out)
Whichever part is bigger is the main reason it moved.
"""
import math
from collections import defaultdict

import config as C


def krach_fast(games, init=None, tol=1e-7):
    """Same model as build.krach, warm-started so the many what-if fits stay quick."""
    teams = sorted({t for x in games for t in (x["a"], x["h"])})
    W = defaultdict(float); N = defaultdict(lambda: defaultdict(float))
    for x in games:
        a, h = x["a"], x["h"]
        if x["ag"] > x["hg"]: W[a] += 1
        elif x["hg"] > x["ag"]: W[h] += 1
        else: W[a] += .5; W[h] += .5
        N[a][h] += 1; N[h][a] += 1
    K = {t: (init or {}).get(t, 100.0) for t in teams}
    for _ in range(3000):
        new = {t: (W[t] + .5) / (sum(n / (K[t] + K[o]) for o, n in N[t].items()) + 1 / (K[t] + C.GHOST_RATING)) for t in teams}
        done = max(abs(new[t] - K[t]) / K[t] for t in teams) < tol
        K = new
        if done: break
    return K


def _ranks(K, ranked):
    order = sorted((t for t in K if t in ranked), key=lambda t: -K[t])
    return {t: i + 1 for i, t in enumerate(order)}


def summarize(before, after, ranked, names):
    """before/after: lists of played games. ranked: ids that get a rank.
    Returns dict(games=n, teams={id: {...}}, movers=[ids], upsets=[...])."""
    seen = {x["id"] for x in before}
    new_games = [x for x in after if x["id"] not in seen]
    K0 = krach_fast(before) if before else {}
    K1 = krach_fast(after, K0)
    r0, r1 = _ranks(K0, ranked), _ranks(K1, ranked)
    name = lambda t: names.get(t, t)

    def rk_txt(t, ranks):
        return f"#{ranks[t]} " if t in ranks else ""

    mine = defaultdict(list)
    for x in new_games:
        mine[x["a"]].append(x); mine[x["h"]].append(x)

    teams = {}
    for t in r1:
        played = sorted(mine.get(t, []), key=lambda x: x["date"])
        d_total = math.log(K1[t] / K0[t]) if t in K0 else None
        chg = (r0[t] - r1[t]) if t in r0 else None

        # Each game, from this team's side, with the chance it had going in (pre-period ratings)
        lines, key = [], None
        w = l = tie = 0
        for x in played:
            home = x["h"] == t
            o = x["a"] if home else x["h"]
            gf, ga = (x["hg"], x["ag"]) if home else (x["ag"], x["hg"])
            kt, ko = K0.get(t, C.GHOST_RATING), K0.get(o, C.GHOST_RATING)
            p = kt / (kt + ko)
            res = "W" if gf > ga else "L" if gf < ga else "T"
            w += res == "W"; l += res == "L"; tie += res == "T"
            ot = " OT" if x.get("ot") else ""
            lines.append(f"{res} {gf}\u2013{ga}{ot} {'vs' if home else 'at'} {rk_txt(o, r0)}{name(o)}")
            # how much this game should have moved them: surprise in the direction of the result
            swing = (1 - p) if res == "W" else -p if res == "L" else 0.5 - p
            if key is None or abs(swing) > abs(key[0]):
                key = (swing, res, o, p)

        why = ""
        if d_total is not None and chg:
            own = league = 0.0
            if played:
                K_own = krach_fast(before + played, K0)
                own = math.log(K_own[t] / K0[t])
            others = [x for x in new_games if t not in (x["a"], x["h"])]
            if others and before:
                K_lg = krach_fast(before + others, K0)
                league = math.log(K_lg[t] / K0[t])

            # opponents from before the period: how did they do in it?
            past_opps = {x["h"] if x["a"] == t else x["a"] for x in before if t in (x["a"], x["h"])}
            ow = ol = 0
            for x in others:
                for side, o in (("a", x["a"]), ("h", x["h"])):
                    if o in past_opps:
                        gf, ga = (x["ag"], x["hg"]) if side == "a" else (x["hg"], x["ag"])
                        ow += gf > ga; ol += gf < ga
            dir_ = "raising" if league > 0 else "lowering"
            if (league > 0 and ow >= ol) or (league < 0 and ow <= ol):
                lg_txt = f"teams they'd already played went {ow}\u2013{ol}, {dir_} their strength of schedule"
            else:
                lg_txt = (f"teams they'd already played {'rose' if league > 0 else 'slipped'} in the ratings overall, "
                          f"{dir_} their strength of schedule")
            up = chg > 0
            game_txt = ""
            if key:
                swing, res, o, p = key
                pct, opp = round(p * 100), f"{rk_txt(o, r0)}{name(o)}"
                odds = ("a toss-up going in" if 40 <= pct <= 60 else
                        f"they were about {pct}% favorites" if pct > 60 else f"they had about a {pct}% chance")
                if res == "W" and up:
                    game_txt = (f"Took care of {opp} as expected ({odds}), which still nudges the rating up."
                                if pct > 60 else f"The win over {opp} did the most \u2013 {odds}.")
                elif res == "L" and not up:
                    game_txt = (f"The loss to {opp} hurt most \u2013 {odds}." if pct >= 40
                                else f"Lost to {opp} as expected ({odds}), which still costs a little.")
                elif res == "T":
                    game_txt = f"The tie with {opp} ({odds})."
            if not played:
                why = f"Didn't play, but {lg_txt}." if (ow or ol) else "Didn't play; teams around them moved."
            elif abs(own) >= 2 * abs(league) or not (ow or ol):
                why = game_txt or ("Their results beat what the ratings expected." if up else "Their results fell short of what the ratings expected.")
            elif abs(league) >= 2 * abs(own):
                why = f"Mostly from around the league: {lg_txt}."
            else:
                why = (game_txt + " " if game_txt else "") + f"Also, {lg_txt}."

        rec = f"{w}–{l}" + (f"–{tie}" if tie else "")
        teams[t] = dict(
            chg=chg, rk=r1[t], was=r0.get(t),
            rec=rec if played else None,
            games="; ".join(lines),
            why=why,
        )

    # Upsets: winner had the lower chance going in
    upsets = []
    for x in new_games:
        if x["ag"] == x["hg"]: continue
        win, lose = (x["a"], x["h"]) if x["ag"] > x["hg"] else (x["h"], x["a"])
        if win not in K0 or lose not in K0: continue
        p = K0[win] / (K0[win] + K0[lose])
        if p < 0.4:
            hi, lo = max(x["ag"], x["hg"]), min(x["ag"], x["hg"])
            upsets.append([round(p, 2), x["date"], win, lose, f"{hi}–{lo}" + (" OT" if x.get("ot") else ""), r0.get(win), r0.get(lose)])
    upsets.sort()
    return dict(games=len(new_games), teams=teams, upsets=upsets[:12])
