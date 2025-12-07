"""Simulation manager for FoamCutter application."""

import math
import time
from PySide6.QtCore import QTimer
from . import gcodegen
from . import config


class SimulationManager:
    def __init__(self, on_log_update, on_plot_update, on_simulation_end):
        self.state = 'stopped'  # 'stopped', 'running', 'paused'
        self.log_entries = []
        self.points = []
        self.index = 0
        self.start_time = None
        self.scale = 1.0
        self.timer = None
        self.on_log_update = on_log_update  # callback: lambda line: simulation_view.append(line)
        self.on_plot_update = on_plot_update  # callback: lambda points: update_airfoil_views_with_points(points)
        self.on_simulation_end = on_simulation_end  # callback: lambda: ...
        self.full_root_xlim = None
        self.full_root_ylim = None
        self.full_tip_xlim = None
        self.full_tip_ylim = None

    def start_simulation(self, gcode_text, scale, foam_width, foam_height):
        if self.state == 'running':
            return
        try:
            moves = gcodegen.parse_gcode_moves(gcode_text)
        except Exception as e:
            raise ValueError(f"Failed to parse G-code for simulation: {e}")
        if not moves:
            raise ValueError("No valid G-code moves found for simulation")

        # Clear previous
        self.log_entries = []
        self.points = gcodegen.parse_gcode_path(gcode_text)
        self.index = 0
        self.scale = scale

        # Calculate plot limits
        if self.points:
            root_points = [(x, y) for x, y, z, a, t in self.points]
            tip_points = [(a, z) for x, y, z, a, t in self.points]
            if root_points:
                x_root, y_root = zip(*root_points)
                self.full_root_xlim = (min(list(x_root) + [0, foam_width]), max(list(x_root) + [0, foam_width]))
                self.full_root_ylim = (min(list(y_root) + [0, foam_height]), max(list(y_root) + [0, foam_height]))
            if tip_points:
                x_tip, y_tip = zip(*tip_points)
                self.full_tip_xlim = (min(list(x_tip) + [0, foam_width]), max(list(x_tip) + [0, foam_width]))
                self.full_tip_ylim = (min(list(y_tip) + [0, foam_height]), max(list(y_tip) + [0, foam_height]))

        # Simulation parameters
        current_pos = {'x': 0.0, 'y': 0.0, 'z': 0.0, 'a': 0.0}
        sim_time = 0.0
        rapid_feedrate = config.RAPID_FEEDRATE

        for move in moves:
            dx = move['x'] - current_pos['x']
            dy = move['y'] - current_pos['y']
            dz = move['z'] - current_pos['z']
            da = move['a'] - current_pos['a']
            dist = math.sqrt(dx**2 + dy**2 + dz**2 + da**2)

            if dist > 0:
                if move['type'] == 'G1' and move['f']:
                    speed = move['f']
                else:
                    speed = rapid_feedrate
                time_taken = (dist / speed) * 60  # speed in units/min, time in seconds
            else:
                time_taken = 0.0

            sim_time += time_taken

            # Determine action
            if move['type'] == 'G1':
                action = "Cutting"
            elif move['z'] > current_pos['z']:
                action = "Retracting"
            else:
                action = "Rapid move"

            line = f"Timestamp: {sim_time:.2f}s - {action} to XY({move['x']:.2f}, {move['y']:.2f}) AZ({move['a']:.2f}, {move['z']:.2f})"
            is_cutting = move['type'] == 'G1'
            self.log_entries.append((sim_time, line, is_cutting))

            current_pos = {'x': move['x'], 'y': move['y'], 'z': move['z'], 'a': move['a']}

        # Start timer
        self.start_time = time.time()
        self.state = 'running'
        self.timer = QTimer()
        self.timer.timeout.connect(self.update_simulation)
        self.timer.start(50)  # update every 50ms

    def stop_simulation(self):
        if self.timer:
            self.timer.stop()
        self.state = 'stopped'
        self.on_simulation_end()

    def update_simulation(self):
        if self.state != 'running' or self.index >= len(self.log_entries):
            self.stop_simulation()
            return
        elapsed = (time.time() - self.start_time) * self.scale
        updated = False
        while self.index < len(self.log_entries) and self.log_entries[self.index][0] <= elapsed:
            self.on_log_update(self.log_entries[self.index][1])
            self.index += 1
            updated = True
        if updated:
            self.on_plot_update(self.points[:self.index])
        if self.index >= len(self.log_entries):
            self.stop_simulation()