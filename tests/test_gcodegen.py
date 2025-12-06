import unittest
import foammaker.gcodegen as gcodegen


class TestGCodeGen(unittest.TestCase):
    def test_rectangle_contains_header_and_moves(self):
        g = gcodegen.rectangle(0, 0, 10, 5)
        self.assertIn("G21", g)
        self.assertIn("G1 Z", g)
        self.assertIn("Rectangle:", g)

    def test_circle_segments(self):
        g = gcodegen.circle(0, 0, 5, segments=8)
        self.assertIn("Circle:", g)
        self.assertIn("G0 Z", g)


    def test_naca_airfoil(self):
        upper, lower = gcodegen.get_naca_airfoil("0012")
        self.assertEqual(len(upper), 51)
        self.assertEqual(len(lower), 51)
        self.assertAlmostEqual(upper[0][0], 0.0, places=4)
        self.assertAlmostEqual(upper[-1][0], 1.0, places=4)
        self.assertGreater(max(y for _, y in upper), 0.0)
        self.assertLess(min(y for _, y in lower), 0.0)
        # Max thickness ~10.5% for NACA0012 (actual max thickness distribution)
        max_t = max(abs(yu - yl) for xu,yu in upper for xl,yl in lower if abs(xu - xl) < 0.01)
        self.assertAlmostEqual(max_t, 0.105, places=2)

    def test_naca_airfoil_cambered(self):
        upper, lower = gcodegen.get_naca_airfoil("2412", num_points=100)
        self.assertEqual(len(upper), 51)
        self.assertEqual(len(lower), 51)
        # Camber: max yc ~0.02 at x~0.4
        max_yc = max(0.5*(yu + yl) for xu,yu in upper for xl,yl in lower if abs(xu - xl) < 0.01)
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
        # Test that thickness scaling now works correctly (was halving before)
        upper, lower = gcodegen.get_naca_airfoil("0012")
        points20 = gcodegen.get_airfoil_points(100, 20, upper, lower)
        points10 = gcodegen.get_airfoil_points(100, 10, upper, lower)
        
        # Extract z coordinates (y in airfoil coords)
        z20 = [p[1] for p in points20]
        z10 = [p[1] for p in points10]
        
        # Max thickness should scale linearly
        max_t20 = max(z20) - min(z20)
        max_t10 = max(z10) - min(z10)
        self.assertAlmostEqual(max_t20, 20.0, places=1)
        self.assertAlmostEqual(max_t10, 10.0, places=1)
        self.assertAlmostEqual(max_t20 / max_t10, 2.0, places=1)
if __name__ == '__main__':
    unittest.main()
