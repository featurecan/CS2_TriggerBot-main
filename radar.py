"""Separate-window ESP radar: reads entity positions, draws top-down view."""
import math
import struct
import sys
import threading
import time
import tkinter as tk
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.resolve()))

from offsets import Client
import main

SIZE = 320
RANGE = 2500.0  # world units shown across half the radar
REFRESH_MS = 33
SCAN_HZ = 15


def read_vec3(pm, addr):
    data = pm.read_bytes(addr, 12)
    return struct.unpack("fff", data)


def scan_players(pm, client_base, elist, offs):
    players = []
    for chunk in range(64):
        entry = pm.read_longlong(elist + 8 * chunk + 0x10)
        if not main._valid_ptr(entry):
            continue
        for i in range(512):
            ent = pm.read_longlong(entry + 112 * i)
            if not main._valid_ptr(ent):
                continue
            try:
                hp = pm.read_int(ent + offs["m_iHealth"])
                team = pm.read_uchar(ent + offs["m_iTeamNum"])
                if not (0 < hp <= 300 and team in (2, 3)):
                    continue
                node = pm.read_longlong(ent + offs["m_pGameSceneNode"])
                if not main._valid_ptr(node):
                    continue
                pos = read_vec3(pm, node + offs["m_vecAbsOrigin"])
                players.append((team, pos))
            except Exception:
                continue
    return players


class Radar(tk.Tk):
    def __init__(self, state):
        super().__init__()
        self.state = state
        self.title("Radar")
        self.geometry(f"{SIZE}x{SIZE}+40+40")
        self.attributes("-topmost", True)
        self.configure(bg="black")
        self.canvas = tk.Canvas(self, width=SIZE, height=SIZE,
                                bg="#0a0f0a", highlightthickness=0)
        self.canvas.pack()
        self._draw_static()
        self.after(REFRESH_MS, self._tick)

    def _draw_static(self):
        c = self.canvas
        m = SIZE // 2
        for r in (40, 80, 120, 150):
            c.create_oval(m - r, m - r, m + r, m + r, outline="#123312")
        c.create_line(m, 0, m, SIZE, fill="#123312")
        c.create_line(0, m, SIZE, m, fill="#123312")

    def _tick(self):
        snap = dict(self.state)
        c = self.canvas
        c.delete("dyn")
        self._draw_static()
        m = SIZE // 2
        yaw = math.radians(snap.get("yaw", 0.0))
        ox, oy = snap.get("origin", (0.0, 0.0))
        scale = m / RANGE

        def dot(x, y, color):
            dx = (x - ox) * scale
            dy = (y - oy) * scale
            rx = dx * math.cos(yaw) - dy * math.sin(yaw)
            ry = -(dx * math.sin(yaw) + dy * math.cos(yaw))
            px, py = m + rx, m + ry
            dist = math.hypot(px - m, py - m)
            if dist > m - 6:
                px = m + (px - m) / dist * (m - 6)
                py = m + (py - m) / dist * (m - 6)
            r = 4 if color == "#ff3333" else 3
            c.create_oval(px - r, py - r, px + r, py + r,
                        fill=color, outline="", tags="dyn")

        # self
        c.create_oval(m - 5, m - 5, m + 5, m + 5,
                      fill="#33ff33", outline="", tags="dyn")
        c.create_line(m, m, m, m - 14, fill="#33ff33", width=2, tags="dyn")

        my_team = snap.get("team", 0)
        for team, (x, y, _z) in snap.get("players", []):
            dot(x, y, "#ff3333" if team != my_team else "#3399ff")

        self.after(REFRESH_MS, self._tick)


def reader(state, stop):
    import pymem
    import pymem.process

    pm = None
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
            node = pm.read_longlong(pawn + offs["m_pGameSceneNode"])
            pos = read_vec3(pm, node + offs["m_vecAbsOrigin"]) if main._valid_ptr(node) else (0, 0, 0)
            va = offs.get("dwViewAngles")
            yaw = pm.read_float(client_base + va + 4) if va else 0.0
            state.update({
                "team": pm.read_uchar(pawn + offs["m_iTeamNum"]),
                "origin": (pos[0], pos[1]),
                "yaw": yaw,
                "players": scan_players(pm, client_base, elist, offs),
            })
        except Exception:
            pm = None
        time.sleep(1.0 / SCAN_HZ)


def run():
    state = {"players": [], "yaw": 0.0, "origin": (0.0, 0.0), "team": 0}
    stop = threading.Event()
    t = threading.Thread(target=reader, args=(state, stop), daemon=True)
    t.start()
    app = Radar(state)
    try:
        app.mainloop()
    finally:
        stop.set()


if __name__ == "__main__":
    run()
