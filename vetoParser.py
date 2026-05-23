"""Compute per-map ban/pick preferences for a team from scraped veto CSV.

Input CSV is the output of scrape_vetoes.py (DictReader; expects a `veto_data`
column holding a Python-list-literal of strings like `"3. de_mirage picked by
TeamName"`). Each match's contribution is weighted by recency
(weight = decay ** index_from_most_recent).
"""

import argparse
import ast
import csv
import sys
from collections import defaultdict

GAMES = {
    "cs2": {
        "groups": None,
        "pretty": lambda m: m.removeprefix("de_").replace("_", " ").title(),
    },
    "ow2": {
        "groups": {
            "Control": ["Lijiang Tower", "Nepal", "Samoa", "Ilios"],
            "Hybrid": ["King's Row", "Blizzard World", "Midtown", "Hollywood"],
            "Push": ["Colosseo", "New Queen Street", "Esperança"],
            "Flashpoint": ["Suravasa", "New Junk City"],
            "Escort": ["Dorado", "Circuit Royal", "Shambali Monastery", "Rialto"],
        },
        "pretty": lambda m: m,
    },
}


def parse_line(line: str) -> tuple[str, str, str] | None:
    """Return (team, action, map_name) or None if unparseable.

    action is "ban" or "pick".
    """
    _, _, rest = line.partition(". ")
    if not rest:
        return None
    if " banned " in rest:
        team, _, map_name = rest.partition(" banned ")
        return team, "ban", map_name
    if " picked by " in rest:
        map_name, _, team = rest.partition(" picked by ")
        return team, "pick", map_name
    return None


def score_team(rows: list[dict], team: str, decay: float) -> dict[str, float]:
    score: dict[str, float] = defaultdict(float)
    for i, row in enumerate(rows):
        weight = decay ** i
        for line in ast.literal_eval(row["veto_data"]):
            parsed = parse_line(line)
            if not parsed:
                continue
            actor, action, map_name = parsed
            if actor != team:
                continue
            if action == "pick":
                score[map_name] += weight
            else:
                score[map_name] -= weight
    return dict(score)


def print_flat(score: dict[str, float], pretty) -> None:
    if not score:
        print("(no matches for this team in the dataset)")
        return
    rows = sorted(score.items(), key=lambda kv: kv[1], reverse=True)
    width = max(len(pretty(m)) for m, _ in rows)
    for m, s in rows:
        print(f"  {pretty(m).ljust(width)}  {s:+.3f}")


def print_grouped(
    score: dict[str, float], groups: dict[str, list[str]], pretty
) -> None:
    for group, maps in groups.items():
        sub = {m: score.get(m, 0.0) for m in maps}
        ranked = sorted(sub.items(), key=lambda kv: kv[1], reverse=True)
        line = " > ".join(f"{pretty(m)} ({s:+.3f})" for m, s in ranked)
        print(f"{group}: {line}")


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--csv", required=True, help="Path to scraped veto CSV")
    parser.add_argument("--team", required=True, help="Team name to analyze")
    parser.add_argument(
        "--game",
        default="cs2",
        choices=sorted(GAMES.keys()),
        help="Game id (default: cs2)",
    )
    parser.add_argument(
        "--decay",
        type=float,
        default=0.95,
        help="Per-match recency weight (newer matches first; default 0.95)",
    )
    args = parser.parse_args()

    cfg = GAMES[args.game]
    with open(args.csv, newline="", encoding="utf-8") as f:
        rows = list(csv.DictReader(f))
    if not rows:
        print("CSV has no rows", file=sys.stderr)
        return 1
    if "veto_data" not in (rows[0] if rows else {}):
        print("CSV missing 'veto_data' column", file=sys.stderr)
        return 1

    score = score_team(rows, args.team, args.decay)
    print(
        f"team={args.team}  game={args.game}  matches={len(rows)}  decay={args.decay}"
    )
    print()
    if cfg["groups"]:
        print_grouped(score, cfg["groups"], cfg["pretty"])
    else:
        print_flat(score, cfg["pretty"])
    return 0


if __name__ == "__main__":
    sys.exit(main())
