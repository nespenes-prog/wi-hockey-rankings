"""Checks the GAME TOTALS numbers (power plays and shots) against the rest of each box score.

Writes docs/data/totals_check.json and prints a summary. Nothing here changes the stored data.

Oddities flagged per game:
  pp_more_goals_than_chances  - e.g. "1 for 0"
  pp_goals_vs_labels          - site's PP goals differ from goals labeled "power play"
  chances_vs_penalties        - a team's chances differ from the other team's penalty count
  shots_missing_period        - a period shown as "-"
  shots_fewer_than_goals      - a team has fewer shots than goals in a period or the game

And for the power-play question - does the site count coincidental penalties as chances?
  coincidental                - both teams penalized at the same period and clock with the same minutes
                                (those cancel out on the ice, so they shouldn't be power plays)
  ten_minute_only             - a 10-minute misconduct (no power play on the ice)
For each, we note whether the site's chance count includes them.
"""
import json
from collections import Counter, defaultdict
from pathlib import Path

DATA = Path(__file__).resolve().parent.parent / "docs" / "data"


def main():
    box = json.loads((DATA / "boxscores.json").read_text())
    games = json.loads((DATA / "games.json").read_text())
    out, counts = [], Counter()
    coinc_cases = Counter()
    major_cases = Counter()
    for gid, b in box.items():
        g = games.get(gid)
        if not g or b.get("status") != "ok" or b.get("v", 0) < 9 or "a_pp" not in b or "h_pp" not in b:
            continue
        counts["games"] += 1
        flags = []
        for s, o in (("a", "h"), ("h", "a")):
            gl, ch = b[s + "_pp"]
            if gl > ch:
                flags.append(f"{s}: {gl} for {ch}")
                counts["pp_more_goals_than_chances"] += 1
            labeled = sum(1 for e in b.get(s + "_goals", []) if "PP" in e[4])
            if b.get("gok") and labeled != gl:
                flags.append(f"{s}: {gl} PP goals on the site vs {labeled} labeled")
                counts["pp_goals_vs_labels"] += 1
            if ch != b.get(o + "_pen"):
                flags.append(f"{s}: {ch} chances vs {b.get(o + '_pen')} penalties by the other team")
                counts["chances_vs_penalties"] += 1
        # coincidental / 10-minute checks (need penalty times)
        pa, ph = b.get("a_pens"), b.get("h_pens")
        if pa is not None and ph is not None:
            at = Counter((p[0], p[1], p[2]) for p in pa if p[1])
            ht = Counter((p[0], p[1], p[2]) for p in ph if p[1])
            coinc = sum(min(at[k], ht[k]) for k in at if k in ht)   # same period, clock and minutes on both sides
            tens = [sum(1 for p in x if p[2] == 10) for x in (pa, ph)]
            if coinc:
                counts["games_with_coincidentals"] += 1
                # does the site count them? compare chances with the other team's total vs total minus coincidentals
                for s, o in (("a", "h"), ("h", "a")):
                    ch, opp = b[s + "_pp"][1], b.get(o + "_pen")
                    coinc_cases["counted (chances = all penalties)" if ch == opp else
                                "left out (chances = penalties minus coincidentals)" if ch == opp - coinc else "neither"] += 1
                flags.append(f"{coinc} coincidental pair(s)")
            if any(tens):
                counts["games_with_10_minute_misconducts"] += 1
            # majors: does a power-play goal during a 5-minute major add another chance? ("1 for 2")
            PO = {"1st": 0, "2nd": 1, "3rd": 2, "OT": 3, "OT2": 4}
            def tsec(per, clk):
                try:
                    m_, s_ = clk.split(":"); return PO.get(per, 9) * 1200 + int(m_) * 60 + int(s_)
                except Exception:
                    return None
            for s, o in (("a", "h"), ("h", "a")):
                majors = [tsec(p[0], p[1]) for p in b[o + "_pens"] if p[2] == 5]
                ppg = [tsec(e[0], e[1]) for e in b.get(s + "_goals", []) if "PP" in e[4]]
                during = sum(1 for g_ in ppg if g_ is not None and any(m is not None and m <= g_ < m + 300 for m in majors))
                if not during:
                    continue
                own = Counter((p[0], p[1], p[2]) for p in b[s + "_pens"] if p[1])
                oth = Counter((p[0], p[1], p[2]) for p in b[o + "_pens"] if p[1])
                c2 = sum(min(own[k], oth[k]) for k in oth if k in own)
                base = sum(1 for p in b[o + "_pens"] if p[2] in (2, 4, 5)) - c2
                ch = b[s + "_pp"][1]
                major_cases["extra chance added" if ch == base + during else "no extra chance" if ch == base else "neither"] += 1
                flags.append(f"{s}: {during} PP goal(s) during a major")
        for s in "ah":
            sog = b.get(s + "_sog")
            if not sog:
                continue
            if any(v is None for v in sog):
                counts["shots_missing_period"] += 1
                flags.append(f"{s}: shots missing for a period")
            goals_by = Counter(e[0] for e in b.get(s + "_goals", []))
            per_names = ["1st", "2nd", "3rd"]
            if any(v is not None and i < 3 and v < goals_by.get(per_names[i], 0) for i, v in enumerate(sog)):
                counts["shots_fewer_than_goals"] += 1
                flags.append(f"{s}: fewer shots than goals in a period")
        if flags:
            out.append(dict(gid=gid, date=g["date"], game=f"{g['a_name']} {g['ag']} @ {g['h_name']} {g['hg']}",
                            pp=[b["a_pp"], b["h_pp"]], pens=[b.get("a_pen"), b.get("h_pen")],
                            sog=[b.get("a_sog"), b.get("h_sog")], flags=flags))
    out.sort(key=lambda r: r["date"], reverse=True)
    report = dict(summary=dict(counts), coincidental_check=dict(coinc_cases), major_check=dict(major_cases), games=out)
    (DATA / "totals_check.json").write_text(json.dumps(report, indent=1))
    print("Game totals check:", dict(counts))
    print("  Coincidental penalties - how the site counts chances:", dict(coinc_cases))
    print("  Power-play goals during a major - does the site add a chance:", dict(major_cases))
    for r in out[:15]:
        print("  ", r["date"], r["game"], "|", "; ".join(r["flags"]))


if __name__ == "__main__":
    main()
