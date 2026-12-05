import json
from pathlib import Path

DEFAULT_CONFIG = {
    "trigger_key": "shift",
    "process_name": "cs2.exe",
    "window_title": "Counter-Strike 2",
    "active_delay": 0.03,
    "idle_delay": 0.1,
    "focus_delay": 0.2,
    "error_retry_delay": 0.5,
    "max_errors_before_reconnect": 10,
    "shot_delay_min": 0.01,
    "shot_delay_max": 0.03,
    "release_delay_min": 0.01,
    "release_delay_max": 0.05,
    "request_timeout": 10,
}

NUMERIC_FIELDS = (
    "active_delay",
    "idle_delay",
    "focus_delay",
    "error_retry_delay",
    "shot_delay_min",
    "shot_delay_max",
    "release_delay_min",
    "release_delay_max",
    "request_timeout",
)


def validate_config(config):
    if not isinstance(config.get("trigger_key"), str) or not config["trigger_key"].strip():
        raise ValueError("trigger_key must be a non-empty string")

    for field in ("process_name", "window_title"):
        if not isinstance(config.get(field), str) or not config[field].strip():
            raise ValueError(f"{field} must be a non-empty string")

    for field in NUMERIC_FIELDS:
        value = config.get(field)
        if isinstance(value, bool) or not isinstance(value, (int, float)) or value <= 0:
            raise ValueError(f"{field} must be a positive number")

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


def load_config(path="config.json"):
    config = DEFAULT_CONFIG.copy()
    path = Path(path)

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
