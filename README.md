# Wisconsin HS hockey power rankings

Every morning at a random time between about 10:15 and 10:45 AM Central, GitHub runs `scripts/scrape.py` (results and
schedules from wisconsinprephockey.net) and `scripts/build.py` (KRACH ratings,
weekly history, win chances), and saves `docs/data/rankings.json`. GitHub Pages
publishes that file, and the private web page (`wordpress/rankings-block.html`)
draws the rankings from it.

## One-time setup

1. **Settings > Actions > General > Workflow permissions:** choose *Read and write permissions*, Save.
2. **Settings > Pages:** Source *Deploy from a branch*, Branch `main`, folder `/docs`, Save.
3. **Settings > Secrets and variables > Actions > New repository secret:** Name `CONTACT_EMAIL`, Secret = your email. It's sent with every request so the site knows who is asking, and stays out of the public code.
4. **Actions tab > Update rankings > Run workflow:** tick *Reload the whole season*, Run. The first run takes about 6-8 minutes.
5. **Open** `https://YOUR-GITHUB-NAME.github.io/wi-hockey-rankings/data/rankings.json` to confirm the file exists.
6. **WordPress:** in `wordpress/rankings-block.html`, replace `YOUR-GITHUB-NAME` in `DATA_URL`, paste the whole block into a Beaver Builder HTML module, and set the page's Visibility to **Private**.

## Each season

The jobs only run from **November 15 to March 15**. Over the summer GitHub may switch
the schedules off after 60 days without activity; in November, open the Actions tab and
click **Enable workflow** on both "Update rankings" and "Penalty catch-up" if it asks.

Update the season dates and the league / subseason / standings ids in `scripts/config.py`
(they're in the links on the site's Boys and Girls season pages), then run the workflow
with *Reload the whole season* ticked.

## If something breaks

GitHub emails you when a run fails. Open the run on the Actions tab; the red step's log
says what went wrong. Lines starting `WARNING:` are teams or days the script skipped.
