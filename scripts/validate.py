"""End-to-end acceptance harness. No external services or production databases."""

import argparse
import json
import math
import tempfile
import traceback
from pathlib import Path

from fastapi.testclient import TestClient

from backend.app.api import build
from backend.app.schemas import Command, Incident
from backend.app.simulation import create, project, transition
from backend.app.simulation.fixtures import BANK, checksum, load

ROOT = Path(__file__).resolve().parents[1]
DOCS = ROOT / "docs"
ARTIFACTS = ROOT / "artifacts/traces"
IDS = [f"S{i:02}" for i in range(1, 51)]
V = "/api/v1"
BRANCHES = ("script", "alt")


def require(predicate, message):
    if not predicate:
        raise AssertionError(message)


def manifest(bank=BANK):
    paths = sorted(bank.glob("*.json"))
    require([p.stem for p in paths] == IDS, "Expected exactly S01–S50")
    titles = set()
    for path in paths:
        f = json.loads(path.read_text(encoding="utf8"))
        sid = f["id"]
        require(
            sid == path.stem and f["title"] not in titles,
            "Duplicate case or inconsistent ID",
        )
        titles.add(f["title"])
        require(
            f["script"] and f["alt"] and f["script"] != f["alt"],
            f"{sid} duplicate branch",
        )
        require(f["checksum"] == checksum(f["graph"]), f"{sid} stale graph")
        require(
            f["crs"] == "EPSG:4326" and f["source"] == "Synthetic", "Fixture CRS/source"
        )
        g = f["graph"]
        points = g["nodes"]
        edges = {e["id"] for e in g["edges"]}
        sites = {e["site"] for e in g["edges"] if "site" in e}
        require(
            len(edges) == len(g["edges"]) and f["truth"] in sites,
            "Edge or truth identity",
        )
        require(all(u["node"] in points for u in g["units"]), "Unresolved fleet node")
        require(all(m["site"] in sites for m in g["landmarks"]), "Unresolved landmark")
        require(
            all(e in edges for pair in g["turns"] for e in pair),
            "Unresolved restriction",
        )
        require(
            all(set(f["updates"][k]["edges"]) <= edges for k in f["changes"]),
            "Bad update",
        )
        require(
            all(
                e["points"][0] == points[e["u"]] and e["points"][-1] == points[e["v"]]
                for e in g["edges"]
            ),
            "Unresolved geometry",
        )
        require(
            f["oracle"] in f["assertions"] and f["assumptions"],
            "Missing independent expectation",
        )
        require(
            all(len(f[k]) == len(f["branch_seconds"][k]) for k in BRANCHES),
            "Timed branches",
        )


def response(res):
    require(
        res.status_code == 200, f"Endpoint failure {res.status_code} {res.text[:240]}"
    )
    return res.json()


def best(view):
    idx = view["decision"]["best"]
    return view["scene"]["actions"][idx] if idx is not None else None


def action(view, site="B", unit="MED-01"):
    return next(
        a for a in view["scene"]["actions"] if a["unit"] == unit and a["site"] == site
    )


def validate_decision(view):
    d = view["decision"]
    scene = view["scene"]
    ids = [c["id"] for c in scene["candidates"]]
    p = d["p"]
    require(len(p) == len(ids) and (not p or math.isclose(sum(p), 1)), "Posterior mass")
    losses = []
    for a in scene["actions"]:
        require(set(a["outcomes"]) == set(ids), "Incomplete outcome matrix")
        cells = []
        for site in ids:
            o = a["outcomes"][site]
            if site == a["site"]:
                require(
                    o["via"] == "direct" and math.isclose(a["seconds"], o["seconds"]),
                    "Wrong diagonal",
                )
            elif o["seconds"] is not None:
                tails = (
                    [sum(e["seconds"] for e in o["recovery"])] if o["recovery"] else []
                )
                if o["backup"]:
                    tails.append(o["backup"]["seconds"])
                require(
                    tails
                    and math.isclose(
                        a["seconds"] + min(tails), o["seconds"], abs_tol=1e-6
                    ),
                    "Discovery charged incorrectly",
                )
            cells.append(o["seconds"])
        losses.append(
            math.inf if None in cells else sum(x * y for x, y in zip(cells, p))
        )
    if d["best"] is None:
        require(
            not any(math.isfinite(x) for x in losses) and d["escalate"],
            "Missing feasible action",
        )
    else:
        require(
            math.isclose(min(losses), d["loss"])
            and math.isclose(losses[d["best"]], d["loss"]),
            "Cost minimisation",
        )
    if d["ask"]:
        require(
            d["ask"] == d["questions"][0]["id"] and d["questions"][0]["value"] > 0,
            "Question with no positive value",
        )


def counterfactual(view, truth):
    actions = view["scene"]["actions"]
    wrong = [a for a in actions if a["site"] != truth and truth in a["outcomes"]]
    if not wrong:
        return {"reason": "No accessible wrong approach with truth on shortlist"}
    a = min(wrong, key=lambda a: a["seconds"])
    return {
        "unit": a["unit"],
        "site": a["site"],
        "initial": a["edges"],
        "result": a["outcomes"][truth],
    }


def baseline(view, truth):
    s = view["scene"]
    c = min(s["candidates"], key=lambda c: (c["distance"], c["id"]))
    units = [u for u in s["units"] if u["available"]]
    if not units:
        return {"reason": "No eligible unit"}
    u = min(units, key=lambda u: (u["distance"], u["id"]))
    a = next(
        (a for a in s["actions"] if (a["site"], a["unit"]) == (c["id"], u["id"])), None
    )
    row = {"site": c["id"], "unit": u["id"]}
    if not a or truth not in a["outcomes"]:
        return dict(row, reason="Inaccessible or missing truth")
    return dict(row, arrival=a["outcomes"][truth]["seconds"])


def fingerprint(view):
    data = {k: v for k, v in view.items() if k not in ("id", "updated", "scope")}
    return checksum(data)


class Walk:
    """Replay each accepted public command from the same initial conditions."""

    def __init__(self, client, sid, branch):
        self.client = client
        self.sid = sid
        self.branch = branch
        scope = f"validation_{sid}_{branch}_417"
        start = response(
            client.post(V + "/incidents", json={"scenario": sid, "scope": scope})
        )
        self.view = start["state"]
        self.initial = self.view
        self.path = V + "/incidents/" + self.view["id"]
        self.headers = {"Authorization": start["token"]}
        self.replayed = create(self.view["id"], sid, scope)
        self.events = []
        self.verify({"kind": "create"})

    def verify(self, cmd):
        v = self.view
        require(v["revision"] == len(self.events), "Non-monotone revision")
        require(
            not set(v).intersection({"truth", "alt", "script", "oracle", "assertions"}),
            "Private fields leaked",
        )
        self.replayed["updated"] = v["updated"]
        expected = Incident.model_validate(project(self.replayed)).model_dump(
            mode="json"
        )
        require(v == expected, "Reducer and public state diverged")
        if v["phase"] in ("review", "moving", "hold"):
            validate_decision(v)
        recommendation = best(v)
        self.events.append(
            {
                "command": cmd,
                "revision": v["revision"],
                "phase": v["phase"],
                "time": v["elapsed"],
                "belief": v["decision"]["p"],
                "ask": v["decision"]["ask"],
                "language": v["language"],
                "recommendation": [recommendation["unit"], recommendation["site"]]
                if recommendation
                else None,
                "digest": fingerprint(v),
            }
        )

    def send(self, kind, **kwargs):
        cmd = dict(
            kind=kind,
            key=f"step-{self.sid}-{self.branch}-{len(self.events)}",
            revision=self.view["revision"],
            **kwargs,
        )
        self.view = response(
            self.client.post(self.path, json=cmd, headers=self.headers)
        )
        self.replayed = transition(self.replayed, Command.model_validate(cmd))
        self.verify(cmd)
        return self.view

    def history(self):
        entries = response(
            self.client.get(self.path + "/history", headers=self.headers)
        )
        require(len(entries) == len(self.events), "Lost acknowledged event")
        for entry, event in zip(entries, self.events):
            require(entry["revision"] == event["revision"], "History order")
            state = response(
                self.client.get(
                    self.path + "/history",
                    headers=self.headers,
                    params={"revision": entry["revision"]},
                )
            )
            require(fingerprint(state) == event["digest"], "Snapshot replay drift")


def exercise(client, sid, branch):
    f = load(sid)
    w = Walk(client, sid, branch)
    send = w.send
    canonical = branch == "script"
    start = w.initial
    case = int(sid[1:])
    static_oracle(case, start)
    if f.get("changes") and (canonical or case == 41):
        for mode in f["changes"]:
            changed = send("change", value=mode)
            if case == 13:
                require(
                    action(changed)["seconds"] > action(start)["seconds"], "Gate delay"
                )
            if case == 18:
                require(
                    action(changed, "A")["outcomes"]["B"]["seconds"]
                    > action(start, "A")["outcomes"]["B"]["seconds"],
                    "Median closure",
                )
            if case == 19:
                require(
                    "divert" in [e["id"] for e in action(changed)["edges"]],
                    "Missing diversion",
                )
                require(
                    send("tick", seconds=f["expires"])["scene"]["actions"]
                    == start["scene"]["actions"],
                    "Diversion expiry",
                )
            if case == 24:
                require(
                    best(start)["unit"] != best(changed)["unit"], "Congestion ranking"
                )
            if case in (25, 28) and mode in ("isolated", "schedule"):
                require(best(changed) is None, "Unsafe access")
            if case == 41:
                require(
                    len(start["decision"]["p"]) == 1
                    and len(changed["decision"]["p"]) == 2,
                    "Widening",
                )
    if f.get("offsite"):
        send("review", reason="Secondary synthetic witness locates scene")
    if canonical and case in (45, 46, 48, 50):
        send("share")
    if f.get("out"):
        prior = best(w.view)
        after = send("withdraw", value=prior["unit"])
        require(
            best(after)["unit"] != prior["unit"] and after["unit"] is None,
            "Stale unit selected",
        )
        if not canonical:
            send("withdraw", value=best(after)["unit"])
    if f.get("outage") and canonical:
        send("tick", seconds=8)
        position = w.view["progress"]
        require(send("stale")["stale"], "Outage not detected")
        require(send("recover")["progress"] == position, "Progress lost")
    before = w.view
    if before["decision"]["ask"]:
        for i, answer in enumerate(f[branch]):
            if i and f.get("switch"):
                pre = w.view
                require(
                    send("language", language=f["switch"])["decision"]["p"]
                    == pre["decision"]["p"],
                    "Language drift",
                )
            previous = w.view
            now = send("script", branch=branch)
            obs = now["observations"][-1]
            require(obs["answer"] == answer, "Wrong scripted response")
            if (
                answer in ("unsure", "blind", "unavailable", "left", "conflict")
                or obs["ignored"]
            ):
                require(
                    all(
                        math.isclose(a, b) for a, b in zip(obs["before"], obs["after"])
                    ),
                    "Uninformative answer changed belief",
                )
            if canonical and case in (1, 3):
                require(best(now)["site"] == "B", "Affirmation did not select B")
            if canonical and case == 7 and not i:
                require(
                    now["decision"]["ask"]
                    and now["decision"]["ask"] != obs["question"],
                    "No useful second distinction",
                )
            if canonical and case == 36 and not i:
                require(
                    now["decision"]["ask"].startswith("direction:"),
                    "Nonvisual cue missing",
                )
            if canonical and case == 38:
                require(
                    now["elapsed"] - previous["elapsed"] == f["timeout"],
                    "Timeout charge",
                )
            if canonical and case == 40 and i:
                require(
                    obs["ignored"] and previous["elapsed"] == now["elapsed"],
                    "Repeated evidence",
                )
    if canonical and case in (5, 39):
        require(w.view["disputed"], "Unflagged contradiction")
    if canonical and case in (37, 38):
        require(w.view["ended"], "Caller still present")
    if canonical and case == 45:
        require(w.view["moved"] == f["duration"], "Approved overlap")
    if canonical and case == 46:
        require(
            w.view["phase"] == "hold" and not w.view["approval"],
            "Unapproved divergence",
        )
    if w.view["decision"]["escalate"]:
        send("escalate", reason="Unresolved simulation requires manual review")
    else:
        if not canonical and not before["decision"]["ask"]:
            idx = next(
                (
                    i
                    for i, a in enumerate(w.view["scene"]["actions"])
                    if a["site"] != best(w.view)["site"]
                    and w.view["decision"]["losses"][i] is not None
                ),
                None,
            )
            require(idx is not None, "No alternative approach")
            send(
                "override",
                action=idx,
                reason="Instructor comparison with another legal approach",
            )
        else:
            send("approve")
        expected = w.view["elapsed"] + best(w.view)["outcomes"][f["truth"]]["seconds"]
        for _ in range(20):
            if w.view["phase"] == "discovered":
                require(
                    w.view["result"] is None
                    and w.view["discovery"]["target"] == f["truth"],
                    "Premature outcome",
                )
                send("approve")
            elif w.view["phase"] == "committed":
                t = w.view["elapsed"]
                step = send("tick", seconds=600)
                require(0 <= step["elapsed"] - t <= 600.000001, "Clock overrun")
            else:
                break
        require(
            abs(w.view["elapsed"] - expected) < 1e-6,
            "Arrival differs from approved plan",
        )
    require(w.view["phase"] in ("complete", "escalated"), "No terminal outcome")
    outcome = w.view["result"]
    if outcome:
        require(
            outcome["site"] == f["truth"] and outcome["arrival"] > 0, "Invalid arrival"
        )
    w.history()
    return {
        "simulation": True,
        "scenario": sid,
        "branch": branch,
        "graph": f["checksum"],
        "oracle": f["oracle"],
        "input_seed": f["seed"],
        "baseline": baseline(before, f["truth"]),
        "counterfactual": counterfactual(before, f["truth"]),
        "events": w.events,
        "outcome": outcome,
        "phase": w.view["phase"],
        "observations": w.view["observations"],
        "initial_miss": f["truth"]
        not in {c["id"] for c in start["scene"]["candidates"]},
    }


def static_oracle(case, v):
    """Acceptance assertions inspect actual results, separate from planner and fixture generator."""
    d = v["decision"]
    s = v["scene"]
    c = s["candidates"]
    q = [q["id"] for q in d["questions"]]
    chosen = best(v)

    def approach(site="B"):
        return [e["id"] for e in action(v, site)["edges"]]

    checks = {
        1: lambda: chosen["site"] == "A" and d["ask"] == "deck:1",
        2: lambda: (
            "cross" in [e["id"] for e in action(v, "A")["outcomes"]["B"]["recovery"]]
        ),
        3: lambda: d["ask"] == "landmark:Local shops",
        4: lambda: d["ask"] == "landmark:Railway crossing",
        6: lambda: (
            chosen["unit"] == "MED-02"
            and s["units"][0]["distance"] < s["units"][1]["distance"]
            and chosen["outcomes"]["B"]["via"] == "backup"
        ),
        7: lambda: {x["level"] for x in c} == {-1, 0, 1},
        8: lambda: (
            c[1]["level"] is None and set(approach()[1:]).isdisjoint(approach("A")[1:])
        ),
        9: lambda: c[1]["level"] == -1 and d["p"][1] > 0.1 and c[1]["uncertainty"] > 45,
        10: lambda: (
            c[0]["direction"] != c[1]["direction"] and approach() != approach("A")
        ),
        11: lambda: "forbidden" not in approach() and "enterB" in approach(),
        12: lambda: approach("A")[1:4] == ["circle0", "circle1", "circle2"],
        14: lambda: "adjacent" not in approach() and "enterB" in approach(),
        15: lambda: all(x["last_m"] > 0 for x in c) and "internal" not in approach(),
        16: lambda: (
            d["window"]["usable"] > d["questions"][0]["duration"]
            and action(v, "A")["outcomes"]["B"]["recovery_seconds"] > 150
        ),
        17: lambda: d["ask"] == "landmark:Toll booth",
        20: lambda: (
            d["ask"].startswith("direction:") and not any("KM 42" in k for k in q)
        ),
        21: lambda: (
            d["window"]["checkpoint"]
            and d["ask"] is None
            and d["questions"][0]["gain"] > 0
            and abs(d["questions"][0]["reduction"]) < 1e-7
        ),
        22: lambda: (
            d["p"][0] > 0.6
            and chosen["site"] == "B"
            and d["losses"][1] < d["losses"][0]
        ),
        23: lambda: s["offsite"] and d["escalate"],
        26: lambda: (
            len(c) == 2 and "Block office" in d["ask"] and c[0]["id"] != c[1]["id"]
        ),
        27: lambda: d["ask"] == "landmark:Canal junction",
        29: lambda: (
            all(a["site"] != "B" or a["unit"] == "MED-02" for a in s["actions"])
            and c[1]["last_m"] > 0
        ),
        30: lambda: (
            sum(m["name"] == "Central bus stop" for m in s["landmarks"]) == 2
            and len(c) == 2
        ),
        31: lambda: "landmark:Petrol station" not in q,
        32: lambda: d["ask"] == "landmark:Lit junction" and "landmark:School" in q,
        33: lambda: "landmark:Old mill" not in q and d["ask"] == "landmark:Clinic",
        34: lambda: (
            "landmark:Janata" not in q and d["ask"] == "landmark:Depot entrance"
        ),
        35: lambda: v["language"] == "or",
        36: lambda: v["language"] == "kn",
        41: lambda: d["escalate"] and s["missed"],
        42: lambda: len(c) == 4 and d["entropy"] > 1.8 and len(q) >= 3,
        43: lambda: d["window"]["seconds"] == 0 and not d["window"]["allowed"],
        44: lambda: (
            action(v, "A")["edges"][0]["points"][2:4]
            == action(v)["edges"][0]["points"][2:4]
            and d["window"]["seconds"] == 0
        ),
        45: lambda: (
            d["window"]["allowed"]
            and d["window"]["usable"] > d["questions"][0]["duration"]
        ),
        46: lambda: (
            d["window"]["allowed"]
            and d["window"]["usable"] < d["questions"][0]["duration"]
        ),
        47: lambda: d["window"]["seconds"] > 0 and not d["window"]["allowed"],
        49: lambda: len({a["unit"] for a in s["actions"]}) > 1,
    }
    if case in checks:
        require(checks[case](), f"S{case:02} scenario oracle failed")


def validate(ui_required=False, artifacts=ARTIFACTS):
    manifest()
    browser = DOCS / "browser.json"
    ui = json.loads(browser.read_text(encoding="utf8")) if browser.exists() else {}
    artifacts.mkdir(exist_ok=True, parents=True)
    rows = {}
    unique = set()
    with (
        tempfile.TemporaryDirectory() as root,
        TestClient(build("sqlite:///" + str(Path(root) / "testing.sqlite"))) as client,
    ):
        catalog = response(client.get(V + "/catalog"))
        require([f["id"] for f in catalog["items"]] == IDS, "API catalogue incomplete")
        require(
            all(set(load(sid)["languages"]) <= set(catalog["packs"]) for sid in IDS),
            "Missing language pack",
        )
        for sid in IDS:
            row = {
                "backend": False,
                "decision": False,
                "counterfactual": False,
                "replay": False,
                "traces": {},
            }
            rows[sid] = row
            seen = ui.get(sid, {})
            row["ui"] = all(seen.get(k) is True for k in BRANCHES) if seen else None
            if sid in ("S49", "S50"):
                row["separate_integration_gate"] = "tests/test_api.py"
            try:
                digests = []
                for branch in BRANCHES:
                    case = exercise(client, sid, branch)
                    digests.append(checksum([e["digest"] for e in case["events"]]))
                    path = artifacts / f"{sid}-{branch}.json"
                    path.write_text(
                        json.dumps(case, ensure_ascii=False, indent=2, allow_nan=False),
                        encoding="utf8",
                    )
                    row["traces"][branch] = {
                        "digest": digests[-1],
                        "events": len(case["events"]),
                        "phase": case["phase"],
                        "arrival": (case["outcome"] or {}).get("arrival"),
                        "baseline": case["baseline"].get("arrival"),
                        "initial_miss": case["initial_miss"],
                    }
                require(len(set(digests)) == 2, "Indistinguishable branches")
                unique.update(digests)
                row.update(
                    backend=True, decision=True, counterfactual=True, replay=True
                )
                if ui_required:
                    require(row["ui"] is True, "Missing two browser traces")
            except (
                AssertionError,
                ValueError,
                TypeError,
                LookupError,
                RuntimeError,
                OSError,
                StopIteration,
            ) as exc:
                row["failure"] = f"{type(exc).__name__}: {exc}"
                traceback.print_exc()
    report = {
        "simulation": True,
        "held_out": False,
        "required_ui": ui_required,
        "cases": rows,
        "traces": len(unique),
        "passed": sum("failure" not in r for r in rows.values()),
        "limitations": [
            "API replay uses the same reducer and independent scenario assertions.",
            "S49 contention and S50 restart require the separate integration suite.",
            "Baseline at pre-question state, no approval delay. See evaluation for paired estimates.",
        ],
    }
    (DOCS / "SCENARIOS.json").write_text(
        json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf8"
    )
    print(
        f"{report['passed']}/50 acceptance cases. {len(unique)}/100 distinct traces. {sum(bool(r['ui']) for r in rows.values())}/50 UI evidence."
    )
    require(
        report["passed"] == 50 and len(unique) == 100,
        "Failed gates in docs/SCENARIOS.json",
    )
    return report


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--ui", action="store_true", help="Also require paired browser evidence"
    )
    validate(parser.parse_args().ui)
