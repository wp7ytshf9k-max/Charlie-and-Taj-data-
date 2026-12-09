import csv
import json
from pathlib import Path
from collections import defaultdict
from datetime import datetime, timezone
from functools import lru_cache

from screen import rows, norm
from fos_lite import components, score

INPUT = Path("rapid-input")
OUTPUT = Path("fos-output")
OUTPUT.mkdir(exist_ok=True)

summary = json.loads(
    (INPUT / "summary.json").read_text()
)
target = summary["date"]
season = summary["season"]

@lru_cache(maxsize=None)
def history(league):
    data = defaultdict(list)
    for r in rows(
        f"data/{league}/results_{season}.csv"
    ):
        day = r.get("date", "")
        if not day or day >= target:
            continue
        try:
            h = int(r["ft_home"])
            a = int(r["ft_away"])
            data[norm(r["home"])].append(
                (day, h, a, "H")
            )
            data[norm(r["away"])].append(
                (day, a, h, "A")
            )
        except (ValueError, KeyError, TypeError):
            continue
    return data

def points(gf, ga):
    return 3 if gf > ga else 1 if gf == ga else 0

def team_inputs(matches, venue):
    games = sorted(matches, key=lambda x: x[0])
    if len(games) < 5:
        return {}
    recent = games[-5:]
    n = len(games)
    venue_games = [
        g for g in games if g[3] == venue
    ]
    result = {
        "results": "".join(
            "W" if g[1] > g[2] else
            "D" if g[1] == g[2] else "L"
            for g in recent
        ),
        "gd_per_game": sum(
            g[1] - g[2] for g in games
        ) / n,
        "defensive_improvement": (
            sum(g[2] for g in games) / n
            - sum(g[2] for g in recent) / 5
        )
    }
    if venue_games:
        result["venue_ppg"] = sum(
            points(g[1], g[2])
            for g in venue_games
        ) / len(venue_games)
    return result

with (INPUT / "shortlist.csv").open(
    encoding="utf-8"
) as f:
    candidates = list(csv.DictReader(f))

results = []

for row in candidates:
    record = dict(row)
    record.update({
        "fos": None,
        "rfs": None,
        "coverage": 0,
        "classification": "rapid_retained",
        "qc_status": "PENDING",
        "source": "Open Matchday",
        "parent_run_id": summary["run_id"]
    })
    try:
        league = history(row["competition"])
        home = team_inputs(
            league.get(norm(row["home"]), []),
            "H"
        )
        away = team_inputs(
            league.get(norm(row["away"]), []),
            "A"
        )
        direction = row["outcome"]
        c = components(home, away)
        if direction == "A":
            c = components(away, home)

        calculated = score(c)
        record["coverage"] = calculated["coverage"]
        record["components"] = c
        record["missing"] = calculated["missing"]
        record["home_inputs"] = home
        record["away_inputs"] = away

        if direction == "D":
            record["classification"] = (
                "draw_mapping_unavailable"
            )
        elif calculated["home"] is not None:
            fos = calculated["home"]
            rapid = float(row["rapid_score"])
            record["fos"] = round(fos, 4)
            record["rfs"] = round(
                0.60 * rapid + 0.40 * fos, 4
            )
            record["classification"] = (
                calculated["status"]
            )
    except Exception as exc:
        record["error"] = str(exc)

    results.append(record)

report = {
    "date": target,
    "parent_run_id": summary["run_id"],
    "generated_utc": datetime.now(
        timezone.utc
    ).isoformat(),
    "status": "SHADOW_TRIAL_ONLY",
    "candidate_count": len(results),
    "fos_count": sum(
        r["fos"] is not None for r in results
    ),
    "rfs_count": sum(
        r["rfs"] is not None for r in results
    ),
    "candidates": results
}

(OUTPUT / "fos_report.json").write_text(
    json.dumps(report, indent=2),
    encoding="utf-8"
)

fields = [
    "pool", "competition", "date", "time",
    "home", "away", "outcome", "rapid_score",
    "fos", "rfs", "coverage", "classification",
    "qc_status", "missing", "error"
]

with (OUTPUT / "fos_scores.csv").open(
    "w", newline="", encoding="utf-8"
) as f:
    writer = csv.DictWriter(
        f, fieldnames=fields,
        extrasaction="ignore"
    )
    writer.writeheader()
    writer.writerows(results)

print("Original Rapid run:", summary["run_id"])
print("Candidates:", len(results))
print("FOS calculated:", report["fos_count"])
print("RFS calculated:", report["rfs_count"])
print("Shadow report published locally.")
