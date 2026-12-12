"""Geometric controls for transferring a pattern without copying a reference flow."""
import copy
import unittest

from shapely import box

from bsa import case_layout as layout
from bsa.knowledge import layout_patterns


def fixture():
    branch = dict(room_number="010", tag="VAV", ceiling_z_mm=2400, vav_mm=[800, 1900, 2700], main_end_x_mm=5450,
                  terminals=[dict(tag="A", xy_mm=[2478, 2888], flow_l_s=45),
                             dict(tag="B", xy_mm=[4484, 912], flow_l_s=55)])
    equipment = dict(outlet_offset_mm=[532, -194], trunk_mm=[356, 279], neck_mm=152, half_face_mm=305)
    pair = [dict(uv=[.22, .58], flow_l_s=1234), dict(uv=[.83, .25], flow_l_s=999)]
    match = dict(reference=dict(layout_evidence=dict(supply_pair=pair)))
    return branch, equipment, match


class CaseLayout(unittest.TestCase):
    def test_direct_rejected_and_refit_preserves_target_duties(self):
        branch, hardware, match = fixture()
        result = layout.fit(branch, (0, 0, 5900, 3800), hardware, [match])
        self.assertIn("takeoff_outside_trunk", result["candidates"][0]["problems"])
        self.assertIn("insufficient_runout", result["candidates"][0]["problems"])
        chosen = result["selected"]
        self.assertEqual(chosen["method"], "fit_trunk")
        self.assertLess(chosen["total_reach_mm"], result["baseline"]["total_reach_mm"])
        self.assertGreaterEqual(chosen["separation_mm"], result["baseline"]["separation_mm"])
        self.assertLessEqual(chosen["farthest_corner_mm"], result["baseline"]["farthest_corner_mm"])
        duties = layout.target_duties(branch, hardware)
        self.assertEqual(duties["discharge_l_s"], 100)
        self.assertEqual(duties["terminal_l_s"], [45, 55])
        self.assertAlmostEqual(duties["discharge_velocity_m_s"], .1 / (.356*.279), places=5)
        branch["terminals"][0]["flow_l_s"] = 50
        changed = layout.target_duties(branch, hardware)
        self.assertEqual(changed["discharge_l_s"], 105)
        self.assertGreater(changed["neck_velocity_m_s"][0], duties["neck_velocity_m_s"][0])

    def test_empty_colliding_and_same_side_fall_back(self):
        branch, hardware, match = fixture()
        for refs in ([], [match]):
            match["reference"]["layout_evidence"]["supply_pair"][1]["uv"] = [.22, .65]
            result = layout.fit(branch, (0, 0, 5900, 3800), hardware, refs)
            self.assertIsNone(result["selected"])
        self.assertIn("overlapping_takeoffs", result["candidates"][1]["problems"])
        self.assertIn("same_trunk_side", result["candidates"][1]["problems"])

    def test_door_projection_flips_geometry_without_swapping_duties(self):
        branch, hardware, match = fixture()
        opening = dict(category="OST_Doors", xyz_mm=[1460, 3880, 0], width_mm=2440)
        result = layout.fit(branch, (0, 0, 5900, 3800), hardware, [match], [opening])
        self.assertIn("projected_door_zone", result["candidates"][1]["problems"])
        self.assertEqual(result["selected"]["method"], "reflect_trunk")
        self.assertLess(result["selected"]["xy_mm"][0][1], result["start_xy_mm"][1])
        self.assertEqual(layout.target_duties(branch, hardware)["terminal_l_s"], [45, 55])

    def test_office_label_checks_use_reopened_extents(self):
        import ezdxf
        from bsa.storey_callouts import exported_boxes, reserve
        notes = [dict(key="room-1", text="Sales", xy_mm=[2000,2000])]
        rooms = [dict(id=1, loops_mm=[[[0,0],[4200,0],[4200,4000],[0,4000]]])]
        elements = [dict(id=11, bounds_mm=[[1900,1400,10],[2900,2100,15]])]
        opening = dict(category="OST_Doors", xyz_mm=[950,2000,0], width_mm=1050)
        doc = ezdxf.new()
        label = doc.modelspace().add_mtext("Sales", dxfattribs={"insert":(2000,2000),"char_height":120})
        bad = exported_boxes(doc, elements, notes, [opening])
        self.assertEqual(bad["overlaps"][0]["element_ids"], [11])
        result = reserve(notes, rooms, elements, [opening])
        self.assertEqual(result[0]["status"], "pass")
        label.dxf.insert = notes[0]["xy_mm"]
        self.assertEqual(exported_boxes(doc, elements, notes, [opening])["status"], "pass")
        label.dxf.insert = (850, 2000)
        self.assertTrue(exported_boxes(doc, elements, notes, [opening])["overlaps"][0]["door_zone"])
        label.text = "Stale"
        with self.assertRaisesRegex(ValueError, "lines differ"):
            exported_boxes(doc, elements, notes)

    def test_unverified_shape_and_mixed_hardware(self):
        self.assertIsNone(layout.hardware([], {"vav": 8, "terminal": 10}))
        term = dict(xyz_mm=[0, 0, 2400], type_id=10, bounds_mm=[[-305,-305,2380],[305,305,2500]],
                    ports=[dict(shape="Round", xyz_mm=[0,0,2500], size_mm=[152])])
        vav = dict(xyz_mm=[0,0,2700], type_id=8, ports=[dict(direction="Out", shape="Rectangular",
                   axis=[0,1,0], xyz_mm=[194,532,2700], size_mm=[356,279])])
        types = {"vav":8, "terminal":10}
        self.assertEqual(layout.hardware([term, vav], types), fixture()[1])
        second = copy.deepcopy(term)
        second["ports"][0]["size_mm"] = [200]
        self.assertIsNone(layout.hardware([term, second, vav], types))

    def test_body_screen_rejects_bad_sources(self):
        terms = [dict(id=i, uid=str(i)) for i in range(2)]
        room = dict(area_m2=25)
        for point, reason in [([1,1,2], "overlapping"), ([6,1,2], "outside"), ([3,1,2.5], "elevations")]:
            def read(room, ts):
                a, b, z = point
                return box(0,0,5,5), (0,3), [([1,1,2],[1.5,1.5,2.1],"a"), (point,[a+.5,b+.5,z+.1],"b")]
            with self.assertRaisesRegex(ValueError, reason):
                layout_patterns.check(room, terms, read, "ifc_geometry")

    def test_reopen_blocks_shifted_wrong_size_or_changed_flow(self):
        branch, hardware, _ = fixture()
        plan = dict(branches=[branch], case_decisions=[dict(outcome="adapted", hardware=hardware,
                    screen={"start_xy_mm":[1332,1706]}, recalculated=layout.target_duties(branch,hardware))])
        equipment = dict(mark="VAV", ports=[dict(direction="Out", xyz_mm=[1332,1706,2700],
                         size_mm=[356,279], flow_l_s=100)])
        items = [dict(mark=t["tag"], uid=t["tag"], xyz_mm=[*t["xy_mm"],2400], flow_l_s=t["flow_l_s"],
                      ports=[dict(size_mm=[152])]) for t in branch["terminals"]]
        observed = dict(model_sha256="sample", elements=[equipment, *items])
        self.assertEqual(layout.verify(plan, observed)[0]["status"], "pass")
        for change in ({"flow_l_s":50}, {"xyz_mm":[2478,2890,2400]}, {"ports":[{"size_mm":[150]}]}):
            with self.assertRaises(ValueError):
                layout.verify(plan, dict(observed, elements=[equipment, dict(items[0], **change), items[1]]))
