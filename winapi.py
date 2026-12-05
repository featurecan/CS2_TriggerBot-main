import ctypes
import logging
from ctypes import wintypes

user32 = ctypes.WinDLL("user32", use_last_error=True)
kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
winmm = ctypes.WinDLL("winmm", use_last_error=True)
shell32 = ctypes.WinDLL("shell32", use_last_error=True)

HIGH_PRIORITY_CLASS = 0x00000080
INPUT_MOUSE = 0
MOUSEEVENTF_MOVE = 0x0001
MOUSEEVENTF_LEFTDOWN = 0x0002
MOUSEEVENTF_LEFTUP = 0x0004


class MOUSEINPUT(ctypes.Structure):
    _fields_ = [
        ("dx", wintypes.LONG),
        ("dy", wintypes.LONG),
        ("mouseData", wintypes.DWORD),
        ("dwFlags", wintypes.DWORD),
        ("time", wintypes.DWORD),
        ("dwExtraInfo", wintypes.LPVOID),
    ]


class _INPUT_UNION(ctypes.Union):
    _fields_ = [("mi", MOUSEINPUT)]


class INPUT(ctypes.Structure):
    _anonymous_ = ("u",)
    _fields_ = [("type", wintypes.DWORD), ("u", _INPUT_UNION)]


user32.SendInput.argtypes = [wintypes.UINT, ctypes.POINTER(INPUT), ctypes.c_int]
user32.SendInput.restype = wintypes.UINT
user32.GetAsyncKeyState.argtypes = [ctypes.c_int]
user32.GetAsyncKeyState.restype = wintypes.SHORT
user32.GetForegroundWindow.restype = wintypes.HWND
user32.GetWindowTextW.argtypes = [wintypes.HWND, wintypes.LPWSTR, ctypes.c_int]
user32.GetWindowTextW.restype = ctypes.c_int
user32.FindWindowW.argtypes = [wintypes.LPCWSTR, wintypes.LPCWSTR]
user32.FindWindowW.restype = wintypes.HWND
kernel32.GetCurrentProcess.restype = wintypes.HANDLE
kernel32.SetPriorityClass.argtypes = [wintypes.HANDLE, wintypes.DWORD]
kernel32.SetPriorityClass.restype = wintypes.BOOL
shell32.IsUserAnAdmin.restype = wintypes.BOOL
winmm.timeBeginPeriod.argtypes = [wintypes.UINT]
winmm.timeEndPeriod.argtypes = [wintypes.UINT]


def time_begin():
    winmm.timeBeginPeriod(1)


def time_end():
    winmm.timeEndPeriod(1)


def set_high_priority():
    kernel32.SetPriorityClass(kernel32.GetCurrentProcess(), HIGH_PRIORITY_CLASS)


def key_down(vk):
    return bool(user32.GetAsyncKeyState(vk) & 0x8000)


_send_blocked_warned = False


def _send_mouse(flag):
    global _send_blocked_warned
    inp = INPUT()
    inp.type = INPUT_MOUSE
    inp.mi.dwFlags = flag
    inp.mi.dwExtraInfo = None
    sent = user32.SendInput(1, ctypes.byref(inp), ctypes.sizeof(inp))
    if sent == 0 and not _send_blocked_warned:
        _send_blocked_warned = True
        logging.warning("SendInput blocked, click not delivered (error %s)", ctypes.get_last_error())


def mouse_down():
    _send_mouse(MOUSEEVENTF_LEFTDOWN)


def mouse_up():
    _send_mouse(MOUSEEVENTF_LEFTUP)


def mouse_move(dx, dy):
    if dx == 0 and dy == 0:
        return
    inp = INPUT()
    inp.type = INPUT_MOUSE
    inp.mi.dwFlags = MOUSEEVENTF_MOVE
    inp.mi.dx = dx
    inp.mi.dy = dy
    inp.mi.dwExtraInfo = None
    user32.SendInput(1, ctypes.byref(inp), ctypes.sizeof(inp))


def foreground_hwnd():
    return user32.GetForegroundWindow()


def find_window(title):
    return user32.FindWindowW(None, title)


def foreground_title():
    buffer = ctypes.create_unicode_buffer(256)
    user32.GetWindowTextW(user32.GetForegroundWindow(), buffer, 256)
    return buffer.value


def is_admin():
    return bool(shell32.IsUserAnAdmin())


_KEY_VKS = {
    "shift": 0x10,
    "ctrl": 0x11,
    "alt": 0x12,
    "space": 0x20,
    "capslock": 0x14,
    "tab": 0x09,
    "x": 0x58,
    "c": 0x43,
    "y": 0x59,
    "v": 0x56,
    "mouse4": 0x05,
    "mouse5": 0x06,
}
_KEY_VKS.update({f"f{i}": 0x70 + i - 1 for i in range(1, 13)})


def vk_from_name(name):
    key = name.strip().lower()
    try:
        return _KEY_VKS[key]
    except KeyError:
        raise ValueError(f"Unknown key name: {name!r}") from None
