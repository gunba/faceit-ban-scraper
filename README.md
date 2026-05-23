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
