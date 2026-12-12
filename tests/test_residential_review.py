import unittest
from bsa import residential_issue, residential_review as checks
from bsa import residential_design as design
from bsa.coordination_tools import catalogue


def port(own, peer, sign):
    return dict(
        id=own,
        xyz_mm=[0, 0, 0],
        size_mm=[150, 150],
        axis=[sign, 0, 0],
        direction="Out" if sign > 0 else "In",
        peers=[peer],
    )


class ReopenTests(unittest.TestCase):
    def test_wrong_allocation_lists_both_terminals_before_note_review(self):
        terms = {"SA-09-1": {"l_s": 29}, "SA-12-1": {"l_s": 29}}
        members = {"SA-09-1": {"flow_l_s": 31}, "SA-12-1": {"flow_l_s": 27}}
        with self.assertRaisesRegex(
            ValueError, "09-1 expected 29, observed 31.*12-1 expected 29, observed 27"
        ):
            checks.check_allocation(members, terms)

    def test_physical_connected_then_disconnect(self):
        model = {
            "AH-01": dict(
                id=1,
                category="OST_MechanicalEquipment",
                ports=[port(0, [2, 0], 1), port(1, [4, 0], -1)],
            ),
            "SA-UP": dict(
                id=2,
                category="OST_DuctCurves",
                ports=[port(0, [1, 0], -1), port(1, [3, 0], 1)],
            ),
            "SA-01-1": dict(
                id=3, category="OST_DuctTerminal", ports=[port(0, [2, 1], -1)]
            ),
            "RA-01": dict(
                id=4, category="OST_DuctTerminal", ports=[port(0, [1, 1], 1)]
            ),
        }
        self.assertEqual(
            checks.trace(model)["SA-01-1"], [[1, 0], [2, 0], [2, 1], [3, 0]]
        )
        model["SA-UP"]["ports"][1]["peers"].clear()
        with self.assertRaisesRegex(ValueError, "SA-UP"):
            checks.trace(model)

    def test_curve_contact_requires_real_skin(self):
        main = dict(port(0, [2, 0], 1), size_mm=[350, 300])
        tap = dict(port(0, [1, 0], -1), xyz_mm=[175, 0, 0])
        checks.check_pair("SA-M1", main, "SA-04-1-T", tap)
        tap["xyz_mm"][0] = 177
        with self.assertRaisesRegex(ValueError, "duct side"):
            checks.check_pair("SA-M1", main, "SA-04-1-T", tap)

    def test_correct_total_wrong_intermediate_duty_or_pressure(self):
        def system(name, values):
            return dict(
                name=name,
                well_connected=True,
                multiple_networks=False,
                sections=[
                    dict(number=i, total_loss_pa=3, flow_l_s=v)
                    for i, v in enumerate(values)
                ],
                critical_numbers=[0, 1],
                critical_pa=6,
            )

        supply = system("Supply Air", [80, 35, 45, 45, 0])
        pair = dict(systems=[supply, system("Return Air", [80, 80])])
        self.assertEqual(
            checks.pressure(pair, [35, 45], 15), {"supply": 6, "return": 6}
        )
        with self.assertRaisesRegex(ValueError, "duties"):
            checks.pressure(pair, [36, 44], 15)
        supply["critical_pa"] = 3
        with self.assertRaisesRegex(ValueError, "loss"):
            checks.pressure(pair, [35, 45], 15)

    def test_native_operation_and_both_issue_costs(self):
        self.assertIn("def author_system", residential_issue.native_script())
        self.assertIn("bsa_issue_residential_air", {row["mcp"] for row in catalogue()})
        self.assertEqual(
            design.rank(
                [
                    dict(comparison={"m": 3}, revision_comparison={"m": 10}),
                    dict(comparison={"m": 4}, revision_comparison={"m": 5}),
                ],
                ["m"],
            )[0],
            1,
        )

    def test_changed_dimension_or_replacement_rejected(self):
        def view(uid):
            return dict(
                elements=[dict(mark="AH-01", uid=uid)],
                view_data=dict(
                    notes=[dict(text="SA 30", uid="note")],
                    dimensions=[dict(uid="d")],
                    schedule_uid="s",
                    plan=1,
                    sheet=2,
                ),
            )

        reports = [
            dict(dimension_mm=1000, branch_mm=500),
            dict(dimension_mm=1250, branch_mm=750),
        ]
        checks.continuity(view("1"), view("1"), reports)
        with self.assertRaisesRegex(ValueError, "replaced"):
            checks.continuity(view("1"), view("2"), reports)
        reports[1]["branch_mm"] = 500
        with self.assertRaisesRegex(ValueError, "resize"):
            checks.continuity(view("1"), view("1"), reports)
