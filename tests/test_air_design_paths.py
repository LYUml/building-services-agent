from pathlib import Path
import unittest

from bsa.air_design_paths import PhysicalNetwork
from bsa.packaged_source import manifest
from bsa.port_paths import from_port
from bsa import port_paths


def member(number, mark, category, peers, directions):
    ports = [dict(id=i, peers=[] if other is None else [list(other)], connected=other is not None,
                  system_type="SupplyAir", direction=directions[i], xyz_mm=[number,i,0], size_mm=[150],
                  flow_l_s=10) for i,other in enumerate(peers)]
    return dict(id=number, uid="uid-"+str(number), category=category, mark=mark, ports=ports)


class PhysicalPaths(unittest.TestCase):
    def setUp(self):
        self.supply = dict(mark="VAV",port=0,toward="equipment")
        self.binding = dict(passages=[dict(mark="VAV",inlet=0,outlet=1)])
        self.rows = [
            member(1,"VAV","OST_MechanicalEquipment",[(4,0),(2,0)],["In","Out"]),
            member(2,"D","OST_DuctCurves",[(1,1),(3,0)],["Bidirectional"]*2),
            member(3,"SA","OST_DuctTerminal",[(2,1)],["In"]),
            member(4,"upstream","OST_DuctCurves",[(1,0)],["Bidirectional"]),
        ]

    def trace(self):
        net = PhysicalNetwork(self.rows, [self.binding])
        graph, paths = net.downstream(self.supply)
        return net.trace(self.supply,"SA",graph,paths), paths

    def test_upstream_and_owned_breadth_first_paths(self):
        info = manifest(Path(port_paths.__file__).parent)
        self.assertEqual(info["license"], "BSD-3-Clause")
        graph = {0:[1,2],1:[0,3],2:[0,3],3:[1,2],4:[]}
        self.assertEqual(from_port(graph,0),{0:[0],1:[0,1],2:[0,2],3:[0,1,3]})

    def test_only_bound_supply_side(self):
        (check, route), paths = self.trace()
        self.assertEqual(check["status"], "pass")
        self.assertEqual(route,[(1,0),(1,1),(2,0),(2,1),(3,0)])
        self.assertNotIn((4,0),paths)

    def test_one_sided_reference_cannot_prove_connection(self):
        self.rows[2]["ports"][0].update(peers=[], connected=False)
        (check, _), _ = self.trace()
        self.assertEqual(check["status"], "fail")
        self.assertEqual(check["evidence"]["terminal_frontier"][0]["port"], 0)

    def test_unknown_equipment_passage_stays_pending(self):
        self.binding["passages"] = []
        (check, _), _ = self.trace()
        self.assertEqual(check["status"], "pending")

    def test_coincident_open_ends_are_disconnected(self):
        for item in (self.rows[1]["ports"][1], self.rows[2]["ports"][0]):
            item.update(peers=[],connected=False,xyz_mm=[1,2,3])
        (check, _), _ = self.trace()
        self.assertEqual(check["status"], "fail")
        self.assertEqual(len(check["evidence"]["supply_frontier"]),1)

    def test_external_peer_requires_wider_observation(self):
        self.rows.pop(1)
        (check, _), _ = self.trace()
        self.assertEqual(check["status"], "pending")

    def test_return_passage_is_excluded(self):
        self.rows[0]["ports"][1]["system_type"] = "ReturnAir"
        (check, _), _ = self.trace()
        self.assertNotEqual(check["status"], "pass")

    def test_elbow_count_uses_native_part_type_and_excludes_upstream_owner(self):
        self.rows[1].update(category="OST_DuctFitting",part_type="Elbow")
        net = PhysicalNetwork(self.rows,[self.binding])
        _, paths = net.downstream(self.supply)
        measured = net.component_metrics(paths)
        self.assertEqual(measured["elbow_count"],1)
        self.assertEqual(measured["duct_ids"],[])
