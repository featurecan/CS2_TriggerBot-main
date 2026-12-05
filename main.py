# Made by im-razvan - CS2 TriggerBot W/O Memory Writing
import logging
import time
from random import uniform

import keyboard
import pymem
import pymem.process
from pynput.mouse import Button, Controller
from win32gui import GetForegroundWindow, GetWindowText

from config import load_config
from offsets import Client

mouse = Controller()


def attach_process(process_name):
    pm = pymem.Pymem(process_name)
    try:
        module = pymem.process.module_from_name(pm.process_handle, "client.dll")
    except Exception:
        close_process(pm)
        raise
    if module is None:
        close_process(pm)
        raise RuntimeError("client.dll module not found")
    return pm, module.lpBaseOfDll


def close_process(pm):
    try:
        pm.close_process()
    except Exception as exc:
        logging.debug("Unable to close process handle: %s", exc)


def load_offsets(client):
    return {
        "dwEntityList": client.offset("dwEntityList"),
        "dwLocalPlayerPawn": client.offset("dwLocalPlayerPawn"),
        "m_iIDEntIndex": client.get("C_CSPlayerPawn", "m_iIDEntIndex"),
        "m_iTeamNum": client.get("C_BaseEntity", "m_iTeamNum"),
        "m_iHealth": client.get("C_BaseEntity", "m_iHealth"),
    }


def enemy_in_crosshair(pm, client_base, offsets):
    player = pm.read_longlong(client_base + offsets["dwLocalPlayerPawn"])
    if not player:
        return False

    entity_id = pm.read_int(player + offsets["m_iIDEntIndex"])
    if entity_id <= 0:
        return False

    entity_list = pm.read_longlong(client_base + offsets["dwEntityList"])
    if not entity_list:
        return False

    entity_entry = pm.read_longlong(entity_list + 0x8 * (entity_id >> 9) + 0x10)
    if not entity_entry:
        return False

    entity = pm.read_longlong(entity_entry + 120 * (entity_id & 0x1FF))
    if not entity:
        return False

    entity_team = pm.read_int(entity + offsets["m_iTeamNum"])
    player_team = pm.read_int(player + offsets["m_iTeamNum"])
    if entity_team == player_team:
        return False

    return pm.read_int(entity + offsets["m_iHealth"]) > 0


def click_mouse(config):
    time.sleep(uniform(config["shot_delay_min"], config["shot_delay_max"]))
    mouse.press(Button.left)
    try:
        time.sleep(uniform(config["release_delay_min"], config["release_delay_max"]))
    finally:
        mouse.release(Button.left)


def main():
    logging.basicConfig(level=logging.INFO, format="%(levelname)s: %(message)s")

    try:
        config = load_config()
    except ValueError as exc:
        logging.error("%s", exc)
        return 1

    try:
        keyboard.is_pressed(config["trigger_key"])
    except Exception as exc:
        logging.error("Invalid trigger_key %r: %s", config["trigger_key"], exc)
        return 1

    try:
        offset_client = Client(timeout=config["request_timeout"])
        offsets = load_offsets(offset_client)
    except (RuntimeError, ValueError, KeyError, TypeError) as exc:
        logging.error("Unable to load offsets: %s", exc)
        return 1

    try:
        pm, client_base = attach_process(config["process_name"])
    except Exception as exc:
        logging.error("Open Counter-Strike 2 before starting the bot. (%s)", exc)
        return 1

    print(f"[-] TriggerBot started.\n[-] Trigger key: {config['trigger_key'].upper()}")
    consecutive_errors = 0

    try:
        while True:
            try:
                if GetWindowText(GetForegroundWindow()) != config["window_title"]:
                    time.sleep(config["focus_delay"])
                    continue

                if keyboard.is_pressed(config["trigger_key"]):
                    if enemy_in_crosshair(pm, client_base, offsets):
                        click_mouse(config)
                    time.sleep(config["active_delay"])
                else:
                    time.sleep(config["idle_delay"])

                consecutive_errors = 0
            except KeyboardInterrupt:
                print("\n[-] TriggerBot stopped.")
                break
            except Exception as exc:
                consecutive_errors += 1
                logging.warning(
                    "Memory error %d/%d: %s",
                    consecutive_errors,
                    config["max_errors_before_reconnect"],
                    exc,
                )
                time.sleep(config["error_retry_delay"])

                if consecutive_errors >= config["max_errors_before_reconnect"]:
                    close_process(pm)
                    try:
                        pm, client_base = attach_process(config["process_name"])
                    except Exception as reconnect_error:
                        logging.warning("Reattach failed: %s", reconnect_error)
                    else:
                        logging.info("Reattached to %s", config["process_name"])
                        consecutive_errors = 0
    finally:
        close_process(pm)

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
