"""Compile and verify the private scenario bank. Never serve raw fixtures to clients."""

import hashlib
import json
from copy import deepcopy
from functools import lru_cache
from pathlib import Path

from backend.app.geospatial import Projection

DATA = Path(__file__).resolve().parents[3] / "data"
BANK = DATA / "scenarios"


def checksum(obj):
    return hashlib.sha256(
        json.dumps(obj, sort_keys=True, separators=(",", ":")).encode()
    ).hexdigest()


@lru_cache(maxsize=50)
def _read(sid):
    if sid not in {f"S{i:02}" for i in range(1, 51)}:
        raise KeyError(sid)
    case = json.loads((BANK / (sid + ".json")).read_text(encoding="utf-8"))
    if case["id"] != sid or case["checksum"] != checksum(case["graph"]):
        raise ValueError("Scenario identity or graph checksum mismatch")
    return case


def load(sid):
    return deepcopy(_read(sid))


def build(
    n,
    title,
    names,
    ambiguity,
    *,
    levels=None,
    directions=None,
    weights=None,
    separations=(-14, 14),
    branch=400,
    lead=540,
    zoom=1,
    detour=510,
    **attributes,
):
    sid = f"S{n:02}"
    gps = [20.299 + ((n - 1) // 8) * 0.014, 85.821 + ((n - 1) % 8) * 0.012]
    proj = Projection(gps)
    x0, y0 = proj.xy(gps)

    def point(x, y):
        return proj.point((x0 + x * zoom, y0 + y * zoom))

    nodes = {}
    edges = []
    turns = []
    landmarks = []
    units = []
    graph = {
        "nodes": nodes,
        "edges": edges,
        "turns": turns,
        "units": units,
        "landmarks": landmarks,
    }

    def node(name, x, y):
        nodes[name] = point(x, y)

    def arc(uid, u, v, *via, speed=12, name="Connector", **fields):
        edges.append(
            dict(
                id=uid,
                u=u,
                v=v,
                name=name,
                points=[nodes[u], *[point(*p) for p in via], nodes[v]],
                speed=speed,
                **fields,
            )
        )

    def unit(uid, origin, vehicle="van"):
        units.append({"id": uid, "node": origin, "vehicle": vehicle})

    node("split", -branch, 0)
    node("depot", -branch - lead, -100)
    node("reserve", -branch - lead * 0.8, -410)
    arc(
        "trunk",
        "depot",
        "split",
        (-branch - lead * 0.6, -90),
        (-branch - lead * 0.3, -5),
        name="Ring Road",
    )
    arc(
        "inbound",
        "reserve",
        "depot",
        (-branch - lead, -320),
        speed=9,
        name="Station Road",
    )
    unit("MED-01", "depot")
    unit("MED-02", "reserve", "4x4")
    for i, name in enumerate(names):
        site = chr(65 + i)
        y = separations[i]
        sign = 1 if y > 0 else -1
        node("in" + site, -120, y)
        node("out" + site, 140, y)
        arc(
            "enter" + site,
            "split",
            "in" + site,
            (-branch * 0.74, sign * 74),
            (-180, y * 1.3),
            name=name,
        )
        arc(
            "road" + site,
            "in" + site,
            "out" + site,
            speed=12,
            name=name,
            site=site,
            level=levels[i] if levels else 0,
            direction=directions[i] if directions else "east",
            weight=weights[i] if weights else 1,
        )
        arc(
            "return" + site,
            "out" + site,
            "split",
            (detour, y * 1.2),
            (detour + 55, sign * 110),
            (detour, sign * 210),
            (-branch + 50, sign * 210),
            speed=11,
            name="Legal turnaround",
            turnaround=True,
        )
    landmarks.extend(
        [
            {
                "name": "Bus shelter",
                "point": point(5, -38),
                "site": "A",
                "visible": True,
                "quality": 0.71,
            },
            {
                "name": "Water tower",
                "point": point(38, 36),
                "site": "B",
                "visible": False,
                "quality": 0.5,
            },
        ]
    )
    base = {
        "id": sid,
        "version": 1,
        "seed": 417 + n,
        "title": title,
        "environment": "Urban",
        "region": "Odisha",
        "difficulty": "Moderate",
        "ambiguity": ambiguity,
        "language": "en",
        "source": "Synthetic",
        "gps": gps,
        "crs": "EPSG:4326",
        "radius": 65,
        "sigma": 35,
        "graph": graph,
        "truth": "B",
        "script": ["yes"],
        "alt": ["no"],
        "hold": True,
        "reliability": 0.94,
        "duration": 7,
        "changes": [],
        "updates": {},
        "notes": [],
        "caller": "witness-1",
        "assertions": ["Distinct approaches", "Only legal directed recovery"],
        "failures": ["No available vehicle", "Caller unavailable"],
    }
    base.update(attributes)

    def edge(uid):
        return next(e for e in edges if e["id"] == uid)

    def omit(*uids):
        edges[:] = [e for e in edges if e["id"] not in uids]

    def cue(name, site, x, y, quality=0.96, **props):
        return dict(
            name=name,
            site=site,
            point=point(x, y),
            visible=True,
            quality=quality,
            **props,
        )

    def change(mode, note, **changes):
        base["updates"][mode] = {"note": note, "edges": changes}
        base["changes"].append(mode)

    def replace(uid, *args, **kwargs):
        omit(uid)
        arc(uid, *args, **kwargs)

    def reserve_delay():
        edge("inbound")["speed"] = 2

    def far_opening():
        reserve_delay()
        replace(
            "enterB",
            "split",
            "inB",
            (detour, -100),
            (detour + 70, 0),
            (detour, 54),
            name="Median opening",
            turnaround=True,
            speed=19,
        )
        replace(
            "returnB",
            "outB",
            "split",
            (-branch + 30, 100),
            name="West crossover",
            turnaround=True,
        )
        arc(
            "cross",
            "outA",
            "inB",
            (detour, -14),
            (detour + 16, 0),
            (detour, 14),
            name="East crossover",
            turnaround=True,
        )
        omit("returnA")

    def service_gate():
        reserve_delay()
        arc(
            "bypass",
            "split",
            "inB",
            (-170, 295),
            (170, 275),
            (150, 75),
            name="Outer bypass",
        )

    # Tags describe directed geometry, never create topological connections.
    if directions:
        for i, d in enumerate(directions):
            site = chr(65 + i)
            if d == "west":
                node("in" + site, 120, separations[i])
                node("out" + site, -140, separations[i])
                edge("enter" + site)["points"][-1] = nodes["in" + site]
                edge("road" + site)["points"] = [
                    nodes["in" + site],
                    nodes["out" + site],
                ]
                edge("return" + site)["points"][0] = nodes["out" + site]
    for e in edges:
        if e.get("level") == 1:
            e["bridge"] = True
        if e.get("level") == -1:
            e["tunnel"] = True
    if n == 2:
        far_opening()
    if n == 3:
        edge("roadB")["class"] = "service"
        landmarks[:] = [
            cue("Local shops", "B", 0, 14, 1),
            cue("Weighbridge", "A", -30, -50, 0.63),
        ]
    if n == 4:
        landmarks[:] = [
            cue("Railway crossing", "B", 16, 30),
            cue("Temple", "A", 32, -35, 0.6),
        ]
    if n == 5:
        landmarks[:] = [cue("South gate", "B", 5, 40)]
    if n == 6:
        node("near", 40, -55)
        units[0]["node"] = "near"
        units[1]["node"] = "depot"
        arc(
            "detour",
            "near",
            "split",
            (110, -150),
            (-405, -210),
            (-510, -96),
            speed=9,
            name="Barrier bypass",
        )
        arc("barrier", "near", "inA", closed=True, name="Sealed barrier")
    if n == 7:
        replace("enterC", "split", "inC", (-220, 0), name=names[2])
        edge("returnC")["speed"] = 8
    if n == 8:
        node("north", 0, 140)
        node("south", 0, -140)
        replace("enterB", "split", "south", (-200, -210), name="Bank access")
        replace(
            "roadB",
            "south",
            "north",
            name=names[1],
            site="B",
            direction="north",
            level=None,
        )
        replace(
            "returnB",
            "north",
            "split",
            (-350, 240),
            name="Upper turnaround",
            turnaround=True,
        )
    if n == 9:
        edge("roadB")["quality"] = 0.68
        landmarks[:] = [
            cue("Tunnel lighting", "B", 9, 45),
            cue("Portal sign", "A", -45, -5, 0.63),
        ]
    if n in (10, 17):
        replace("enterB", "split", "inB", (-310, 154), (-195, 104), name="Entry slip")
        edge("roadB")["class"] = "motorway_link"
        landmarks[:] = [cue("Toll booth" if n == 17 else "Ramp sign", "B", -20, 45)]
    if n == 11:
        replace(
            "enterB",
            "split",
            "inB",
            (-278, 30),
            (-160, 45),
            (-95, 90),
            (-100, 182),
            (-180, 215),
            (-230, 189),
            (-254, 116),
            (-200, 62),
            name="Loop ramp",
        )
        arc("forbidden", "split", "inB", name="No right turn")
        turns.append(["trunk", "forbidden"])
    if n == 12:
        base["hold"] = False
        omit("enterA", "enterB")
        ring = [
            ("split", -branch, 0),
            ("r1", -320, 75),
            ("r2", -245, 0),
            ("r3", -320, -75),
        ]
        for key, x, y in ring:
            node(key, x, y)
        for i, (key, *_) in enumerate(ring):
            arc(
                "circle" + str(i),
                key,
                ring[(i + 1) % 4][0],
                name="Clockwise roundabout",
                speed=7,
            )
        arc("enterA", "r3", "inA", name="Third exit")
        arc("enterB", "r1", "inB", name="First exit")
    if n == 13:
        service_gate()
        edge("enterB")["name"] = "Railway gate"
        change(
            "gate",
            "Railway gate closed. Outer bypass required.",
            enterB={"closed": True},
        )
    if n == 14:
        replace("enterB", "split", "inB", (210, 142), (190, 35), name="Far entrance")
        arc("adjacent", "split", "inB", name="No entry", closed=True)
    if n == 15:
        arc("internal", "inA", "inB", name="Campus barrier", closed=True)
        edge("roadA")["last_m"] = 64
        edge("roadB")["last_m"] = 85
        landmarks[:] = [
            cue("Emergency sign", "B", 20, 40),
            cue("Pharmacy", "A", 8, -45, 0.8),
        ]
    if n == 16:
        reserve_delay()
        edge("roadA")["speed"] = 23
        edge("enterB")["speed"] = 8
        landmarks[:] = [cue("Toll plaza", "B", 45, 65)]
    if n in (18, 19):
        base["hold"] = False
        far_opening()
        arc("median", "outA", "inB", (220, 0), name="Near crossover", turnaround=True)
        if n == 18:
            change(
                "blocked",
                "Near median opening closed. Use next legal opening.",
                median={"closed": True},
            )
        else:
            arc(
                "divert",
                "split",
                "inB",
                (-145, -85),
                (145, -60),
                (210, 5),
                closed=True,
                name="Temporary contraflow",
            )
            change(
                "diversion",
                "Temporary contraflow active.",
                enterB={"closed": True},
                divert={"closed": False},
            )
    if n == 20:
        landmarks[:] = [cue("KM 42", site, 0, 0) for site in "AB"]
    if n == 21:
        omit("enterA", "enterB", "roadA", "roadB", "returnA", "returnB")
        node("before", -56, 0)
        node("after", 65, 0)
        arc(
            "roadA",
            "split",
            "before",
            site="A",
            name=names[0],
            level=0,
            direction="east",
        )
        arc("middle", "before", "after", name="Through road")
        node("beyond", 230, 0)
        arc(
            "roadB",
            "after",
            "beyond",
            site="B",
            name=names[1],
            level=0,
            direction="east",
        )
        arc(
            "loop",
            "beyond",
            "split",
            (195, 175),
            (-240, 185),
            turnaround=True,
            name="Legal return",
        )
        landmarks[:] = [cue("First shelter", "A", -56, 20)]
    if n == 22:
        reserve_delay()
        edge("returnA")["speed"] = 4
        edge("returnB")["speed"] = 22
        edge("inbound")["speed"] = 1
    if n == 23:
        base["phone"] = point(650, 70)
    if n == 24:
        arc(
            "fast",
            "reserve",
            "split",
            (-590, -245),
            speed=10,
            name="Independent approach",
        )
        change("congestion", "Ring Road queue, mean speed 3 m/s.", trunk={"speed": 3})
    if n == 25:
        change("schedule", "Timed reversal unsupported. Manual routing required.")
        base["updates"]["schedule"]["unsupported"] = True
    if n in (26, 27, 30):
        same = (
            "Balianta" if n == 26 else "River bridge" if n == 27 else "Central bus stop"
        )
        for site, locality in zip("AB", ["West block", "East block"]):
            edge("road" + site).update(locality=locality, alias=same)
        landmarks[:] = [
            cue(same, "A", 0, -85),
            cue(same, "B", 0, 85),
            cue("Canal junction" if n == 27 else "Block office", "B", 40, 105),
        ]
    if n == 28:
        service_gate()
        change(
            "flood",
            "Floodwater at direct crossing. Use bridge.",
            enterB={"closed": True},
        )
        change(
            "isolated",
            "All access roads flooded.",
            enterA={"closed": True},
            enterB={"closed": True},
            bypass={"closed": True},
        )
    if n == 29:
        edge("roadB").update(vehicles=["4x4"], last_m=35, surface="unpaved")
        edge("enterB").update(vehicles=["4x4"])
    if n == 31:
        landmarks[:] = [
            dict(cue("Petrol station", "A", 0, -12), visible=False, visibility=0),
            cue("Bus shelter", "B", 20, 22),
        ]
    if n == 32:
        landmarks[:] = [
            cue("School", "A", -14, -22, recognition=0.14),
            cue("Lit junction", "B", 28, 45, recognition=0.85),
        ]
    if n == 33:
        landmarks[:] = [
            cue("Old mill", "A", -12, -34, stale=True, freshness=0),
            cue("Clinic", "B", 18, 34),
        ]
    if n == 34:
        landmarks[:] = [
            cue("Janata", "A", 0, -22),
            cue("Janata", "B", 0, 22),
            cue("Depot entrance", "B", -14, 28),
        ]
    if n in (36, 39, 40):
        landmarks[:] = [cue("Direction sign", "B", 5, 24)]
    if n == 41:
        change("widen", "Second caller expands the search to 220 m.")
        base["updates"]["widen"]["radius"] = 220
    if n in (43, 44):
        units[0]["node"] = "split"
        omit("trunk")
        arc("feed", "depot", "split", name="Reserve approach")
        if n == 44:
            for site, sign in zip("AB", (-1, 1)):
                replace(
                    "enter" + site,
                    "split",
                    "in" + site,
                    (-325, 75 * sign),
                    (-270, 0),
                    (-190, 0),
                    name="Parallel carriageway",
                )
    if n == 46:
        reserve_delay()
        edge("enterA")["speed"] = 9
        edge("enterB")["speed"] = 9
    if n == 50:
        edge("trunk")["speed"] = 16
    for e in edges:
        e.setdefault("class", "primary")
    base["branch_seconds"] = {
        key: [
            0
            if i and base.get("duplicate")
            else base.get("timeout", base["duration"])
            if answer == "unavailable"
            else base["duration"]
            for i, answer in enumerate(base[key])
        ]
        for key in ("script", "alt")
    }
    base["assumptions"] = {
        "truth": "Same scene across both branches",
        "script": "Canonical caller evidence, fallible even when confident",
        "alt": "Alternative response from the same observation context",
        "discovery": "At the projected stopping point",
        "traffic": "Snapshot until explicit change",
        "reassignment": "Standby vehicle starts at discovery",
        "baseline": "Nearest unit and nearest projected candidate",
    }
    base["error_model"] = "Isotropic Gaussian offset in UTM"
    base["languages"] = ["en", "hi", "kn", "or"]
    base["assertions"].append(base["oracle"])
    base["holds"] = [nodes["split"]] if base["hold"] else []
    base["decision_points"] = [nodes["split"]]
    base["checksum"] = checksum(graph)
    return base


def original_cases():

    opposite = ["east", "west"]
    levels = [0, 1]
    highway = {"environment": "Highway"}
    rural = {"environment": "Rural", "language": "or"}
    hard = {"difficulty": "Advanced"}
    lanes = ["Eastbound", "Westbound"]
    flyover = ["Lower road", "Flyover deck"]
    yield build(
        1,
        "Jayadev Vihar flyover",
        flyover,
        "Road level",
        levels=levels,
        weights=[0.56, 0.44],
        oracle="A deck confirmation switches A to B.",
    )
    yield build(
        2,
        "Distant median opening",
        lanes,
        "Carriageway",
        directions=opposite,
        detour=850,
        **highway,
        truth="A",
        oracle="A to B recovery passes through the east crossover.",
    )
    yield build(
        3,
        "Service road exit",
        ["Main highway", "Service lane"],
        "Service road",
        weights=[0.6, 0.4],
        **highway,
        oracle="The shops distinguish the service approach.",
    )
    yield build(
        4,
        "Village railway crossing",
        ["Village road", "Station approach"],
        "Landmark",
        levels=[None, None],
        zoom=1.45,
        **rural,
        oracle="A draft rail crossing cue partitions the candidates.",
    )
    yield build(
        5,
        "Conflicting directions",
        lanes,
        "Conflicting reports",
        directions=opposite,
        script=["unsure", "conflict"],
        alt=["yes", "no"],
        reliability=0.83,
        **hard,
        oracle="Unsure preserves the prior and a conflict triggers review.",
    )
    yield build(
        6,
        "Barrier at the closest unit",
        ["Frontage road", "Through road"],
        "Fleet access",
        levels=levels,
        weights=[0.57, 0.43],
        oracle="MED-02 is farther and faster; a backup beats the turnaround.",
    )
    yield build(
        7,
        "Three-level interchange",
        ["Surface", "Upper deck", "Tunnel"],
        "Three levels",
        levels=[0, 1, -1],
        weights=[0.4, 0.33, 0.27],
        separations=(-20, 20, 0),
        script=["no", "yes"],
        alt=["yes"],
        truth="C",
        **hard,
        oracle="Rejecting the deck leaves a meaningful tunnel question.",
    )
    yield build(
        8,
        "Riverside crossing",
        ["Bridge", "Bank road"],
        "Missing layer",
        levels=[1, None],
        directions=["east", "north"],
        oracle="The crossing lacks a shared graph vertex.",
        notes=["No layer tag on bank road. Connectivity comes from explicit links."],
    )
    yield build(
        9,
        "Last fix at tunnel portal",
        ["Portal", "Tunnel interior"],
        "Aged GPS",
        levels=[0, -1],
        age=45,
        sigma=72,
        radius=135,
        separations=(0, 68),
        notes=["Fix age 45 s. Error scale expanded to 72 m."],
        oracle="The stale portal point retains interior probability.",
    )
    yield build(
        10,
        "Parallel ramps",
        ["Airport ramp", "Port ramp"],
        "Ramp entry",
        directions=opposite,
        **highway,
        oracle="Ramps require different directed entries.",
    )
    yield build(
        11,
        "Cloverleaf slip road",
        ["Mainline", "Slip road"],
        "Turn restriction",
        levels=levels,
        **highway,
        oracle="The incoming turn ban forces the legal loop.",
    )
    yield build(
        12,
        "Roundabout exits",
        ["Third exit", "First exit"],
        "Roundabout",
        branch=395,
        oracle="The third exit traverses three clockwise arcs.",
    )
    yield build(
        13,
        "Railway gate closure",
        ["Underpass", "Level crossing"],
        "Gate closure",
        levels=[-1, 0],
        truth="A",
        oracle="The closed crossing gate increases arrival time.",
    )
    yield build(
        14,
        "Far end of a narrow lane",
        ["Arterial", "Market lane"],
        "One-way entry",
        directions=opposite,
        oracle="No route takes the closed near entrance.",
    )
    yield build(
        15,
        "Hospital campus",
        ["Pharmacy gate", "Emergency gate"],
        "Campus barrier",
        separations=(-32, 44),
        notes=[
            "Internal barrier. Last 64 m or 85 m beyond vehicle access require manual coordination."
        ],
        oracle="The gate access time excludes unresolved on-foot distances.",
    )
    yield build(
        16,
        "Last expressway exit",
        ["Expressway", "Collector"],
        "Last exit",
        detour=1300,
        branch=660,
        lead=220,
        **highway,
        oracle="Missing the exit requires a long continuation.",
    )
    yield build(
        17,
        "Booth on the toll slip",
        ["Through lane", "Toll slip"],
        "Toll booth",
        **highway,
        oracle="The booth cue distinguishes the slip from through traffic.",
    )
    yield build(
        18,
        "Blocked median",
        lanes,
        "Temporary closure",
        directions=opposite,
        detour=640,
        **highway,
        oracle="Closure moves recovery to the next median opening.",
    )
    yield build(
        19,
        "Temporary contraflow",
        lanes,
        "Contraflow",
        directions=opposite,
        expires=45,
        detour=550,
        **highway,
        oracle="The temporary connector replaces and then restores base access.",
    )
    yield build(
        20,
        "Shared kilometre marker",
        lanes,
        "Shared landmark",
        directions=opposite,
        **highway,
        oracle="KM 42 does not distinguish carriageways.",
    )
    yield build(
        21,
        "Two stops on one path",
        ["First stop", "Second stop"],
        "Ordered checkpoints",
        radius=110,
        sigma=80,
        hold=False,
        oracle="Information gain is positive but net time value is negative.",
    )
    yield build(
        22,
        "Asymmetric recovery",
        flyover,
        "Cost asymmetry",
        levels=levels,
        weights=[0.62, 0.38],
        **hard,
        oracle="A is more likely, B has lower expected time.",
    )
    yield build(
        23,
        "Passenger drove past",
        lanes,
        "Off-site reporter",
        offsite=True,
        directions=opposite,
        sigma=150,
        radius=250,
        notes=[
            "Reported scene estimate differs from phone GPS by about 654 m. Seek a second source."
        ],
        oracle="The remote phone is not the scene.",
    )
    yield build(
        24,
        "Congested approach",
        flyover,
        "Traffic",
        levels=levels,
        lead=560,
        oracle="MED-02 becomes fastest after congestion.",
    )
    yield build(
        25,
        "Scheduled direction reversal",
        lanes,
        "Time dependence",
        directions=opposite,
        oracle="The unsupported timed reversal blocks routing.",
    )
    yield build(
        26,
        "Two villages named Balianta",
        ["Balianta West", "Balianta East"],
        "Duplicate locality",
        **rural,
        separations=(-90, 110),
        radius=185,
        sigma=130,
        oracle="The two blocks keep separate IDs.",
    )
    yield build(
        27,
        "Neighbouring bridges",
        ["South bank bridge", "North bank bridge"],
        "River bank",
        **rural,
        levels=[1, 1],
        separations=(-115, 105),
        radius=220,
        sigma=170,
        branch=780,
        oracle="The canal junction identifies a bank.",
    )
    yield build(
        28,
        "Flooded village link",
        ["River path", "Village lane"],
        "Inundation",
        **rural,
        **hard,
        oracle="Complete isolation yields no legal action.",
    )
    yield build(
        29,
        "Unpaved final approach",
        ["Paved road", "Farm track"],
        "Vehicle class",
        **rural,
        notes=[
            "4x4 required for farm track. Final 35 m beyond stopping point unresolved."
        ],
        oracle="The van cannot use the final track.",
    )
    yield build(
        30,
        "District bus stop",
        ["Central West", "Central East"],
        "Duplicate stop",
        **rural,
        separations=(-88, 120),
        sigma=230,
        radius=310,
        zoom=1.55,
        oracle="Both matching stops remain plausible.",
    )
    yield build(
        31,
        "Screened petrol station",
        ["Barrier side", "Bus bay"],
        "Obstructed view",
        separations=(-19, 17),
        oracle="The blocked petrol station cue is suppressed.",
    )
    yield build(
        32,
        "Unlit school at night",
        ["School road", "Junction road"],
        "Night visibility",
        **rural,
        reliability=0.82,
        notes=["Night. School recognition reduced to 14%."],
        oracle="The lit junction outranks the school.",
    )
    yield build(
        33,
        "Renamed landmark",
        ["Mill road", "Clinic road"],
        "Stale landmark",
        separations=(-23, 20),
        notes=["Mill listing stale. Do not rely on the old name."],
        oracle="The old mill is excluded.",
    )
    yield build(
        34,
        "Market and depot share a name",
        ["Janata market", "Janata depot"],
        "Shared name",
        separations=(-15, 26),
        oracle="The depot entrance identifies a unique location.",
    )
    yield build(
        35,
        "Odia to Hindi handoff",
        flyover,
        "Language switch",
        levels=levels,
        language="or",
        switch="hi",
        variants=["en", "kn"],
        script=["unsure", "yes"],
        oracle="Language does not change beliefs.",
    )
    yield build(
        36,
        "Kannada witness cannot see",
        lanes,
        "No line of sight",
        language="kn",
        directions=opposite,
        script=["blind", "no"],
        oracle="Cannot see preserves the prior and permits a direction cue.",
    )
    yield build(
        37,
        "Caller left the scene",
        flyover,
        "Absent caller",
        levels=levels,
        script=["left"],
        language="hi",
        oracle="The caller leaving stops visual questions.",
    )
    yield build(
        38,
        "Call dropped",
        flyover,
        "Timeout",
        levels=levels,
        timeout=16,
        script=["unavailable"],
        oracle="Timeout is charged only once.",
    )
    yield build(
        39,
        "Opposing witness reports",
        lanes,
        "Independent sources",
        directions=opposite,
        script=["yes", "no"],
        contradiction=True,
        sources=["witness-1", "witness-2"],
        reliability=0.8,
        oracle="Unresolved source conflict requires escalation.",
    )
    yield build(
        40,
        "Forwarded witness report",
        lanes,
        "Dependent reports",
        directions=opposite,
        script=["yes", "yes"],
        duplicate=True,
        sources=["witness-1", "witness-1"],
        reliability=0.78,
        oracle="Repeated provenance contributes only once.",
    )
    yield build(
        41,
        "Beyond the search radius",
        flyover,
        "Outside shortlist",
        levels=levels,
        missed=True,
        separations=(-18, 132),
        radius=60,
        sigma=90,
        notes=["Unconfirmed report outside initial bounds."],
        oracle="The initial miss survives audit after widening.",
    )
    yield build(
        42,
        "Diffuse urban GPS",
        ["Main road", "Deck", "Tunnel", "Service lane"],
        "Large radius",
        **hard,
        separations=(-71, 32, 122, -156),
        levels=[0, 1, -1, 0],
        sigma=240,
        radius=310,
        oracle="All four hypotheses retain nonzero mass.",
    )
    yield build(
        43,
        "At the fork",
        flyover,
        "Immediate split",
        levels=levels,
        hold=False,
        oracle="Useful prefix length is zero.",
    )
    yield build(
        44,
        "Overlap after separate turns",
        flyover,
        "Later overlap",
        levels=levels,
        hold=False,
        oracle="Later co-located geometry creates no common start.",
    )
    yield build(
        45,
        "Long common approach",
        flyover,
        "Shared movement",
        levels=levels,
        lead=1150,
        duration=18,
        **highway,
        oracle="Approved movement consumes only the common trunk.",
    )
    yield build(
        46,
        "Answer after deadline",
        flyover,
        "Late answer",
        levels=levels,
        lead=240,
        duration=42,
        **hard,
        oracle="Hold before diverging and await approval.",
    )
    yield build(
        47,
        "No permitted hold",
        flyover,
        "No stopping",
        levels=levels,
        lead=490,
        hold=False,
        oracle="Positive overlap alone does not authorise movement.",
    )
    yield build(
        48,
        "Unit goes unavailable",
        flyover,
        "Fleet outage",
        levels=levels,
        out=True,
        lead=425,
        **hard,
        oracle="Removal of both vehicles requires manual coordination.",
    )
    yield build(
        49,
        "Competing dispatchers",
        flyover,
        "Fleet contention",
        levels=levels,
        contested=True,
        lead=485,
        **hard,
        oracle="Only one incident may claim a given unit.",
    )
    yield build(
        50,
        "Network loss near fork",
        flyover,
        "Telemetry outage",
        levels=levels,
        outage=True,
        lead=320,
        **hard,
        oracle="Stale approvals fail after recovery.",
    )


@lru_cache(maxsize=1)
def old_graphs():
    return {f["id"]: f for f in original_cases()}


def cases():
    from backend.app.simulation.landscapes import survey

    for f in original_cases():
        survey(f)
        f["checksum"] = checksum(f["graph"])
        yield f


if __name__ == "__main__":
    for case in cases():
        path = BANK / (case["id"] + ".json")
        path.write_text(
            json.dumps(case, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
        )
