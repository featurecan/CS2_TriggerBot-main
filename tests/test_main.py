import sys
import types
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

mouse_calls = []
winapi_stub = types.ModuleType("winapi")
winapi_stub.time_begin = lambda: None
winapi_stub.time_end = lambda: None
winapi_stub.set_high_priority = lambda: None
winapi_stub.key_down = lambda vk: False
winapi_stub.mouse_down = lambda: mouse_calls.append("down")
winapi_stub.mouse_up = lambda: mouse_calls.append("up")
winapi_stub.foreground_title = lambda: ""
winapi_stub.foreground_hwnd = lambda: 0
winapi_stub.find_window = lambda title: 0
winapi_stub.is_admin = lambda: True
_VKS = {"shift": 0x10, "ctrl": 0x11, "f8": 0x77, "f9": 0x78}


def _vk_from_name(name):
    try:
        return _VKS[name.strip().lower()]
    except KeyError:
        raise ValueError(f"Unknown key name: {name!r}") from None


winapi_stub.vk_from_name = _vk_from_name
sys.modules["winapi"] = winapi_stub

process_stub = types.ModuleType("pymem.process")
process_stub.module_from_name = lambda handle, name: None

exception_stub = types.ModuleType("pymem.exception")


class ProcessNotFound(Exception):
    pass


class WinAPIError(Exception):
    def __init__(self, error_code):
        super().__init__(error_code)
        self.error_code = error_code


exception_stub.ProcessNotFound = ProcessNotFound
exception_stub.WinAPIError = WinAPIError

pymem_stub = types.ModuleType("pymem")
pymem_stub.process = process_stub
pymem_stub.exception = exception_stub
pymem_stub.Pymem = object
sys.modules["pymem"] = pymem_stub
sys.modules["pymem.process"] = process_stub
sys.modules["pymem.exception"] = exception_stub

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

    def read_float(self, address):
        return self.values.get(address, 0.0)


def make_config(**overrides):
    config = {
        "check_flash": False,
        "flash_limit": 0.15,
        "check_reload": False,
        "check_ammo": False,
        "scoped_only": False,
        "max_distance": 0.0,
    }
    config.update(overrides)
    return config


class TriggerLogicTests(unittest.TestCase):
    def setUp(self):
        self.offsets = {
            "dwEntityList": 300,
            "dwLocalPlayerPawn": 200,
            "m_iIDEntIndex": 10,
            "m_iTeamNum": 20,
            "m_iHealth": 30,
            "m_bInReload": 0,
            "m_pClippingWeapon": 0,
            "m_iClip1": 0,
            "m_AttributeManager": 0,
            "m_Item": 0,
            "m_iItemDefinitionIndex": 0,
            "m_bIsScoped": 0,
            "m_flFlashDuration": 0,
            "m_pGameSceneNode": 0,
            "m_vecAbsOrigin": 0,
        }
        self.values = {
            1200: 5000,
            5010: 5,
            5020: 1,
            5030: 100,
            1300: 9000,
            9016: 11000,
            11600: 7000,
            7020: 2,
            7030: 100,
        }
        self.config = make_config()

    def check(self):
        return main.enemy_in_crosshair(FakeMemory(self.values), 1000, self.offsets, self.config)

    def test_enemy_in_crosshair(self):
        self.assertTrue(self.check())

    def test_same_team_is_ignored(self):
        self.values[7020] = 1
        self.assertFalse(self.check())

    def test_dead_enemy_is_ignored(self):
        self.values[7030] = 0
        self.assertFalse(self.check())

    def test_missing_entity_is_ignored(self):
        self.values[11600] = 0
        self.assertFalse(self.check())

    def test_dead_player_is_ignored(self):
        self.values[5030] = 0
        self.assertFalse(self.check())

    def test_entity_id_upper_bound(self):
        self.values[5010] = 0x5000
        self.assertFalse(self.check())

    def test_reload_blocks_shot(self):
        self.offsets["m_bInReload"] = 40
        self.values[5040] = 1
        self.config["check_reload"] = True
        self.assertFalse(self.check())

    def test_empty_clip_blocks_shot(self):
        self.offsets["m_pClippingWeapon"] = 50
        self.offsets["m_iClip1"] = 10
        self.values[5050] = 8000
        self.values[8010] = 0
        self.config["check_ammo"] = True
        self.assertFalse(self.check())

    def test_clip_with_ammo_allows_shot(self):
        self.offsets["m_pClippingWeapon"] = 50
        self.offsets["m_iClip1"] = 10
        self.values[5050] = 8000
        self.values[8010] = 30
        self.config["check_ammo"] = True
        self.assertTrue(self.check())

    def test_unscoped_sniper_blocked(self):
        self.offsets["m_pClippingWeapon"] = 50
        self.offsets["m_AttributeManager"] = 100
        self.offsets["m_Item"] = 16
        self.offsets["m_iItemDefinitionIndex"] = 8
        self.offsets["m_bIsScoped"] = 60
        self.values[5050] = 8000
        self.values[8124] = 9
        self.values[5060] = 0
        self.config["scoped_only"] = True
        self.assertFalse(self.check())

    def test_scoped_sniper_allowed(self):
        self.offsets["m_pClippingWeapon"] = 50
        self.offsets["m_AttributeManager"] = 100
        self.offsets["m_Item"] = 16
        self.offsets["m_iItemDefinitionIndex"] = 8
        self.offsets["m_bIsScoped"] = 60
        self.values[5050] = 8000
        self.values[8124] = 9
        self.values[5060] = 1
        self.config["scoped_only"] = True
        self.assertTrue(self.check())

    def test_non_sniper_unaffected_by_scoped_only(self):
        self.offsets["m_pClippingWeapon"] = 50
        self.offsets["m_AttributeManager"] = 100
        self.offsets["m_Item"] = 16
        self.offsets["m_iItemDefinitionIndex"] = 8
        self.offsets["m_bIsScoped"] = 60
        self.values[5050] = 8000
        self.values[8124] = 7
        self.values[5060] = 0
        self.config["scoped_only"] = True
        self.assertTrue(self.check())

    def test_flash_over_limit_blocks(self):
        self.offsets["m_flFlashDuration"] = 70
        self.values[5070] = 0.5
        self.config["check_flash"] = True
        self.assertFalse(self.check())

    def test_distance_over_limit_blocks(self):
        self.offsets["m_pGameSceneNode"] = 80
        self.offsets["m_vecAbsOrigin"] = 200
        self.values[5080] = 9000
        self.values[7080] = 9500
        self.values[9700] = 100.0
        self.config["max_distance"] = 50.0
        self.assertFalse(self.check())

    def test_distance_within_limit_allows(self):
        self.offsets["m_pGameSceneNode"] = 80
        self.offsets["m_vecAbsOrigin"] = 200
        self.values[5080] = 9000
        self.values[7080] = 9500
        self.values[9700] = 10.0
        self.config["max_distance"] = 50.0
        self.assertTrue(self.check())

    def test_disabled_checks_do_not_read(self):
        self.offsets["m_bInReload"] = 40
        self.offsets["m_pClippingWeapon"] = 50
        self.offsets["m_iClip1"] = 10
        self.offsets["m_flFlashDuration"] = 70
        self.values[5040] = 1
        self.values[5050] = 8000
        self.values[8010] = 0
        self.values[5070] = 9.9
        self.assertTrue(self.check())


class DecideTests(unittest.TestCase):
    def setUp(self):
        mouse_calls.clear()
        self.shooter = main.Shooter()

    def press(self):
        self.shooter.arm(0.0, 0.0, 0.01)
        self.shooter.tick(0.0)

    def test_invalid_target_releases(self):
        self.assertEqual(main.decide(False, True, False, self.shooter), "release")

    def test_invalid_target_user_lmb_cancels(self):
        self.assertEqual(main.decide(False, True, True, self.shooter), "cancel")

    def test_invalid_target_our_press_releases(self):
        # pressed=True iken lmb_down bizim enjeksiyonumuz; maske dongude,
        # decide pressed iken release dusmeli
        self.press()
        self.assertEqual(main.decide(False, True, True, self.shooter), "release")

    def test_valid_target_user_lmb_cancels(self):
        self.assertEqual(main.decide(True, True, True, self.shooter), "cancel")

    def test_valid_target_our_press_waits(self):
        self.press()
        action = main.decide(True, True, True, self.shooter)
        self.assertEqual(action, "wait")
        self.assertEqual(mouse_calls, ["down"])
        self.shooter.release()
        self.assertEqual(mouse_calls, ["down", "up"])

    def test_valid_target_free_arms(self):
        self.assertEqual(main.decide(True, True, False, self.shooter), "arm")

    def test_guard_off_ignores_lmb(self):
        self.assertEqual(main.decide(True, False, True, self.shooter), "arm")
        self.assertEqual(main.decide(False, False, True, self.shooter), "release")


class ShooterTests(unittest.TestCase):
    def setUp(self):
        mouse_calls.clear()
        self.shooter = main.Shooter()

    def test_arm_does_not_press(self):
        self.shooter.arm(0.0, 0.01, 0.02)
        self.assertEqual(mouse_calls, [])
        self.assertTrue(self.shooter.busy())

    def test_tick_presses_after_delay(self):
        self.shooter.arm(0.0, 0.01, 0.02)
        self.shooter.tick(0.005)
        self.assertEqual(mouse_calls, [])
        self.shooter.tick(0.011)
        self.assertEqual(mouse_calls, ["down"])

    def test_tick_releases_after_hold(self):
        self.shooter.arm(0.0, 0.01, 0.02)
        self.shooter.tick(0.011)
        self.shooter.tick(0.02)
        self.assertEqual(mouse_calls, ["down"])
        self.shooter.tick(0.032)
        self.assertEqual(mouse_calls, ["down", "up"])
        self.assertFalse(self.shooter.busy())

    def test_hold_mode_stays_pressed(self):
        self.shooter.arm(0.0, 0.0, None)
        self.shooter.tick(0.0)
        self.shooter.tick(10.0)
        self.assertEqual(mouse_calls, ["down"])
        self.assertTrue(self.shooter.busy())
        self.shooter.release()
        self.assertEqual(mouse_calls, ["down", "up"])

    def test_cancel_skips_pending_shot(self):
        self.shooter.arm(0.0, 0.0, 0.01)
        self.shooter.cancel()
        self.shooter.tick(1.0)
        self.assertEqual(mouse_calls, [])
        self.assertFalse(self.shooter.busy())

    def test_cancel_while_pressed_sends_no_up(self):
        self.shooter.arm(0.0, 0.0, 0.01)
        self.shooter.tick(0.0)
        self.shooter.cancel()
        self.shooter.release()
        self.assertEqual(mouse_calls, ["down"])

    def test_release_without_press_is_quiet(self):
        self.shooter.release()
        self.assertEqual(mouse_calls, [])


if __name__ == "__main__":
    unittest.main()
