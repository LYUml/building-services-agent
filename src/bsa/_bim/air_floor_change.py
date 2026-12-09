"""Design checks and bounded corrections for a floor diffuser with a rigid drop."""
import math

from shapely.geometry import Point

from .air_design_paths import finding, finite
from .air_design_placement import polygon
from .air_design_review import status


def positive(value):
    return finite(value) and value > 0


def validate(order):
    if (order.get("schema") != "bsa.air-floor-order/1" or not order.get("level")
            or order.get("design_scope") != "main_and_primary"):
        raise ValueError("Expected a source-bound mechanical floor order")
    for field in ("position_tolerance_mm", "flow_tolerance_l_s"):
        if not positive(order[field]):
            raise ValueError("Positive finite project tolerance required")
    for point in (order["terminal"]["initial_xyz_mm"], order["change"]["target_xyz_mm"]):
        if len(point) != 3 or not all(map(finite,point)):
            raise ValueError("Three finite host coordinates in millimetres required")
    if not all(positive(q) for q in (order["terminal"]["initial_l_s"],order["change"]["target_l_s"])):
        raise ValueError("Positive design airflow in L/s required")


def branch(inventory, order):
    """Trace both ends of every physical connection up to the specified fixed port."""
    by_uid = {e["uid"]:e for e in inventory["elements"]}
    by_id = {e["id"]:e for e in inventory["elements"]}
    terminal = by_uid[order["terminal"]["uid"]]
    if (terminal["category"] != "OST_DuctTerminal" or terminal["mark"] != order["terminal"]["mark"]
            or len(terminal["ports"]) != 1 or terminal["ports"][0]["system_type"] != "SupplyAir"):
        raise ValueError("Expected the specified single-port native supply terminal")
    current, port = terminal, terminal["ports"][0]
    route = [terminal]
    for category in ("OST_DuctCurves","OST_DuctFitting","OST_DuctCurves","OST_DuctAccessory"):
        if len(port["peers"]) != 1:
            raise ValueError("Missing or ambiguous physical connection at "+str([current["id"],port["id"]]))
        peer_id, peer_port = port["peers"][0]
        other = by_id.get(peer_id)
        if not other or other["category"] != category or other in route:
            raise ValueError("Unsupported branch member at "+str([peer_id,peer_port]))
        ends = {p["id"]:p for p in other["ports"]}
        p = ends.get(peer_port)
        if (p is None or p["peers"] != [[current["id"],port["id"]]] or p["system_type"] != "SupplyAir"
                or p["shape"] != port["shape"] or p["size_mm"] != port["size_mm"]
                or math.dist(p["xyz_mm"],port["xyz_mm"]) > .5):
            raise ValueError("Physical peer, size or location mismatch at "+str([peer_id,peer_port]))
        route.append(other)
        if category == "OST_DuctAccessory":
            if other["uid"] != order["handoff"]["uid"] or peer_port != order["handoff"]["port"]:
                raise ValueError("The route ended at a different supply handoff")
            break
        if len(ends) != 2 or (category == "OST_DuctFitting" and other.get("part_type") != "Elbow"):
            raise ValueError("Only a simple rigid drop and elbow can be repositioned automatically")
        current, port = other, next(v for k,v in ends.items() if k != peer_port)
    return route


def reconcile(order, inventory, revised):
    validate(order)
    route = branch(inventory,order)
    term, drop, elbow, approach, handoff = route
    point = order["change"]["target_xyz_mm"] if revised else order["terminal"]["initial_xyz_mm"]
    duty = order["change"]["target_l_s"] if revised else order["terminal"]["initial_l_s"]
    measured = term["path_mm"][0]
    delta = [a-b for a,b in zip(point,measured)]
    room = next((r for r in inventory["rooms"] if r["uid"] == order["terminal"]["room_uid"]),None)
    boundary = polygon(room) if room else None
    if boundary is None or not boundary.covers(Point(point[:2])):
        raise ValueError("Requested setting-out point falls outside the specified native room")
    p = order["position_tolerance_mm"]
    if abs(point[2]-room["loops_mm"][0][0][2]) > p or abs(delta[2]) > p:
        raise ValueError("This correction requires a floor-mounted outlet at the surveyed room datum")
    room_status = "pass" if boundary.covers(Point(measured[:2])) else "fail"
    rows = [finding("room_placement",room_status,[term["id"]],room_uid=room["uid"],insertion_mm=measured),
            finding("terminal_position","pass" if math.dist(measured,point)<=p else "fail",[term["id"]],
                    target_mm=point,observed_mm=measured),
            finding("physical_supply_path","pass",[e["id"] for e in route],handoff=order["handoff"])]
    for e in (term,drop,approach):
        q = e["flow_l_s"]
        verdict = "pending" if not finite(q) else "pass" if abs(q-duty)<=order["flow_tolerance_l_s"] else "fail"
        rows.append(finding("terminal_duty" if e==term else "branch_duty",verdict,[e["id"]],design_l_s=duty,observed_l_s=q))
    tx = None
    if status(rows) != "pass":
        vertical = drop["path_mm"]
        ends = approach["path_mm"]
        if len(ends)!=2 or len(vertical)!=2 or math.dist(vertical[0][:2],vertical[1][:2])>p:
            raise ValueError("The existing branch is outside the supported vertical-drop geometry")
        fixed = next(c for c in handoff["ports"] if c["id"] == order["handoff"]["port"])["xyz_mm"]
        moving = max(ends,key=lambda pt:math.dist(pt,fixed))
        length = math.dist(moving,fixed)
        axis = [(x-y)/length for x,y in zip(moving,fixed)]
        along = sum(a*b for a,b in zip(delta,axis))
        if abs(axis[2])*length>p or math.dist(delta,[along*a for a in axis])>p or length+along<=p:
            raise ValueError("The requested move would kink or reverse the fixed branch approach")
        tx = dict(members=[dict(id=e["id"],uid=e["uid"]) for e in (term,drop,elbow)],
                  target_l_s=duty,delta_mm=delta)
    return dict(status=status(rows),findings=rows,route=[e["id"] for e in route],correction=tx)


def verify_change(before, after, route, tolerance):
    old = {e["uid"]:e for e in before["elements"]}
    new = {e["uid"]:e for e in after["elements"]}
    if old.keys()!=new.keys() or before["rooms"]!=after["rooms"] or before["spaces"]!=after["spaces"]:
        raise ValueError("The floor membership or spatial boundaries changed")
    terminal = next(e for e in old.values() if e["id"]==route[0])
    initial = terminal["path_mm"][0]
    final = new[terminal["uid"]]["path_mm"][0]
    delta = [b-a for a,b in zip(initial,final)]
    edges = set()
    for uid,a in old.items():
        b = new[uid]
        if any(a[k]!=b[k] for k in ("id","type_id","mark","category","section_mm","source_level")):
            raise ValueError("Member identity, level or section changed: "+uid)
        ends = lambda e:{p["id"]:(p["peers"],p["shape"],p["size_mm"]) for p in e["ports"]}
        if ends(a)!=ends(b):
            raise ValueError("An original physical connection or port section changed: "+uid)
        for p in a["ports"]:
            edges.update(tuple(sorted(((a["id"],p["id"]),tuple(peer)))) for peer in p["peers"])
            moved = a["id"] in route[:3] or (a["id"]==route[3] and any(peer[0]==route[2] for peer in p["peers"]))
            predicted = [v+d for v,d in zip(p["xyz_mm"],delta)] if moved else p["xyz_mm"]
            current = next(q for q in b["ports"] if q["id"]==p["id"])["xyz_mm"]
            if math.dist(current,predicted)>tolerance:
                raise ValueError("A port departed from the coordinated branch translation: "+str([a["id"],p["id"]]))
        if a["id"] not in route[:4]:
            if a["path_mm"]!=b["path_mm"] or a["bounds_mm"]!=b["bounds_mm"]:
                raise ValueError("Geometry outside the revised branch changed: "+uid)
            if a["category"]=="OST_DuctTerminal" and a["flow_l_s"]!=b["flow_l_s"]:
                raise ValueError("Another terminal duty changed: "+uid)
    a,b = [next(e for e in s["elements"] if e["id"]==route[3]) for s in (before,after)]
    length = lambda e:math.dist(*e["path_mm"])
    return dict(physical_edges=len(edges),preserved_native_ids=len(old),terminal_displacement_mm=delta,
                approach_before_mm=length(a),approach_after_mm=length(b))
