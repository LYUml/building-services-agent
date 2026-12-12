"""Fit screened pair positions to an actual two-takeoff bay, then check the saved work."""
import math
from pathlib import Path

from bsa.knowledge import case_search
from bsa.knowledge.cases import project_key
from bsa.source_refs import file_hash


def hardware(elements, type_ids):
    """Rotate an existing identical VAV discharge onto the authored +X axis."""
    vavs, diffusers = set(), set()
    for element in elements:
        point = element.get("xyz_mm")
        if not point:
            continue
        if element["type_id"] == type_ids["vav"]:
            outputs = [p for p in element["ports"] if p["direction"] == "Out"]
            if len(outputs) != 1 or outputs[0]["shape"] != "Rectangular":
                continue
            port = outputs[0]
            ax, ay, az = port["axis"]
            if abs(az) > 1e-6 or abs(math.hypot(ax, ay)-1) > 1e-6:
                continue
            dx, dy = [port["xyz_mm"][i]-point[i] for i in (0, 1)]
            vavs.add(tuple(round(n, 4) for n in (dx*ax+dy*ay, dy*ax-dx*ay, *port["size_mm"])))
        elif element["type_id"] == type_ids["terminal"]:
            ports = element["ports"]
            if (len(ports) != 1 or ports[0]["shape"] != "Round" or not element.get("bounds_mm")
                    or math.dist(ports[0]["xyz_mm"][:2], point[:2]) > .01):
                continue
            radius = max(abs(p[i]-point[i]) for p in element["bounds_mm"] for i in (0, 1))
            diffusers.add((ports[0]["size_mm"][0], round(radius, 4)))
    if len(vavs) != 1 or len(diffusers) != 1:
        return None
    dx, dy, width, height = vavs.pop()
    diameter, radius = diffusers.pop()
    if not all(math.isfinite(n) and n > 0 for n in (width, height, diameter, radius)):
        return None
    return dict(outlet_offset_mm=[dx, dy], trunk_mm=[width, height], neck_mm=diameter, half_face_mm=radius)


def target_duties(branch, equipment):
    flows = [t["flow_l_s"] for t in branch["terminals"]]
    diameter = equipment["neck_mm"]
    w, h = equipment["trunk_mm"]
    return dict(terminal_l_s=flows, discharge_l_s=sum(flows),
                neck_velocity_m_s=[round(q*1000/(math.pi*(diameter/2)**2), 5) for q in flows],
                discharge_velocity_m_s=round(sum(flows)*1000/(w*h), 5))


def assess(points, bounds, start, end_x, equipment, doors=()):
    """Plan-distance proxies only. Saved native lengths and critical losses are reviewed later."""
    x0, y0, x1, y1 = bounds
    radius = equipment["half_face_mm"]
    diameter = equipment["neck_mm"]
    offsets = [p[1]-start[1] for p in points]
    errors = []
    for x, y in points:
        if not x0+radius < x < x1-radius or not y0+radius < y < y1-radius:
            errors.append("face_outside_bay")
        if not start[0]+diameter/2 < x < end_x-diameter/2:
            errors.append("takeoff_outside_trunk")
        if any(left-radius < x < right+radius and bottom-radius < y < top+radius
               for left, bottom, right, top in doors):
            errors.append("projected_door_zone")
    if offsets[0]*offsets[1] >= 0:
        errors.append("same_trunk_side")
    if abs(points[1][0]-points[0][0]) <= diameter:
        errors.append("overlapping_takeoffs")
    if max(abs(points[1][i]-points[0][i]) for i in (0, 1)) <= 2*radius:
        errors.append("overlapping_faces")
    # Reserve the native 400 mm flex approach plus the trunk half-width and a neck
    # diameter for the takeoff. This is a routing screen, not a code clearance.
    if min(map(abs, offsets)) <= 400 + equipment["trunk_mm"][0]/2 + diameter:
        errors.append("insufficient_runout")
    corners = [(x, y) for x in (x0, x1) for y in (y0, y1)]
    return dict(xy_mm=points, problems=sorted(set(errors)), separation_mm=math.dist(*points),
                total_reach_mm=sum(map(abs, offsets)),
                farthest_corner_mm=max(min(math.dist(c, p) for p in points) for c in corners))


def fit(branch, bounds, equipment, matches, openings=()):
    """Keep the original as a candidate and require shorter reach without worse spatial spread."""
    x0, y0, x1, y1 = bounds
    width, depth = x1-x0, y1-y0
    start = [a+b for a, b in zip(branch["vav_mm"][:2], equipment["outlet_offset_mm"])]
    end = branch["main_end_x_mm"]
    from .storey_callouts import door_boxes
    doors = list(door_boxes(openings))
    baseline = assess([t["xy_mm"] for t in branch["terminals"]], bounds, start, end, equipment, doors)
    options = []
    for index, ref in enumerate(matches):
        pair = ref["reference"]["layout_evidence"]["supply_pair"]
        uv = [t["uv"] for t in pair]
        literal = [[x0+u*width, y0+v*depth] for u, v in uv]
        # Re-centre an opposing pair on the actual discharge, retaining source order
        # and span where feasible. Reserve a further neck radius for a straight stub.
        reach = max(abs(uv[0][1]-uv[1][1])*depth/2,
                    400 + equipment["trunk_mm"][0]/2 + 1.5*equipment["neck_mm"])
        routed = [[start[0]+u*(end-start[0]), start[1]+math.copysign(reach, v-.5)] for u, v in uv]
        mirrored = [[x, 2*start[1]-y] for x,y in routed]
        for mode, points in (("direct", literal), ("fit_trunk", routed), ("reflect_trunk", mirrored)):
            row = assess(points, bounds, start, end, equipment, doors)
            if row["separation_mm"] < baseline["separation_mm"]:
                row["problems"].append("closer_outlets")
            if row["farthest_corner_mm"] > baseline["farthest_corner_mm"]:
                row["problems"].append("worse_corner_distance")
            if row["total_reach_mm"] >= baseline["total_reach_mm"]:
                row["problems"].append("no_reach_saving")
            options.append(dict(source_index=index, method=mode, **row))
    accepted = [r for r in options if not r["problems"]]
    selected = min(accepted, key=lambda r: (round(r["total_reach_mm"], 3), r["source_index"], r["method"] == "reflect_trunk",
                                             r["farthest_corner_mm"]),
                   default=None)
    return dict(baseline=baseline, candidates=options, selected=selected, start_xy_mm=start)


def plan(library, project, inventory, branch, room, bounds, type_ids, rules=None):
    project = project_key(project)
    target = dict(project=project, rooms=inventory["architecture"]["rooms"],
                  evidence=dict(files={k: inventory[k] for k in ("model_sha256", "link_sha256")}))
    use = room["name"]
    if rules is not None:
        if not rules.get("basis") or not isinstance(rules.get("uses"), dict):
            raise ValueError("Supply a source basis for target use mappings")
        use = rules["uses"].get(room["number"], use)
    query = dict(uid=room["uid"], number=room["number"], name=use, level=None,
                 area_m2=branch["area_m2"], height_m=room["height_mm"]/1000,
                 geometry="revit_room_moosas_verified")
    search = case_search.select(library, target, query, scope="layout", limit=20, max_area_ratio=2)
    decision = dict(room=room["number"], native_use=room["name"], use_basis=rules,
                    search=search, outcome="no_reference", design_accepted=False)
    equipment = hardware(inventory["elements"], type_ids)
    if equipment is None:
        decision["outcome"] = "missing_target_geometry"
        return decision
    decision.update(hardware=equipment, recalculated=target_duties(branch, equipment))
    if not search["matches"]:
        return decision
    result = fit(branch, bounds, equipment, search["matches"], inventory["architecture"].get("openings", []))
    decision["screen"] = result
    choice = result["selected"]
    if choice is None:
        decision["outcome"] = "no_better_feasible_layout"
        return decision
    ref = search["matches"][choice["source_index"]]
    decision.update(outcome="adapted", source_receipt_sha256=file_hash(Path(library)/ref["case"]/"case.json"))
    for terminal, xy in zip(branch["terminals"], choice["xy_mm"], strict=True):
        terminal["xy_mm"] = xy
    return decision


def verify(planned, observed):
    """Block delivery when a saved case-derived placement differs from its plan."""
    results = []
    marks = {}
    for e in observed["elements"]:
        marks.setdefault(e.get("mark"), []).append(e)
    for decision, branch in zip(planned["case_decisions"], planned["branches"], strict=True):
        if decision["outcome"] != "adapted":
            continue
        hw = decision["hardware"]
        vav, = marks[branch["tag"]]
        outlet, = (p for p in vav["ports"] if p["direction"] == "Out")
        errors = []
        if (math.dist(outlet["xyz_mm"][:2], decision["screen"]["start_xy_mm"]) > .5 or
                outlet["size_mm"] != hw["trunk_mm"] or
                abs(outlet["flow_l_s"]-decision["recalculated"]["discharge_l_s"]) > .5):
            errors.append("discharge")
        locations = []
        for terminal in branch["terminals"]:
            device, = marks[terminal["tag"]]
            port, = device["ports"]
            delta = math.dist(device["xyz_mm"], [*terminal["xy_mm"], branch["ceiling_z_mm"]])
            if (delta > .5 or port["size_mm"] != [hw["neck_mm"]]
                    or abs(device["flow_l_s"]-terminal["flow_l_s"]) > .5):
                errors.append(terminal["tag"])
            locations.append(dict(uid=device["uid"], tag=terminal["tag"], difference_mm=delta,
                                  observed_flow_l_s=device["flow_l_s"], neck_mm=port["size_mm"]))
        if errors:
            raise ValueError("Reopened layout differs from the selected target design: " + str(errors))
        results.append(dict(room=branch["room_number"], status="pass", terminals=locations,
                            model_sha256=observed["model_sha256"], discharge_l_s=outlet["flow_l_s"]))
    return results
