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
# swapped order on the page still attributes by name
r2 = parse_box(PAGE, "Viroqua", "Regis/Altoona/McDonell")
assert (r2["h_pen"], r2["a_pen"]) == (4, 5), r2
# zero-zero with no player stats = not entered
empty = """<table><tr><td>A</td><td>0 minutes on 0 infractions</td></tr><tr><td>B</td><td>0 minutes on 0 infractions</td></tr></table>"""
assert parse_box(empty, "A", "B")["status"] == "missing"
assert parse_box("<p>no box score</p>", "A", "B")["status"] == "missing"
assert which_team("Madison Me...", "Madison Memorial", "Madison West") == "a"
print("penalty parser ok")
