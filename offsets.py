import json
import logging
import os
import time
from pathlib import Path

import requests

OFFSETS_URL = "https://raw.githubusercontent.com/a2x/cs2-dumper/main/output/offsets.json"
CLIENT_DLL_URL = "https://raw.githubusercontent.com/a2x/cs2-dumper/main/output/client_dll.json"
REQUIRED_OFFSETS = ("dwEntityList", "dwLocalPlayerPawn")
REQUIRED_FIELDS = (
    ("C_CSPlayerPawn", "m_iIDEntIndex"),
    ("C_BaseEntity", "m_iTeamNum"),
    ("C_BaseEntity", "m_iHealth"),
)
CACHE_MAX_AGE = 7 * 24 * 3600


def default_cache_path():
    local_app_data = os.environ.get("LOCALAPPDATA")
    if local_app_data:
        return Path(local_app_data) / "CS2TriggerBot" / "offsets-cache.json"
    return Path.home() / ".cs2_triggerbot_offsets_cache.json"


class Client:
    def __init__(self, timeout=10, cache_path=None):
        self.timeout = timeout
        self.cache_path = Path(cache_path) if cache_path else default_cache_path()
        self.offsets, self.clientdll = self._load_all()

    def _fetch_json(self, url):
        response = requests.get(url, timeout=self.timeout)
        response.raise_for_status()
        data = response.json()
        if not isinstance(data, dict):
            raise ValueError(f"Invalid JSON object from {url}")
        return data

    def _load_all(self):
        try:
            offsets = self._fetch_json(OFFSETS_URL)
            clientdll = self._fetch_json(CLIENT_DLL_URL)
            self._validate_payload(offsets, clientdll)
        except (requests.RequestException, ValueError) as exc:
            cached = self._read_cache()
            if cached:
                self._validate_payload(*cached)
                logging.warning("Using cached offsets because download failed: %s", exc)
                return cached
            raise RuntimeError(f"Unable to get offsets: {exc}") from exc

        self._write_cache(offsets, clientdll)
        return offsets, clientdll

    @staticmethod
    def _validate_payload(offsets, clientdll):
        client_offsets = offsets.get("client.dll")
        if not isinstance(client_offsets, dict):
            raise ValueError("Missing client.dll offsets")

        client_dll_data = clientdll.get("client.dll")
        classes = client_dll_data.get("classes") if isinstance(client_dll_data, dict) else None
        if not isinstance(classes, dict):
            raise ValueError("Missing client.dll classes")

        try:
            for name in REQUIRED_OFFSETS:
                Client._validated_int(client_offsets.get(name), f"Offset {name}")

            for class_name, field_name in REQUIRED_FIELDS:
                class_data = classes.get(class_name)
                fields = class_data.get("fields") if isinstance(class_data, dict) else None
                value = fields.get(field_name) if isinstance(fields, dict) else None
                Client._validated_int(value, f"Field {class_name}.{field_name}")
        except TypeError as exc:
            raise ValueError(str(exc)) from exc

    def _read_cache(self):
        try:
            data = json.loads(self.cache_path.read_text(encoding="utf-8"))
        except (FileNotFoundError, OSError, json.JSONDecodeError):
            return None

        if not isinstance(data, dict):
            return None

        offsets = data.get("offsets")
        clientdll = data.get("client_dll")
        if not (isinstance(offsets, dict) and isinstance(clientdll, dict)):
            return None

        ts = data.get("ts")
        if isinstance(ts, (int, float)) and not isinstance(ts, bool):
            if time.time() - ts > CACHE_MAX_AGE:
                logging.warning("Offset cache eski, indirme basarisiz")
        return offsets, clientdll

    def _write_cache(self, offsets, clientdll):
        payload = {"offsets": offsets, "client_dll": clientdll, "ts": int(time.time())}
        try:
            self.cache_path.parent.mkdir(parents=True, exist_ok=True)
            self.cache_path.write_text(json.dumps(payload), encoding="utf-8")
        except OSError as exc:
            logging.warning("Unable to write offsets cache: %s", exc)

    @staticmethod
    def _validated_int(value, description):
        if isinstance(value, bool) or not isinstance(value, int):
            raise TypeError(f"{description} must be an integer")
        return value

    def offset(self, name):
        try:
            value = self.offsets["client.dll"][name]
        except KeyError as exc:
            raise KeyError(f"Offset {name} not found") from exc
        return self._validated_int(value, f"Offset {name}")

    def get(self, class_name, field_name):
        try:
            value = self.clientdll["client.dll"]["classes"][class_name]["fields"][field_name]
        except KeyError as exc:
            raise KeyError(f"Field {class_name}.{field_name} not found") from exc
        return self._validated_int(value, f"Field {class_name}.{field_name}")

    def try_get(self, class_name, field_name):
        try:
            return self.get(class_name, field_name)
        except (KeyError, TypeError):
            return 0
