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
SEASON_LAST_DAY = "2027-02-28"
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

# Backup list of area team ids (from the 2026-27 standings), used only if the
# standings page can't be read.
AREA_TEAM_IDS = {
    "B": "9644952 9644953 9644954 9644955 9644956 9644957 9644958 9644959 9644960 9644961 9644962 9644963 9644964 "
         "9644978 9644979 9644981 9644982 9644983 9644984 9644985".split(),
    "G": "9645396 9645397 9645398 9645400 9645401 9645402 9645403".split(),
}
