import json
import sys
import tempfile
import types
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

requests_stub = types.ModuleType("requests")


class RequestException(Exception):
    pass


requests_stub.RequestException = RequestException
requests_stub.get = lambda *args, **kwargs: None
sys.modules["requests"] = requests_stub

import offsets


class OffsetTests(unittest.TestCase):
    def make_client(self):
        client = offsets.Client.__new__(offsets.Client)
        client.offsets = {"client.dll": {"dwEntityList": 123, "bad": "x"}}
        client.clientdll = {
            "client.dll": {"classes": {"C_BaseEntity": {"fields": {"m_iHealth": 45}}}}
        }
        return client

    def test_offset_lookup(self):
        client = self.make_client()
        self.assertEqual(client.offset("dwEntityList"), 123)
        with self.assertRaises(KeyError):
            client.offset("missing")
        with self.assertRaises(TypeError):
            client.offset("bad")

    def test_field_lookup(self):
        client = self.make_client()
        self.assertEqual(client.get("C_BaseEntity", "m_iHealth"), 45)
        with self.assertRaises(KeyError):
            client.get("C_BaseEntity", "missing")

    def test_try_get_returns_zero_on_missing(self):
        client = self.make_client()
        self.assertEqual(client.try_get("C_BaseEntity", "m_iHealth"), 45)
        self.assertEqual(client.try_get("C_BaseEntity", "missing"), 0)
        self.assertEqual(client.try_get("Nope", "missing"), 0)

    def test_cache_roundtrip(self):
        client = self.make_client()
        with tempfile.TemporaryDirectory() as temp_dir:
            client.cache_path = Path(temp_dir) / "cache.json"
            client._write_cache(client.offsets, client.clientdll)
            data = json.loads(client.cache_path.read_text(encoding="utf-8"))
            self.assertIsInstance(data["ts"], int)
            self.assertEqual(client._read_cache(), (client.offsets, client.clientdll))

    def test_stale_cache_warns_but_returns(self):
        client = self.make_client()
        with tempfile.TemporaryDirectory() as temp_dir:
            client.cache_path = Path(temp_dir) / "cache.json"
            payload = {
                "offsets": client.offsets,
                "client_dll": client.clientdll,
                "ts": 1,
            }
            client.cache_path.write_text(json.dumps(payload), encoding="utf-8")
            with self.assertLogs(level="WARNING"):
                result = client._read_cache()
            self.assertEqual(result, (client.offsets, client.clientdll))

    def test_validate_payload_requires_schema(self):
        valid_offsets = {"client.dll": {"dwEntityList": 1, "dwLocalPlayerPawn": 2}}
        valid_clientdll = {
            "client.dll": {
                "classes": {
                    "C_CSPlayerPawn": {"fields": {"m_iIDEntIndex": 3}},
                    "C_BaseEntity": {"fields": {"m_iTeamNum": 4, "m_iHealth": 5}},
                }
            }
        }
        offsets.Client._validate_payload(valid_offsets, valid_clientdll)
        with self.assertRaises(ValueError):
            offsets.Client._validate_payload({}, {})

    def test_fetch_uses_timeout(self):
        calls = []

        class Response:
            def raise_for_status(self):
                pass

            def json(self):
                return {"ok": True}

        def fake_get(url, timeout):
            calls.append((url, timeout))
            return Response()

        client = self.make_client()
        client.timeout = 7
        original_get = offsets.requests.get
        offsets.requests.get = fake_get
        try:
            self.assertEqual(client._fetch_json("https://example.test"), {"ok": True})
        finally:
            offsets.requests.get = original_get
        self.assertEqual(calls, [("https://example.test", 7)])


if __name__ == "__main__":
    unittest.main()
