import unittest
import foammaker.gcodegen as gcodegen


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

    def test_full_cut_mode_generates_gcode(self):
        g = gcodegen.tapered_airfoil(
            200, 20, 150, 15, 100, 50,
            naca_code="0012", cut_mode=gcodegen.CUT_MODE_FULL,
            slider_separation=0, root_offset=0,
        )
        self.assertIn("Full closed contour", g)
        self.assertIn("G1", g)
        self.assertIn("M3", g)
        self.assertIn("M5", g)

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

    def _flying_wing_params(self):
        upper, lower = gcodegen.load_airfoil_from_dat("k3.dat")
        max_t = max(abs(yu - yl) for (xu, yu), (xl, yl) in zip(upper, lower))
        root_t = max_t * 262.0
        tip_t = max_t * 165.0
        return {
            "root_chord": 262.0, "root_thickness": root_t,
            "tip_chord": 165.0, "tip_thickness": tip_t,
            "foam_height": 30.0, "foam_width": 400.0, "foam_depth": 600.0,
            "offset_x": 15.0, "offset_y": 3.0, "offset_z": 3.0, "offset_a": 15.0,
            "kerf": 2.0, "slider_separation": 900.0, "root_offset": 150.0,
            "washout": 2.0, "wing_type": "Left", "dat_path": "k3.dat",
            "upper": upper, "lower": lower,
        }

    def test_display_profiles_share_foam_centering_across_cut_modes(self):
        p = self._flying_wing_params()
        fh = 50.0
        common = dict(
            root_chord=p["root_chord"], root_thickness=p["root_thickness"],
            tip_chord=p["tip_chord"], tip_thickness=p["tip_thickness"],
            foam_height=fh, dat_path=p["dat_path"],
            offset_x=p["offset_x"], offset_y=p["offset_y"],
            offset_z=p["offset_z"], offset_a=p["offset_a"],
            washout=p["washout"], wing_type=p["wing_type"],
            upper=p["upper"], lower=p["lower"],
        )
        full_root, _ = gcodegen.prepare_display_profiles(
            **common, cut_mode=gcodegen.CUT_MODE_FULL,
        )
        upper_root, _ = gcodegen.prepare_display_profiles(
            **common, cut_mode=gcodegen.CUT_MODE_UPPER,
        )
        lower_root, _ = gcodegen.prepare_display_profiles(
            **common, cut_mode=gcodegen.CUT_MODE_LOWER,
        )
        full_mid_y = (min(y for _, y in full_root) + max(y for _, y in full_root)) / 2.0
        self.assertAlmostEqual(full_mid_y, fh / 2.0 + p["offset_y"], delta=0.5)
        self.assertAlmostEqual(max(y for _, y in upper_root), max(y for _, y in full_root), delta=0.01)
        self.assertAlmostEqual(min(y for _, y in lower_root), min(y for _, y in full_root), delta=0.01)
        for mode, root in ((gcodegen.CUT_MODE_UPPER, upper_root),
                           (gcodegen.CUT_MODE_LOWER, lower_root),
                           (gcodegen.CUT_MODE_FULL, full_root)):
            ys = [y for _, y in root]
            self.assertTrue(all(-0.01 <= y <= fh + 0.01 for y in ys),
                            f"{mode} profile must stay inside foam block")

    def test_gcode_each_foam_face_centered_for_each_wing_side(self):
        fh = 50.0
        upper, lower = gcodegen.get_naca_airfoil("0012", num_points=50)
        kw = dict(
            root_chord=262.0, root_thickness=40.0, tip_chord=165.0, tip_thickness=25.0,
            foam_height=fh, upper=upper, lower=lower, washout=2.0, kerf=0.0,
            offset_x=15.0, offset_y=3.0, offset_z=3.0, offset_a=15.0,
            slider_separation=0.0, root_offset=0.0, foam_depth=600.0,
        )

        for wing_type in ("Right", "Left"):
            root_delta, tip_delta = gcodegen._foam_face_centering_deltas(
                **kw, wing_type=wing_type, machine_space=True,
            )
            root, tip = gcodegen._profile_points_for_surface(
                kw["root_chord"], kw["root_thickness"], kw["tip_chord"], kw["tip_thickness"],
                upper, lower, None,
            )
            root, tip = gcodegen._apply_profile_transforms(
                root, tip, kw["tip_chord"], kw["washout"], 0.0, 0.0, 0.0,
                wing_type, 0.0, kw["offset_x"], kw["offset_a"],
                closed=True, machine_space=True,
            )
            root = gcodegen._shift_profile_y(root, root_delta)
            tip = gcodegen._shift_profile_y(tip, tip_delta)
            root, tip = gcodegen._apply_vertical_offsets(
                root, tip, kw["offset_y"], kw["offset_z"],
                wing_type=wing_type, machine_space=True,
            )
            root_mid = (min(y for _, y in root) + max(y for _, y in root)) / 2.0
            tip_mid = (min(y for _, y in tip) + max(y for _, y in tip)) / 2.0
            self.assertAlmostEqual(root_mid, fh / 2.0 + kw["offset_y"], delta=0.01, msg=f"{wing_type} root face")
            self.assertAlmostEqual(tip_mid, fh / 2.0 + kw["offset_z"], delta=0.01, msg=f"{wing_type} tip face")

    def test_display_profiles_center_each_foam_face_for_left_wing(self):
        p = self._flying_wing_params()
        fh = 50.0
        root, tip = gcodegen.prepare_display_profiles(
            p["root_chord"], p["root_thickness"], p["tip_chord"], p["tip_thickness"],
            fh, dat_path=p["dat_path"], offset_x=p["offset_x"], offset_y=p["offset_y"],
            offset_z=p["offset_z"], offset_a=p["offset_a"], washout=p["washout"],
            wing_type="Left", cut_mode=gcodegen.CUT_MODE_FULL,
            upper=p["upper"], lower=p["lower"],
        )
        root_mid = (min(y for _, y in root) + max(y for _, y in root)) / 2.0
        tip_mid = (min(y for _, y in tip) + max(y for _, y in tip)) / 2.0
        self.assertAlmostEqual(root_mid, fh / 2.0 + p["offset_y"], delta=0.5)
        self.assertAlmostEqual(tip_mid, fh / 2.0 + p["offset_z"], delta=0.5)

    def test_left_wing_swaps_machine_axes_in_gcode(self):
        g_right = gcodegen.tapered_airfoil(
            200, 20, 150, 15, 100, 40, naca_code="0012",
            cut_mode=gcodegen.CUT_MODE_FULL, slider_separation=0, root_offset=0,
            offset_x=10.0, offset_y=1.0, offset_z=2.0, offset_a=20.0, wing_type="Right",
        )
        g_left = gcodegen.tapered_airfoil(
            200, 20, 150, 15, 100, 40, naca_code="0012",
            cut_mode=gcodegen.CUT_MODE_FULL, slider_separation=0, root_offset=0,
            offset_x=10.0, offset_y=1.0, offset_z=2.0, offset_a=20.0, wing_type="Left",
        )

        def first_cut_move(gcode: str) -> tuple:
            for line in gcode.splitlines():
                if line.startswith("G1") and "X" in line and "Y" in line and "F" in line:
                    vals = {}
                    for part in line.split():
                        if part[0] in "XYZA":
                            vals[part[0]] = float(part[1:])
                    return vals["X"], vals["Y"], vals["Z"], vals["A"]
            self.fail("no cutting move found")

        self.assertNotEqual(first_cut_move(g_right), first_cut_move(g_left))

    def test_workpiece_keeps_geometric_root_tip_for_left_wing(self):
        p = self._flying_wing_params()
        common = dict(
            root_chord=p["root_chord"], root_thickness=p["root_thickness"],
            tip_chord=p["tip_chord"], tip_thickness=p["tip_thickness"],
            foam_height=50.0, dat_path=p["dat_path"], offset_x=p["offset_x"],
            offset_y=p["offset_y"], offset_z=p["offset_z"], offset_a=p["offset_a"],
            washout=p["washout"], cut_mode=gcodegen.CUT_MODE_FULL,
            upper=p["upper"], lower=p["lower"],
        )
        right_root, right_tip = gcodegen.prepare_display_profiles(**common, wing_type="Right")
        left_root, left_tip = gcodegen.prepare_display_profiles(**common, wing_type="Left")
        self.assertEqual(right_root, left_root)
        self.assertEqual(right_tip, left_tip)
        root_span = max(x for x, _ in left_root) - min(x for x, _ in left_root)
        tip_span = max(x for x, _ in left_tip) - min(x for x, _ in left_tip)
        self.assertGreater(root_span, tip_span)

    def test_toolpath_swaps_machine_faces_for_left_wing(self):
        p = self._flying_wing_params()
        common = dict(
            root_chord=p["root_chord"], root_thickness=p["root_thickness"],
            tip_chord=p["tip_chord"], tip_thickness=p["tip_thickness"],
            foam_height=50.0, dat_path=p["dat_path"], offset_x=p["offset_x"],
            offset_y=p["offset_y"], offset_z=p["offset_z"], offset_a=p["offset_a"],
            slider_separation=p["slider_separation"], root_offset=p["root_offset"],
            foam_depth=p["foam_depth"], washout=p["washout"],
            cut_mode=gcodegen.CUT_MODE_FULL, upper=p["upper"], lower=p["lower"], kerf=0.0,
        )
        right_root, right_tip = gcodegen.prepare_machine_carriage_profiles(**common, wing_type="Right")
        left_root, left_tip = gcodegen.prepare_machine_carriage_profiles(**common, wing_type="Left")
        right_root_span = max(x for x, _ in right_root) - min(x for x, _ in right_root)
        left_root_span = max(x for x, _ in left_root) - min(x for x, _ in left_root)
        left_tip_span = max(x for x, _ in left_tip) - min(x for x, _ in left_tip)
        self.assertGreater(right_root_span, left_root_span)
        self.assertGreater(left_tip_span, left_root_span)
        self.assertNotEqual(right_root, left_root)

    def test_toolpath_swaps_offsets_for_left_wing(self):
        root, tip = gcodegen.prepare_machine_carriage_profiles(
            200.0, 20.0, 150.0, 15.0, 40.0, naca_code="0012",
            offset_x=10.0, offset_y=1.0, offset_z=2.0, offset_a=20.0,
            wing_type="Left", cut_mode=gcodegen.CUT_MODE_FULL,
        )
        self.assertAlmostEqual(min(x for x, _ in root), 20.0, places=1)
        self.assertAlmostEqual(min(x for x, _ in tip), 10.0, places=1)

    def test_validate_slider_geometry_rejects_root_offset_beyond_separation(self):
        with self.assertRaises(ValueError) as ctx:
            gcodegen.validate_slider_geometry(600.0, 5000.0, 600.0)
        self.assertIn("less than slider separation", str(ctx.exception))

    def test_toolpath_differs_from_workpiece_with_slider_scaling(self):
        common = dict(
            root_chord=200.0, root_thickness=20.0, tip_chord=150.0, tip_thickness=15.0,
            foam_height=40.0, naca_code="0012", num_points=50,
            offset_x=10.0, offset_y=3.0, offset_z=3.0, offset_a=10.0,
            slider_separation=900.0, root_offset=150.0, foam_depth=600.0,
            washout=0.0, wing_type="Right", cut_mode=gcodegen.CUT_MODE_FULL,
        )
        work_root, work_tip = gcodegen.prepare_display_profiles(
            common["root_chord"], common["root_thickness"], common["tip_chord"], common["tip_thickness"],
            common["foam_height"], naca_code=common["naca_code"], num_points=common["num_points"],
            offset_x=common["offset_x"], offset_y=common["offset_y"],
            offset_z=common["offset_z"], offset_a=common["offset_a"],
            slider_separation=common["slider_separation"], root_offset=common["root_offset"],
            foam_depth=common["foam_depth"], washout=common["washout"],
            wing_type=common["wing_type"], cut_mode=common["cut_mode"],
        )
        tool_root, tool_tip = gcodegen.prepare_toolpath_profiles(**common, kerf=2.0)
        self.assertNotEqual(work_root, tool_root)
        self.assertNotEqual(work_tip, tool_tip)
        work_root_span = max(x for x, _ in work_root) - min(x for x, _ in work_root)
        tool_root_span = max(x for x, _ in tool_root) - min(x for x, _ in tool_root)
        self.assertNotAlmostEqual(work_root_span, tool_root_span, delta=0.5)

    def test_foam_face_wire_profiles_interpolate_along_slider(self):
        xy = [(0.0, 0.0), (100.0, 20.0)]
        az = [(50.0, 10.0), (150.0, 30.0)]
        root_face, tip_face = gcodegen._foam_face_wire_profiles(
            xy, az, slider_separation=100.0, root_offset=25.0, foam_depth=50.0,
            wing_type="Right",
        )
        self.assertAlmostEqual(root_face[0][0], 12.5)
        self.assertAlmostEqual(root_face[0][1], 2.5)
        self.assertAlmostEqual(tip_face[1][0], 137.5)
        self.assertAlmostEqual(tip_face[1][1], 27.5)

    def test_slider_compensation_root_bigger_tip_smaller(self):
        p = self._flying_wing_params()
        for wing_type in ("Right", "Left"):
            work_root, work_tip = gcodegen.prepare_display_profiles(
                p["root_chord"], p["root_thickness"], p["tip_chord"], p["tip_thickness"],
                p["foam_height"], dat_path=p["dat_path"], offset_x=p["offset_x"],
                offset_y=p["offset_y"], offset_z=p["offset_z"], offset_a=p["offset_a"],
                washout=p["washout"], wing_type=wing_type, cut_mode=gcodegen.CUT_MODE_FULL,
                upper=p["upper"], lower=p["lower"],
            )
            tool_root, tool_tip = gcodegen.prepare_toolpath_profiles(
                p["root_chord"], p["root_thickness"], p["tip_chord"], p["tip_thickness"],
                p["foam_height"], dat_path=p["dat_path"], offset_x=p["offset_x"],
                offset_y=p["offset_y"], offset_z=p["offset_z"], offset_a=p["offset_a"],
                kerf=0.0, slider_separation=p["slider_separation"],
                root_offset=p["root_offset"], foam_depth=p["foam_depth"],
                washout=p["washout"], wing_type=wing_type, cut_mode=gcodegen.CUT_MODE_FULL,
                upper=p["upper"], lower=p["lower"],
            )
            stats = gcodegen.slider_compensation_stats(work_root, work_tip, tool_root, tool_tip)
            self.assertGreater(stats["root"]["chord_pct"], 0.0, msg=wing_type)
            self.assertGreater(stats["root"]["thickness_pct"], 0.0, msg=wing_type)
            self.assertLess(stats["tip"]["chord_pct"], 0.0, msg=wing_type)
            self.assertLess(stats["tip"]["thickness_pct"], 0.0, msg=wing_type)

    def test_gcode_cut_paths_swap_panels_for_left_wing(self):
        g = gcodegen.tapered_airfoil(
            200, 20, 150, 15, 100, 40, naca_code="0012", num_points=50,
            offset_x=10.0, offset_y=3.0, offset_z=3.0, offset_a=10.0,
            slider_separation=900.0, root_offset=150.0, foam_depth=600.0,
            cut_mode=gcodegen.CUT_MODE_FULL, wing_type="Left",
        )
        left_root, left_tip = gcodegen.gcode_cut_paths_for_foam_faces(g, wing_type="Left")
        right_root, right_tip = gcodegen.gcode_cut_paths_for_foam_faces(g, wing_type="Right")
        self.assertNotEqual(left_root[:5], right_root[:5])
        self.assertNotEqual(left_tip[:5], right_tip[:5])

    def test_map_toolpath_to_foam_faces_swaps_left_wing(self):
        machine_root = [(0.0, 0.0), (100.0, 10.0)]
        machine_tip = [(50.0, 5.0), (150.0, 15.0)]
        root, tip = gcodegen.map_toolpath_to_foam_faces(
            machine_root, machine_tip, wing_type="Left",
        )
        self.assertEqual(root, machine_tip)
        self.assertEqual(tip, machine_root)

    def test_toolpath_profiles_match_gcode_cut_coordinates(self):
        g = gcodegen.tapered_airfoil(
            200, 20, 150, 15, 100, 40, naca_code="0012", num_points=50,
            offset_x=10.0, offset_y=3.0, offset_z=3.0, offset_a=10.0,
            kerf=2.0, slider_separation=900.0, root_offset=150.0, foam_depth=600.0,
            cut_mode=gcodegen.CUT_MODE_FULL,
        )
        tool_root, tool_tip = gcodegen.prepare_toolpath_profiles(
            200, 20, 150, 15, 40, naca_code="0012", num_points=50,
            offset_x=10.0, offset_y=3.0, offset_z=3.0, offset_a=10.0,
            kerf=2.0, slider_separation=900.0, root_offset=150.0, foam_depth=600.0,
            cut_mode=gcodegen.CUT_MODE_FULL, align_to_workpiece=False,
        )
        cut_xs, cut_ys = [], []
        for line in g.splitlines():
            if not line.startswith("G1") or "F" not in line:
                continue
            if "X" not in line or "Y" not in line:
                continue
            vals = {}
            for part in line.split():
                if part[0] in "XYZA":
                    vals[part[0]] = float(part[1:])
            if vals.get("Y", 0) > 35:
                continue
            if "X" in vals:
                cut_xs.append(vals["X"])
            if "Y" in vals:
                cut_ys.append(vals["Y"])
        self.assertGreater(len(cut_xs), 10)
        self.assertAlmostEqual(min(cut_xs), min(x for x, _ in tool_root), delta=0.05)
        self.assertAlmostEqual(max(cut_xs), max(x for x, _ in tool_root), delta=0.05)
        self.assertAlmostEqual(min(cut_ys), min(y for _, y in tool_root), delta=0.05)
        self.assertAlmostEqual(max(cut_ys), max(y for _, y in tool_root), delta=0.05)

    def test_large_kerf_value_is_not_clamped(self):
        common = dict(
            root_chord=200.0, root_thickness=20.0, tip_chord=150.0, tip_thickness=15.0,
            foam_height=40.0, naca_code="0012", num_points=50,
            slider_separation=0.0, root_offset=0.0, foam_depth=600.0,
            wing_type="Right", cut_mode=gcodegen.CUT_MODE_FULL,
        )
        tool_20, _ = gcodegen.prepare_toolpath_profiles(**common, kerf=20.0, align_to_workpiece=False)
        tool_2, _ = gcodegen.prepare_toolpath_profiles(**common, kerf=2.0, align_to_workpiece=False)
        span_20 = max(x for x, _ in tool_20) - min(x for x, _ in tool_20)
        span_2 = max(x for x, _ in tool_2) - min(x for x, _ in tool_2)
        self.assertGreater(span_20, span_2)

    def test_kerf_visible_on_upper_lower_toolpath_overlay(self):
        import math
        common = dict(
            root_chord=200.0, root_thickness=20.0, tip_chord=150.0, tip_thickness=15.0,
            foam_height=40.0, naca_code="0012", num_points=50,
            slider_separation=900.0, root_offset=150.0, foam_depth=600.0,
            wing_type="Right",
        )
        for cut_mode in (gcodegen.CUT_MODE_UPPER, gcodegen.CUT_MODE_LOWER):
            work_root, _ = gcodegen.prepare_display_profiles(**common, cut_mode=cut_mode)
            tool_root, _ = gcodegen.prepare_toolpath_profiles(
                **common, kerf=2.0, cut_mode=cut_mode, align_to_workpiece=True,
            )
            dists = [
                math.hypot(tx - wx, ty - wy)
                for (wx, wy), (tx, ty) in zip(work_root, tool_root)
            ]
            self.assertGreater(max(dists), 0.5, msg=cut_mode)

    def test_kerf_expands_machine_toolpath_and_gcode(self):
        common = dict(
            root_chord=200.0, root_thickness=20.0, tip_chord=150.0, tip_thickness=15.0,
            foam_height=40.0, naca_code="0012", num_points=50,
            slider_separation=900.0, root_offset=150.0, foam_depth=600.0,
            offset_x=10.0, offset_y=0.0, offset_z=0.0, offset_a=10.0,
            wing_type="Right", cut_mode=gcodegen.CUT_MODE_FULL,
        )
        tool_no_kerf, _ = gcodegen.prepare_toolpath_profiles(**common, kerf=0.0, align_to_workpiece=False)
        tool_kerf, _ = gcodegen.prepare_toolpath_profiles(**common, kerf=2.0, align_to_workpiece=False)

        no_kerf_span = max(x for x, _ in tool_no_kerf) - min(x for x, _ in tool_no_kerf)
        kerf_span = max(x for x, _ in tool_kerf) - min(x for x, _ in tool_kerf)

        self.assertGreater(kerf_span, no_kerf_span)
        self.assertGreater(kerf_span - no_kerf_span, 0.5)

        g0 = gcodegen.tapered_airfoil(length=100, **common, kerf=0.0)
        g2 = gcodegen.tapered_airfoil(length=100, **common, kerf=2.0)
        self.assertNotEqual(g0, g2)

    def test_vertical_offsets_shift_profiles_and_gcode(self):
        common = dict(
            root_chord=262.0, root_thickness=40.1, tip_chord=165.0, tip_thickness=25.3,
            foam_height=50.0, dat_path="k3.dat", num_points=50,
            slider_separation=900.0, root_offset=150.0, foam_depth=600.0,
            offset_x=10.0, offset_a=10.0, wing_type="Right",
        )
        base_root, base_tip = gcodegen.prepare_display_profiles(
            **common, offset_y=0.0, offset_z=0.0,
        )
        shifted_root, shifted_tip = gcodegen.prepare_display_profiles(
            **common, offset_y=8.0, offset_z=-4.0,
        )
        base_root_mid = (min(y for _, y in base_root) + max(y for _, y in base_root)) / 2.0
        shifted_root_mid = (min(y for _, y in shifted_root) + max(y for _, y in shifted_root)) / 2.0
        base_tip_mid = (min(y for _, y in base_tip) + max(y for _, y in base_tip)) / 2.0
        shifted_tip_mid = (min(y for _, y in shifted_tip) + max(y for _, y in shifted_tip)) / 2.0
        self.assertAlmostEqual(shifted_root_mid - base_root_mid, 8.0, delta=0.05)
        self.assertAlmostEqual(shifted_tip_mid - base_tip_mid, -4.0, delta=0.05)

        g0 = gcodegen.tapered_airfoil(length=600, **common, offset_y=0.0, offset_z=0.0)
        g1 = gcodegen.tapered_airfoil(length=600, **common, offset_y=8.0, offset_z=-4.0)

        def in_foam_cut_y_values(gcode: str) -> list:
            vals = []
            for line in gcode.splitlines():
                if not line.startswith("G1") or "Y" not in line or "F" not in line:
                    continue
                y_val = None
                for part in line.split():
                    if part.startswith("Y"):
                        y_val = float(part[1:])
                if y_val is not None and y_val <= common["foam_height"] + 1.0:
                    vals.append(y_val)
            return vals

        y_only = gcodegen.tapered_airfoil(length=600, **common, offset_y=8.0, offset_z=0.0)
        y0 = sorted(v for v in in_foam_cut_y_values(g0) if v > 0.5)
        y_only_vals = sorted(v for v in in_foam_cut_y_values(y_only) if v > 0.5)
        self.assertTrue(y0 and y_only_vals)
        self.assertAlmostEqual(y_only_vals[0] - y0[0], 8.0, delta=0.05)

        def in_foam_cut_z_values(gcode: str) -> list:
            vals = []
            for line in gcode.splitlines():
                if not line.startswith("G1") or "Z" not in line or "F" not in line:
                    continue
                z_val = None
                for part in line.split():
                    if part.startswith("Z"):
                        z_val = float(part[1:])
                if z_val is not None and z_val <= common["foam_height"] + 1.0:
                    vals.append(z_val)
            return vals

        z0 = sorted(v for v in in_foam_cut_z_values(g0) if v > 0.5)
        z1 = sorted(v for v in in_foam_cut_z_values(g1) if v > 0.5)
        self.assertTrue(z0 and z1)
        self.assertAlmostEqual(z1[0] - z0[0], -4.0, delta=0.05)

    def test_parse_gcode_moves_extracts_feed_and_coords(self):
        gcode = "\n".join([
            "G21",
            "G0 X10 Y0 Z0 A0",
            "G1 X20 Y5 Z3 A15 F200",
            "G1 X30 Y5",
        ])
        moves = gcodegen.parse_gcode_moves(gcode)
        self.assertEqual(len(moves), 3)
        self.assertEqual(moves[0]['type'], 'G0')
        self.assertEqual(moves[1]['type'], 'G1')
        self.assertEqual(moves[1]['f'], 200.0)
        self.assertEqual(moves[2]['x'], 30.0)
        self.assertEqual(moves[2]['y'], 5.0)
        self.assertEqual(moves[2]['z'], 3.0)
        self.assertEqual(moves[2]['a'], 15.0)

    def test_foam_face_paths_from_move_points_left_wing_swap(self):
        points = [
            (1.0, 2.0, 3.0, 4.0, 'G0'),
            (5.0, 6.0, 7.0, 8.0, 'G1'),
        ]
        right_root, right_tip = gcodegen.foam_face_paths_from_move_points(points, wing_type="Right")
        left_root, left_tip = gcodegen.foam_face_paths_from_move_points(points, wing_type="Left")
        self.assertEqual(right_root, [(1.0, 2.0, 'G0'), (5.0, 6.0, 'G1')])
        self.assertEqual(right_tip, [(4.0, 3.0, 'G0'), (8.0, 7.0, 'G1')])
        self.assertEqual(left_root, right_tip)
        self.assertEqual(left_tip, right_root)

    def test_wing_gcode_with_features(self):
        holes = [{"span_position": 50.0, "diameter": 10.0}]
        spars = [{"span_percentage": 50.0, "chord_percentage": 25.0}]
        g = gcodegen.tapered_airfoil(
            200, 20, 150, 15, 100, 50,
            naca_code="0012",
            cut_mode=gcodegen.CUT_MODE_FULL,
            lightning_holes=holes, spars=spars,
            slider_separation=0, root_offset=0,
        )
        self.assertIn("(Lightning Holes)", g)
        self.assertIn("(Spar Locations)", g)


if __name__ == '__main__':
    unittest.main()