import copy
import json
from pathlib import Path
import tempfile
import unittest

from bsa import air_design_review as review
from bsa.air_design_placement import placement, service_gap
from bsa.air_design_pressure import critical_sections
from bsa.source_refs import file_hash


def face(z, size=1500):
    return dict(id=10, uid="ceiling", loops_mm=[[[0,0,z],[size,0,z],[size,size,z],[0,size,z]]])


def station(owner, mark, port, flow):
    return dict(element=owner, uid="u"+str(owner), mark=mark, port=port, xyz_mm=[owner,0,0],
                size_mm=[150], flow_l_s=flow, shape="Round", axis=[0,0,1])


class DesignReview(unittest.TestCase):
    def test_missing_design_flow_retains_observed_total(self):
        a,b,total,supply=review.duty_findings({"T1":45,"T2":None},{"T1":45,"T2":55},100,.5)
        self.assertEqual([r["status"] for r in (a,b,total,supply)],["pass","pending","pending","pending"])
        self.assertEqual(total["evidence"]["observed_l_s"],100)

    def test_other_room_on_shared_discharge(self):
        rows = review.duty_findings({"T":45},{"T":45},100,.5,discharge_targets=[45,55])
        self.assertEqual(rows[-1]["evidence"]["design_l_s"],100)
        self.assertEqual(review.status(rows),"pass")

    def test_source_bits_and_missing_dimensions(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp)
            p=root/"spec.json"
            ref=dict(file=p.name,sha256="absent",pointer="/gap")
            self.assertIsNone(review.service_rule(root,ref))
            p.write_text('{"gap":{}}',encoding="utf-8")
            with self.assertRaisesRegex(ValueError,"Changed design source"):
                review.service_rule(root,ref)
            ref["sha256"]=file_hash(p)
            self.assertIsNone(review.service_rule(root,ref))

    def test_missing_room_area_and_wrong_ceiling(self):
        room=dict(face(0), number="A",height_mm=2000)
        arch=dict(link_id=1,ceilings=[face(1000)])
        device=dict(id=3,mark="T",category="OST_DuctTerminal",bounds_mm=[[450,450,990],[550,550,1010]],
                    xyz_mm=[500,500,1000],host_face=[2,10])
        rows=placement(room,device,arch)
        self.assertEqual([r["status"] for r in rows],["pass","fail"])
        room["loops_mm"].append([[400,400,0],[600,400,0],[600,600,0],[400,600,0]])
        self.assertEqual(placement(room,device,arch)[0]["status"],"fail")

    def test_access_uses_ceiling_top_and_physical_obstacle(self):
        room=dict(face(0),height_mm=2000)
        arch=dict(ceiling_tops=[face(900)])
        device=dict(id=1, mark="V", bounds_mm=[[0,0,1000],[200,200,1500]])
        other=dict(id=2, bounds_mm=[[5,5,930],[20,20,940]])
        rule=dict(minimum_mm=75)
        self.assertEqual(service_gap(device,room,arch,[device],None)["status"],"pending")
        self.assertEqual(service_gap(device,room,arch,[device],rule)["status"],"pass")
        hit=service_gap(device,room,arch,[device,other],rule)
        self.assertEqual(hit["evidence"]["obstructing_hvac_bounds"],[2])
        self.assertEqual(hit["status"],"fail")
        self.assertEqual(service_gap(device,room,{"ceiling_tops":[]},[device],rule)["status"],"pending")

    def setUp(self):
        s,d,t=station(1,"V",0,10),station(1,"V",1,10),station(3,"T",0,10)
        self.case=dict(case="A",status="pass",network_status="pass",feasibility_status="pass",
                       model_sha256="model",link_sha256="link",stations={"T":dict(supply=s,discharge=d,terminal=t)},
                       findings=[dict(check="physical_path",status="pass",components=["V","T"],
                                      evidence=dict(ports=[s,d,station(2,"D",0,10),station(2,"D",1,10),t]))],
                       scoped_networks=[dict(source=s,element_ids=[1,2,3])],metrics=dict(installed_duct_length_m=5.,elbow_count=0))
        self.native=dict(application="test", elements=[dict(id=3,category="OST_DuctTerminal")],
                         pressure=dict(air=dict(density_kg_m3=1.2,viscosity_pa_s=.000018),systems=[
                             dict(id=6,uid="sys",well_connected=True,multiple_networks=False,calculation="All",
                                  critical_numbers=[1,2],critical_pa=9.,sections=[
                                      dict(number=1,ids=[1,2],flow_l_s=10.,total_loss_pa=3.),
                                      dict(number=2,ids=[2,3],flow_l_s=10.,total_loss_pa=6.)])]))

    def test_missing_or_inconsistent_native_pressure_is_pending(self):
        for change in ({"critical_pa":8},{"calculation":"FlowOnly"},{"critical_numbers":[2]},
                       {"critical_numbers":[1,1,2]},{"well_connected":False}):
            with self.subTest(change=change):
                data=copy.deepcopy(self.native)
                data["pressure"]["systems"][0].update(change)
                self.assertEqual(critical_sections(self.case,data)["status"],"pending")
        self.assertEqual(critical_sections(self.case,self.native)["critical_drop_pa"],9)
        self.native["pressure"]["systems"][0]["sections"][0]["ids"].append(9999)
        self.assertEqual(critical_sections(self.case,self.native)["status"],"pending")

    def test_pressure_reference_bound_to_model_and_duty(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp)
            study=dict(schema="bsa.station-pressure-study/1",model_sha256="model",brief_sha256="brief",
                       quantity="total_pressure_pa",method="unit-test pressure stations",datum="test room",
                       boundary_conditions="defined test point",stations=[
                           dict(uid="u1",port=1,pa=55.,flow_l_s=10.,locator="A"),
                           dict(uid="u3",port=0,pa=43.,flow_l_s=10.,locator="B")])
            raw=root/"measurements.json"
            def write():
                raw.write_text(json.dumps(dict(data=study)),encoding="utf-8")
                (root/"pressure.json").write_text(json.dumps(dict(study=dict(file=raw.name,sha256=file_hash(raw),pointer="/data"))),encoding="utf-8")
            write()
            self.assertEqual(review.pressure_result(self.case,root,"brief",{})["critical_drop_pa"],12.)
            study["stations"][1]["flow_l_s"]=7.
            write()
            self.assertEqual(review.pressure_result(self.case,root,"brief",{})["status"],"pending")
            with self.assertRaisesRegex(ValueError,"must match"):
                review.pressure_result(self.case,root,"different brief",{})

    def test_options_need_common_interfaces_and_air_conditions(self):
        self.case["pressure"]=critical_sections(self.case,self.native)
        second=copy.deepcopy(self.case)
        second["case"]="B"
        self.assertEqual(review.compare_cases([self.case,second])["pressure_status"],"pass")
        second["pressure"]["air"]["density_kg_m3"]=1.3
        self.assertEqual(review.compare_cases([self.case,second])["pressure_status"],"pending")
        second["stations"]["T"]["terminal"]["xyz_mm"][0]+=100
        self.assertEqual(review.compare_cases([self.case,second])["status"],"pending")
