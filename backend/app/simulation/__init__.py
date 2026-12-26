"""Deterministic simulation reducer. No database, timers or network calls."""

import itertools
from copy import deepcopy
from functools import lru_cache
from math import cos, dist, hypot, radians

from backend.app.decision import generate, plan, posterior
from backend.app.geospatial import Projection
from backend.app.routing import scene
from backend.app.routing.engine import length as route_length

from .fixtures import _read, load, old_graphs


@lru_cache(maxsize=160)
def cached(sid, checksum, mode, excluded):
    f = load(sid)
    if checksum != f["checksum"]:
        f = old_graphs()[sid]
    if checksum != f["checksum"]:
        raise ValueError("Graph changed. Start a new incident")
    return scene(f, mode, excluded)


def create(id, sid, scope):
    f = _read(sid)
    return {
        "id": id,
        "scenario": sid,
        "scope": scope,
        "revision": 0,
        "model": "bayes-1",
        "v": 1,
        "graph": f["checksum"],
        "phase": "review",
        "elapsed": 0,
        "progress": 0,
        "unit": None,
        "withdrawn": [],
        "blocked": [],
        "language": f["language"],
        "observations": [],
        "mode": "base",
        "stale": False,
        "disputed": False,
        "changes": list(f["changes"]),
        "depth": 1,
        "message": "Awaiting dispatcher review",
        "p": None,
        "selected": None,
        "result": None,
        "scriptIndex": 0,
        "asked": [],
        "ended": False,
        "moved": 0,
        "changedAt": 0,
        "approval": None,
        "viewBlind": False,
    }


def advance(edges, seconds):
    result = []
    for e in edges:
        if seconds >= e["seconds"]:
            seconds -= e["seconds"]
            continue
        if seconds > 0:
            r = seconds / e["seconds"]
            poly = e["points"]
            lengths = [
                hypot(x[0] - y[0], (x[1] - y[1]) * cos(radians((x[0] + y[0]) / 2)))
                for x, y in itertools.pairwise(poly)
            ]
            remaining = sum(lengths) * r
            for i, length in enumerate(lengths):
                if length and remaining <= length:
                    point = [
                        a + (b - a) * remaining / length
                        for a, b in zip(poly[i], poly[i + 1])
                    ]
                    e = dict(
                        e,
                        seconds=e["seconds"] - seconds,
                        meters=e["meters"] * (1 - r),
                        points=[point] + poly[i + 1 :],
                    )
                    break
                remaining -= length
            seconds = 0
        result.append(e)
    return result


def recovery_options(data, found):
    """Reprice eligible units at discovery. Preserve the first unit's incoming turn."""
    first, target = found["unit"], found["target"]
    next(u for u in data["units"] if u["id"] == first)["point"] = found["point"]
    data["candidates"] = [c for c in data["candidates"] if c["id"] == target]
    data["landmarks"] = [m for m in data["landmarks"] if m["site"] == target]
    options = []
    for a in data["actions"]:
        if a["unit"] == first:
            if a["site"] != found["site"]:
                continue
            outcome = a["outcomes"][target]
            if outcome["recovery_seconds"] is None:
                continue
            edges = outcome["recovery"]
            via = "continue"
        elif a["site"] == target:
            edges = a["edges"]
            via = "backup"
        else:
            continue
        cost = {
            "seconds": sum(e["seconds"] for e in edges),
            "meters": route_length(edges),
        }
        options.append(
            dict(
                unit=a["unit"],
                site=target,
                edges=edges,
                **cost,
                outcomes={target: dict(**cost, via=via, recovery=[])},
            )
        )
    data["actions"] = options


def _clone_scene(base, *, mutable_actions=False, mutable_landmarks=False):
    """Clone only the mutable scene structures, sharing immutable road geometry."""
    actions = (
        [
            {
                **a,
                "outcomes": {k: dict(v) for k, v in a["outcomes"].items()},
            }
            for a in base["actions"]
        ]
        if mutable_actions
        else base["actions"]
    )
    return {
        **base,
        "units": [dict(u) for u in base["units"]] if mutable_actions else base["units"],
        "candidates": [dict(c) for c in base["candidates"]],
        "landmarks": [dict(m) for m in base["landmarks"]]
        if mutable_landmarks
        else base["landmarks"],
        "actions": actions,
    }


def project(s):
    f = _read(s["scenario"])
    base = cached(
        s["scenario"],
        s["graph"],
        s["mode"],
        tuple(sorted(set(s["withdrawn"] + s["blocked"]))),
    )
    unit = s["unit"]
    has_discovery = bool(s.get("discovery"))
    data = _clone_scene(
        base,
        mutable_actions=bool(unit or has_discovery),
        mutable_landmarks=bool(s["viewBlind"] or has_discovery),
    )
    if s.get("discovery"):
        recovery_options(data, s["discovery"])
    if unit and s["phase"] != "discovered":
        data["actions"] = [a for a in data["actions"] if a["unit"] == unit]
        if s["approval"]:
            data["actions"] = [a for a in data["actions"] if a["site"] == s["approval"]]
        for a in data["actions"]:
            t = min(s["progress"], a["seconds"])
            path = advance(a["edges"], t)
            travelled = a["meters"] - sum(e["meters"] for e in path)
            a.update(
                edges=path,
                seconds=a["seconds"] - t,
                meters=max(0, a["meters"] - travelled),
            )
            for o in a["outcomes"].values():
                if o["seconds"] is not None:
                    o.update(
                        seconds=max(0, o["seconds"] - t),
                        meters=max(0, o["meters"] - travelled),
                    )
                if "elapsed" in o:
                    o["elapsed"] = a["seconds"]
        ref = next(
            (a for a in data["actions"] if a["site"] == s["approval"]), None
        ) or next(iter(data["actions"]), None)
        if ref:
            pos = (
                ref["edges"][0]["points"][0]
                if ref["edges"]
                else next(
                    c["point"] for c in data["candidates"] if c["id"] == ref["site"]
                )
            )
            next(u for u in data["units"] if u["id"] == unit)["point"] = pos
    if unit or s.get("discovery"):
        xy = Projection(data["gps"]).xy
        for u in data["units"]:
            u["distance"] = dist(xy(u["point"]), xy(data["gps"]))
    data.update(
        hold=f["hold"],
        stale=s["stale"],
        conflict=s["disputed"] or s["ended"],
        offsite=f.get("offsite", False) and not s.get("reviewed"),
        missed=f.get("missed", False) and s["mode"] == "base",
    )
    if "timeout" in f:
        data["timeout"] = f["timeout"]
    if s["phase"] == "moving":
        data["approved_remaining"] = max(0, s["limit"] - s["progress"])
    if s["viewBlind"]:
        for m in data["landmarks"]:
            m["visible"] = False
    d = plan(data, s["p"], s["asked"], f["reliability"], f["duration"], s["depth"])
    if s["phase"] == "discovered":
        d.update(ask=None, reason="Review recovery options")
        d["window"].update(allowed=False, reason="Unit stopped at first approach")
    if s["phase"] in ("committed", "complete", "escalated"):
        d.update(ask=None, reason="Decision recorded")
        if s["approval"]:
            d["window"].update(
                seconds=0, usable=0, edges=[], reason="Approach committed"
            )
    if s["phase"] in ("moving", "hold", "committed", "complete", "escalated"):
        d["window"]["allowed"] = False
    if s["phase"] == "moving":
        d["window"]["usable"] = min(
            d["window"]["usable"], max(0, s["limit"] - s["progress"])
        )
    if s["phase"] == "hold":
        d["window"]["usable"] = 0
    for i, c in enumerate(data["candidates"]):
        c["probability"] = d["p"][i]
    return dict(
        s,
        selected=0 if s["approval"] and data["actions"] else None,
        scene=data,
        decision=d,
        scriptAvailable={
            key: s["phase"] in ("review", "moving", "hold")
            and s["scriptIndex"] < len(f[key])
            and bool(d["ask"] or s["scriptIndex"])
            and not s["ended"]
            for key in ("script", "alt")
        },
    )


def elapse(s, seconds, d):
    s["elapsed"] += seconds
    if s["phase"] == "moving":
        move = min(seconds, d["window"]["usable"])
        s["progress"] += move
        s["moved"] += move
        if seconds >= d["window"]["usable"]:
            s.update(
                phase="hold",
                message="Verification deadline reached • holding before fork",
            )


def reprice(s, mode, *, allow_escalate=False):
    """Map the travelled prefix onto new edge times, never onto another road."""
    if s["unit"]:
        old, new = (
            cached(
                s["scenario"],
                s["graph"],
                m,
                tuple(sorted(set(s["withdrawn"] + s["blocked"]))),
            )
            for m in (s["mode"], mode)
        )
        previous = next(
            a["edges"]
            for a in old["actions"]
            if a["unit"] == s["unit"]
            and (not s["approval"] or a["site"] == s["approval"])
        )
        all_old = [a["edges"] for a in old["actions"] if a["unit"] == s["unit"]]
        all_routes = [a["edges"] for a in new["actions"] if a["unit"] == s["unit"]]
        target_routes = (
            [
                a["edges"]
                for a in new["actions"]
                if a["unit"] == s["unit"] and a["site"] == s["approval"]
            ]
            if s["approval"]
            else all_routes
        )

        def matches_prefix(routes):
            if not routes:
                return False
            rem = s["progress"]
            for i, e in enumerate(previous):
                if rem <= 0:
                    break
                if any(
                    len(r) <= i
                    or r[i]["id"] != e["id"]
                    or r[i]["points"] != e["points"]
                    for r in routes
                ):
                    return False
                rem -= e["seconds"]
            return True

        if not matches_prefix(target_routes):
            if allow_escalate:
                s.update(
                    phase="escalated",
                    selected=0 if s["approval"] else None,
                    message="Diversion expired on active route • manual coordination required",
                )
                return False
            raise ValueError(
                "Changed route cannot preserve position. Escalate for review"
            )
        spent = s["progress"]
        mapped = 0.0
        for i, e in enumerate(previous):
            if spent <= 0:
                break
            mapped += min(spent / e["seconds"], 1) * target_routes[0][i]["seconds"]
            spent -= e["seconds"]
        keep_branch = bool(s["approval"]) and (
            not matches_prefix(all_old) or not matches_prefix(all_routes)
        )
        s.update(
            phase="hold",
            progress=mapped,
            approval=s["approval"] if keep_branch else None,
            selected=0 if keep_branch else None,
        )
    s.update(
        mode=mode,
        changedAt=s["elapsed"],
        message="Network recomputed" + (" • stopped for approval" if s["unit"] else ""),
    )
    return True


def transition(state, cmd):
    s = deepcopy(state)
    k = cmd.kind
    f = _read(s["scenario"])
    view = project(s)
    d = view["decision"]
    graph = view["scene"]
    actions = graph["actions"]
    phase = s["phase"]
    expiry = (
        s["changedAt"] + f["expires"]
        if f.get("expires") and s["mode"] != "base"
        else None
    )
    if k == "reset":
        s = create(s["id"], s["scenario"], s["scope"])
    elif k == "language":
        s.update(language=cmd.language, message="Caller language changed")
    elif phase in ("complete", "escalated"):
        raise ValueError("Incident closed. Reset to replay")
    elif k == "recover":
        s.update(stale=False, message="Position resynchronised")
    elif k == "stale":
        s.update(stale=True, message="Stale telemetry • movement frozen")
        if phase == "moving":
            s["phase"] = "hold"
    elif k == "escalate":
        s.update(
            phase="escalated", message=cmd.reason or "Manual coordination requested"
        )
    elif s["stale"]:
        raise ValueError("Refresh telemetry before proceeding")
    elif phase == "discovered" and k not in ("approve", "override", "withdraw", "tick"):
        raise ValueError("Review recovery or escalate")
    elif k == "tick":
        if phase == "committed":
            a = actions[0]
            truth = f["truth"]
            delta = min(
                cmd.seconds,
                a["seconds"],
                max(0, expiry - s["elapsed"]) if expiry is not None else cmd.seconds,
            )
            s["elapsed"] += delta
            s["progress"] += delta
            if delta >= a["seconds"]:
                result = a["outcomes"].get(truth)
                if not result:
                    s.update(
                        phase="escalated", message="Site outside search • manual review"
                    )
                elif a["site"] != truth:
                    s.update(
                        phase="discovered",
                        selected=None,
                        approval=None,
                        progress=0,
                        discovery={
                            "site": a["site"],
                            "unit": a["unit"],
                            "target": truth,
                            "point": result["discovery"],
                            "at": s["elapsed"],
                        },
                        p=[1.0],
                        message="Wrong approach • review recovery",
                    )
                else:
                    s.update(
                        phase="complete",
                        message="Simulation complete",
                        result={
                            "site": truth,
                            "via": result["via"],
                            "arrival": s["elapsed"],
                            "first": s.get("discovery", {}).get("site", a["site"]),
                            "unit": a["unit"],
                            "shared": s["moved"],
                        },
                    )
        elif phase in ("review", "moving", "hold", "discovered"):
            elapse(s, cmd.seconds, d)
    elif k == "change" and not s.get("discovery"):
        if cmd.value not in ["base", *f["changes"]]:
            raise ValueError("Unknown update")
        if cmd.value != "base" and f.get("expires") and s["progress"]:
            raise ValueError("Temporary diversion requires review before departure")
        reprice(s, cmd.value)
        if [c["id"] for c in project(dict(s, p=None))["scene"]["candidates"]] != [
            c["id"] for c in graph["candidates"]
        ]:
            s.update(p=None, asked=[], message="Candidate set changed • prior rebuilt")
    elif phase == "committed":
        raise ValueError("Approach already authorised")
    elif k == "withdraw":
        if cmd.value not in [u["id"] for u in graph["units"] if u["available"]]:
            raise ValueError("Unit unavailable")
        s["withdrawn"].append(cmd.value)
        if cmd.value == s["unit"]:
            s.update(
                unit=None,
                phase="discovered" if s.get("discovery") else "review",
                progress=0,
                moved=0,
                approval=None,
            )
        s.update(message="Fleet updated • re-evaluate")
    elif k == "depth":
        s["depth"] = 3 - s["depth"]
    elif k == "review":
        s.update(
            disputed=False,
            ended=False,
            reviewed=True,
            message="Reviewed • " + cmd.reason,
        )
    elif k in ("approve", "override", "share"):
        if d["best"] is None or d["escalate"]:
            raise ValueError("Review required")
        idx = cmd.action if k == "override" else d["best"]
        if idx is None or idx >= len(actions) or d["losses"][idx] is None:
            raise ValueError("Infeasible action")
        a = actions[idx]
        if k == "share":
            if not d["window"]["allowed"]:
                raise ValueError("No safe prefix")
            s.update(
                phase="moving",
                unit=a["unit"],
                limit=d["window"]["usable"],
                message="Common approach approved",
            )
        else:
            s.update(
                unit=a["unit"],
                approval=a["site"],
                phase="committed",
                selected=0,
                message=cmd.reason
                or (
                    f"Recovery approved • {a['unit']}"
                    if s.get("discovery")
                    else "Approach approved"
                ),
            )
    elif k in ("script", "answer", "report"):
        scripted = k == "script"
        branch = f[cmd.branch]
        index = s["scriptIndex"]
        if scripted and index >= len(branch):
            raise ValueError("Script finished")
        answer = branch[index] if scripted else cmd.answer
        if not answer:
            raise ValueError("Answer required")
        source = cmd.source
        if scripted:
            s["scriptIndex"] += 1
            source = f.get("caller", "witness-1")
            if index and not f.get("duplicate"):
                source = f"witness-{index + 1}"
        repeat = (
            scripted and (f.get("duplicate") or f.get("contradiction")) and index > 0
        ) or k == "report"
        q = None
        if k == "report" and cmd.question:
            q = next((q for q in d["questions"] if q["id"] == cmd.question), None)
            if q is None:
                q = next(
                    (
                        o["evidence"]
                        for o in reversed(s["observations"])
                        if o["question"] == cmd.question
                    ),
                    None,
                )
        else:
            q = next(
                (q for q in d["questions"] if q["id"] == (cmd.question or d["ask"])),
                None,
            )
            if repeat and s["observations"]:
                q = s["observations"][-1]["evidence"]
        if scripted and index and not q and d["questions"]:
            q = d["questions"][0]
        if (
            not q
            or s["ended"]
            or (not scripted and not repeat and cmd.question != d["ask"])
        ):
            raise ValueError("No active question")
        ignored = any(
            o["source"] == source and o["question"] == q["id"]
            for o in s["observations"]
        )
        if not ignored:
            if answer == "conflict" or any(
                o["question"] == q["id"] and {answer, o["answer"]} == {"yes", "no"}
                for o in s["observations"]
            ):
                s["disputed"] = True
            if answer in ("left", "unavailable"):
                s["ended"] = True
            if answer == "blind":
                s["viewBlind"] = True
            if q["id"] not in s["asked"]:
                s["asked"].append(q["id"])
            source_rel = f.get("source_reliability", {}).get(source, f["reliability"])
            ev_q = q
            if source_rel != f["reliability"]:
                ev_q = next(
                    (
                        item
                        for item in generate(graph, source_rel, f["duration"])
                        if item["id"] == q["id"]
                    ),
                    q,
                )
            s["p"] = posterior(d["p"], ev_q["likelihood"][answer])
            elapse(
                s,
                f.get("timeout", q["duration"])
                if answer == "unavailable"
                else q["duration"],
                d,
            )
        s["observations"].append(
            {
                "source": source,
                "question": q["id"],
                "answer": answer,
                "at": s["elapsed"],
                "ignored": ignored,
                "language": s["language"],
                "evidence": q,
                "reliability": f.get("source_reliability", {}).get(
                    source, f["reliability"]
                ),
                "before": d["p"],
                "after": s["p"] or d["p"],
            }
        )
        s["message"] = (
            "Forwarded statement ignored"
            if ignored
            else "Conflicting reports • review"
            if s["disputed"]
            else "Caller response • " + answer
        )
    else:
        raise ValueError("Unsupported event")
    if (
        expiry is not None
        and s["elapsed"] >= expiry
        and s["mode"] != "base"
        and s["phase"] not in ("complete", "escalated")
        and reprice(s, "base", allow_escalate=True)
    ):
        s["message"] = (
            "Diversion expired • stopped for approval"
            if s["unit"]
            else "Temporary road update expired"
        )
    if s["phase"] == "moving" and (s["ended"] or s["disputed"]):
        s["phase"] = "hold"
    s["revision"] = state["revision"] + 1
    return s
