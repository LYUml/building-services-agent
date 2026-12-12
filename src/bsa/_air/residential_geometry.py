"""Bounded search for an exposed, southbound, single offset trunk with orthogonal taps."""

from collections import defaultdict
import math
from shapely import Polygon, Point, box, STRtree, union_all
from shapely.geometry import LineString

from . import residential_duty as duty


def shapes(floor):
    result = {}
    for room in floor["rooms"]:
        loops = [[p[:2] for p in ring] for ring in room["loops_mm"]]
        loops.sort(key=lambda v: Polygon(v).area, reverse=True)
        poly = Polygon(loops[0], loops[1:])
        if not poly.is_valid or abs(poly.area / 1e6 - room["area_m2"]) > 0.02:
            raise ValueError("Bad room outline " + room["number"])
        result[room["number"]] = poly
    return result


class Layout:
    def __init__(self, floor, order, unit):
        self.rooms = shapes(floor)
        self.order, self.unit = order, unit
        self.t, self.face = order["targets"], order["outlet"]
        self.z, self.zface = self.t["main_z_mm"], self.t["terminal_z_mm"]
        self.supply, self.ret = (unit["ports"][k] for k in ("SupplyAir", "ReturnAir"))
        self.w, self.h = self.supply["size"]
        self.plant, self.hall = (self.rooms[order[k]] for k in ("plant", "return_room"))
        self.ry = self.hall.bounds[3]
        self.pitch = self.t["min_tap_pitch_mm"]
        self.frames = []
        self.elements = []
        self.partitions = []
        for obj in floor["obstacles"] + floor["walls"]:
            lo, hi = obj["box"]
            shape = box(*lo[:2], *hi[:2])
            if (
                obj["category"] == "Walls"
                and not obj["structural"]
                and not obj["exterior"]
            ):
                self.partitions.append((obj, shape))
                continue
            self.frames.append(shape.buffer(self.t["margin_mm"], join_style=2))
            self.elements.append(obj)
        self.index = STRtree(self.frames)
        self.cover = union_all([v.buffer(145) for v in self.rooms.values()]).buffer(2)
        self.setback = self.face["face_mm"] / 2 + self.t["min_wall_mm"]

    def hits(self, region, bottom, top):
        z = self.order["targets"]["margin_mm"]
        result = []
        for i in self.index.query(region, predicate="intersects"):
            e = self.elements[i]
            a, b = e["box"]
            if a[2] - z < top and b[2] + z > bottom:
                result.append(e["id"])
        return sorted(result)

    def route(self, opt):
        x, y = opt["unit_xy"]
        j, sx = opt["jog_y"], opt["south_x"]
        first = y + self.supply["offset"][1]
        end = min(o["xy"][1] for o in opt["outlets"]) - self.t["cap_tail_mm"]
        return [(x, first), (x, j), (sx, j), (sx, end)]

    def header(self, opt):
        x, y = opt["unit_xy"]
        lo, hi = self.unit["bounds"]
        area = box(x + lo[0], y + lo[1], x + hi[0], y + hi[1])
        rear = self.t["unit_rear_mm"]
        if not self.plant.covers(
            box(x + lo[0], y + lo[1], x + hi[0], y + hi[1] + rear)
        ):
            return ["plant envelope"]
        problems = self.hits(area, 0, hi[2])
        if (
            not self.hall.covers(Point(x, self.ry - 1))
            or y + self.ret["offset"][1] - self.ry < 800
        ):
            problems.append("return path")
        half = max(self.face["return_face_mm"], self.ret["size"][0]) / 2
        z = self.ret["offset"][2]
        problems += self.hits(box(x - half, self.ry, x + half, y + lo[1]), 0, z + half)
        route = self.route(opt)
        if (
            not route[0][1] > route[1][1] > route[-1][1]
            or x - opt["south_x"] < 2 * self.w
        ):
            return ["main offset"]
        envelope = LineString(route).buffer(self.w / 2, join_style=2, cap_style=2)
        if not self.cover.covers(envelope):
            problems.append("main outside building")
        problems += self.hits(envelope, self.z - self.h / 2, self.z + self.h / 2)
        problems += self.hits(
            box(
                x - self.w / 2,
                route[0][1] - self.h / 2,
                x + self.w / 2,
                route[0][1] + self.h / 2,
            ),
            hi[2],
            self.z + self.h / 2,
        )
        return problems

    def station(self, opt, room, x, y):
        trunk = opt["unit_xy"][0] if y > opt["jog_y"] else opt["south_x"]
        if (
            abs(trunk - x) < self.t["min_branch_mm"]
            or abs(y - opt["jog_y"]) < self.t["min_elbow_lead_mm"]
            or y
            > opt["unit_xy"][1] + self.supply["offset"][1] - self.t["min_elbow_lead_mm"]
        ):
            return False
        half = self.face["neck_mm"] / 2
        face = self.face["face_mm"] / 2
        pad = self.setback
        if not room.covers(box(x - pad, y - pad, x + pad, y + pad)):
            return False
        tube = box(min(x, trunk) - half, y - half, max(x, trunk) + half, y + half)
        return (
            self.cover.covers(tube)
            and not self.hits(tube, self.z - half, self.z + half)
            and not self.hits(
                box(x - face, y - face, x + face, y + face), self.zface, self.z + half
            )
        )

    def feasible(self, opt, terms):
        expected = {p["tag"]: (p["room"], p["l_s"]) for p in terms}
        outlets = opt["outlets"]
        if (
            len(outlets) != len(expected)
            or {p["tag"]: (p["room"], p["l_s"]) for p in outlets} != expected
        ):
            raise ValueError("Scheduled terminal allocation differs")
        if opt["unit_type"] != self.unit["type"]:
            raise ValueError("Incorrect unit selection")
        issues = self.header(opt)
        for i, device in enumerate(outlets):
            xy = device["xy"]
            if not self.station(opt, self.rooms[device["room"]], *xy):
                issues.append(device["tag"])
            for other in outlets[:i]:
                if (
                    abs(xy[1] - other["xy"][1]) < self.pitch
                    or math.dist(xy, other["xy"]) < self.t["min_separation_mm"]
                ):
                    issues.append(device["tag"] + " conflicts with " + other["tag"])
        if issues:
            raise ValueError("Route or physical envelope conflict " + str(issues))

    def score(self, opt, *, register=True):
        groups = defaultdict(list)
        x0, y0 = opt["unit_xy"]
        lines = [
            ("SA-MAIN", LineString(self.route(opt)), self.z, self.supply["size"]),
            (
                "RA-01",
                LineString([(x0, self.ry), (x0, y0 + self.ret["offset"][1])]),
                self.ret["offset"][2],
                [self.face["return_neck_mm"]] * 2,
            ),
        ]
        for p in opt["outlets"]:
            x, y = p["xy"]
            arm = opt["unit_xy"][0] if y > opt["jog_y"] else opt["south_x"]
            groups[p["room"]].append((x, y))
            lines.append(
                (
                    p["tag"],
                    LineString([(arm, y), (x, y)]),
                    self.z,
                    [self.face["neck_mm"]] * 2,
                )
            )
        # Include points between corners on long walls. This is a distance proxy only.
        gaps = {
            k: max(
                min(math.dist(a, b) for b in points)
                for a in self.rooms[k].segmentize(250).exterior.coords
            )
            for k, points in groups.items()
        }
        result = duty.estimate(opt, self.unit, self.order)
        penetrations = []
        for tag, line, z, size in lines:
            for wall, shape in self.partitions if register else ():
                if wall["box"][0][2] <= z <= wall["box"][1][2] and shape.intersects(
                    line
                ):
                    p = shape.intersection(line).centroid
                    penetrations.append(
                        dict(
                            tag=tag,
                            wall_id=wall["id"],
                            xy_mm=[p.x, p.y],
                            z_mm=z,
                            nominal_duct_mm=size,
                            opening="review",
                        )
                    )
        result.update(
            coverage_mm=gaps,
            worst_mm=max(gaps.values()),
            partition_candidates=penetrations,
        )
        if result["unit_static_margin_pa"] < 0:
            raise ValueError("Pressure exceeds declared static allowance")
        return result

    def refine(self, seed, terms, fields):
        """Try progressively smaller changes to the preferred seed. Recheck both states."""
        from copy import deepcopy

        revision = self.order["revision"]
        edited_terms = duty.change(terms, revision)

        def metrics(a, b):
            return [max(a[k], b[k]) for k in fields]

        ceiling = metrics(seed["comparison"], seed["revision_comparison"])
        # Shorter routes must not be bought by degrading the furthest point
        # in another bedroom, even when the global maximum is unchanged.
        baseline = (seed["comparison"], seed["revision_comparison"])
        current = {
            k: deepcopy(v)
            for k, v in seed.items()
            if k not in ("comparison", "revision_comparison")
        }
        penalty = len(ceiling)
        count = 0
        for step in (300, 150, 75, 25):
            # Explore the header and its northmost station together. A fixed
            # header alone would trap a tap at its elbow setback.
            first = max(range(len(terms)), key=lambda i: current["outlets"][i]["xy"][1])
            for i in [None, *range(len(terms))]:
                origin = deepcopy(current)
                for dx, dy in (
                    (0, step),
                    (0, -step),
                    (step, 0),
                    (-step, 0),
                    (step, step),
                    (-step, step),
                    (step, -step),
                    (-step, -step),
                ):
                    trial = deepcopy(origin)
                    if i is None:
                        trial["unit_xy"][0] += dx
                        trial["unit_xy"][1] += dy
                        trial["outlets"][first]["xy"][1] += dy
                    else:
                        point = trial["outlets"][i]["xy"]
                        point[0] += dx
                        point[1] += dy
                    changed = dict(
                        trial, outlets=duty.change(trial["outlets"], revision)
                    )
                    try:
                        self.feasible(trial, terms)
                        self.feasible(changed, edited_terms)
                        measured = (
                            self.score(trial, register=False),
                            self.score(changed, register=False),
                        )
                        if any(
                            v > old["coverage_mm"][zone] + 1e-5
                            for old, new in zip(baseline, measured)
                            for zone, v in new["coverage_mm"].items()
                        ):
                            continue
                        scores = metrics(*measured)
                    except ValueError:
                        continue
                    count += 1
                    ratio = [a / b for a, b in zip(scores, ceiling)]
                    if max(ratio) <= 1 + 1e-9 and sum(ratio) < penalty - 1e-8:
                        current, penalty = trial, sum(ratio)
        if penalty == len(ceiling):
            return None
        changed = dict(current, outlets=duty.change(current["outlets"], revision))
        return dict(
            current,
            comparison=self.score(current),
            revision_comparison=self.score(changed),
            feasible_local_moves=count,
        )

    def populate(self, opt, terms, weight):
        occupied = []
        best = {}

        # Deal with the furthest rooms and constrained header first.
        def priority(n):
            poly = self.rooms[n]
            west, south, east, north = poly.bounds
            return (
                min(abs(west - opt["unit_xy"][0]), abs(east - opt["unit_xy"][0])),
                poly.centroid.y,
                n,
            )

        for number in sorted({p["room"] for p in terms}, key=priority, reverse=True):
            region = self.rooms[number]
            west, south, east, north = region.bounds
            group = [p for p in terms if p["room"] == number]
            span_x, span_y = east - west, north - south
            divide_x = span_x > span_y
            for i, member in enumerate(group):
                ratio = (i + 0.5) / len(group)
                goal = [
                    west + span_x * (ratio if divide_x else 0.5),
                    south + span_y * (0.5 if divide_x else ratio),
                ]
                dx = (
                    self.order["revision"]["east_delta_mm"]
                    if self.order["revision"]["tag"] == member["tag"]
                    else 0
                )
                candidates = []
                for y in range(
                    math.ceil((south + self.setback) / 100) * 100,
                    int(north - self.setback) + 1,
                    100,
                ):
                    if any(abs(y - p[1]) < self.pitch for p in occupied):
                        continue
                    side = opt["unit_xy"][0] if y > opt["jog_y"] else opt["south_x"]
                    for x in range(
                        math.ceil((west + self.setback) / 100) * 100,
                        int(east - self.setback) + 1,
                        100,
                    ):
                        cost = math.dist([x, y], goal) ** 2 + weight * abs(x - side)
                        candidates.append((cost, x, y))
                for _, x, y in sorted(candidates):
                    points = [(x, y)] + ([(x + dx, y)] if dx else [])
                    if any(
                        math.dist(p, b) < self.t["min_separation_mm"]
                        for p in points
                        for b in occupied
                    ):
                        continue
                    if all(self.station(opt, region, *p) for p in points):
                        occupied.extend(points)
                        best[member["tag"]] = [x, y]
                        break
                else:
                    raise ValueError("No clear station for " + member["tag"])
        opt["outlets"] = [dict(p, xy=best[p["tag"]]) for p in terms]

    def propose(self, terms):
        # Centre the unit across its available closet. Seek a clear offset
        # at the interface to the most southerly zone.
        far = min((self.rooms[p["room"]] for p in terms), key=lambda a: a.centroid.y)
        plant = self.plant.centroid
        trials, rejected = [], []
        for stride, weight in (
            (0, 0),
            (-150, 350),
            (150, 680),
            (100, 180),
            (-100, 540),
            (50, 1000),
        ):
            for adjust in (0, 200, -200, 400, -400):
                west = round(far.centroid.x / 100) * 100 + adjust
                jog = (
                    math.ceil((far.bounds[3] + self.t["min_elbow_lead_mm"]) / 100) * 100
                )
                if stride > 0:
                    jog += 100
                o = dict(
                    unit_xy=[
                        round(plant.x / 50) * 50 + stride,
                        round(plant.y / 50) * 50 + 100,
                    ],
                    unit_type=self.unit["type"],
                    return_y=self.ry,
                    south_x=west,
                    jog_y=jog,
                )
                try:
                    self.populate(o, terms, weight)
                    self.feasible(o, terms)
                    edited = dict(
                        o, outlets=duty.change(o["outlets"], self.order["revision"])
                    )
                    self.feasible(edited, duty.change(terms, self.order["revision"]))
                    o["comparison"] = self.score(o)
                    o["revision_comparison"] = self.score(edited)
                except ValueError as err:
                    rejected.append(
                        dict(unit_xy=o["unit_xy"], offset=west, reason=str(err))
                    )
                    if "station" in str(err):
                        break
                    continue
                trials.append(o)
                break
        return trials, rejected
