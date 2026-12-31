"""Mock box score modeled on the Wisconsin Prep Hockey game page layout."""
import sys; sys.path.insert(0, "scripts")
from penalties import parse_box, which_team

PAGE = """<html><body>
<table><tr><th>POWER PLAYS</th></tr>
<tr><td>Regis/Altoona/McDonell</td><td>1 for 5 (20.0%)</td></tr>
<tr><td>Viroqua Blackhawks</td><td>1 for 4 (25.0%)</td></tr></table>
<table><tr><th>PENALTIES</th></tr>
<tr><td>Regis/Altoona/McDonell</td><td>8 minutes on 4 infractions</td></tr>
<tr><td>Viroqua Blackhawks</td><td>10 minutes on 5 infractions</td></tr></table>
<h3>PENALTY SUMMARY</h3><table>
<tr><th>1ST PERIOD</th></tr>
<tr><td>10:24</td><td>Regis/Altoona/Mc...</td><td>#17 <a href="#">Quentin Daniel</a> Tripping - Minor (2:00)</td></tr>
<tr><td>13:07</td><td>Regis/Altoona/Mc...</td><td>#18 <a href="#">Masen Hopwood</a> Elbowing - Minor (2:00)</td></tr>
<tr><td>15:04</td><td>Viroqua Blackha...</td><td>#8 <a href="#">Haaken Berg</a> Tripping - Minor (2:00)</td></tr>
<tr><td>14:07</td><td>Regis/Altoona/Mc...</td><td>#27 <a href="#">Andy Bauer</a> Cross-Checking - Minor (2:00)</td></tr>
<tr><td>9:32</td><td>Regis/Altoona/Mc...</td><td>Too Many Men on the Ice - Minor (2:00)</td></tr>
<tr><td>7:56</td><td>Viroqua Blackha...</td><td>#20 <a href="#">Logan Gronemus</a> Boarding - Major (5:00)</td></tr>
<tr><td>NO PENALTY</td></tr></table>
<table><tr><th>#</th><th>NAME</th><th>PIM</th></tr></table>
</body></html>"""

r = parse_box(PAGE, "Regis/Altoona/McDonell", "Viroqua")
assert r["status"] == "ok", r
assert (r["a_pen"], r["a_pim"], r["h_pen"], r["h_pim"]) == (4, 8, 5, 10), r
assert r["a_types"] == {"Tripping": 1, "Elbowing": 1, "Cross-Checking": 1, "Too Many Men On The Ice": 1}, r["a_types"]
assert r["h_types"] == {"Tripping": 1, "Boarding": 1} and r["h_major"] == 1 and r["a_major"] == 0, r
assert r["h_big"] == [["1st", "7:56", "20", "Boarding", "Major"]], r["h_big"]
# swapped order on the page still attributes by name
r2 = parse_box(PAGE, "Viroqua", "Regis/Altoona/McDonell")
assert (r2["h_pen"], r2["a_pen"]) == (4, 5), r2
# zero-zero with no player stats = not entered
empty = """<table><tr><td>A</td><td>0 minutes on 0 infractions</td></tr><tr><td>B</td><td>0 minutes on 0 infractions</td></tr></table>"""
assert parse_box(empty, "A", "B")["status"] == "missing"
assert parse_box("<p>no box score</p>", "A", "B")["status"] == "missing"
assert which_team("Madison Me...", "Madison Memorial", "Madison West") == "a"
print("penalty parser ok")

LIST_PAGE = """<table><tr><td>Regis/Altoona/McDonell</td><td>8 minutes on 4 infractions</td></tr>
<tr><td>Viroqua Blackhawks</td><td>10 minutes on 5 infractions</td></tr></table>
<h3>Scoring Summary</h3><ul class="scoring_summary">
<li class="scoring_info odd"><ul><li class="game_clock">4:41</li><li class="team_name">Regis/Altoona/McDonell</li>
<li class="play_details">#12 <a href="#">Isak Fedie</a> (power play) (#19 Sean Wagner)</li></ul></li></ul>
<h3>Penalty Summary</h3>
<ul class="scoring_summary">
  <li class="interval_row"><ul><li><span>1st</span> Period</li><li class="game_clock"></li><li class="team_name"></li><li class="play_details"></li></ul></li>
  <li class="scoring_info even"><ul><li class="game_clock">10:24</li><li class="team_name">Regis/Altoona/McDonell</li>
    <li class="play_details"><span class="playerLink">
    #17 <a class="" href="https://x/roster_players/1">Quentin Daniel</a> Tripping - Minor (2:00)</span></li></ul></li>
  <li class="scoring_info odd"><ul><li class="game_clock">13:07</li><li class="team_name">Regis/Altoona/McDonell</li>
    <li class="play_details"><span class="playerLink">
    #18 <a class="" href="https://x/roster_players/2">Masen Hopwood</a> Elbowing - Minor (2:00)</span></li></ul></li>
  <li class="scoring_info even"><ul><li class="game_clock">9:32</li><li class="team_name">Regis/Altoona/McDonell</li>
    <li class="play_details"><span class="playerLink">Too Many Men on the Ice - Minor (2:00)</span></li></ul></li>
  <li class="scoring_info odd"><ul><li class="game_clock">7:56</li><li class="team_name">Viroqua Blackhawks</li>
    <li class="play_details"><span class="playerLink">#20 <a href="#">Logan Gronemus</a> Boarding - Major (5:00)</span></li></ul></li>
  <li class="scoring_info even"><ul><li class="game_clock">7:56</li><li class="team_name">Viroqua Blackhawks</li>
    <li class="play_details"><span class="playerLink">#20 <a href="#">Logan Gronemus</a> Boarding - Game Misconduct (10:00)</span></li></ul></li>
</ul><table><tr><th>PIM</th></tr></table>"""
r = parse_box(LIST_PAGE, "Regis/Altoona/McDonell", "Viroqua")
assert r["a_types"] == {"Tripping": 1, "Elbowing": 1, "Too Many Men On The Ice": 1}, r["a_types"]
assert r["h_types"] == {"Boarding": 2} and r["h_major"] == 2 and r["v"] == 8, r
assert r["h_big"] == [["1st", "7:56", "20", "Boarding", "Major"], ["1st", "7:56", "20", "Boarding", "Game Misconduct"]], r["h_big"]
assert r["a_big"] == []
assert r["h_kinds"] == {"Major": 1, "Misconduct": 0, "DQ": 1} and r["a_kinds"] == {"Major": 0, "Misconduct": 0, "DQ": 0}, r["h_kinds"]
assert r["h_players"] == {"20": [2, 15]} and r["a_players"] == {"17": [1, 2], "18": [1, 2]}, (r["a_players"], r["h_players"])
assert "Gronemus" not in str(r) and "Daniel" not in str(r)
assert r["a_goals"] == [["", "4:41", "12", ["19"], ["PP"]]] and r["h_goals"] == [], (r["a_goals"], r["h_goals"])
assert "Isak" not in str(r) and "Wagner" not in str(r)   # jersey numbers only, never names
print("list layout ok (goals too)")


def test_unmatched_label_goes_to_other_team():
    from penalties import parse_box
    html = """
    <table><tr><td>SPASH</td><td>4 minutes on 2 infractions</td></tr>
    <tr><td>Wausau West</td><td>2 minutes on 1 infractions</td></tr></table>
    <ul><li class="interval_row">1st Period</li>
    <li class="scoring_info"><ul><li class="team_name">SPASH</li><li class="play_details">#9 Goal (#4, #22) PPG</li><li class="game_clock">3:10</li></ul></li>
    <li class="scoring_info"><ul><li class="team_name">Wausau West</li><li class="play_details">#5 Goal</li><li class="game_clock">8:00</li></ul></li>
    <li class="scoring_info"><ul><li class="team_name">SPASH</li><li class="play_details">#17 Tripping - Minor (2:00)</li><li class="game_clock">9:00</li></ul></li>
    </ul>"""
    r = parse_box(html, "Wausau West", "Stevens Point")
    assert r["h_goals"] == [["1st", "3:10", "9", ["4", "22"], ["PP"]]], r
    assert r["a_goals"] == [["1st", "8:00", "5", [], []]], r
    assert r["h_players"] == {"17": [1, 2]}, r


test_unmatched_label_goes_to_other_team()
print("unmatched label ok")


from penalties import period_name, fix_ot
for t, want in [("1st Period", "1st"), ("3rd Period", "3rd"), ("Overtime", "OT"), ("1st Overtime", "OT"), ("OT 1", "OT"), ("4th Period", "OT"), ("OT1 Period", "OT"), ("OT2 Period", "OT2"), ("2nd Overtime", "OT2"), ("5th Period", "OT2")]:
    assert period_name(t) == want, (t, period_name(t))
_r = {"status": "ok", "a_goals": [["1st", "2:00", "9", [], []], ["3rd", "1:08", "4", [], []]], "h_goals": [["2nd", "3:00", "5", [], []]]}
fix_ot(_r, {"ot": True, "ag": 2, "hg": 1}); assert _r["a_goals"][-1][0] == "OT"
_html = """<table><tr><td>Onalaska</td><td>2 minutes on 1 infractions</td></tr><tr><td>Waunakee</td><td>2 minutes on 1 infractions</td></tr></table>
<ul><li class="interval_row">3rd Period</li>
<li class="scoring_info"><ul><li class="team_name">Waunakee</li><li class="play_details">#5 Goal</li><li class="game_clock">8:00</li></ul></li>
<li class="interval_row">Sudden Victory</li>
<li class="scoring_info"><ul><li class="team_name">Onalaska</li><li class="play_details">#9 Goal</li><li class="game_clock">1:08</li></ul></li></ul>"""
_p = parse_box(_html, "Onalaska", "Waunakee")
assert _p["a_goals"][0][0] == "OT", _p
print("overtime ok")


_gt = """<table><tr><td>Onalaska/La Crosse Hilltoppers</td><td>2 minutes on 1 infraction</td></tr><tr><td>McFarland Spartans</td><td>4 minutes on 2 infractions</td></tr></table>
<table><tr><th>SCORING</th><th>1</th><th>2</th><th>3</th><th>POWER PLAYS</th><th></th></tr>
<tr><td>Onalaska/La Crosse Hilltoppers</td><td>0</td><td>1</td><td>1</td><td>Onalaska/La Crosse Hilltoppers</td><td>1 for 2 (50.0%)</td></tr>
<tr><td>McFarland Spartans</td><td>1</td><td>2</td><td>0</td><td>McFarland Spartans</td><td>1 for 1 (100.0%)</td></tr>
<tr><th>SHOTS</th><th>1</th><th>2</th><th>3</th></tr>
<tr><td>Onalaska/La Crosse Hilltoppers</td><td>-</td><td>1</td><td>20</td></tr><tr><td>McFarland Spartans</td><td>1</td><td>2</td><td>26</td></tr></table>"""
_r = parse_box(_gt, "Onalaska/La Crosse", "McFarland")
assert _r["a_pp"] == [1, 2] and _r["h_pp"] == [1, 1], _r
assert _r["a_sog"] == [None, 1, 20] and _r["h_sog"] == [1, 2, 26], _r
print("game totals ok")
