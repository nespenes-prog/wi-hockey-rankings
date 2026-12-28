"""Settings for the power rankings job. Edit here, not in the other scripts."""

import os

# Identify ourselves honestly in every request. The email is kept in a GitHub
# secret named CONTACT_EMAIL (Settings > Secrets and variables > Actions) so it
# isn't visible in this public repository.
CONTACT_EMAIL = os.environ.get("CONTACT_EMAIL") or "not-set"
USER_AGENT = f"nespenes-hockey-rankings/1.0 (personal, non-commercial; contact: {CONTACT_EMAIL})"

SITE = "https://www.wisconsinprephockey.net"

# Season settings. Update these each fall from the Boys / Girls season pages.
SEASON_START_YEAR = 2026
SEASON_FIRST_DAY = "2026-11-09"
SEASON_LAST_DAY = "2027-03-15"

# The daily jobs only run between these dates (month, day) each year.
ACTIVE_FROM = (11, 15)   # November 15
ACTIVE_TO = (3, 15)      # March 15
LEAGUES = {
    # gender: (league_instance id, subseason id, standings page id)
    "B": (233007, 967574, 9644948),
    "G": (233008, 967575, 9645392),
}

# Which conferences count as "our area" (names as shown on the standings page,
# before the " - 2026-2027 Regular Season" part).
AREA_CONFERENCES = {
    "B": ["Badger", "Big Eight"],
    "G": ["Badger Conference"],
}

# How far back to re-check scores each morning (late-posted scores get picked up).
DAYS_BACK = 7
# The upcoming schedule only changes now and then, so it's loaded once a week
# (Mondays, weekday 0), DAYS_AHEAD days out.
SCHEDULE_DAY = 0
DAYS_AHEAD = 14

# Be polite: pause a random 2-5 seconds between page requests.
REQUEST_PAUSE_MIN = 2.0
REQUEST_PAUSE_MAX = 5.0

# Rating settings
GHOST_RATING = 100.0  # every team gets one virtual tie vs. an average team
GOAL_CAP = 5          # cap goal differential per game for the goal rating
GOAL_RIDGE = 2.0      # pulls the goal rating toward 0 for teams with few games

# Projected scores (Poisson attack/defense model)
SCORE_GOAL_CAP = 8      # count at most 8 goals per team per game (blowouts)
SCORE_PRIOR_GAMES = 3   # every team starts as if it had played 3 average games

# Backup list of area team ids (from the 2026-27 standings), used only if the
# standings page can't be read.
AREA_TEAM_IDS = {
    "B": "9644952 9644953 9644954 9644955 9644956 9644957 9644958 9644959 9644960 9644961 9644962 9644963 9644964 "
         "9644978 9644979 9644981 9644982 9644983 9644984 9644985".split(),
    "G": "9645396 9645397 9645398 9645400 9645401 9645402 9645403".split(),
}

# WIAA boys Division 2 teams for 2026-27, from the WIAA's Division 2 assignments
# (wiaawi.org, d2bhockeyassignments26-27.pdf), matched to this site's team ids.
# Every other ranked Wisconsin boys team is Division 1. Girls have one division.
# Update each fall when the WIAA posts new assignments.
DIVISION2_TEAM_IDS = {
    "9645032",  # Ashland/Hurley/Ironwood/Washburn
    "9645021",  # Antigo/Wittenberg-Birnamwood
    "9645058",  # Chequamegon/Butternut/Phillips
    "9691313",  # Merrill
    "9645034",  # Hayward/Lac Courte Oreilles
    "9645025",  # Mosinee
    "9645023",  # Lakeland
    "9645061",  # Pacelli co-op
    "9645024",  # Medford co-op
    "9644971",  # Saint Mary's Springs (Fond du Lac Springs)
    "9645026",  # Northland Pines
    "9645063",  # Shawano/Bonduel
    "9645027",  # Rhinelander co-op
    "9645029",  # Waupaca
    "9645038",  # Spooner/Shell Lake
    "9645056",  # Wisconsin Rapids Lincoln
    "9645033",  # Baldwin-Woodville/Saint Croix Central
    "9644952",  # Baraboo/Portage
    "9645035",  # Northwest Icemen (Barron/Bloomer/Cameron/Chetek-Weyerhaeuser/Cumberland/Turtle Lake)
    "9645044",  # Black River Falls co-op
    "9645060",  # WSFLG (Luck/Frederic/Grantsburg/Siren/Webster)
    "9645001",  # Cedarburg
    "9644993",  # Menomonie
    "9644958",  # McFarland
    "9644994",  # New Richmond
    "9644961",  # Sauk Prairie/Wisconsin Heights
    "9644995",  # Rice Lake
    "9645047",  # Viroqua co-op
    "9644996",  # River Falls
    "9644976",  # Waupun
    "9645037",  # Somerset/Saint Croix Falls
    "9645048",  # West Salem/Bangor
}

# Penalty data (box scores)
BOX_MAX_PER_RUN = int(__import__("os").environ.get("BOX_MAX_PER_RUN", "30"))  # most game pages fetched in one run (keeps the backfill gentle)
BOX_PAUSE_MIN = 10.0      # game pages are bigger, so wait longer between them
BOX_PAUSE_MAX = 15.0
BOX_RECHECK_DAYS = 7      # keep re-checking a game with no penalty details for this many days
PEN_PRIOR_GAMES = 3       # every team starts as if it had played 3 average games

# Games against Minnesota teams often have their box score on Minnesota Hockey Hub
# (same SportsEngine system, same game number). Checked only when this site has none.
MN_SITE = "https://stats.mnhockeyhub.com"

# Goals and assists (jersey numbers only) are read from box scores. Older games were read before
# this existed; switch on once new games check out to re-read them in the background, last in line.
GOALS_BACKFILL = True
