"""Paired simulator. The only consumers of truth are the answer channel and scorer."""

from copy import deepcopy

from backend.app.decision import plan, posterior
from backend.app.geospatial import Projection
from backend.app.routing import scene
from experiments.corridors import CFG, offset, stream


def perturb(fixture, seed, index):
    f = deepcopy(fixture)
    graph, sid = f["graph"], f["id"]
    trial = f"{seed}-{sid}-{index:03d}"

    def rng(name):
        return stream(trial, name)

    truth_edge = rng("truth").choice([e for e in graph["edges"] if e.get("site")])
    crs = Projection(f["gps"])
    line = crs.line(truth_edge["points"])
    center = crs.point(line.interpolate(0.5, normalized=True).coords[0])
    sigma = rng("uncertainty").choice(CFG["gps_sigma_m"])
    gps = rng("gps")
    f["gps"] = offset(center, gps.gauss(0, sigma), gps.gauss(0, sigma))
    f.update(sigma=sigma, radius=sigma * rng("radius").choice(CFG["radius_sigma"]))
    traffic, tags, signs = rng("traffic"), rng("tags"), rng("signs")
    for edge in graph["edges"]:
        edge["speed"] = min(60, edge["speed"] * traffic.uniform(*CFG["traffic_factor"]))
        if edge.get("site") and tags.random() < CFG["missing_tag"]:
            edge["level"] = None
    for sign in graph.get("landmarks", []):
        if signs.random() < CFG["obscured_sign"]:
            sign["visible"] = False
    units = rng("fleet")
    unavailable = [
        u["id"] for u in graph["units"] if units.random() < CFG["unit_offline"]
    ]
    state = scene(f, unavailable=unavailable)
    stale = rng("telemetry").random() < CFG["stale"]
    disconnected = rng("network").random() < CFG["network_down"]
    state.update(
        stale=stale, hold=f.get("hold", False), offsite=f.get("offsite", False)
    )
    meta = {
        "trial": trial,
        "scenario": sid,
        "truth": truth_edge["site"],
        "sigma": sigma,
        "radius": f["radius"],
        "missing_tag": any(
            e.get("site") and e.get("level") is None for e in graph["edges"]
        ),
        "visible_sign": any(m.get("visible") for m in graph.get("landmarks", [])),
        "hour": rng("time").randrange(24),
        "stale": stale,
        "outage": disconnected,
        "offline_units": len(unavailable),
        "reliability": rng("reliability").uniform(*CFG["reliability"]),
        "duration": rng("duration").randint(*CFG["question_s"]),
        "dropped": rng("call").random() < CFG["dropout"],
    }
    return state, meta


def choose(policy, state, decision):
    """All tie breaks use stable keys or the planner's stable input order."""
    actions = state["actions"]
    candidates = state["candidates"]
    if policy in {"nearest", "network", "posterior", "fastest"}:
        nearest = min(candidates, key=lambda c: (c["distance"], c["id"]))["id"]
        site = (
            candidates[decision["p"].index(max(decision["p"]))]["id"]
            if policy == "posterior"
            else nearest
        )
        possible = [a for a in actions if a["site"] == site or policy == "fastest"]
        if policy == "nearest":
            closest = min(
                (u for u in state["units"] if u["available"]),
                key=lambda u: (u["distance"], u["id"]),
                default=None,
            )
            if not closest:
                return None
            possible = [a for a in possible if a["unit"] == closest["id"]]
        return min(
            possible, key=lambda a: (a["seconds"], a["unit"], a["site"]), default=None
        )
    return actions[decision["best"]] if decision["best"] is not None else None


def shared_eligible(state, decision, q):
    win = decision["window"]
    if not win["allowed"] or q["duration"] > win["usable"]:
        return False
    # On a common prefix the elapsed time to the new state is identical for all paths
    # of this unit. Requiring it to win even without that credit is conservative.
    for likelihood in q["likelihood"].values():
        p = posterior(decision["p"], likelihood)
        next_plan = plan(state, p, budget=0)
        if next_plan["window"]["unit"] != win["unit"]:
            return False
    return True


def respond(meta, sites, q):
    if meta["dropped"] or meta["truth"] not in sites:
        return "unavailable"
    index = sites.index(meta["truth"])
    outcomes = q["likelihood"]
    weights = [values[index] for values in outcomes.values()]
    return stream(meta["trial"], "answer", q["id"]).choices(
        list(outcomes), weights=weights, k=1
    )[0]


def simulate(policy, state, meta, initial, oracle):
    trial = dict(meta, policy=policy, simulation=True)
    candidates = state["candidates"]
    sites = [c["id"] for c in candidates]
    trial.update(
        n=len(sites),
        ambiguous=len(sites) > 1,
        missed=meta["truth"] not in sites,
        asking_s=0,
        questions=0,
        confirmed=False,
        confirmed_correct=None,
        confirm_s=None,
        shared_eligible=False,
        shared=False,
        overlap_s=0,
        reviewed=False,
        approved=False,
        unit=None,
        site=None,
        escalation=True,
        wrong=None,
        correct=None,
        arrival_s=None,
        extra_m=None,
        expected_regret_s=None,
        regret_s=None,
        excluded=None,
        caller_log="",
        unresolved=True,
    )
    for flag, label in [
        (not sites, "empty shortlist"),
        (meta["outage"], "network loss"),
        (meta["stale"], "stale telemetry"),
        (initial["escalate"], "manual coordination"),
    ]:
        if flag:
            trial["excluded"] = label
            return trial

    d = initial
    working = state
    asked = []
    approval = CFG["approval_delay_s"]
    if policy in {"onequestion", "stationary", "information"}:
        while len(asked) < CFG["budget"]:
            if policy == "information":
                q = max(d["questions"], key=lambda x: x["gain"], default=None)
                if not q or q["gain"] < 1e-9:
                    break
            else:
                q = next((q for q in d["questions"] if q["id"] == d["ask"]), None)
                if not q:
                    break
            if not asked:
                trial["shared_eligible"] = shared_eligible(state, d, q)
                if policy == "onequestion" and trial["shared_eligible"]:
                    trial.update(shared=True, overlap_s=q["duration"])
                    locked = [
                        a for a in state["actions"] if a["unit"] == d["window"]["unit"]
                    ]
                    working = dict(state, actions=locked)
            answer = respond(meta, sites, q)
            asked.append(q["id"])
            trial["caller_log"] += f"{q['id']}={answer}|"
            trial["asking_s"] += q["duration"]
            trial["questions"] = len(asked)
            belief = posterior(d["p"], q["likelihood"][answer])
            if answer == "blind":
                working = dict(
                    working,
                    landmarks=[
                        dict(m, visible=False) for m in working.get("landmarks", [])
                    ],
                )
            d = plan(working, belief, asked, meta["reliability"], meta["duration"])
            if answer in {"yes", "no"} and max(belief) >= CFG["confirmation_p"]:
                trial.update(
                    confirmed=True,
                    confirmed_correct=sites[belief.index(max(belief))] == meta["truth"],
                    confirm_s=trial["asking_s"] + approval * trial["shared"],
                )
                break
            if answer in {"left", "unavailable", "conflict"}:
                if answer == "conflict":
                    trial["excluded"] = "conflict"
                    return trial
                break

    action = choose(policy, working, d)
    if action is None:
        trial["excluded"] = "unreachable commitment"
        return trial
    target = action["site"]
    review = len(sites) < 2 or d["p"][sites.index(target)] < CFG["confirmation_p"]
    trial.update(
        approved=True,
        unit=action["unit"],
        site=target,
        reviewed=review,
        wrong=target != meta["truth"],
        correct=target == meta["truth"],
    )
    if trial["missed"]:
        trial["excluded"] = "truth outside shortlist"
        return trial
    actual = action["outcomes"][meta["truth"]]
    if actual["seconds"] is None:
        trial["excluded"] = "no recovery"
        return trial
    delay = (
        trial["asking_s"]
        - trial["overlap_s"]
        + approval * trial["shared"]
        + CFG["base_review_s"] * review
    )
    arrival = approval + delay + actual["seconds"]
    fastest, distance = oracle[meta["truth"]]
    regret = arrival - approval - fastest
    if regret < -1e-6 or arrival <= 0:
        raise ArithmeticError("Inconsistent oracle or elapsed time")
    expected_regret = delay
    for p, site in zip(d["p"], sites, strict=True):
        possible = action["outcomes"][site]["seconds"]
        if possible is None or site not in oracle:
            expected_regret = None
            break
        expected_regret += p * (possible - oracle[site][0])
    if expected_regret is not None and expected_regret < -1e-6:
        raise ArithmeticError("Negative expected regret")
    trial.update(
        arrival_s=arrival,
        regret_s=max(0, regret),
        expected_regret_s=expected_regret,
        extra_m=actual["meters"] - distance,
        escalation=False,
        unresolved=False,
    )
    return trial


def evaluate(state, meta):
    initial = plan(state, reliability=meta["reliability"], duration=meta["duration"])
    oracle = {}
    for c in state["candidates"]:
        matches = [
            (a["seconds"], a["meters"])
            for a in state["actions"]
            if a["site"] == c["id"]
        ]
        if matches:
            oracle[c["id"]] = min(matches)
    return [
        simulate(policy, state, meta, initial, oracle)
        for policy in CFG["primary"] + CFG["ablations"]
    ]
