import json
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from config import DEFAULT_CONFIG, load_config


class ConfigTests(unittest.TestCase):
    def test_missing_file_uses_defaults(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            config = load_config(Path(temp_dir) / "missing.json")
        self.assertEqual(config, DEFAULT_CONFIG)

    def test_valid_override(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            path = Path(temp_dir) / "config.json"
            path.write_text(json.dumps({"trigger_key": "ctrl"}), encoding="utf-8")
            config = load_config(path)
        self.assertEqual(config["trigger_key"], "ctrl")
        self.assertEqual(config["idle_delay"], DEFAULT_CONFIG["idle_delay"])

    def test_unknown_key_fails(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            path = Path(temp_dir) / "config.json"
            path.write_text(json.dumps({"unknown": True}), encoding="utf-8")
            with self.assertRaises(ValueError):
                load_config(path)

    def test_invalid_delay_fails(self):
        config = DEFAULT_CONFIG.copy()
        config["shot_delay_max"] = 0
        with tempfile.TemporaryDirectory() as temp_dir:
            path = Path(temp_dir) / "config.json"
            path.write_text(json.dumps(config), encoding="utf-8")
            with self.assertRaises(ValueError):
                load_config(path)


if __name__ == "__main__":
    unittest.main()
