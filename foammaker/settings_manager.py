"""Settings and project management for FoamCutter application."""
import json
from pathlib import Path
from . import config


class SettingsManager:
    """Handles saving and loading application settings and projects."""

    def __init__(self, settings_file_path: Path, projects_dir: Path):
        """Initialize with paths for settings file and projects directory."""
        self.settings_file = Path(settings_file_path)
        self.projects_dir = Path(projects_dir)
        self.projects_dir.mkdir(exist_ok=True)
        self.current_project_path = None

    def get_default_settings(self) -> dict:
        """Return default settings dictionary."""
        return {
            "airfoil_type": "File-based",
            "naca_code": config.DEFAULT_NACA_CODE,
            "selected_dat": config.DEFAULT_DAT_FILE,
            "feedrate": str(config.DEFAULT_FEEDRATE),
            "wire_length": str(config.DEFAULT_WIRE_LENGTH),
            "root_chord": str(config.DEFAULT_ROOT_CHORD),
            "tip_chord": str(config.DEFAULT_TIP_CHORD),
            "root_thickness_change": str(config.DEFAULT_ROOT_THICKNESS_CHANGE),
            "tip_thickness_change": str(config.DEFAULT_TIP_THICKNESS_CHANGE),
            "span_length": str(config.DEFAULT_SPAN_LENGTH),
            "num_points": str(config.DEFAULT_NUM_POINTS),
            "foam_width": str(config.DEFAULT_FOAM_WIDTH),
            "foam_height": str(config.DEFAULT_FOAM_HEIGHT),
            "foam_depth": str(config.DEFAULT_FOAM_DEPTH),
            "offset_x": str(config.DEFAULT_OFFSET_X),
            "offset_y": str(config.DEFAULT_OFFSET_Y),
            "offset_z": str(config.DEFAULT_OFFSET_Z),
            "offset_a": str(config.DEFAULT_OFFSET_A),
            "kerf": str(config.DEFAULT_KERF),
            "kerf_units": config.DEFAULT_KERF_UNITS,
            "kerf_enable": True,
            "slider_separation": str(config.DEFAULT_SLIDER_SEPARATION),
            "root_offset": str(config.DEFAULT_ROOT_OFFSET),
            "washout": str(config.DEFAULT_TIP_WASHOUT),
            "wing_type": config.DEFAULT_WING_TYPE,
            "cut_mode": config.DEFAULT_CUT_MODE,
            "lightning_holes": "",
            "spars": "",
            "current_project_path": ""
        }

    def save_settings(self, settings_dict: dict):
        """Save settings dictionary to settings file."""
        try:
            with open(self.settings_file, 'w') as f:
                json.dump(settings_dict, f, indent=2)
        except Exception as e:
            raise Exception(f"Error saving settings: {e}")

    def load_settings(self) -> dict:
        """Load settings from file, return defaults if file doesn't exist."""
        if not self.settings_file.exists():
            return self.get_default_settings()
        try:
            with open(self.settings_file, 'r') as f:
                settings = json.load(f)
            # Merge with defaults for any missing keys
            defaults = self.get_default_settings()
            defaults.update(settings)
            self.current_project_path = defaults.get("current_project_path") or None
            return defaults
        except Exception as e:
            raise Exception(f"Error loading settings: {e}")

    def save_project(self, project_dict: dict, name: str):
        """Save project dictionary to projects directory."""
        try:
            project_path = self.projects_dir / f"{name}.json"
            with open(project_path, 'w') as f:
                json.dump(project_dict, f, indent=2)
            self.current_project_path = str(project_path)
        except Exception as e:
            raise Exception(f"Error saving project: {e}")

    def load_project(self, name: str) -> dict:
        """Load project dictionary from projects directory."""
        try:
            project_path = self.projects_dir / f"{name}.json"
            with open(project_path, 'r') as f:
                project = json.load(f)
            self.current_project_path = str(project_path)
            return project
        except FileNotFoundError:
            raise Exception(f"Project '{name}' not found")
        except Exception as e:
            raise Exception(f"Error loading project '{name}': {e}")

    def get_current_project_path(self) -> str:
        """Get current project path."""
        return self.current_project_path

    def set_current_project_path(self, path: str):
        """Set current project path."""
        self.current_project_path = path