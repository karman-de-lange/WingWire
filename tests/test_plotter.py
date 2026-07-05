import unittest
from unittest.mock import Mock, patch, MagicMock
import foammaker.plotter as plotter


class TestAirfoilPlotter(unittest.TestCase):
    def setUp(self):
        # Mock matplotlib figures and canvases
        self.mock_root_figure = Mock()
        self.mock_root_canvas = Mock()
        self.mock_tip_figure = Mock()
        self.mock_tip_canvas = Mock()
        self.plotter = plotter.AirfoilPlotter(
            self.mock_root_figure, self.mock_root_canvas,
            self.mock_tip_figure, self.mock_tip_canvas,
            200, 100, 50
        )

    def test_update_foam_dims(self):
        self.plotter.update_foam_dims(250, 150, 75)
        self.assertEqual(self.plotter.foam_width, 250)
        self.assertEqual(self.plotter.foam_height, 150)
        self.assertEqual(self.plotter.foam_depth, 75)

    @patch('foammaker.plotter.Rectangle')
    def test_update_2d_airfoil_plots_empty_points(self, mock_rect):
        self.plotter.update_2d_airfoil_plots([])
        self.mock_root_figure.clear.assert_called_once()
        self.mock_root_canvas.draw.assert_called_once()
        self.mock_tip_figure.clear.assert_called_once()
        self.mock_tip_canvas.draw.assert_called_once()

    @patch('foammaker.plotter.Rectangle')
    def test_update_2d_airfoil_plots_with_points(self, mock_rect):
        points = [
            (0, 0, 0, 0, 'G0'),
            (50, 10, 5, 25, 'G1'),
            (100, 20, 10, 50, 'G0')
        ]
        mock_ax_root = Mock()
        mock_ax_tip = Mock()
        mock_ax_root.get_xlim.return_value = (0, 200)
        mock_ax_root.get_ylim.return_value = (0, 100)
        mock_ax_root.figure = self.mock_root_figure
        mock_ax_tip.get_xlim.return_value = (0, 150)
        mock_ax_tip.get_ylim.return_value = (0, 80)
        mock_ax_tip.figure = self.mock_tip_figure
        self.mock_root_figure.get_size_inches.return_value = (10.0, 2.0)
        self.mock_tip_figure.get_size_inches.return_value = (10.0, 2.0)
        self.mock_root_figure.legends = []
        self.mock_tip_figure.legends = []
        self.mock_root_figure.add_axes.return_value = mock_ax_root
        self.mock_tip_figure.add_axes.return_value = mock_ax_tip
        mock_rect.return_value = Mock()

        self.plotter.update_2d_airfoil_plots(points)

        self.mock_root_figure.clear.assert_called()
        self.mock_tip_figure.clear.assert_called()
        self.mock_root_canvas.draw.assert_called_once()
        self.mock_tip_canvas.draw.assert_called_once()
        mock_ax_root.set_xlim.assert_called()
        mock_ax_root.set_ylim.assert_called()
        mock_ax_tip.set_xlim.assert_called()
        mock_ax_tip.set_ylim.assert_called()

    @patch('foammaker.plotter.Rectangle')
    def test_update_2d_airfoil_plots_with_fixed_limits(self, mock_rect):
        points = [(0, 0, 0, 0, 'G0'), (100, 20, 10, 50, 'G1')]
        desired_root_points = [(0, 0), (100, 20)]
        desired_tip_points = [(0, 0), (50, 10)]
        full_root_xlim = (0, 200)
        full_root_ylim = (0, 100)
        full_tip_xlim = (0, 150)
        full_tip_ylim = (0, 80)

        mock_ax_root = Mock()
        mock_ax_tip = Mock()
        mock_ax_root.get_xlim.return_value = (0, 200)
        mock_ax_root.get_ylim.return_value = (0, 100)
        mock_ax_root.figure = self.mock_root_figure
        mock_ax_tip.get_xlim.return_value = (0, 150)
        mock_ax_tip.get_ylim.return_value = (0, 80)
        mock_ax_tip.figure = self.mock_tip_figure
        self.mock_root_figure.get_size_inches.return_value = (10.0, 2.0)
        self.mock_tip_figure.get_size_inches.return_value = (10.0, 2.0)
        self.mock_root_figure.legends = []
        self.mock_tip_figure.legends = []
        self.mock_root_figure.add_axes.return_value = mock_ax_root
        self.mock_tip_figure.add_axes.return_value = mock_ax_tip

        self.plotter.update_2d_airfoil_plots(points, desired_root_points, desired_tip_points, full_root_xlim, full_root_ylim, full_tip_xlim, full_tip_ylim)

        # Check that padded simulation limits are stored before canvas refit
        mock_ax_root.set_xlim.assert_any_call(full_root_xlim[0] - 20.0, full_root_xlim[1] + 20.0)
        mock_ax_root.set_ylim.assert_any_call(full_root_ylim[0] - 10.0, full_root_ylim[1] + 10.0)
        mock_ax_root.set_position.assert_called()
        mock_ax_root.set_aspect.assert_called_with("equal", adjustable="box")

    @patch.object(plotter.AirfoilPlotter, '_show_figure_dialog')
    @patch('foammaker.plotter.Figure')
    def test_plot_3d_wing_surface(self, mock_figure_cls, mock_show_dialog):
        mock_fig = Mock()
        mock_ax = Mock()
        mock_figure_cls.return_value = mock_fig
        mock_fig.add_subplot.return_value = mock_ax

        root_points = [(0, 0), (50, 10), (100, 0)]
        tip_points = [(0, 0), (40, 8), (80, 0)]
        root_chord = 100
        tip_chord = 80
        length = 200
        profile_name = "NACA0012"

        self.plotter.plot_3d_wing_surface(root_points, tip_points, root_chord, tip_chord, length, profile_name)

        mock_figure_cls.assert_called_once_with(figsize=(10, 8))
        mock_ax.plot_surface.assert_called_once()
        mock_ax.set_xlabel.assert_called_with('Chord (mm)')
        mock_ax.set_title.assert_called_with('NACA0012 Wing Surface with Foam Block')
        mock_show_dialog.assert_called_once()

    @patch.object(plotter.AirfoilPlotter, '_show_figure_dialog')
    @patch('foammaker.plotter.Figure')
    def test_plot_3d_gcode_paths(self, mock_figure_cls, mock_show_dialog):
        mock_fig = Mock()
        mock_ax = Mock()
        mock_figure_cls.return_value = mock_fig
        mock_fig.add_subplot.return_value = mock_ax

        points = [
            (0, 0, 0, 0, 'G0'),
            (50, 10, 5, 25, 'G1'),
            (100, 20, 10, 50, 'G0')
        ]
        length = 200

        self.plotter.plot_3d_gcode_paths(points, length)

        mock_figure_cls.assert_called_once_with(figsize=(10, 8))
        mock_ax.plot.assert_called()  # Should plot root and tip paths
        mock_ax.set_xlabel.assert_called_with('Chord (X mm)')
        mock_show_dialog.assert_called_once()

    @patch.object(plotter.AirfoilPlotter, '_show_figure_dialog')
    @patch('foammaker.plotter.Figure')
    def test_plot_3d_gcode_paths_empty_points(self, mock_figure_cls, mock_show_dialog):
        # Should not crash with empty points
        self.plotter.plot_3d_gcode_paths([], 200)
        mock_show_dialog.assert_called_once()

    # Error conditions
    def test_update_2d_airfoil_plots_invalid_points(self):
        # Points with wrong structure
        with self.assertRaises(ValueError):
            self.plotter.update_2d_airfoil_plots([(1, 2)])  # Too few elements

    def test_plot_3d_wing_surface_invalid_points(self):
        with self.assertRaises(ValueError):
            self.plotter.plot_3d_wing_surface([], [], 100, 80, 200, "Test")  # Empty points


if __name__ == '__main__':
    unittest.main()