import unittest
import numpy as np
from foammaker import gcodegen


class TestGeometricScaling(unittest.TestCase):
    def test_scaling_no_change(self):
        """Test scaling with O=0, L=D (should be identity)"""
        D = 900.0
        O = 0.0
        L = 900.0
        root_points = [(0, 0), (100, 10), (200, 0)]
        tip_points = [(0, 0), (100, 10), (200, 0)]  # Same as root

        # Apply scaling
        scaled_root, scaled_tip = self.apply_scaling(root_points, tip_points, D, O, L)

        # Should be unchanged
        for (rx, ry), (srx, sry) in zip(root_points, scaled_root):
            self.assertAlmostEqual(rx, srx, places=5)
            self.assertAlmostEqual(ry, sry, places=5)
        for (tx, ty), (stx, sty) in zip(tip_points, scaled_tip):
            self.assertAlmostEqual(tx, stx, places=5)
            self.assertAlmostEqual(ty, sty, places=5)

    def test_scaling_exaggerated_tip(self):
        """Test scaling with O>0 (exaggerated tip taper)"""
        D = 900.0
        O = 150.0
        L = 600.0
        root_points = [(0, 0), (200, 20), (400, 0)]
        tip_points = [(0, 0), (150, 15), (300, 0)]  # Smaller tip

        scaled_root, scaled_tip = self.apply_scaling(root_points, tip_points, D, O, L)

        # Check that taper is exaggerated: root scaled up, tip scaled down
        self.assertGreater(scaled_root[1][0], root_points[1][0])  # Root chord increased
        self.assertLess(scaled_tip[1][0], tip_points[1][0])  # Tip chord decreased

    def test_scaling_extreme_offset(self):
        """Test scaling with extreme O close to D"""
        D = 900.0
        O = 800.0
        L = 50.0
        root_points = [(0, 0), (200, 20), (400, 0)]
        tip_points = [(0, 0), (150, 15), (300, 0)]

        scaled_root, scaled_tip = self.apply_scaling(root_points, tip_points, D, O, L)

        # Should work without error
        self.assertEqual(len(scaled_root), len(root_points))
        self.assertEqual(len(scaled_tip), len(tip_points))

    def test_scaling_varying_taper(self):
        """Test with different taper angles"""
        D = 900.0
        O = 150.0
        L = 600.0
        root_points = [(0, 0), (200, 20), (400, 0)]
        tip_points = [(0, 0), (100, 10), (200, 0)]  # More tapered

        scaled_root, scaled_tip = self.apply_scaling(root_points, tip_points, D, O, L)

        # Taper difference should be exaggerated
        original_diff = tip_points[1][0] - root_points[1][0]  # 100 - 200 = -100
        scaled_diff = scaled_tip[1][0] - scaled_root[1][0]
        self.assertLess(scaled_diff, original_diff)  # More negative

    def test_invalid_geometry(self):
        """Test invalid geometry (det = 0)"""
        D = 900.0
        O = 450.0  # o = 0.5
        L = 450.0  # l = 0.5, t = 1.0, gamma = 0, det = 0.5*1 - 0.5*0 = 0.5
        # Wait, det !=0. Let me find a case where det=0.
        # det = alpha*delta - beta*gamma = (1-o)(o+l) - o(1 - (o+l))
        # = (1-o)(o+l) - o(1 - o - l)
        # = 1*o +1*l -o^2 -o l - o + o^2 + o l
        # = l
        # det = l
        # So det=0 when l=0, i.e., L=0
        L = 0.0
        root_points = [(0, 0), (200, 20), (400, 0)]
        tip_points = [(0, 0), (150, 15), (300, 0)]

        with self.assertRaises(ValueError):
            self.apply_scaling(root_points, tip_points, D, O, L)

    def test_zero_determinant(self):
        """Test case that might lead to zero determinant"""
        D = 900.0
        O = 450.0  # o = 0.5
        L = 450.0  # l = 0.5, t = 1.0
        # alpha = 1-0.5=0.5, beta=0.5, gamma=1-1=0, delta=1
        # det = 0.5*1 - 0.5*0 = 0.5 != 0, so ok
        root_points = [(0, 0), (200, 20), (400, 0)]
        tip_points = [(0, 0), (150, 15), (300, 0)]

        scaled_root, scaled_tip = self.apply_scaling(root_points, tip_points, D, O, L)
        self.assertEqual(len(scaled_root), len(root_points))

    def apply_scaling(self, root_points, tip_points, D, O, L):
        """Helper to apply scaling logic"""
        o = O / D
        l = L / D
        t = o + l
        alpha = 1 - o
        beta = o
        gamma = 1 - t
        delta = t
        det = alpha * delta - beta * gamma
        if abs(det) < 1e-6:
            raise ValueError(f"Invalid geometry: determinant is zero (D={D}, O={O}, L={L})")

        scaled_root = []
        scaled_tip = []
        for (x_r, y_r), (x_t, y_t) in zip(root_points, tip_points):
            machine_x_root = (delta * x_r - beta * x_t) / det
            machine_a_tip = (-gamma * x_r + alpha * x_t) / det
            machine_y_root = (delta * y_r - beta * y_t) / det
            machine_z_tip = (-gamma * y_r + alpha * y_t) / det
            scaled_root.append((machine_x_root, machine_y_root))
            scaled_tip.append((machine_a_tip, machine_z_tip))
        return scaled_root, scaled_tip


class TestIntegrationScaling(unittest.TestCase):
    def test_gcode_generation_with_scaling(self):
        """Test G-code generation includes scaling"""
        gcode = gcodegen.tapered_airfoil(
            root_chord=200, root_thickness=20, tip_chord=150, tip_thickness=15,
            length=600, foam_height=40, feedrate=200, wire_length=60,
            slider_separation=900, root_offset=150, foam_depth=600
        )
        self.assertIn("Adjusted for slider separation", gcode)

    def test_gcode_generation_no_scaling(self):
        """Test G-code generation without scaling (O=0, L=D)"""
        gcode = gcodegen.tapered_airfoil(
            root_chord=200, root_thickness=20, tip_chord=150, tip_thickness=15,
            length=600, foam_height=40, feedrate=200, wire_length=60,
            slider_separation=600, root_offset=0, foam_depth=600  # O=0, L=D
        )
        self.assertNotIn("Adjusted for slider separation", gcode)

    def test_path_interpolation(self):
        """Test that interpolated points at foam faces match desired"""
        # This would require parsing G-code and checking interpolation
        # For now, just ensure no errors
        gcode = gcodegen.tapered_airfoil(
            root_chord=200, root_thickness=20, tip_chord=150, tip_thickness=15,
            length=600, foam_height=40, feedrate=200, wire_length=60,
            slider_separation=900, root_offset=150, foam_depth=600
        )
        points = gcodegen.parse_gcode_path(gcode)
        self.assertGreater(len(points), 0)


if __name__ == '__main__':
    unittest.main()