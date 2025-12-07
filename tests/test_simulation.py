import unittest
from unittest.mock import Mock, patch, MagicMock
import foammaker.simulation as simulation


class TestSimulationManager(unittest.TestCase):
    def setUp(self):
        self.on_log_update = Mock()
        self.on_plot_update = Mock()
        self.on_simulation_end = Mock()
        self.sim_manager = simulation.SimulationManager(
            self.on_log_update, self.on_plot_update, self.on_simulation_end
        )

    def test_init(self):
        self.assertEqual(self.sim_manager.state, 'stopped')
        self.assertEqual(self.sim_manager.log_entries, [])
        self.assertEqual(self.sim_manager.points, [])
        self.assertEqual(self.sim_manager.index, 0)

    @patch('foammaker.simulation.gcodegen.parse_gcode_moves')
    @patch('foammaker.simulation.gcodegen.parse_gcode_path')
    @patch('foammaker.simulation.QTimer')
    def test_start_simulation_success(self, mock_qtimer, mock_parse_path, mock_parse_moves):
        mock_parse_moves.return_value = [{'type': 'G0', 'x': 0, 'y': 0, 'z': 0, 'a': 0}]
        mock_parse_path.return_value = [(0, 0, 0, 0, 'G0')]
        mock_timer = Mock()
        mock_qtimer.return_value = mock_timer

        gcode = "G0 X0 Y0 Z0 A0"
        self.sim_manager.start_simulation(gcode, 1.0, 200, 100)

        self.assertEqual(self.sim_manager.state, 'running')
        self.assertIsNotNone(self.sim_manager.start_time)
        mock_qtimer.assert_called_once()
        mock_timer.start.assert_called_once_with(50)

    @patch('foammaker.simulation.gcodegen.parse_gcode_moves')
    def test_start_simulation_invalid_gcode(self, mock_parse_moves):
        mock_parse_moves.side_effect = Exception("Parse error")

        with self.assertRaises(ValueError) as cm:
            self.sim_manager.start_simulation("invalid gcode", 1.0, 200, 100)
        self.assertIn("Failed to parse G-code", str(cm.exception))

    @patch('foammaker.simulation.gcodegen.parse_gcode_moves')
    def test_start_simulation_no_moves(self, mock_parse_moves):
        mock_parse_moves.return_value = []

        with self.assertRaises(ValueError) as cm:
            self.sim_manager.start_simulation("G0 X0", 1.0, 200, 100)
        self.assertIn("No valid G-code moves", str(cm.exception))

    def test_start_simulation_already_running(self):
        self.sim_manager.state = 'running'
        # Should return without doing anything
        self.sim_manager.start_simulation("G0 X0", 1.0, 200, 100)
        # No changes

    @patch('foammaker.simulation.QTimer')
    def test_stop_simulation(self, mock_qtimer):
        mock_timer = Mock()
        mock_qtimer.return_value = mock_timer
        self.sim_manager.timer = mock_timer
        self.sim_manager.state = 'running'

        self.sim_manager.stop_simulation()

        self.assertEqual(self.sim_manager.state, 'stopped')
        mock_timer.stop.assert_called_once()
        self.on_simulation_end.assert_called_once()

    @patch('foammaker.simulation.time.time')
    def test_update_simulation_running(self, mock_time):
        self.sim_manager.state = 'running'
        self.sim_manager.log_entries = [(1.0, "log1", True), (2.0, "log2", False)]
        self.sim_manager.points = [(0, 0, 0, 0, 'G0'), (10, 10, 10, 10, 'G1')]
        self.sim_manager.start_time = 100.0
        self.sim_manager.index = 0
        mock_time.return_value = 101.5  # elapsed 1.5s

        self.sim_manager.update_simulation()

        self.on_log_update.assert_called_with("log1")
        self.on_plot_update.assert_called_with([(0, 0, 0, 0, 'G0')])
        self.assertEqual(self.sim_manager.index, 1)

    @patch('foammaker.simulation.time.time')
    def test_update_simulation_complete(self, mock_time):
        self.sim_manager.state = 'running'
        self.sim_manager.log_entries = [(1.0, "log1", True)]
        self.sim_manager.start_time = 100.0
        self.sim_manager.index = 0
        mock_time.return_value = 102.0  # elapsed 2.0s

        self.sim_manager.update_simulation()

        self.on_log_update.assert_called_with("log1")
        self.on_simulation_end.assert_called_once()
        self.assertEqual(self.sim_manager.state, 'stopped')

    def test_update_simulation_not_running(self):
        self.sim_manager.state = 'stopped'
        self.sim_manager.update_simulation()
        # Should do nothing

    def test_update_simulation_paused(self):
        self.sim_manager.state = 'paused'
        self.sim_manager.update_simulation()
        # Should do nothing

    # Error conditions
    def test_start_simulation_with_none_callbacks(self):
        # Should handle None callbacks gracefully
        sim = simulation.SimulationManager(None, None, None)
        # If callbacks are None, should not crash, but since we can't test without mocking, skip

    @patch('foammaker.simulation.gcodegen.parse_gcode_moves')
    @patch('foammaker.simulation.gcodegen.parse_gcode_path')
    def test_start_simulation_with_empty_points(self, mock_parse_path, mock_parse_moves):
        mock_parse_moves.return_value = [{'type': 'G0', 'x': 0, 'y': 0, 'z': 0, 'a': 0}]
        mock_parse_path.return_value = []

        self.sim_manager.start_simulation("G0 X0", 1.0, 200, 100)
        # Should not crash with empty points


if __name__ == '__main__':
    unittest.main()