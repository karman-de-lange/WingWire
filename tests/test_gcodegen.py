import unittest
import foammaker.gcodegen as gcodegen
from foammaker import config


class TestGCodeGen(unittest.TestCase):
    def test_naca_airfoil(self):
        upper, lower = gcodegen.get_naca_airfoil("0012")
        self.assertEqual(len(upper), 51)
        self.assertEqual(len(lower), 51)
        self.assertAlmostEqual(upper[0][0], 0.0, places=4)
        self.assertAlmostEqual(upper[-1][0], 1.0, places=4)
        self.assertGreater(max(y for _, y in upper), 0.0)
        self.assertLess(min(y for _, y in lower), 0.0)
        max_t = max(abs(yu - yl) for xu, yu in upper for xl, yl in lower if abs(xu - xl) < 0.01)
        self.assertAlmostEqual(max_t, 0.105, places=2)

    def test_naca_airfoil_cambered(self):
        upper, lower = gcodegen.get_naca_airfoil("2412", num_points=100)
        self.assertEqual(len(upper), 51)
        self.assertEqual(len(lower), 51)
        max_yc = max(0.5 * (yu + yl) for xu, yu in upper for xl, yl in lower if abs(xu - xl) < 0.01)
        self.assertAlmostEqual(max_yc, 0.02, places=2)

    def test_naca_airfoil_num_points(self):
        upper50, lower50 = gcodegen.get_naca_airfoil("0012", num_points=50)
        upper100, lower100 = gcodegen.get_naca_airfoil("0012", num_points=100)
        self.assertEqual(len(upper50), 26)
        self.assertEqual(len(upper100), 51)

    def test_naca_invalid(self):
        with self.assertRaises(ValueError):
            gcodegen.get_naca_airfoil("abc")
        with self.assertRaises(ValueError):
            gcodegen.get_naca_airfoil("123")

    def test_airfoil_thickness_scaling(self):
        upper, lower = gcodegen.get_naca_airfoil("0012")
        points20 = gcodegen.get_airfoil_points(100, 20, upper, lower)
        points10 = gcodegen.get_airfoil_points(100, 10, upper, lower)
        z20 = [p[1] for p in points20]
        z10 = [p[1] for p in points10]
        max_t20 = max(z20) - min(z20)
        max_t10 = max(z10) - min(z10)
        self.assertAlmostEqual(max_t20, 20.0, places=1)
        self.assertAlmostEqual(max_t10, 10.0, places=1)
        self.assertAlmostEqual(max_t20 / max_t10, 2.0, places=1)

    def test_upper_lower_surface_points(self):
        upper, lower = gcodegen.get_naca_airfoil("0012")
        upper_pts = gcodegen.get_upper_surface_points(200, 20, upper, lower)
        lower_pts = gcodegen.get_lower_surface_points(200, 20, upper, lower)
        full_pts = gcodegen.get_airfoil_points(200, 20, upper, lower)

        self.assertGreater(len(upper_pts), 10)
        self.assertGreater(len(lower_pts), 10)
        self.assertAlmostEqual(upper_pts[0][0], 0.0, places=1)  # TE at x=0
        self.assertAlmostEqual(lower_pts[-1][0], 0.0, places=1)  # TE at x=0
        self.assertLess(len(upper_pts) + len(lower_pts) - 1, len(full_pts) + 5)

    def test_two_pass_cut_mode(self):
        g = gcodegen.tapered_airfoil(
            200, 20, 150, 15, 100, 50,
            naca_code="0012", cut_mode=gcodegen.CUT_MODE_BOTH,
            slider_separation=0, root_offset=0,
        )
        self.assertIn("Upper surface pass - cut 1 of 2", g)
        self.assertIn("Lower surface pass - cut 2 of 2", g)
        self.assertEqual(g.count("(Upper surface pass"), 1)
        self.assertEqual(g.count("(Lower surface pass"), 1)

    def test_upper_only_cut_mode(self):
        g = gcodegen.tapered_airfoil(
            200, 20, 150, 15, 100, 50,
            naca_code="0012", cut_mode=gcodegen.CUT_MODE_UPPER,
            slider_separation=0, root_offset=0,
        )
        self.assertIn("Upper surface pass", g)
        self.assertNotIn("Lower surface pass", g)

    def test_cut_lightning_holes(self):
        holes = [{"span_position": 50.0, "diameter": 10.0, "chord_percentage": 50.0}]
        lines = gcodegen.cut_lightning_holes(
            holes, root_chord=200.0, tip_chord=150.0,
            root_thickness=20.0, tip_thickness=15.0, span_length=100.0,
        )
        g = "\n".join(lines)
        self.assertIn("(Lightning Holes)", g)
        self.assertIn("G1", g)
        # Mid-span chord = 175, 50% from LE -> x = 87.5
        self.assertIn("X87.5000", g)

    def test_cut_spar_locations(self):
        spars = [{"span_percentage": 50.0, "chord_percentage": 25.0}]
        lines = gcodegen.cut_spar_locations(
            spars, span_length=100.0, root_chord=200.0, tip_chord=150.0,
            root_thickness=20.0, tip_thickness=15.0, slot_width=10.0,
        )
        g = "\n".join(lines)
        self.assertIn("(Spar Locations)", g)
        self.assertIn("G1", g)
        # chord at 50% span = 175, 25% from LE -> 131.25, slot half=5 -> start 126.25
        self.assertIn("X126.2500", g)

    def test_parse_holes_and_spars_text(self):
        holes = gcodegen.parse_holes_text("25, 10\n50, 15, 40\n# comment")
        spars = gcodegen.parse_spars_text("50, 25, 10")
        self.assertEqual(len(holes), 2)
        self.assertEqual(holes[1]["chord_percentage"], 40.0)
        self.assertEqual(spars[0]["slot_width"], 10.0)

    def test_rapid_moves_outside_foam_block(self):
        foam_height = 40.0
        foam_width = 300.0
        g = gcodegen.tapered_airfoil(
            200, 20, 150, 15, 100, foam_height,
            naca_code="0012", cut_mode=gcodegen.CUT_MODE_BOTH,
            slider_separation=0, root_offset=0, foam_width=foam_width,
        )
        safe_y = foam_height + config.RAPID_CLEARANCE
        moves = gcodegen.parse_gcode_moves(g)
        g0_moves = [m for m in moves if m["type"] == "G0"]
        self.assertTrue(g0_moves, "Expected rapid moves in G-code")
        cx, cy, cz, ca = 0.0, 0.0, 0.0, 0.0
        for move in moves:
            nx = move["x"] if move["x"] is not None else cx
            ny = move["y"] if move["y"] is not None else cy
            nz = move["z"] if move["z"] is not None else cz
            na = move["a"] if move["a"] is not None else ca
            if move["type"] == "G0":
                dx = abs(nx - cx)
                da = abs(na - ca)
                inside = (cy < safe_y - 0.01 or cz < safe_y - 0.01)
                if inside and (dx > 1.0 or da > 1.0):
                    self.fail(
                        f"G0 rapid travels through foam block: ({cx},{cy},{cz},{ca}) -> ({nx},{ny},{nz},{na})"
                    )
            cx, cy, cz, ca = nx, ny, nz, na
        for move in g0_moves:
            if (move["y"] or 0) > 0 or (move["z"] or 0) > 0:
                self.assertGreaterEqual(move["y"] or 0, safe_y - 0.01)
                self.assertGreaterEqual(move["z"] or 0, safe_y - 0.01)

    def test_both_mode_centers_profile_on_foam_midplane(self):
        foam_height = 40.0
        g = gcodegen.tapered_airfoil(
            200, 20, 150, 15, 100, foam_height,
            naca_code="0012", cut_mode=gcodegen.CUT_MODE_BOTH,
            slider_separation=0, root_offset=0,
        )
        self.assertIn("Foam block split at mid-plane", g)
        moves = gcodegen.parse_gcode_moves(g)
        safe_y = foam_height + config.RAPID_CLEARANCE
        profile_ys = [
            m["y"] for m in moves
            if m["type"] == "G1" and m["y"] is not None and 0.5 < m["y"] < safe_y - 0.01
        ]
        profile_zs = [
            m["z"] for m in moves
            if m["type"] == "G1" and m["z"] is not None and 0.5 < m["z"] < safe_y - 0.01
        ]
        parting = foam_height / 2.0
        self.assertAlmostEqual((min(profile_ys) + max(profile_ys)) / 2.0, parting, delta=1.0)
        self.assertAlmostEqual((min(profile_zs) + max(profile_zs)) / 2.0, parting, delta=1.0)

    def test_g0_only_in_clearance_zone(self):
        foam_height = 40.0
        safe_y = foam_height + config.RAPID_CLEARANCE
        g = gcodegen.tapered_airfoil(
            200, 20, 150, 15, 100, foam_height,
            naca_code="0012", cut_mode=gcodegen.CUT_MODE_BOTH,
            slider_separation=0, root_offset=0, foam_width=300.0,
        )
        for move in gcodegen.parse_gcode_moves(g):
            if move["type"] != "G0":
                continue
            if move["y"] is not None:
                self.assertGreaterEqual(move["y"], safe_y - 0.01)
            if move["z"] is not None:
                self.assertGreaterEqual(move["z"], safe_y - 0.01)

    def test_no_bed_level_rapids(self):
        foam_height = 40.0
        g = gcodegen.tapered_airfoil(
            200, 20, 150, 15, 100, foam_height,
            naca_code="0012", cut_mode=gcodegen.CUT_MODE_BOTH,
            slider_separation=0, root_offset=0, foam_width=300.0,
        )
        moves = gcodegen.parse_gcode_moves(g)
        cx, cy, cz, ca = 0.0, 0.0, 0.0, 0.0
        for move in moves:
            nx = move["x"] if move["x"] is not None else cx
            ny = move["y"] if move["y"] is not None else cy
            nz = move["z"] if move["z"] is not None else cz
            na = move["a"] if move["a"] is not None else ca
            if move["type"] == "G0" and (abs(nx - cx) > 1.0 or abs(na - ca) > 1.0):
                self.assertGreaterEqual(cy, foam_height + config.RAPID_CLEARANCE - 0.01)
                self.assertGreaterEqual(cz, foam_height + config.RAPID_CLEARANCE - 0.01)
            cx, cy, cz, ca = nx, ny, nz, na

    def test_no_horizontal_core_exit(self):
        g = gcodegen.tapered_airfoil(
            200, 20, 150, 15, 100, 40,
            naca_code="0012", cut_mode=gcodegen.CUT_MODE_UPPER,
            slider_separation=0, root_offset=0,
        )
        moves = gcodegen.parse_gcode_moves(g)
        for prev, curr in zip(moves, moves[1:]):
            if prev["type"] == "G1" and curr["type"] == "G1":
                px = prev["x"] if prev["x"] is not None else 0
                cx = curr["x"] if curr["x"] is not None else px
                py = prev["y"] if prev["y"] is not None else 0
                cy = curr["y"] if curr["y"] is not None else py
                dx = cx - px
                if dx < -1.0 and abs(cy - py) < 0.5:
                    self.fail("Found horizontal G1 move back through the core")

    def test_exit_travels_to_block_end(self):
        foam_width = 300.0
        g = gcodegen.tapered_airfoil(
            200, 20, 150, 15, 100, 40,
            naca_code="0012", cut_mode=gcodegen.CUT_MODE_UPPER,
            slider_separation=0, root_offset=0, foam_width=foam_width,
        )
        moves = gcodegen.parse_gcode_moves(g)
        g0_x = [m["x"] for m in moves if m["type"] == "G0" and m["x"] is not None]
        self.assertTrue(any(abs(x - foam_width) < 0.01 for x in g0_x),
                        "Expected rapid travel to block end after cut")

    def test_wing_gcode_with_features(self):
        holes = [{"span_position": 50.0, "diameter": 10.0}]
        spars = [{"span_percentage": 50.0, "chord_percentage": 25.0}]
        g = gcodegen.tapered_airfoil(
            200, 20, 150, 15, 100, 50,
            naca_code="0012",
            cut_mode=gcodegen.CUT_MODE_BOTH,
            lightning_holes=holes, spars=spars,
            slider_separation=0, root_offset=0,
        )
        self.assertIn("(Lightning Holes)", g)
        self.assertIn("(Spar Locations)", g)


if __name__ == '__main__':
    unittest.main()