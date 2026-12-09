import copy
import unittest

from bsa import air_floor_change as change
from bsa.floor_issue_review import corrections


def project():
    marks = ["T1",None,None,None,"D1"]
    categories = ["OST_DuctTerminal","OST_DuctCurves","OST_DuctFitting","OST_DuctCurves","OST_DuctAccessory"]
    coordinates = [[[0,0,100]],[[0,0,100],[0,0,1000]],[[0,0,1000],[100,0,1100]],
                   [[100,0,1100],[600,0,1100]],[[600,0,1100]]]
    rows = []
    for i,points in enumerate(coordinates):
        ports = []
        for j,p in enumerate(points):
            peer = [i-1,1 if i>1 else 0] if i and j==0 else [i+1,0]
            ports.append(dict(id=j,peers=[peer],xyz_mm=p,system_type="SupplyAir",shape="Round",size_mm=[125]))
        rows.append(dict(uid=str(i),id=i,mark=marks[i],category=categories[i],ports=ports,path_mm=points,
                         flow_l_s=40,type_id=115,section_mm={},bounds_mm=None,source_level="EG"))
    rows[0]["path_mm"]=[[0,0,0]]
    rows[2]["part_type"]="Elbow"
    room=dict(uid="room",loops_mm=[[[-1000,-1000,0],[1000,-1000,0],[1000,1000,0],[-1000,1000,0]]])
    order = dict(schema="bsa.air-floor-order/1",level="EG",design_scope="main_and_primary",
                 position_tolerance_mm=.5,flow_tolerance_l_s=.01,terminal=dict(uid="0",mark="T1",
                 room_uid="room",initial_xyz_mm=[0,0,0],initial_l_s=40),change=dict(target_xyz_mm=[-300,0,0],
                 target_l_s=50),handoff=dict(uid="4",port=0))
    return order,dict(elements=rows,rooms=[room],spaces=[])


class IssuedAirFloor(unittest.TestCase):
    def test_audit_derives_bounded_move_then_reads_result(self):
        order,source=project()
        self.assertEqual(change.reconcile(order,source,False)["status"],"pass")
        result=change.reconcile(order,source,True)
        self.assertEqual(result["correction"]["delta_mm"],[-300,0,0])
        revised=copy.deepcopy(source)
        for row in revised["elements"][:4]:
            row["flow_l_s"]=50
            for i,p in enumerate(row["ports"]):
                if row["id"]==3 and i==1:continue
                p["xyz_mm"][0]-=300
        revised["elements"][0]["path_mm"][0][0]-=300
        self.assertIsNone(change.reconcile(order,revised,True)["correction"])
        check=change.verify_change(source,revised,result["route"],.5)
        self.assertEqual(check["approach_after_mm"]-check["approach_before_mm"],300)

    def test_unsafe_geometry_and_half_connected_ports_refused(self):
        order,source=project()
        order["change"]["target_xyz_mm"][1]=150
        with self.assertRaisesRegex(ValueError,"kink"):
            change.reconcile(order,source,True)
        source["elements"][3]["ports"][0]["peers"]=[]
        with self.assertRaisesRegex(ValueError,"peer"):
            change.reconcile(order,source,False)

    def test_clearance_correction_requires_complete_evidence(self):
        planned = dict(branches=[dict(tag="V1")])
        finding = dict(check="service_gap",status="fail",components=["V1"],evidence=dict(element=45,
                       obstructing_hvac_bounds=[],missing_hvac_bounds=[],requirement=dict(minimum_mm=76.2),
                       measured_vertical_mm=30.16))
        review = dict(status="fail",findings=[finding])
        self.assertEqual(corrections(review,planned),[dict(mark="V1",raise_mm=47,element=45)])
        finding["evidence"]["obstructing_hvac_bounds"].append(7)
        with self.assertRaisesRegex(ValueError,"Unresolved"):
            corrections(review,planned)
