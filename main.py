# Made by im-razvan - CS2 TriggerBot W/O Memory Writing
import logging
import math
import struct
import time
from logging.handlers import RotatingFileHandler
from pathlib import Path
from random import uniform

import pymem
import pymem.exception
import pymem.process

import winapi
from config import base_dir, load_config
from offsets import Client

VK_LMB = 0x01
SNIPER_IDS = {9, 40, 11, 38}
OPTIONAL_OFFSETS = (
    "m_bInReload",
    "m_hController",
    "m_iPing",
    "m_modelState",
    "m_angEyeAngles",
    "m_entitySpottedState",
    "m_bSpottedByMask",
    "m_pWeaponServices",
    "m_hActiveWeapon",
    "m_iClip1",
    "m_AttributeManager",
    "m_Item",
    "m_iItemDefinitionIndex",
    "m_bIsScoped",
    "m_flFlashDuration",
    "m_pGameSceneNode",
    "m_vecAbsOrigin",
)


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
    if pm is None:
        return
    try:
        pm.close_process()
    except Exception as exc:
        logging.debug("Unable to close process handle: %s", exc)


def _try_offset(client, name):
    try:
        return client.offset(name)
    except (KeyError, TypeError):
        return 0


def load_offsets(client):
    return {
        "dwEntityList": client.offset("dwEntityList"),
        "dwLocalPlayerPawn": client.offset("dwLocalPlayerPawn"),
        "m_iIDEntIndex": client.get("C_CSPlayerPawn", "m_iIDEntIndex"),
        "m_iTeamNum": client.get("C_BaseEntity", "m_iTeamNum"),
        "m_iHealth": client.get("C_BaseEntity", "m_iHealth"),
        "dwLocalPlayerController": _try_offset(client, "dwLocalPlayerController"),
        "dwViewAngles": _try_offset(client, "dwViewAngles"),
        "dwViewMatrix": _try_offset(client, "dwViewMatrix"),
        "m_hController": client.try_get("C_BasePlayerPawn", "m_hController"),
        "m_iPing": client.try_get("CCSPlayerController", "m_iPing"),
        "m_modelState": client.try_get("CSkeletonInstance", "m_modelState"),
        "m_angEyeAngles": client.try_get("C_CSPlayerPawn", "m_angEyeAngles"),
        "m_entitySpottedState": client.try_get("C_CSPlayerPawnBase", "m_entitySpottedState")
        or client.try_get("C_CSPlayerPawn", "m_entitySpottedState"),
        "m_bSpottedByMask": client.try_get("EntitySpottedState_t", "m_bSpottedByMask"),
        "m_bInReload": client.try_get("C_CSWeaponBase", "m_bInReload")
        or client.try_get("C_CSPlayerPawn", "m_bInReload"),
        "m_pWeaponServices": client.try_get("C_BasePlayerPawn", "m_pWeaponServices"),
        "m_hActiveWeapon": client.try_get("CPlayer_WeaponServices", "m_hActiveWeapon"),
        "m_iClip1": client.try_get("C_BasePlayerWeapon", "m_iClip1"),
        "m_AttributeManager": client.try_get("C_EconEntity", "m_AttributeManager"),
        "m_Item": client.try_get("C_AttributeContainer", "m_Item"),
        "m_iItemDefinitionIndex": client.try_get("C_EconItemView", "m_iItemDefinitionIndex"),
        "m_bIsScoped": client.try_get("C_CSPlayerPawn", "m_bIsScoped"),
        "m_flFlashDuration": client.try_get("C_CSPlayerPawnBase", "m_flFlashDuration")
        or client.try_get("C_CSPlayerPawn", "m_flFlashDuration"),
        "m_pGameSceneNode": client.try_get("C_BaseEntity", "m_pGameSceneNode"),
        "m_vecAbsOrigin": client.try_get("CGameSceneNode", "m_vecAbsOrigin"),
    }


BANNER = r"""
  ____      _      _   _
 / ___|    / \    | \ | |
| |       / _ \   |  \| |
| |___   / ___ \  | |\  |
 \____| /_/   \_\ |_| \_|

   [ CAN TRIGGERBOT ]
"""

_VIS_LOG_TS = {"t": 0.0}
BONE_COUNT = 32
BONE_STRIDE = 32
BONE_ARRAY_PTR = 0x80


def _read_vec3(pm, addr):
    return struct.unpack("fff", pm.read_bytes(addr, 12))


def _norm_angle(a):
    while a > 180.0:
        a -= 360.0
    while a < -180.0:
        a += 360.0
    return a


def _enemy_entities(pm, entity_list, offsets, my_team):
    """Bulk scan — call ~1 Hz. Returns live enemy entity pointers."""
    out = []
    hp_off = offsets["m_iHealth"]
    team_off = offsets["m_iTeamNum"]
    node_off = offsets["m_pGameSceneNode"]
    for chunk in range(64):
        entry = pm.read_longlong(entity_list + 8 * chunk + 0x10)
        if not _valid_ptr(entry):
            continue
        try:
            buf = pm.read_bytes(entry, 112 * 512)
        except Exception:
            continue
        for i in range(512):
            ent = struct.unpack_from("<q", buf, 112 * i)[0]
            if not _valid_ptr(ent):
                continue
            try:
                hp = pm.read_int(ent + hp_off)
                if not (0 < hp <= 300):
                    continue
                if pm.read_int(ent + team_off) == my_team:
                    continue
                node = pm.read_longlong(ent + node_off)
                if _valid_ptr(node):
                    out.append(ent)
            except Exception:
                continue
    return out


def aim_step(pm, offsets, config, enemies, eye_pos, yaw, pitch, slot=-1, dt=0.0167):
    """Move view toward the bone closest to the crosshair. Returns angle error or None."""
    best = None
    ex, ey, ez = eye_pos
    spotted_off = offsets["m_entitySpottedState"]
    mask_off = offsets["m_bSpottedByMask"]
    for ent in enemies:
        try:
            if pm.read_int(ent + offsets["m_iHealth"]) <= 0:
                continue
            if config["aim_visible_only"] and 0 <= slot < 64 \
                    and spotted_off and mask_off:
                mask = pm.read_uint(ent + spotted_off + mask_off + 4 * (slot >> 5))
                if not (mask & (1 << (slot & 31))):
                    continue
            node = pm.read_longlong(ent + offsets["m_pGameSceneNode"])
            if not _valid_ptr(node):
                continue
            bones = pm.read_longlong(node + offsets["m_modelState"] + BONE_ARRAY_PTR)
            if not _valid_ptr(bones):
                continue
            for b in range(BONE_COUNT):
                bx, by, bz = _read_vec3(pm, bones + b * BONE_STRIDE)
                dx, dy, dz = bx - ex, by - ey, bz - ez
                flat = math.sqrt(dx * dx + dy * dy)
                dyaw = _norm_angle(math.degrees(math.atan2(dy, dx)) - yaw)
                dpitch = _norm_angle(-math.degrees(math.atan2(dz, flat)) - pitch)
                score = abs(dyaw) + abs(dpitch)
                if abs(dyaw) <= config["aim_fov"] and (best is None or score < best[0]):
                    best = (score, dyaw, dpitch)
        except Exception:
            continue
    if best is None:
        return None
    _, dyaw, dpitch = best
    sens = config["mouse_sensitivity"] * 0.022
    if dt <= 0 or dt > 0.1:
        dt = 0.0167
    smooth = min(1.0, config["aim_smooth"] * dt / 0.0167)
    winapi.mouse_move(
        int(round(-dyaw / sens * smooth)),
        int(round(dpitch / sens * smooth)),
    )
    return math.hypot(dyaw, dpitch)


def _local_slot(pm, player, offsets):
    ctrl_off = offsets["m_hController"]
    if not ctrl_off:
        return -1
    return (pm.read_int(player + ctrl_off) & 0x7FFF) - 1


def _trace(trace, key, value):
    if trace is not None:
        trace[key] = value


def _valid_ptr(value):
    return 0x1000000000 <= value <= 0x00007FFFFFFFFFFF


def _entity_at(pm, entity_list, index, trace=None, key="entity"):
    entry = pm.read_longlong(entity_list + 0x8 * (index >> 9) + 0x10)
    _trace(trace, key + "_entry", entry)
    if not _valid_ptr(entry):
        return 0
    entity = pm.read_longlong(entry + 112 * (index & 0x1FF))
    _trace(trace, key, entity)
    return entity


def enemy_in_crosshair(pm, client_base, offsets, config, trace=None):
    if trace is not None:
        trace.clear()

    player = pm.read_longlong(client_base + offsets["dwLocalPlayerPawn"])
    _trace(trace, "player", player)
    if not _valid_ptr(player):
        return False

    if pm.read_int(player + offsets["m_iHealth"]) <= 0:
        return False

    entity_list = pm.read_longlong(client_base + offsets["dwEntityList"])
    _trace(trace, "entity_list", entity_list)
    if not _valid_ptr(entity_list):
        return False

    flash_off = offsets["m_flFlashDuration"]
    if config["check_flash"] and flash_off:
        if pm.read_float(player + flash_off) > config["flash_limit"]:
            return False

    weapon = 0
    services_off = offsets["m_pWeaponServices"]
    handle_off = offsets["m_hActiveWeapon"]
    want_weapon = config["check_ammo"] or config["check_reload"] or config["scoped_only"]
    if want_weapon and services_off and handle_off:
        services = pm.read_longlong(player + services_off)
        _trace(trace, "weapon_services", services)
        if _valid_ptr(services):
            handle = pm.read_int(services + handle_off)
            weapon_idx = handle & 0x7FFF
            _trace(trace, "weapon_idx", weapon_idx)
            if 0 < weapon_idx < 0x4000:
                weapon = _entity_at(pm, entity_list, weapon_idx, trace, "weapon")
    if not _valid_ptr(weapon):
        weapon = 0

    if weapon and config["check_reload"] and offsets["m_bInReload"]:
        if pm.read_int(weapon + offsets["m_bInReload"]):
            return False

    if weapon and config["check_ammo"] and offsets["m_iClip1"]:
        if pm.read_int(weapon + offsets["m_iClip1"]) == 0:
            return False

    if weapon and config["scoped_only"]:
        attr_off = offsets["m_AttributeManager"]
        item_off = offsets["m_Item"]
        defidx_off = offsets["m_iItemDefinitionIndex"]
        scoped_off = offsets["m_bIsScoped"]
        if attr_off and item_off and defidx_off and scoped_off:
            weapon_id = pm.read_int(weapon + attr_off + item_off + defidx_off)
            if weapon_id in SNIPER_IDS and not pm.read_int(player + scoped_off):
                return False

    entity_id = pm.read_int(player + offsets["m_iIDEntIndex"])
    _trace(trace, "entity_id", entity_id)
    if entity_id <= 0 or entity_id >= 0x4000:
        return False

    entity = _entity_at(pm, entity_list, entity_id, trace)
    if not _valid_ptr(entity):
        return False

    entity_team = pm.read_int(entity + offsets["m_iTeamNum"])
    player_team = pm.read_int(player + offsets["m_iTeamNum"])
    if entity_team == player_team:
        return False

    if pm.read_int(entity + offsets["m_iHealth"]) <= 0:
        return False

    spotted_off = offsets["m_entitySpottedState"]
    mask_off = offsets["m_bSpottedByMask"]
    if config["check_visibility"] and spotted_off and mask_off:
        slot = _local_slot(pm, player, offsets)
        if 0 <= slot < 64:
            mask_base = entity + spotted_off + mask_off
            mask = pm.read_uint(mask_base + 4 * (slot >> 5))
            now = time.monotonic()
            if now - _VIS_LOG_TS["t"] >= 1.0:
                _VIS_LOG_TS["t"] = now
                logging.info("spotted slot=%d mask=0x%08x", slot, mask)
            if not (mask & (1 << (slot & 31))):
                return False

    node_off = offsets["m_pGameSceneNode"]
    vec_off = offsets["m_vecAbsOrigin"]
    if config["max_distance"] > 0 and node_off and vec_off:
        player_node = pm.read_longlong(player + node_off)
        entity_node = pm.read_longlong(entity + node_off)
        _trace(trace, "player_node", player_node)
        _trace(trace, "entity_node", entity_node)
        if _valid_ptr(player_node) and _valid_ptr(entity_node):
            dx = pm.read_float(player_node + vec_off) - pm.read_float(entity_node + vec_off)
            dy = pm.read_float(player_node + vec_off + 4) - pm.read_float(entity_node + vec_off + 4)
            dz = pm.read_float(player_node + vec_off + 8) - pm.read_float(entity_node + vec_off + 8)
            if dx * dx + dy * dy + dz * dz > config["max_distance"] ** 2:
                return False

    return True


def decide(target_valid, spray_guard, lmb_down, shooter):
    if not target_valid:
        if shooter.pressed:
            return "release"
        if shooter.press_at is not None:
            return "cancel"
        return "wait"
    if spray_guard and lmb_down and not shooter.pressed:
        return "cancel"
    if shooter.busy():
        return "wait"
    return "arm"


class Shooter:
    def __init__(self):
        self.press_at = None
        self.release_at = None
        self.hold = None
        self.pressed = False

    def arm(self, now, delay, hold):
        self.press_at = now + delay
        self.hold = hold

    def tick(self, now):
        if self.press_at is not None and now >= self.press_at:
            winapi.mouse_down()
            self.pressed = True
            self.press_at = None
            self.release_at = None if self.hold is None else now + self.hold
        if self.pressed and self.release_at is not None and now >= self.release_at:
            winapi.mouse_up()
            self.pressed = False
            self.release_at = None

    def busy(self):
        return self.pressed or self.press_at is not None

    def cancel(self):
        # up bilerek gonderilmiyor; kullanicinin fiziksel birakisi bekleniyor
        self.press_at = None
        self.release_at = None
        self.pressed = False

    def release(self):
        self.press_at = None
        self.release_at = None
        if self.pressed:
            winapi.mouse_up()
            self.pressed = False


def setup_logging(config):
    log_path = Path(config["log_file"])
    if not log_path.is_absolute():
        log_path = base_dir() / log_path
    file_handler = RotatingFileHandler(
        log_path, maxBytes=1_000_000, backupCount=3, encoding="utf-8"
    )
    file_handler.setFormatter(logging.Formatter("%(asctime)s %(levelname)s: %(message)s"))
    console = logging.StreamHandler()
    console.setFormatter(logging.Formatter("%(levelname)s: %(message)s"))
    logging.basicConfig(level=logging.INFO, handlers=[file_handler, console])


def main():
    try:
        config = load_config()
    except ValueError as exc:
        logging.basicConfig(level=logging.INFO, format="%(levelname)s: %(message)s")
        logging.error("%s", exc)
        return 1

    setup_logging(config)

    if not winapi.is_admin():
        logging.error("Yonetici olarak calistir")
        return 1

    try:
        trigger_vk = winapi.vk_from_name(config["trigger_key"])
        toggle_vk = winapi.vk_from_name(config["toggle_key"])
        exit_vk = winapi.vk_from_name(config["exit_key"])
        aim_vk = winapi.vk_from_name(config["aim_key"])
    except ValueError as exc:
        logging.error("%s", exc)
        return 1

    try:
        offset_client = Client(timeout=config["request_timeout"])
        offsets = load_offsets(offset_client)
    except (RuntimeError, ValueError, KeyError, TypeError) as exc:
        logging.error("Unable to load offsets: %s", exc)
        return 1

    missing = [name for name in OPTIONAL_OFFSETS if not offsets[name]]
    if missing:
        logging.info("Inactive optional offsets: %s", ", ".join(missing))
    if config["check_visibility"]:
        logging.info("check_visibility enabled")

    pm = None
    client_base = 0
    try:
        pm, client_base = attach_process(config["process_name"])
    except pymem.exception.WinAPIError as exc:
        if getattr(exc, "error_code", None) == 5:
            logging.error("Yonetici olarak calistir")
            return 1
        logging.warning("Attach failed: %s", exc)
    except Exception as exc:
        logging.warning("CS2 acik degil veya hazir degil, bekleniyor: %s", exc)

    game_hwnd = winapi.find_window(config["window_title"])

    print(BANNER)
    print(
        f"[-] Trigger key: {config['trigger_key'].upper()}"
        f"  Aim key: {config['aim_key'].upper()}\n"
        f"[-] Toggle: {config['toggle_key'].upper()}  Exit: {config['exit_key'].upper()}"
    )
    shooter = Shooter()
    consecutive_errors = 0
    hwnd_misses = 0
    trace = {}
    enabled = True
    toggle_was_down = False
    last_error = {"key": None, "ts": 0.0}
    ping_ms = 0.0
    ping_ts = 0.0
    enemies = []
    enemies_ts = 0.0
    aim_last = 0.0

    def warn_once(key, message):
        now = time.monotonic()
        if key != last_error["key"] or now - last_error["ts"] >= 1.0:
            logging.warning("%s", message)
            last_error["key"] = key
            last_error["ts"] = now

    winapi.time_begin()
    winapi.set_high_priority()
    try:
        while True:
            try:
                now = time.perf_counter()

                if winapi.key_down(exit_vk):
                    break

                toggle_down = winapi.key_down(toggle_vk)
                if toggle_down and not toggle_was_down:
                    enabled = not enabled
                    logging.info("TriggerBot %s", "ON" if enabled else "OFF")
                    if not enabled:
                        shooter.release()
                toggle_was_down = toggle_down

                if not enabled:
                    time.sleep(config["idle_delay"])
                    continue

                if not game_hwnd:
                    game_hwnd = winapi.find_window(config["window_title"])
                    if game_hwnd:
                        hwnd_misses = 0
                    else:
                        hwnd_misses += 1
                        if hwnd_misses == 10:
                            logging.warning("window %r not found", config["window_title"])

                if winapi.foreground_hwnd() != game_hwnd:
                    shooter.release()
                    time.sleep(config["focus_delay"])
                    continue

                shooter.tick(now)

                if pm is None:
                    try:
                        pm, client_base = attach_process(config["process_name"])
                    except Exception as exc:
                        warn_once(f"attach:{exc}", f"Reattach failed: {exc}")
                        time.sleep(config["reconnect_delay"])
                    else:
                        logging.info("Reattached to %s", config["process_name"])
                        shooter.release()
                        game_hwnd = 0
                        consecutive_errors = 0
                    continue

                aim_angle = None
                if config["aim_enabled"] and winapi.key_down(aim_vk):
                    player = pm.read_longlong(client_base + offsets["dwLocalPlayerPawn"])
                    entity_list = pm.read_longlong(client_base + offsets["dwEntityList"])
                    if _valid_ptr(player) and _valid_ptr(entity_list):
                        if now - enemies_ts >= 1.0:
                            enemies_ts = now
                            my_team = pm.read_int(player + offsets["m_iTeamNum"])
                            enemies = _enemy_entities(pm, entity_list, offsets, my_team)
                        pnode = pm.read_longlong(player + offsets["m_pGameSceneNode"])
                        ang_off = offsets["m_angEyeAngles"]
                        if _valid_ptr(pnode) and ang_off:
                            ex, ey, ez = _read_vec3(pm, pnode + offsets["m_vecAbsOrigin"])
                            pitch = pm.read_float(player + ang_off)
                            yaw = pm.read_float(player + ang_off + 4)
                            slot = _local_slot(pm, player, offsets) \
                                if config["aim_visible_only"] else -1
                            aim_angle = aim_step(pm, offsets, config, enemies,
                                     (ex, ey, ez + config["aim_eye_height"]),
                                     yaw, pitch, slot,
                                     now - aim_last)
                            aim_last = now

                if not winapi.key_down(trigger_vk):
                    shooter.release()
                    time.sleep(config["idle_delay"])
                    continue

                target_valid = enemy_in_crosshair(pm, client_base, offsets, config, trace)
                if not target_valid and config["aim_fire_link"] \
                        and aim_angle is not None \
                        and aim_angle <= config["aim_fire_fov"]:
                    target_valid = True
                lmb_down = bool(config["spray_guard"] and winapi.key_down(VK_LMB))
                action = decide(target_valid, config["spray_guard"], lmb_down, shooter)
                if action == "release":
                    shooter.release()
                elif action == "cancel":
                    shooter.cancel()
                elif action == "arm":
                    if config["ping_compensation"] and offsets.get("m_iPing") \
                            and now - ping_ts >= 1.0:
                        ping_ts = now
                        ctrl = pm.read_longlong(
                            client_base + offsets["dwLocalPlayerController"])
                        if _valid_ptr(ctrl):
                            ping_ms = pm.read_uint(ctrl + offsets["m_iPing"])
                    delay = uniform(config["shot_delay_min"], config["shot_delay_max"])
                    if config["ping_compensation"]:
                        delay = max(0.0, delay - ping_ms * config["ping_scale"] / 1000.0)
                    hold = None
                    if config["mode"] == "tap":
                        hold = uniform(config["release_delay_min"], config["release_delay_max"])
                    shooter.arm(now, delay, hold)

                if not shooter.busy():
                    time.sleep(config["active_delay"])

                consecutive_errors = 0
            except KeyboardInterrupt:
                print("\n[-] TriggerBot stopped.")
                break
            except Exception as exc:
                shooter.release()
                consecutive_errors += 1
                warn_once(
                    f"{type(exc).__name__}:{exc}",
                    "Memory error %d/%d: %s chain=%s"
                    % (consecutive_errors, config["max_errors_before_reconnect"], exc, trace),
                )
                time.sleep(config["error_retry_delay"])

                if consecutive_errors >= config["max_errors_before_reconnect"]:
                    close_process(pm)
                    pm = None
                    client_base = 0
                    consecutive_errors = 0
    finally:
        shooter.release()
        close_process(pm)
        winapi.time_end()

    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except SystemExit:
        raise
    except BaseException:
        import traceback
        from config import base_dir
        (base_dir() / "crash.log").write_text(traceback.format_exc())
        raise
