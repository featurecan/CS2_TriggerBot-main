import json
import sys
from pathlib import Path

from winapi import vk_from_name


def base_dir():
    if getattr(sys, "frozen", False):
        return Path(sys.executable).parent
    return Path(__file__).parent

DEFAULT_CONFIG = {
    "trigger_key": "shift",
    "process_name": "cs2.exe",
    "window_title": "Counter-Strike 2",
    "mode": "tap",
    "active_delay": 0.03,
    "idle_delay": 0.1,
    "focus_delay": 0.2,
    "error_retry_delay": 0.5,
    "reconnect_delay": 1.0,
    "max_errors_before_reconnect": 10,
    "shot_delay_min": 0.01,
    "shot_delay_max": 0.03,
    "release_delay_min": 0.01,
    "release_delay_max": 0.05,
    "spray_guard": True,
    "scoped_only": False,
    "check_ammo": True,
    "check_reload": True,
    "check_flash": False,
    "check_visibility": False,
    "ping_compensation": False,
    "ping_scale": 1.0,
    "aim_enabled": False,
    "aim_key": "mouse4",
    "aim_visible_only": True,
    "aim_fire_link": True,
    "aim_fire_fov": 3.0,
    "aim_fov": 10.0,
    "aim_smooth": 0.15,
    "aim_eye_height": 64.0,
    "mouse_sensitivity": 1.0,
    "flash_limit": 0.15,
    "max_distance": 4000.0,
    "toggle_key": "f8",
    "exit_key": "f9",
    "esp_toggle_key": "f6",
    "request_timeout": 10,
    "log_file": "triggerbot.log",
}

NUMERIC_FIELDS = (
    "idle_delay",
    "focus_delay",
    "error_retry_delay",
    "reconnect_delay",
    "shot_delay_min",
    "shot_delay_max",
    "release_delay_min",
    "release_delay_max",
    "request_timeout",
)

NON_NEGATIVE_FIELDS = (
    "active_delay",
    "max_distance",
    "flash_limit",
    "ping_scale",
    "aim_fov",
    "aim_fire_fov",
    "aim_smooth",
    "aim_eye_height",
    "mouse_sensitivity",
)

BOOL_FIELDS = (
    "spray_guard",
    "scoped_only",
    "check_ammo",
    "check_reload",
    "check_flash",
    "check_visibility",
    "ping_compensation",
    "aim_enabled",
    "aim_visible_only",
    "aim_fire_link",
)

MODES = ("tap", "hold")


def validate_config(config):
    if not isinstance(config.get("trigger_key"), str) or not config["trigger_key"].strip():
        raise ValueError("trigger_key must be a non-empty string")

    for field in ("process_name", "window_title", "log_file"):
        if not isinstance(config.get(field), str) or not config[field].strip():
            raise ValueError(f"{field} must be a non-empty string")

    for field in ("toggle_key", "exit_key", "aim_key", "esp_toggle_key"):
        value = config.get(field)
        if not isinstance(value, str):
            raise ValueError(f"{field} must be a string")
        try:
            vk_from_name(value)
        except ValueError as exc:
            raise ValueError(f"Invalid {field}: {exc}") from exc

    if config.get("mode") not in MODES:
        raise ValueError(f"mode must be one of {MODES}")

    for field in NUMERIC_FIELDS:
        value = config.get(field)
        if isinstance(value, bool) or not isinstance(value, (int, float)) or value <= 0:
            raise ValueError(f"{field} must be a positive number")

    for field in NON_NEGATIVE_FIELDS:
        value = config.get(field)
        if isinstance(value, bool) or not isinstance(value, (int, float)) or value < 0:
            raise ValueError(f"{field} must be a non-negative number")

    for field in BOOL_FIELDS:
        if not isinstance(config.get(field), bool):
            raise ValueError(f"{field} must be a boolean")

    max_errors = config.get("max_errors_before_reconnect")
    if isinstance(max_errors, bool) or not isinstance(max_errors, int) or max_errors < 1:
        raise ValueError("max_errors_before_reconnect must be a positive integer")

    if config["shot_delay_max"] < config["shot_delay_min"]:
        raise ValueError("shot_delay_max must be greater than or equal to shot_delay_min")

    if config["release_delay_max"] < config["release_delay_min"]:
        raise ValueError("release_delay_max must be greater than or equal to release_delay_min")

    config["trigger_key"] = config["trigger_key"].strip()
    config["process_name"] = config["process_name"].strip()
    config["window_title"] = config["window_title"].strip()

    return config


DEFAULT_CONFIG_PATH = base_dir() / "config.json"


def load_config(path=None):
    config = DEFAULT_CONFIG.copy()
    path = Path(path) if path is not None else DEFAULT_CONFIG_PATH

    if path.exists():
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError) as exc:
            raise ValueError(f"Invalid config file {path}: {exc}") from exc

        if not isinstance(data, dict):
            raise ValueError(f"Config file {path} must contain a JSON object")

        unknown_keys = sorted(set(data) - set(DEFAULT_CONFIG))
        if unknown_keys:
            raise ValueError(f"Unknown config keys: {', '.join(unknown_keys)}")

        config.update(data)

    return validate_config(config)
