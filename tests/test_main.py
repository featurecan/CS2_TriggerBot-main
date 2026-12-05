import sys
import types
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

keyboard_stub = types.ModuleType("keyboard")
keyboard_stub.is_pressed = lambda key: False
sys.modules["keyboard"] = keyboard_stub

process_stub = types.ModuleType("pymem.process")
process_stub.module_from_name = lambda handle, name: None

pymem_stub = types.ModuleType("pymem")
pymem_stub.process = process_stub
pymem_stub.Pymem = object
sys.modules["pymem"] = pymem_stub
sys.modules["pymem.process"] = process_stub

mouse_stub = types.ModuleType("pynput.mouse")
mouse_stub.Button = types.SimpleNamespace(left="left")
mouse_stub.Controller = lambda: types.SimpleNamespace(press=lambda button: None, release=lambda button: None)
pynput_stub = types.ModuleType("pynput")
pynput_stub.mouse = mouse_stub
sys.modules["pynput"] = pynput_stub
sys.modules["pynput.mouse"] = mouse_stub

win32gui_stub = types.ModuleType("win32gui")
win32gui_stub.GetForegroundWindow = lambda: 0
win32gui_stub.GetWindowText = lambda handle: ""
sys.modules["win32gui"] = win32gui_stub

requests_stub = types.ModuleType("requests")
requests_stub.RequestException = Exception
requests_stub.get = lambda *args, **kwargs: None
sys.modules["requests"] = requests_stub

import main


class FakeMemory:
    def __init__(self, values):
        self.values = values

    def read_longlong(self, address):
        return self.values.get(address, 0)

    def read_int(self, address):
        return self.values.get(address, 0)


class TriggerLogicTests(unittest.TestCase):
    def setUp(self):
        self.offsets = {
            "dwEntityList": 300,
            "dwLocalPlayerPawn": 200,
            "m_iIDEntIndex": 10,
            "m_iTeamNum": 20,
            "m_iHealth": 30,
        }
        self.values = {
            1200: 5000,
            5010: 5,
            1300: 9000,
            9016: 11000,
            11600: 7000,
            7020: 2,
            5020: 1,
            7030: 100,
        }

    def test_enemy_in_crosshair(self):
        self.assertTrue(main.enemy_in_crosshair(FakeMemory(self.values), 1000, self.offsets))

    def test_same_team_is_ignored(self):
        self.values[7020] = 1
        self.assertFalse(main.enemy_in_crosshair(FakeMemory(self.values), 1000, self.offsets))

    def test_dead_enemy_is_ignored(self):
        self.values[7030] = 0
        self.assertFalse(main.enemy_in_crosshair(FakeMemory(self.values), 1000, self.offsets))

    def test_missing_entity_is_ignored(self):
        self.values[11600] = 0
        self.assertFalse(main.enemy_in_crosshair(FakeMemory(self.values), 1000, self.offsets))


if __name__ == "__main__":
    unittest.main()
