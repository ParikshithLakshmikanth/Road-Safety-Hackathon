"""Finite-horizon Bayes risk on a directed approach × possible scene matrix."""

import math

import numpy as np

ANSWERS = ("yes", "no", "unsure", "unavailable", "left", "blind", "conflict")


def normal(values):
    x = np.asarray(values, dtype=float)
    if x.ndim != 1 or not np.isfinite(x).all() or (x < 0).any():
        raise ValueError("Invalid weights")
    if not len(x):
        return []
    if x.sum() <= 0:
        raise ValueError("Empty support")
    return (x / x.sum()).tolist()


def posterior(p, likelihood):
    if len(p) != len(likelihood) or any(not 0 <= x <= 1 for x in likelihood):
        raise ValueError("Invalid likelihood")
    p = normal(p)
    weights = np.multiply(p, likelihood)
    return normal(weights) if weights.sum() > 0 else p


def entropy(p):
    return -sum(x * math.log2(x) for x in p if x > 0)


def common(routes):
    result = []
    for group in zip(*routes):
        if len({e["id"] for e in group}) != 1:
            break
        result.append(group[0])
    return result


def window(scene, best, belief=None):
    unit = scene["actions"][best]["unit"] if best is not None else None
    candidates = scene["candidates"]
    if belief is not None and len(belief) == len(candidates):
        active_sites = {
            c["id"] for c, prob in zip(candidates, belief, strict=True) if prob > 0
        }
    else:
        active_sites = {c["id"] for c in candidates}
    paths = [
        a["edges"]
        for a in scene["actions"]
        if a["unit"] == unit and a["site"] in active_sites
    ]
    edges = (
        common(paths)
        if len(paths) > 1 and len(paths) == len(active_sites)
        else []
    )
    seconds = sum(e["seconds"] for e in edges)
    usable = max(0, seconds / 1.2 - 5)
    allowed = bool(usable and scene.get("hold") and not scene.get("stale"))
    return {
        "unit": unit,
        "edges": edges,
        "seconds": seconds,
        "usable": usable,
        "allowed": allowed,
        "checkpoint": any(len(edges) == len(path) for path in paths) and bool(edges),
        "reason": "Telemetry stale"
        if scene.get("stale")
        else "Routes split immediately or lack coverage"
        if not seconds
        else "No approved hold"
        if not scene.get("hold")
        else "Insufficient margin"
        if not usable
        else "Approved holding zone available",
    }


def generate(scene, reliability, duration):
    c = scene["candidates"]
    qs = []

    def add(kind, mask, title, quality=1, extra=0):
        if not any(mask) or all(mask) or quality <= 0:
            return
        r = 0.5 + (reliability - 0.5) * quality
        signal = 0.9 * quality
        y = [signal * (r if m else 1 - r) for m in mask]
        like = {"yes": y, "no": [signal - v for v in y]}
        for k, f in zip(ANSWERS[2:], (0.45, 0.2, 0.08, 0.22, 0.05)):
            like[k] = [(1 - signal) * f] * len(c)
        qs.append(
            {
                "id": kind + ":" + str(title),
                "kind": kind,
                "label": str(title),
                "partition": [x["id"] for x, m in zip(c, mask) if m],
                "reliability": r,
                "quality": quality,
                "duration": duration + extra,
                "likelihood": like,
            }
        )

    levels = [x.get("level") for x in c]
    if None not in levels:
        for level in sorted(set(levels), reverse=True):
            if level != 0:
                add(
                    "deck" if level > 0 else "tunnel",
                    [x == level for x in levels],
                    level,
                )
    add("service", ["service" in x["name"].lower() for x in c], "service")
    directions = [x.get("direction") for x in c]
    if all(directions) and "unknown" not in directions:
        unique_dirs = sorted(set(directions))
        for d in unique_dirs[:1] if len(unique_dirs) == 2 else unique_dirs:
            add("direction", [x == d for x in directions], d, 0.88, 1)
    ranks = []
    for m in scene.get("landmarks", []):
        if not m.get("visible") or m.get("stale"):
            continue
        name = m["name"]
        matches = {l["site"] for l in scene["landmarks"] if l["name"] == name}
        if len(matches) != 1:
            continue
        score = math.prod(
            float(m.get(k, 1))
            for k in (
                "quality",
                "recognition",
                "visibility",
                "distinctiveness",
                "freshness",
            )
        ) / (1 + m.get("distance", 0) / 500)
        ranks.append((min(1, score), name, m["site"]))
    for score, name, site in sorted(set(ranks), reverse=True):
        add("landmark", [x["id"] == site for x in c], name, score)
    if not qs:
        for x in c[:1] if len(c) == 2 else c:
            add("road", [s == x for s in c], x["name"], 0.76, 2)
    return qs


def plan(
    scene,
    belief=None,
    asked=(),
    reliability=0.94,
    duration=8,
    depth=1,
    budget=2,
    threshold=0,
):
    if not 0 <= reliability <= 1 or not 0 <= duration <= 300 or depth not in (1, 2):
        raise ValueError("Invalid question model")
    c = scene["candidates"]
    p = normal([x["prior"] for x in c] if belief is None else belief)
    if len(c) != len(p):
        raise ValueError("Wrong support")
    matrix = np.array(
        [[a["outcomes"][x["id"]]["seconds"] for x in c] for a in scene["actions"]],
        dtype=float,
    ).reshape((len(scene["actions"]), len(c)))

    def costs(b):
        return np.where(np.isfinite(matrix), matrix, 0) @ b + np.where(
            (~np.isfinite(matrix)) @ (np.array(b) > 0), np.inf, 0
        )

    loss = costs(p)
    best = int(np.argmin(loss)) if p and np.isfinite(loss).any() else None
    risk = float(loss[best]) if best is not None else None
    escalate = best is None or any(
        scene.get(k) for k in ("stale", "offsite", "missed", "conflict")
    )
    pool = [q for q in generate(scene, reliability, duration) if q["id"] not in asked]
    win = window(scene, best, p)
    credit = (
        min(win["usable"], max(0, scene.get("approved_remaining", 0)))
        if win["allowed"] and not escalate
        else 0
    )

    def evaluate(b, pool, depth, current, remaining):
        ranked = []
        for q in pool:
            future = 0.0
            entropy_after = 0.0
            timeout = scene.get("timeout", q["duration"])
            unavailable = q["likelihood"]["unavailable"][0]
            expected_duration = q["duration"] + unavailable * (timeout - q["duration"])
            uncovered = (1 - unavailable) * max(
                0, q["duration"] - remaining
            ) + unavailable * max(0, timeout - remaining)
            for answer, lik in q["likelihood"].items():
                raw = np.multiply(b, lik)
                prob = float(raw.sum())
                if prob <= 0:
                    continue
                updated = raw / prob
                branch = float(costs(updated).min())
                if depth > 1 and answer not in ("left", "unavailable", "conflict"):
                    more = evaluate(
                        updated,
                        [
                            other
                            for other in pool
                            if other["id"] != q["id"]
                            and not (answer == "blind" and other["kind"] == "landmark")
                        ],
                        depth - 1,
                        branch,
                        max(0, remaining - q["duration"]),
                    )
                    if more:
                        branch -= max(0, more[0]["value"])
                future += prob * branch
                entropy_after += prob * entropy(updated)
            reduction = current - future
            ranked.append(
                dict(
                    **q,
                    expected_duration=expected_duration,
                    timeout=timeout,
                    gain=max(0, entropy(b) - entropy_after),
                    uncovered=uncovered,
                    reduction=reduction,
                    value=reduction - uncovered,
                )
            )
        return sorted(ranked, key=lambda q: (-round(q["value"], 9), q["id"]))

    questions = (
        evaluate(p, pool, min(depth, budget - len(asked)), risk, credit)
        if risk is not None
        else []
    )
    reason = (
        "Manual coordination required"
        if escalate
        else "Question budget reached"
        if len(asked) >= budget
        else "No distinguishing evidence"
        if not questions
        else "Question time outweighs benefit"
        if questions[0]["value"] <= threshold + 1e-9
        else "Positive expected time saving"
    )
    ask = questions[0]["id"] if reason == "Positive expected time saving" else None
    if escalate:
        win["allowed"] = False
    return {
        "p": p,
        "best": best,
        "loss": risk,
        "losses": [float(x) if np.isfinite(x) else None for x in loss],
        "questions": questions,
        "ask": ask,
        "reason": reason,
        "escalate": escalate,
        "window": win,
        "entropy": entropy(p),
    }
