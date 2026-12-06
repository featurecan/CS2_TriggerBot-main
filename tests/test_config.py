import json
import sys
import tempfile
import types
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

winapi_stub = types.ModuleType("winapi")
_VKS = {"shift": 0x10, "ctrl": 0x11, "f6": 0x75, "f8": 0x77, "f9": 0x78,
        "x": 0x58, "mouse4": 0x05, "alt": 0x12}


def _vk_from_name(name):
    try:
        return _VKS[name.strip().lower()]
    except KeyError:
        raise ValueError(f"Unknown key name: {name!r}") from None


winapi_stub.vk_from_name = _vk_from_name
sys.modules["winapi"] = winapi_stub

from config import DEFAULT_CONFIG, load_config


class ConfigTests(unittest.TestCase):
    def write_config(self, data):
        temp_dir = tempfile.TemporaryDirectory()
        path = Path(temp_dir.name) / "config.json"
        path.write_text(json.dumps(data), encoding="utf-8")
        return temp_dir, path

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

    def test_missing_key_falls_back_to_default(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            path = Path(temp_dir) / "config.json"
            path.write_text(json.dumps({"trigger_key": "x"}), encoding="utf-8")
            config = load_config(path)
        self.assertEqual(config["mode"], "tap")
        self.assertEqual(config["toggle_key"], "f8")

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

    def test_zero_active_delay_allowed(self):
        config = DEFAULT_CONFIG.copy()
        config["active_delay"] = 0
        with tempfile.TemporaryDirectory() as temp_dir:
            path = Path(temp_dir) / "config.json"
            path.write_text(json.dumps(config), encoding="utf-8")
            self.assertEqual(load_config(path)["active_delay"], 0)

    def test_invalid_mode_fails(self):
        config = DEFAULT_CONFIG.copy()
        config["mode"] = "spray"
        with tempfile.TemporaryDirectory() as temp_dir:
            path = Path(temp_dir) / "config.json"
            path.write_text(json.dumps(config), encoding="utf-8")
            with self.assertRaises(ValueError):
                load_config(path)

    def test_invalid_toggle_key_fails(self):
        config = DEFAULT_CONFIG.copy()
        config["toggle_key"] = "nonsense"
        with tempfile.TemporaryDirectory() as temp_dir:
            path = Path(temp_dir) / "config.json"
            path.write_text(json.dumps(config), encoding="utf-8")
            with self.assertRaises(ValueError):
                load_config(path)

    def test_zero_flash_limit_allowed(self):
        config = DEFAULT_CONFIG.copy()
        config["flash_limit"] = 0
        with tempfile.TemporaryDirectory() as temp_dir:
            path = Path(temp_dir) / "config.json"
            path.write_text(json.dumps(config), encoding="utf-8")
            self.assertEqual(load_config(path)["flash_limit"], 0)

    def test_negative_max_distance_fails(self):
        config = DEFAULT_CONFIG.copy()
        config["max_distance"] = -1
        with tempfile.TemporaryDirectory() as temp_dir:
            path = Path(temp_dir) / "config.json"
            path.write_text(json.dumps(config), encoding="utf-8")
            with self.assertRaises(ValueError):
                load_config(path)


if __name__ == "__main__":
    unittest.main()
