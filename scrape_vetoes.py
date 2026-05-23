"""Scrape FACEIT match veto data via undocumented internal endpoints.

No browser. No API key. Uses three endpoints discovered to be unauthenticated
when called with a realistic User-Agent:

  - /api/teams/v1/teams/{team_id}                       -> team metadata
  - /api/stats/v1/stats/time/teams/{team_id}/games/{g}  -> per-map stats (paginated)
  - /api/match/v1/match/{match_id}                      -> faction1/faction2 names
  - /api/democracy/v1/match/{match_id}/history          -> veto tickets

These are internal endpoints and may change without notice.
"""

import argparse
import csv
import os
import re
import sys
import time
from typing import Iterator

import requests

BASE = "https://www.faceit.com/api"
UA = (
    "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/120.0 Safari/537.36"
)
UUID_RE = re.compile(
    r"[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}",
    re.IGNORECASE,
)


def extract_team_id(team_url_or_id: str) -> str:
    if UUID_RE.fullmatch(team_url_or_id):
        return team_url_or_id.lower()
    m = UUID_RE.search(team_url_or_id)
    if not m:
        raise ValueError(f"Could not find a team UUID in: {team_url_or_id!r}")
    return m.group(0).lower()


def request_json(session: requests.Session, url: str, *, retries: int = 4) -> dict:
    backoff = 1.0
    for attempt in range(retries):
        r = session.get(url, timeout=30)
        if r.status_code == 200:
            return r.json()
        if r.status_code in (429, 500, 502, 503, 504) and attempt < retries - 1:
            time.sleep(backoff)
            backoff *= 2
            continue
        r.raise_for_status()
    raise RuntimeError(f"Exhausted retries for {url}")


def resolve_team(session: requests.Session, team_id: str) -> dict:
    payload = request_json(session, f"{BASE}/teams/v1/teams/{team_id}")["payload"]
    return {"id": payload["guid"], "name": payload["name"], "game": payload.get("game")}


def iter_match_ids(
    session: requests.Session,
    team_id: str,
    game: str,
    page_size: int = 100,
) -> Iterator[str]:
    seen: set[str] = set()
    page = 0
    while True:
        url = (
            f"{BASE}/stats/v1/stats/time/teams/{team_id}"
            f"/games/{game}?page={page}&size={page_size}"
        )
        rows = request_json(session, url)
        if not rows:
            return
        for row in rows:
            mid = row.get("matchId")
            if not mid or mid in seen:
                continue
            seen.add(mid)
            yield mid
        page += 1


def fetch_match_meta(session: requests.Session, match_id: str) -> dict:
    payload = request_json(session, f"{BASE}/match/v1/match/{match_id}")["payload"]
    teams = payload.get("teams", {})
    return {
        "faction1_name": teams.get("faction1", {}).get("name", "faction1"),
        "faction2_name": teams.get("faction2", {}).get("name", "faction2"),
        "competition_id": payload.get("competitionId")
            or (payload.get("entity") or {}).get("id"),
        "competition_name": (payload.get("entity") or {}).get("name", ""),
        "date_ms": payload.get("startedAt") or payload.get("configuredAt"),
    }


def fetch_veto(session: requests.Session, match_id: str) -> list[dict]:
    payload = request_json(
        session, f"{BASE}/democracy/v1/match/{match_id}/history"
    )["payload"]
    return payload.get("tickets", [])


def veto_to_legacy_strings(
    tickets: list[dict], faction1_name: str, faction2_name: str
) -> list[str]:
    name_for = {"faction1": faction1_name, "faction2": faction2_name, "": "FACEIT"}
    map_tickets = [t for t in tickets if t.get("entity_type") == "map"]
    if not map_tickets:
        return []
    entities = sorted(map_tickets[0].get("entities", []), key=lambda e: e.get("round", 0))
    out = []
    for i, e in enumerate(entities, start=1):
        guid = e.get("guid", "?")
        status = e.get("status", "")
        team = name_for.get(e.get("selected_by", ""), e.get("selected_by", ""))
        if status == "drop":
            out.append(f"{i}. {team} banned {guid}")
        elif status == "pick":
            out.append(f"{i}. {guid} picked by {team}")
    return out


FIELDS = [
    "match_id",
    "date_ms",
    "faction1",
    "faction2",
    "competition_id",
    "competition_name",
    "veto_data",
]


def load_existing_match_ids(path: str) -> set[str]:
    if not os.path.exists(path) or os.path.getsize(path) == 0:
        return set()
    with open(path, newline="", encoding="utf-8") as f:
        reader = csv.DictReader(f)
        header = reader.fieldnames or []
        if header != FIELDS:
            raise SystemExit(
                f"refusing to append: {path} has incompatible header\n"
                f"  found:    {header}\n"
                f"  expected: {FIELDS}\n"
                f"move or delete the file and rerun, or pass --output to a new path."
            )
        return {row["match_id"] for row in reader if row.get("match_id")}


def append_row(path: str, row: dict) -> None:
    new_file = not os.path.exists(path) or os.path.getsize(path) == 0
    os.makedirs(os.path.dirname(path) or ".", exist_ok=True)
    with open(path, "a", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=FIELDS)
        if new_file:
            writer.writeheader()
        writer.writerow(row)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    src = parser.add_mutually_exclusive_group(required=True)
    src.add_argument("--team-url", help="FACEIT team page URL (UUID is extracted)")
    src.add_argument("--team-id", help="Raw team UUID")
    parser.add_argument("--game", default="cs2", help="FACEIT game id (default: cs2)")
    parser.add_argument(
        "--limit",
        type=int,
        default=None,
        help="Max unseen matches to scrape this run",
    )
    parser.add_argument(
        "--output",
        default="output/processed_rows.csv",
        help="CSV path (resumable; rows appended)",
    )
    parser.add_argument("--page-size", type=int, default=100)
    parser.add_argument(
        "--delay",
        type=float,
        default=0.25,
        help="Seconds between per-match fetches",
    )
    args = parser.parse_args()

    team_id = extract_team_id(args.team_url or args.team_id)
    session = requests.Session()
    session.headers.update({"User-Agent": UA, "Accept": "application/json"})

    team = resolve_team(session, team_id)
    print(f"team: {team['name']} ({team['id']}) game={team.get('game')}", flush=True)
    if team.get("game") and team["game"] != args.game:
        print(
            f"warning: team's primary game is {team['game']!r} "
            f"but --game={args.game!r}; matches for {args.game!r} may be empty",
            file=sys.stderr,
        )

    seen = load_existing_match_ids(args.output)
    print(f"resuming from {len(seen)} previously scraped matches", flush=True)

    scraped = 0
    skipped = 0
    failed = 0
    for match_id in iter_match_ids(session, team_id, args.game, args.page_size):
        if match_id in seen:
            skipped += 1
            continue
        if args.limit is not None and scraped >= args.limit:
            break
        try:
            meta = fetch_match_meta(session, match_id)
            tickets = fetch_veto(session, match_id)
            veto_list = veto_to_legacy_strings(
                tickets, meta["faction1_name"], meta["faction2_name"]
            )
            if not veto_list:
                print(f"  {match_id}: no map veto in payload, skipping", flush=True)
                failed += 1
                continue
            append_row(
                args.output,
                {
                    "match_id": match_id,
                    "date_ms": meta.get("date_ms") or "",
                    "faction1": meta["faction1_name"],
                    "faction2": meta["faction2_name"],
                    "competition_id": meta.get("competition_id") or "",
                    "competition_name": meta.get("competition_name") or "",
                    "veto_data": veto_list,
                },
            )
            scraped += 1
            print(
                f"  [{scraped}] {match_id}  "
                f"{meta['faction1_name']} vs {meta['faction2_name']}  "
                f"({len(veto_list)} ban/picks)",
                flush=True,
            )
        except requests.HTTPError as e:
            print(f"  {match_id}: HTTP error {e.response.status_code}", flush=True)
            failed += 1
        except Exception as e:
            print(f"  {match_id}: {type(e).__name__}: {e}", flush=True)
            failed += 1
        time.sleep(args.delay)

    print(
        f"done. scraped={scraped} skipped(already seen)={skipped} failed={failed}",
        flush=True,
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
