import unittest

from bsa.lighting_audit.runtime import parse_pages


class RoomSummaryTests(unittest.TestCase):
    room = "Engineering · Level 4 · Office (Light scene 2)"

    def pages(self):
        return [self.room + "\nSummary\nGround area 40 m²\nClearance height 3 m\nHeight Working plane 0.8 m",
                self.room + "\nSummary\nResults\nWorking plane Ēperpendicular 0 lx ≥ 500 lx WP4\n"
                "Uo (g1) – ≥ 0.60 WP4\nSpace Lighting power density 4.52 W/m² –"]

    def test_workplane_darkness_and_unavailable_uniformity_keep_original_page(self):
        result = parse_pages(self.pages(), [37, 38], self.room)
        self.assertEqual([r["value"] for r in result["measurements"]], [0, 4.52])
        missing, = result["unavailable_measurements"]
        self.assertEqual((missing["calculation_surface"], missing["page"]), ("WP4", 38))
        self.assertNotIn("value", missing)
        self.assertEqual(result["compliance_status"], "not_evaluated")

    def test_wrong_surface_unit_or_room_or_repeated_row_rejected(self):
        for old, new in [("4.52 W/m²", "4.52 kW/m²"), ("0 lx", "0 cd"), ("0.60 WP4", "0.60 WP7"),
                         ("Light scene 2", "Light scene 1"),
                         ("Results", "Results\nUo (g1) 0.40 ≥ 0.60 WP4")]:
            pages = self.pages()
            pages[1] = pages[1].replace(old, new, 1)
            with self.subTest(new=new), self.assertRaises(ValueError):
                parse_pages(pages, [37, 38], self.room)
