"""Read-only aggregate reports. Never return ground truth, action keys or caller answers."""

import csv
import gzip
import json
import math
from collections import defaultdict
from enum import Enum
from functools import lru_cache
from io import StringIO
from pathlib import Path

from fastapi import APIRouter, HTTPException, Query
from fastapi.responses import Response

REPORTS = Path(__file__).resolve().parents[3] / "experiments" / "reports"
router = APIRouter(prefix="/analytics", tags=["synthetic analytics"])


class Study(str, Enum):
    stress = "stress"
    heldout = "heldout"
    smoke = "smoke"


def read_report(study):
    path = REPORTS / f"{study.value}.json"
    if not path.exists():
        raise HTTPException(
            503, f"Missing report. Run python -m experiments.run {study.value}"
        )
    return json.loads(path.read_text(encoding="utf8"))


@router.get("/summary/{study}")
def summary(study: Study):
    return read_report(study)


@router.get("/export/{study}")
def export(study: Study):
    report = read_report(study)
    csvfile = StringIO()
    rows = [
        dict(simulation=True, study=study.value, **row) for row in report["metrics"]
    ]
    writer = csv.DictWriter(csvfile, fieldnames=list(rows[0]))
    writer.writeheader()
    writer.writerows(rows)
    headers = {
        "Content-Disposition": f'attachment; filename="simulation-{study.value}.csv"'
    }
    return Response(csvfile.getvalue(), media_type="text/csv", headers=headers)


def aggregate(trials, size, minimum, start, end, scenario):
    cells = defaultdict(list)
    for row in trials:
        _trial, sid, lat, lon, hour, _sigma, _count = row
        if (scenario and sid != scenario) or not start <= hour <= end:
            continue
        # Local synthetic corridor near 20 degrees N. Ground-grid approximation only.
        key = (math.floor(lat * 111195 / size), math.floor(lon * 104489 / size))
        cells[key].append(row)
    for (y, x), rows in sorted(cells.items()):
        n = len(rows)
        if n >= minimum:
            ambiguous = sum(r[-1] > 1 for r in rows)
            yield {
                "id": f"{size}.{y}.{x}",
                "lat": (y + 0.5) * size / 111195,
                "lon": (x + 0.5) * size / 104489,
                "n": n,
                "ambiguous": ambiguous,
                "rate": ambiguous / n,
                "trials": rows,
            }


@lru_cache(maxsize=6)
def _load_trials(path_str: str, mtime_ns: int):
    with gzip.open(path_str, "rt", encoding="utf8") as handle:
        return json.load(handle)


@router.get("/heat/{study}")
def heat(
    study: Study,
    size: int = Query(500, ge=100, le=5000),
    minimum: int = Query(3, ge=1, le=5000),
    start: int = Query(0, ge=0, le=23),
    end: int = Query(23, ge=0, le=23),
    scenario: str = Query("", pattern=r"^([HS][0-9]{2})?$"),
    cell: str = Query("", max_length=50),
):
    if start > end:
        raise HTTPException(422, "Start hour exceeds end hour")
    path = REPORTS / f"{study.value}.points.json.gz"
    if not path.exists():
        raise HTTPException(503, "Run the local synthetic evaluation first")
    trials = _load_trials(str(path), path.stat().st_mtime_ns)
    result = []
    for point in aggregate(trials, size, minimum, start, end, scenario):
        if cell:
            if point["id"] == cell:
                return point["trials"]
        else:
            del point["trials"]
            result.append(point)
    return result
