"""Overlay ESP: transparent always-on-top window over CS2, reads-only.

Requires CS2 in windowed or borderless-fullscreen mode.
"""
import ctypes
import ctypes.wintypes as wt
import math
import struct
import sys
import threading
import time
import tkinter as tk

from offsets import Client
import winapi
import main
import config as cfg

BANNER = r"""
  ____      _      _   _       _____ ____  ____
 / ___|    / \    | \ | |     | ____/ ___||  _ \
| |       / _ \   |  \| |     |  _| \___ \| |_) |
| |___   / ___ \  | |\  |     | |___ ___) |  __/
 \____| /_/   \_\ |_| \_|     |_____|____/|_|

        [ CAN ESP ]
"""

GWL_EXSTYLE = -20
WS_EX_LAYERED = 0x00080000
WS_EX_TRANSPARENT = 0x00000020
WS_EX_TOPMOST = 0x00000008
WS_EX_NOACTIVATE = 0x08000000
LWA_COLORKEY = 0x00000001
HWND_TOPMOST = -1
SWP_NOSIZE = 0x0001
SWP_NOMOVE = 0x0002
ESP_TITLE = "CAN_ESP_OVERLAY"

user32 = ctypes.windll.user32
user32.GetClientRect.argtypes = [wt.HWND, ctypes.POINTER(wt.RECT)]
user32.ClientToScreen.argtypes = [wt.HWND, ctypes.POINTER(wt.POINT)]

REFRESH_MS = 16
SCAN_HZ = 60
BOX_HEIGHT = 74.0
TITLE = "Counter-Strike 2"


def read_vec3(pm, addr):
    return struct.unpack("fff", pm.read_bytes(addr, 12))


def read_view_matrix(pm, base, offs):
    va = offs.get("dwViewMatrix")
    if not va:
        return None
    return struct.unpack("16f", pm.read_bytes(base + va, 64))


def world_to_screen(m, x, y, z, w, h):
    cx = m[0] * x + m[1] * y + m[2] * z + m[3]
    cy = m[4] * x + m[5] * y + m[6] * z + m[7]
    cw = m[12] * x + m[13] * y + m[14] * z + m[15]
    if cw < 0.001:
        return None
    return (w * 0.5 * (1 + cx / cw), h * 0.5 * (1 - cy / cw))


def game_window():
    hwnd = user32.FindWindowW(None, TITLE)
    if not hwnd:
        return None
    rect = wt.RECT()
    user32.GetClientRect(hwnd, ctypes.byref(rect))
    pt = wt.POINT(0, 0)
    user32.ClientToScreen(hwnd, ctypes.byref(pt))
    return pt.x, pt.y, rect.right - rect.left, rect.bottom - rect.top


_cache = {"players": {}, "rejected": set()}


def scan_players(pm, elist, offs):
    hp_off = offs["m_iHealth"]
    team_off = offs["m_iTeamNum"]
    node_off = offs["m_pGameSceneNode"]
    vec_off = offs["m_vecAbsOrigin"]
    cache = _cache["players"]
    rejected = _cache["rejected"]
    seen = set()

    for chunk in range(64):
        entry = pm.read_longlong(elist + 8 * chunk + 0x10)
        if not main._valid_ptr(entry):
            continue
        try:
            buf = pm.read_bytes(entry, 112 * 512)
        except Exception:
            continue
        for i in range(512):
            ent = struct.unpack_from("<q", buf, 112 * i)[0]
            if not main._valid_ptr(ent) or ent in rejected:
                continue
            seen.add(ent)
            if ent not in cache:
                try:
                    hp = pm.read_int(ent + hp_off)
                    team = pm.read_uchar(ent + team_off)
                    if not (0 < hp <= 300 and team in (2, 3)):
                        rejected.add(ent)
                        continue
                    cache[ent] = team
                except Exception:
                    rejected.add(ent)

    out = []
    for ent in list(cache):
        if ent not in seen:
            del cache[ent]
            continue
        try:
            hp = pm.read_int(ent + hp_off)
            if not (0 < hp <= 300):
                continue
            node = pm.read_longlong(ent + node_off)
            if not main._valid_ptr(node):
                continue
            out.append((cache[ent], hp, read_vec3(pm, node + vec_off)))
        except Exception:
            del cache[ent]
    return out


class Overlay(tk.Tk):
    def __init__(self, state, toggle_vk):
        super().__init__()
        self.state = state
        self.toggle_vk = toggle_vk
        self.visible = True
        self._toggle_was_down = False
        self.title(ESP_TITLE)
        self.overrideredirect(True)
        self.configure(bg="black")
        self.attributes("-topmost", True)
        self.canvas = tk.Canvas(self, bg="black", highlightthickness=0)
        self.canvas.pack(fill="both", expand=True)
        self._make_transparent()
        self._track_window()
        self.after(REFRESH_MS, self._tick)

    def _poll_toggle(self):
        down = winapi.key_down(self.toggle_vk)
        if down and not self._toggle_was_down:
            self.visible = not self.visible
            print(f"[-] ESP {'ON' if self.visible else 'OFF'}", flush=True)
            if self.visible:
                self.deiconify()
            else:
                self.withdraw()
        self._toggle_was_down = down

    def _make_transparent(self):
        hwnd = user32.FindWindowW(None, ESP_TITLE)
        if hwnd:
            style = user32.GetWindowLongW(hwnd, GWL_EXSTYLE)
            user32.SetWindowLongW(hwnd, GWL_EXSTYLE,
                                  style | WS_EX_LAYERED | WS_EX_TRANSPARENT
                                  | WS_EX_TOPMOST | WS_EX_NOACTIVATE)
        try:
            self.attributes("-transparentcolor", "black")
        except tk.TclError:
            user32.SetLayeredWindowAttributes(hwnd, 0, 0, LWA_COLORKEY)

    def _track_window(self):
        geo = game_window()
        if geo:
            x, y, w, h = geo
            cur = (x, y, w, h)
            if cur != getattr(self, "_last_geo", None):
                self._last_geo = cur
                self.geometry(f"{w}x{h}+{x}+{y}")
                self._make_transparent()
            self.state["size"] = (w, h)
            self.state["win_ok"] = True
        else:
            self.state["win_ok"] = False
        self.after(500, self._track_window)

    def _tick(self):
        self._poll_toggle()
        c = self.canvas
        c.delete("all")
        snap = dict(self.state)
        if not snap.get("win_ok"):
            c.create_text(20, 20, anchor="nw", fill="white",
                          text="CS2 window not found")
        else:
            w, h = snap.get("size", (0, 0))
            m = snap.get("matrix")
            my_team = snap.get("team", 0)
            for team, hp, (x, y, z) in snap.get("players", []):
                feet = world_to_screen(m, x, y, z, w, h) if m else None
                head = world_to_screen(m, x, y, z + BOX_HEIGHT, w, h) if m else None
                if not feet or not head:
                    continue
                bh = feet[1] - head[1]
                if bh <= 4:
                    continue
                bw = bh / 2.4
                x1, y1 = head[0] - bw / 2, head[1]
                x2, y2 = head[0] + bw / 2, feet[1]
                color = "#ff3333" if team != my_team else "#3399ff"
                c.create_rectangle(x1, y1, x2, y2, outline=color)
                # hp bar left of box
                frac = min(hp, 100) / 100.0
                c.create_rectangle(x1 - 5, y1, x1 - 3, y2, outline="#003300")
                c.create_rectangle(x1 - 5, y2 - bh * frac, x1 - 3, y2,
                                   fill="#00ff00" if frac > 0.4 else "#ffff00",
                                   outline="")
        self.after(REFRESH_MS, self._tick)


def reader(state, stop):
    import pymem
    import pymem.process

    pm = None
    client_base = 0
    offs = {}
    while not stop.is_set():
        if pm is None:
            try:
                pm = pymem.Pymem("cs2.exe")
                client_base = pymem.process.module_from_name(
                    pm.process_handle, "client.dll").lpBaseOfDll
                offs = main.load_offsets(Client())
            except Exception:
                pm = None
                time.sleep(1.0)
                continue
        try:
            elist = pm.read_longlong(client_base + offs["dwEntityList"])
            pawn = pm.read_longlong(client_base + offs["dwLocalPlayerPawn"])
            if not main._valid_ptr(pawn):
                state["players"] = []
                time.sleep(1.0 / SCAN_HZ)
                continue
            state.update({
                "team": pm.read_uchar(pawn + offs["m_iTeamNum"]),
                "matrix": read_view_matrix(pm, client_base, offs),
                "players": scan_players(pm, elist, offs),
            })
        except Exception:
            pm = None
        time.sleep(1.0 / SCAN_HZ)


def run():
    c = cfg.load_config()
    toggle_vk = winapi.vk_from_name(c["esp_toggle_key"])
    print(BANNER)
    print(f"[-] ESP toggle: {c['esp_toggle_key'].upper()}", flush=True)
    print("[-] ESP ON", flush=True)
    state = {"players": [], "matrix": None, "team": 0, "win_ok": False,
             "size": (0, 0)}
    stop = threading.Event()
    t = threading.Thread(target=reader, args=(state, stop), daemon=True)
    t.start()
    app = Overlay(state, toggle_vk)
    try:
        app.mainloop()
    finally:
        stop.set()


if __name__ == "__main__":
    run()
