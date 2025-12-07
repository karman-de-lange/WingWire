import unittest
import tempfile
import json
import shutil
from pathlib import Path
import foammaker.settings_manager as settings_manager


class TestSettingsManager(unittest.TestCase):
    def setUp(self):
        self.temp_dir = tempfile.TemporaryDirectory()
        self.settings_file = Path(self.temp_dir.name) / "settings.json"
        self.projects_dir = Path(self.temp_dir.name) / "projects"
        self.manager = settings_manager.SettingsManager(self.settings_file, self.projects_dir)

    def tearDown(self):
        self.temp_dir.cleanup()

    def test_get_default_settings(self):
        defaults = self.manager.get_default_settings()
        self.assertIsInstance(defaults, dict)
        self.assertIn("airfoil_type", defaults)
        self.assertIn("feedrate", defaults)
        self.assertEqual(defaults["airfoil_type"], "File-based")

    def test_save_and_load_settings(self):
        settings = {"airfoil_type": "NACA", "feedrate": "1000"}
        self.manager.save_settings(settings)

        loaded = self.manager.load_settings()
        self.assertEqual(loaded["airfoil_type"], "NACA")
        self.assertEqual(loaded["feedrate"], "1000")
        # Should include defaults for missing keys
        self.assertIn("foam_width", loaded)

    def test_load_settings_defaults_when_file_missing(self):
        loaded = self.manager.load_settings()
        defaults = self.manager.get_default_settings()
        self.assertEqual(loaded, defaults)

    def test_save_and_load_project(self):
        project = {"name": "Test Project", "settings": {"feedrate": "800"}}
        self.manager.save_project(project, "test_project")

        loaded = self.manager.load_project("test_project")
        self.assertEqual(loaded["name"], "Test Project")
        self.assertEqual(loaded["settings"]["feedrate"], "800")
        self.assertEqual(self.manager.current_project_path, str(self.projects_dir / "test_project.json"))

    def test_load_project_not_found(self):
        with self.assertRaises(Exception) as cm:
            self.manager.load_project("nonexistent")
        self.assertIn("not found", str(cm.exception))

    def test_get_current_project_path(self):
        self.assertIsNone(self.manager.get_current_project_path())
        self.manager.set_current_project_path("/path/to/project.json")
        self.assertEqual(self.manager.get_current_project_path(), "/path/to/project.json")

    # Error conditions
    def test_save_settings_file_error(self):
        # Make settings_file a directory to cause error
        self.settings_file.mkdir()
        with self.assertRaises(Exception) as cm:
            self.manager.save_settings({})
        self.assertIn("Error saving settings", str(cm.exception))

    def test_load_settings_invalid_json(self):
        self.settings_file.write_text("invalid json")
        with self.assertRaises(Exception) as cm:
            self.manager.load_settings()
        self.assertIn("Error loading settings", str(cm.exception))

    def test_save_project_file_error(self):
        # Remove projects_dir and create a file with same name to cause error
        shutil.rmtree(self.projects_dir)
        self.projects_dir.write_text("not a dir")
        with self.assertRaises(Exception) as cm:
            self.manager.save_project({}, "test")
        self.assertIn("Error saving project", str(cm.exception))

    def test_load_project_invalid_json(self):
        project_file = self.projects_dir / "bad.json"
        project_file.write_text("invalid json")
        with self.assertRaises(Exception) as cm:
            self.manager.load_project("bad")
        self.assertIn("Error loading project", str(cm.exception))

    def test_load_settings_with_current_project_path(self):
        settings = self.manager.get_default_settings()
        settings["current_project_path"] = "/some/path.json"
        self.manager.save_settings(settings)

        loaded = self.manager.load_settings()
        self.assertEqual(self.manager.current_project_path, "/some/path.json")


if __name__ == '__main__':
    unittest.main()