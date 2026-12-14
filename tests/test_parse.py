import sys; sys.path.insert(0, "scripts")
from scrape import parse_day, parse_standings

DAY = """<html><head><title>Game Schedule - 11/28/2026 - Boys Varsity 2026-2027 Regular Season</title></head><body><table>
<tr><th>VISITOR</th></tr>
<tr id="game_list_row_46078207" class="odd completed compactGameList">
<td><div class="scheduleListTeam"><a class="teamName" href="https://www.wisconsinprephockey.net/page/show/9644991-eau-claire-north?subseason=967574">Eau Claire North</a><span class="grayed"> </span></div></td>
<td><div class="winner">&nbsp;5&nbsp;</div></td>
<td><div class="scheduleListTeam"><a class="teamName" href="https://stats.mnhockeyhub.com/page/show/9533637-mora-milaca?subseason=967574">Mora/Milaca</a></div></td>
<td><div>&nbsp;4&nbsp;</div></td><td><div class="scheduleListTeam">Somerset Ice Arena</div></td>
<td class="nowrap"><a class="game_link_referrer" href="/game/show/46078207"><img src="/app_images/game_center/final_ot.gif" alt="Final/OT"></a></td></tr>
<tr id="game_list_row_46062888" class="even">
<td><div class="scheduleListTeam"><a class="teamName" href="https://www.wisconsinprephockey.net/page/show/9644982-madison-west?subseason=967574">Madison West</a> (0-0-0)</div></td>
<td><div>&nbsp;-&nbsp;</div></td>
<td><div class="scheduleListTeam"><a class="teamName" href="https://www.wisconsinprephockey.net/page/show/9644979-janesville?subseason=967574">Janesville</a> (0-0-0)</div></td>
<td><div>&nbsp;-&nbsp;</div></td><td><div class="scheduleListTeam">Woodman's</div></td><td class="nowrap">7:00 PM CST</td></tr>
</table></body></html>"""

day, g = parse_day(DAY, "B")
assert str(day) == "2026-11-28", day
assert g[0]["a"] == "9644991" and g[0]["h"] == "x9533637" and g[0]["ag"] == 5 and g[0]["hg"] == 4 and g[0]["ot"] and g[0]["final"], g[0]
assert g[1]["a_name"] == "Madison West" and g[1]["ag"] is None and not g[1]["final"], g[1]
assert g[0]["rink"] == "Somerset Ice Arena" and g[0]["time"] is None, g[0]
assert g[1]["rink"] == "Woodman's" and g[1]["time"] == "7:00 PM", g[1]
from scrape import clean_rink
assert clean_rink("700 North Avenue, Hartland, WI 53029-1143, US - Howard G. Mullett Ice Center - Main Rink") == "Howard G. Mullett Ice Center - Main Rink"
assert clean_rink("Somerset Ice Arena, Main Street, Somerset, WI, USA -  -") == "Somerset Ice Arena"
assert clean_rink("-  -  -  - 301 Walnut St - Spooner Civic Center") == "Spooner Civic Center"
assert clean_rink("Pierce Park - Pierce Park - Pierce Park") == "Pierce Park"
assert clean_rink("Omni Center") == "Omni Center" and clean_rink("") is None
print("parse_day ok:", g[0]["a_name"], g[0]["ag"], "-", g[0]["hg"], g[0]["h_name"])

# Same game listed twice on the site: keep the final copy, carry over the start time
from scrape import dedupe
gs = {"200": dict(g="B", date="2026-12-12", a="1", h="2", ag=1, hg=1, final=True, time=None, rink=None),
      "100": dict(g="B", date="2026-12-12", a="1", h="2", ag=None, hg=None, final=False, time="3:00 PM", rink="Rink"),
      "300": dict(g="B", date="2026-12-13", a="1", h="2", ag=2, hg=0, final=True, time=None, rink=None)}
assert dedupe(gs) == 1 and set(gs) == {"200", "300"} and gs["200"]["time"] == "3:00 PM" and gs["200"]["rink"] == "Rink", gs
print("dedupe ok")
