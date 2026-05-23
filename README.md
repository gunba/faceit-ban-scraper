# FACEIT Ban Scraper

Scrape FACEIT match veto (ban/pick) data for a team and summarize per-map
preferences. Pure HTTP — no browser, no API key.

Uses three undocumented FACEIT internal endpoints that respond to plain
`requests.get` with a realistic User-Agent. These are not part of the
public Data API and may change without notice.

## Install

```sh
python3 -m venv .venv
.venv/bin/pip install -r requirements.txt
```

## End-to-end walkthrough

This walks through scraping a CS2 team and ranking their map preferences.
The example team is [TenToesDown](https://www.faceit.com/en/teams);
substitute any FACEIT team URL of your own.

**1. Find your team URL.** Open the team page on faceit.com — the URL
will look like `https://www.faceit.com/en/teams/<team-uuid>`. The page
slug after `/teams/` is the team UUID; `scrape_vetoes.py` accepts the
full URL and extracts it.

**2. Scrape the last 10 matches.**

```sh
.venv/bin/python scrape_vetoes.py \
    --team-url https://www.faceit.com/en/teams/<team-uuid> \
    --game cs2 \
    --limit 10 \
    --output output/processed_rows.csv
```

Expected console output:

```
team: TenToesDown (5f...e1) game=cs2
resuming from 0 previously scraped matches
  [1] 1-5cddf904-...  TenToesDown vs Nomadic Tactics  (7 ban/picks)
  [2] 1-...           TenToesDown vs ...              (7 ban/picks)
  ...
done. scraped=10 skipped(already seen)=0 failed=0
```

Re-running the same command is safe — already-scraped `match_id`s are
skipped, so `--limit 10` pulls the next 10 unseen matches each time.

**3. Inspect the CSV.** One row per match; `veto_data` is a
Python-list-literal of veto lines:

```csv
match_id,date_ms,faction1,faction2,competition_id,competition_name,veto_data
1-5cddf904-...,2026-05-20T01:42:29Z,TenToesDown,Nomadic Tactics,...,"['1. Nomadic Tactics banned de_anubis', '2. TenToesDown banned de_inferno', ..., '7. de_mirage picked by Nomadic Tactics']"
```

**4. Rank the team's map preferences.**

```sh
.venv/bin/python vetoParser.py \
    --csv output/processed_rows.csv \
    --team TenToesDown \
    --game cs2
```

Expected output (recent matches weighted more heavily; positive = liked,
negative = banned):

```
team=TenToesDown  game=cs2  matches=10  decay=0.95

  Ancient   +0.815
  Anubis    +0.072
  Nuke      -0.774
  Mirage    -1.480
  Overpass  -6.621
  Dust2     -6.664
  Inferno   -7.211
```

For Overwatch teams, pass `--game ow2` to both scripts and you'll get
the same flow but grouped by map type (Control / Hybrid / Push /
Flashpoint / Escort).

## Usage

Scrape veto data for a team:

```sh
.venv/bin/python scrape_vetoes.py \
    --team-url https://www.faceit.com/en/teams/<team-uuid> \
    --game cs2 \
    --limit 50 \
    --output output/processed_rows.csv
```

- `--team-url` accepts any FACEIT team page URL (with or without
  `/stats`, `/leagues`, etc.); the UUID is extracted.
- `--team-id` accepts a bare team UUID.
- `--game` defaults to `cs2`. Other game ids (`ow2`, `csgo`, etc.) may
  work if the team has matches in that game.
- `--limit N` caps new matches scraped this run; previously-scraped
  matches in the output file are skipped automatically (resumable).
- Output CSV columns: `match_id, date_ms, faction1, faction2,
  competition_id, competition_name, veto_data`. `veto_data` is a
  Python-list-literal of strings in the format `"N. Team banned Map"` /
  `"N. Map picked by Team"`.

Summarize per-map preferences for a team:

```sh
.venv/bin/python vetoParser.py \
    --csv output/processed_rows.csv \
    --team TenToesDown \
    --game cs2
```

- `--game cs2` produces a flat ranked list.
- `--game ow2` groups by map type (Control / Hybrid / Push / Flashpoint /
  Escort).
- `--decay 0.95` (default) weights more recent matches more heavily;
  score = sum of `decay**i` over picks minus bans by the named team.

## Files

- `scrape_vetoes.py` — current scraper.
- `vetoParser.py` — preference summarizer.
- `banScraper.py` — legacy Selenium scraper, kept for reference. Broken
  against current FACEIT UI; do not use.
