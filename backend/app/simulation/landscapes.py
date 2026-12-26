"""Version 2 synthetic corridor survey. All geometry is drawn in local UTM metres."""

from math import cos, radians, sin

from backend.app.geospatial import Projection

# District, counterclockwise orientation, ambulance access street in metres
# relative to its first junction, reserve offset from the primary station.
# The two cost-calibration layouts retain their measured lengths.
SURVEY = {
    1: ("boulevard", 0, [], (0, 0)),
    2: ("expressway", -17, [(-635, 35), (-440, 8), (-210, 0)], (-120, 265)),
    3: (
        "industrial",
        24,
        [(-480, 280), (-270, 280), (-270, 85), (-205, 0)],
        (280, 155),
    ),
    4: (
        "rail village",
        -33,
        [
            (-390, -325),
            (-305, -300),
            (-260, -215),
            (-150, -205),
            (-65, -155),
            (-45, -55),
        ],
        (-210, 110),
    ),
    5: (
        "old town",
        5,
        [(-60, 550), (-60, 250), (-190, 250), (-190, 75), (-85, 75), (-85, 0)],
        (-260, -90),
    ),
    6: ("campus", -26, [(-390, 230), (-120, 230), (-120, 0)], (-180, 230)),
    7: (
        "interchange",
        34,
        [(-545, -200), (-380, -225), (-255, -132), (-170, -35), (-75, 0)],
        (-185, 225),
    ),
    8: (
        "riverbank",
        0,
        [(-195, -530), (-245, -310), (-215, -130), (-120, -25)],
        (-310, 120),
    ),
    9: (
        "hills",
        -20,
        [(-540, 185), (-435, 250), (-310, 260), (-230, 175), (-195, 70), (-130, 0)],
        (45, -330),
    ),
    10: (
        "industrial",
        17,
        [(-475, -310), (-265, -280), (-150, -200), (-100, -80)],
        (-170, 85),
    ),
    11: (
        "interchange",
        -13,
        [(-635, 0), (-405, 0), (-300, -55), (-135, -55)],
        (160, -310),
    ),
    12: (
        "gardens",
        0,
        [(-460, 260), (-315, 260), (-230, 170), (-180, 40), (-120, 0)],
        (-75, -310),
    ),
    13: ("rail yard", 13, [(-370, -370), (-370, -70), (-300, 0)], (230, -95)),
    14: (
        "old town",
        -8,
        [(-520, 320), (-315, 320), (-315, 125), (-125, 125), (-125, 0)],
        (35, -290),
    ),
    15: (
        "campus",
        164,
        [(-285, -380), (-285, -245), (-115, -245), (-115, -40), (-75, 0)],
        (-285, -20),
    ),
    16: ("expressway", 12, [(-315, 95), (-225, 33), (-130, 0)], (-185, 185)),
    17: ("tollway", -29, [(-640, -15), (-355, 0), (-245, 48), (-90, 48)], (-130, -220)),
    18: (
        "expressway",
        14,
        [(-420, -240), (-275, -240), (-145, -120), (-115, -45), (-50, 0)],
        (175, -185),
    ),
    19: (
        "work zone",
        -6,
        [(-585, 185), (-405, 185), (-220, 65), (-100, 0)],
        (-90, -265),
    ),
    20: ("fields", 29, [(-735, 40), (-415, -30), (-115, 0)], (85, -305)),
    21: (
        "canal",
        -24,
        [(-445, -355), (-305, -355), (-205, -288), (-205, -130), (-90, -18)],
        (265, -100),
    ),
    22: ("industrial", 161, [], (0, 0)),
    23: (
        "boulevard",
        -22,
        [(-350, 405), (-350, 210), (-225, 210), (-105, 45)],
        (185, 175),
    ),
    24: ("interchange", 19, [(-490, 260), (-270, 245), (-150, 190), (-85, 80)], (0, 0)),
    25: (
        "old town",
        1,
        [(-385, -310), (-385, -140), (-255, -140), (-255, -70), (-85, -70), (-85, 0)],
        (295, -40),
    ),
    26: (
        "fields",
        11,
        [(-570, 230), (-485, 100), (-385, 95), (-215, 145), (-155, 115), (-90, 0)],
        (-125, -230),
    ),
    27: (
        "twin bridges",
        -9,
        [(-435, -245), (-310, -295), (-225, -240), (-125, -55)],
        (70, 345),
    ),
    28: (
        "wetlands",
        8,
        [(-210, 490), (-165, 345), (-210, 235), (-200, 140), (-125, 75), (-75, 75)],
        (-290, -165),
    ),
    29: (
        "orchards",
        -27,
        [(-505, -65), (-385, -35), (-325, -130), (-235, -130), (-105, -40)],
        (-65, 290),
    ),
    30: (
        "fields",
        17,
        [(-290, -425), (-225, -325), (-245, -240), (-150, -155), (-48, -125)],
        (-245, 175),
    ),
    31: (
        "industrial",
        158,
        [(-610, 110), (-395, 110), (-395, -60), (-205, -60), (-140, 0)],
        (80, 245),
    ),
    32: (
        "night village",
        30,
        [(-485, 65), (-440, 180), (-340, 190), (-245, 115), (-190, 115), (-130, 35)],
        (-120, -260),
    ),
    33: (
        "canal",
        7,
        [(-175, -490), (-225, -345), (-200, -140), (-155, -95), (-60, -95)],
        (-285, 80),
    ),
    34: (
        "old town",
        -15,
        [(-470, 345), (-125, 345), (-125, 165), (-25, 165), (-25, 50)],
        (-70, -315),
    ),
    35: (
        "rail yard",
        184,
        [(-645, -115), (-360, -115), (-230, 15), (-95, 55)],
        (150, -210),
    ),
    36: (
        "gardens",
        -31,
        [(-360, 335), (-245, 300), (-145, 220), (-85, 95)],
        (-265, -185),
    ),
    37: (
        "hills",
        16,
        [
            (-450, -260),
            (-290, -305),
            (-235, -235),
            (-275, -115),
            (-205, -30),
            (-75, -55),
        ],
        (-200, 155),
    ),
    38: (
        "riverbank",
        -12,
        [(-640, 125), (-460, 160), (-320, 130), (-190, 40), (-105, 25)],
        (160, 250),
    ),
    39: (
        "rail yard",
        22,
        [(-225, -430), (-225, -295), (-65, -145), (-65, 0)],
        (-265, -60),
    ),
    40: (
        "boulevard",
        -3,
        [(-515, 270), (-390, 180), (-235, 180), (-135, 125), (-75, 0)],
        (155, 170),
    ),
    41: (
        "gardens",
        -27,
        [(-395, -370), (-290, -235), (-235, -85), (-160, -20)],
        (-70, 315),
    ),
    42: (
        "interchange",
        13,
        [(-560, 190), (-365, 70), (-245, 40), (-120, 40)],
        (-60, -380),
    ),
    43: ("old town", 151, [(-390, 325), (-180, 325), (-180, 55), (-95, 55)], (95, 210)),
    44: ("tollway", 27, [(-430, -255), (-290, -135), (-115, -90)], (-175, 230)),
    45: (
        "expressway",
        -12,
        [(-1160, -195), (-940, -110), (-765, 35), (-570, 120), (-340, 115), (-165, 20)],
        (135, -245),
    ),
    46: ("campus", 10, [(-65, -215), (-65, -80), (-15, -30)], (-295, 55)),
    47: (
        "interchange",
        192,
        [(-535, -110), (-370, -175), (-260, -165), (-150, -65)],
        (90, 270),
    ),
    48: (
        "wetlands",
        -19,
        [(-385, 320), (-270, 285), (-245, 140), (-135, 100), (-35, 105)],
        (-150, -225),
    ),
    49: (
        "boulevard",
        25,
        [(-495, 65), (-345, 65), (-245, -35), (-85, -35)],
        (95, -315),
    ),
    50: (
        "canal",
        -21,
        [(-350, -120), (-265, -190), (-165, -160), (-135, -60), (-70, 0)],
        (-65, 325),
    ),
}

LANDMARKS = {
    "expressway": ("Rest area", "Gantry"),
    "industrial": ("Loading bay", "Chimney"),
    "interchange": ("Underpass sign", "Lighting mast"),
    "gardens": ("Garden gate", "Pavilion"),
    "rail yard": ("Signal cabin", "Freight shed"),
    "campus": ("Security gate", "North wing"),
    "riverbank": ("Boat landing", "Pump house"),
    "wetlands": ("Bridge sign", "Watchtower"),
    "canal": ("Canal steps", "Sluice gate"),
    "orchards": ("Farm gate", "Well"),
    "old town": ("Clock tower", "Arcade"),
    "work zone": ("Site office", "Crane"),
    "hills": ("Trail entrance", "Lookout"),
    "tollway": ("Lane sign", "Inspection shed"),
}


def survey(f):
    n = int(f["id"][1:])
    district, angle, approach, spare = SURVEY[n]
    g = f["graph"]
    proj = Projection(f["gps"])
    cx, cy = proj.xy(f["gps"])

    def local(p):
        x, y = proj.xy(p)
        return (round(x - cx, 3), round(y - cy, 3))

    a = radians(angle)

    def point(x, y):
        return proj.point((cx + x * cos(a) - y * sin(a), cy + x * sin(a) + y * cos(a)))

    def turn(p):
        return point(*local(p))

    nodes = g["nodes"]
    edges = {e["id"]: e for e in g["edges"]}
    positions = {k: local(v) for k, v in nodes.items()}
    turns = {
        key: local(e["points"][1])[0]
        for key, e in edges.items()
        if key.startswith("return")
    }
    sx, _ = positions["split"]
    g["district"] = district
    g["orientation"] = angle
    f["version"] = 2
    if n == 1:
        return
    for key, value in nodes.items():
        nodes[key] = turn(value)
    for item in g["landmarks"]:
        item["point"] = turn(item["point"])
        if (
            district in LANDMARKS
            and item["name"] in ("Bus shelter", "Water tower")
            and n != 31
        ):
            item["name"] = LANDMARKS[district][int(item["site"] == "B")]
    if f.get("phone"):
        f["phone"] = turn(f["phone"])
    for e in edges.values():
        e["points"] = [turn(p) for p in e["points"]]
        if 135 < angle < 225 and "direction" in e:
            e["direction"] = {"east": "west", "west": "east"}[e["direction"]]
    f["holds"] = [turn(p) for p in f["holds"]]
    f["decision_points"] = [turn(p) for p in f["decision_points"]]
    if n == 22:
        return

    def via(uid, *coords):
        e = edges[uid]
        e["points"] = [nodes[e["u"]], *[point(x, y) for x, y in coords], nodes[e["v"]]]

    def link(uid, u, v, name, speed, *coords):
        e = {
            "id": uid,
            "u": u,
            "v": v,
            "name": name,
            "speed": speed,
            "class": "secondary",
        }
        g["edges"].append(e)
        edges[uid] = e
        via(uid, *coords)

    dx, dy = approach[0]
    nodes["depot"] = point(sx + dx, dy)
    if n != 24:
        rx, ry = spare
        nodes["reserve"] = point(sx + dx + rx, dy + ry)
        via("inbound", (sx + dx, dy + ry))
    else:
        via("inbound", (-1080, -315), (-1080, 185))
    via(
        "trunk" if "trunk" in edges else "feed", *((sx + x, y) for x, y in approach[1:])
    )

    # Junction designs. Do not split intersecting paths into fictitious turns.
    grid = district in ("old town", "industrial", "campus", "rail yard")
    rural = f["environment"] == "Rural"
    for i, site in enumerate("ABCD"):
        key = "enter" + site
        if key not in edges or "in" + site not in nodes:
            continue
        road = edges.get("road" + site)
        if not road:
            continue
        x, y = positions["in" + site]
        east = x < 0
        sign = -1 if y <= 0 else 1
        if n in (7, 42):
            level = road.get("level")
            lane = {0: -98, 1: 94, -1: 0 if n == 7 else 220}.get(level, -260)
            if site == "D":
                lane = -260
            via(key, (sx + 58, lane * 0.68), (sx + 123, lane), (-190, lane))
        elif n == 12:
            # Round the four short arcs, retaining all four legal entry nodes.
            for j, ctrl in enumerate(
                [(-395, 65), (-255, 65), (-255, -65), (-395, -65)]
            ):
                via("circle" + str(j), ctrl)
        elif n in (2, 18, 19, 44, 8) or (site == "B" and n in (10, 11, 14, 17)):
            pass
        elif not east:
            via(key, (sx + 80, 128), (115, 128), (190, 76), (185, y))
        elif n == 43:
            via(key, (sx + 70, sign * 150), (-220, sign * 135), (-180, y))
        elif grid:
            bend = sx * 0.58
            via(key, (sx, sign * 115), (bend, sign * 115), (bend, y))
        elif rural:
            via(
                key,
                (sx * 0.83, sign * 85),
                (sx * 0.62, sign * (abs(y) + 90)),
                (sx * 0.45, sign * (abs(y) + 55)),
                (x - 45, y + sign * 12),
            )
        elif district in ("expressway", "tollway"):
            via(key, (sx * 0.78, sign * 28), (sx * 0.5, sign * 44), (x - 50, y))
        else:
            bend = 125 if district in ("riverbank", "hills", "canal") else 85
            via(
                key,
                (sx + 65, sign * bend * 0.75),
                (sx + 150, sign * bend),
                (x - 55, y + sign * 25),
            )

        ret = "return" + site
        if ret not in edges or n in (2, 8, 18, 19):
            continue
        far = turns[ret]
        depth = max(255, abs(y) + 145) + 45 * i
        if not east:
            via(ret, (-210, y), (-295, -105), (sx - 95, -140), (sx - 95, -45))
        elif grid:
            reach = {
                "campus": 245,
                "industrial": 540,
                "old town": 310,
                "rail yard": 455,
            }[district]
            via(
                ret,
                (reach, y),
                (reach, sign * depth),
                (sx - 90, sign * depth),
                (sx - 90, 0),
            )
        elif district in ("expressway", "tollway"):
            via(
                ret,
                (far, y),
                (far + 50, sign * 48),
                (far + 40, sign * 112),
                (far - 10, sign * 135),
                (sx + 150, sign * 135),
                (sx + 65, sign * 96),
            )
        elif district in ("riverbank", "canal", "wetlands", "hills"):
            via(
                ret,
                (295, sign * 75),
                (355, sign * 198),
                (285, sign * 310),
                (65, sign * 385),
                (-95, sign * 350),
                (sx + 55, sign * 240),
            )
        elif rural:
            via(
                ret,
                (280, sign * (abs(y) + 75)),
                (395, sign * depth),
                (235, sign * (depth + 90)),
                (-50, sign * depth),
                (sx * 0.75, sign * (depth + 120)),
                (sx - 65, sign * 175),
            )
        else:
            via(
                ret,
                (far, y),
                (far + 60, sign * 75),
                (far + 54, sign * 180),
                (far - 70, sign * depth),
                (55, sign * (depth + 70)),
                (sx + 140, sign * depth),
                (sx + 15, sign * 125),
            )
    # Real alternate links in the routing graph, including dedicated access
    # streets for the reserve vehicle and legal return streets between gates.
    if n in (3, 5, 7, 10, 15, 26, 27, 29, 31, 34, 36, 39, 42, 48, 49):
        rx, ry = sx + dx + spare[0], dy + spare[1]
        link(
            "relief",
            "reserve",
            "split",
            "District relief road",
            9,
            (rx + 90, ry * 0.64),
            (sx - 75, ry * 0.4),
        )
    if n in (3, 4, 15, 26, 27, 30, 32, 33, 34, 42):
        nodes["hub"] = point(365, 0)
        link("eastLink", "outA", "hub", "Eastern junction", 9, (270, -115), (365, -75))
        link(
            "backLane", "hub", "inB", "Cross-district lane", 8, (365, 165), (-120, 165)
        )
    if n in (5, 10, 14, 20, 23, 25, 36, 39, 40):
        opening = {39: 570, 40: 705}.get(n, 360)
        link(
            "eastTurn",
            "outA",
            "inB",
            "East median opening",
            8,
            (opening, -18),
            (opening + 22, 0),
            (opening, 18),
        )
        edges["eastTurn"]["turnaround"] = True
