"""Roblox-compatible Win32 DirectInput keyboard & mouse automation helpers."""

from __future__ import annotations

import ctypes
import time
from ctypes import wintypes
from typing import Optional, Tuple

user32 = ctypes.windll.user32
kernel32 = ctypes.windll.kernel32

# Windows power management flags for SetThreadExecutionState
ES_CONTINUOUS = 0x80000000
ES_SYSTEM_REQUIRED = 0x00000001
ES_DISPLAY_REQUIRED = 0x00000002

# Enable per-monitor DPI awareness so pixel coordinates always match physical screen coordinates
try:
    # DPI_AWARENESS_CONTEXT_PER_MONITOR_AWARE_V2 = -4
    user32.SetProcessDpiAwarenessContext(ctypes.c_void_p(-4))
except Exception:
    try:
        user32.SetProcessDPIAware()
    except Exception:
        pass

INPUT_MOUSE = 0
INPUT_KEYBOARD = 1

KEYEVENTF_EXTENDEDKEY = 0x0001
KEYEVENTF_KEYUP = 0x0002
KEYEVENTF_SCANCODE = 0x0008

MOUSEEVENTF_MOVE = 0x0001
MOUSEEVENTF_LEFTDOWN = 0x0002
MOUSEEVENTF_LEFTUP = 0x0004
MOUSEEVENTF_WHEEL = 0x0800
WHEEL_DELTA = 120

# DirectInput hardware scan codes
SCAN_CODES = {
    "esc": 0x01,
    "w": 0x11,
    "e": 0x12,
    "a": 0x1E,
    "s": 0x1F,
    "d": 0x20,
    "space": 0x39,
    "enter": 0x1C,
    "f11": 0x57,
    "left": 0x4B,
    "right": 0x4D,
}
EXTENDED_KEYS = {"left", "right"}

# Virtual-key codes for global hotkeys & walk path recording
VK_F8 = 0x77
VK_F9 = 0x78
VK_F10 = 0x79
VK_W = 0x57
VK_A = 0x41
VK_S = 0x53
VK_D = 0x44
VK_SPACE = 0x20
VK_LEFT = 0x25
VK_RIGHT = 0x27


class MOUSEINPUT(ctypes.Structure):
    _fields_ = [
        ("dx", wintypes.LONG),
        ("dy", wintypes.LONG),
        ("mouseData", wintypes.DWORD),
        ("dwFlags", wintypes.DWORD),
        ("time", wintypes.DWORD),
        ("dwExtraInfo", ctypes.POINTER(wintypes.ULONG)),
    ]


class KEYBDINPUT(ctypes.Structure):
    _fields_ = [
        ("wVk", wintypes.WORD),
        ("wScan", wintypes.WORD),
        ("dwFlags", wintypes.DWORD),
        ("time", wintypes.DWORD),
        ("dwExtraInfo", ctypes.POINTER(wintypes.ULONG)),
    ]


class HARDWAREINPUT(ctypes.Structure):
    _fields_ = [
        ("uMsg", wintypes.DWORD),
        ("wParamL", wintypes.WORD),
        ("wParamH", wintypes.WORD),
    ]


class _INPUT_UNION(ctypes.Union):
    _fields_ = [
        ("mi", MOUSEINPUT),
        ("ki", KEYBDINPUT),
        ("hi", HARDWAREINPUT),
    ]


class INPUT(ctypes.Structure):
    _anonymous_ = ("_union",)
    _fields_ = [
        ("type", wintypes.DWORD),
        ("_union", _INPUT_UNION),
    ]


def _send_input(*inputs: INPUT) -> None:
    arr = (INPUT * len(inputs))(*inputs)
    user32.SendInput(len(inputs), ctypes.byref(arr), ctypes.sizeof(INPUT))


def key_down(key: str) -> None:
    """Hold down a key using DirectInput hardware scan codes."""
    k = key.lower()
    scan = SCAN_CODES[k]
    flags = KEYEVENTF_SCANCODE | (KEYEVENTF_EXTENDEDKEY if k in EXTENDED_KEYS else 0)
    extra = ctypes.pointer(wintypes.ULONG(0))
    ev = INPUT(type=INPUT_KEYBOARD)
    ev.ki = KEYBDINPUT(wVk=0, wScan=scan, dwFlags=flags, time=0, dwExtraInfo=extra)
    _send_input(ev)


def key_up(key: str) -> None:
    """Release a held key using DirectInput hardware scan codes."""
    k = key.lower()
    scan = SCAN_CODES[k]
    flags = KEYEVENTF_SCANCODE | KEYEVENTF_KEYUP | (KEYEVENTF_EXTENDEDKEY if k in EXTENDED_KEYS else 0)
    extra = ctypes.pointer(wintypes.ULONG(0))
    ev = INPUT(type=INPUT_KEYBOARD)
    ev.ki = KEYBDINPUT(wVk=0, wScan=scan, dwFlags=flags, time=0, dwExtraInfo=extra)
    _send_input(ev)


def release_movement_keys() -> None:
    """Safety release for all movement keys so a key can never stay stuck down."""
    for k in ("w", "a", "s", "d", "space", "left", "right"):
        try:
            key_up(k)
        except Exception:
            pass


def press_key(key: str, hold_sec: float = 0.08) -> None:
    """Press and release a key using hardware scan codes (works natively in Roblox)."""
    key_down(key)
    time.sleep(hold_sec)
    key_up(key)


def move_mouse(x: int, y: int, roblox_hover_fix: bool = True) -> None:
    """Move cursor to (x, y) and apply tiny relative wiggle so Roblox UI registers hover."""
    user32.SetCursorPos(int(x), int(y))
    if roblox_hover_fix:
        extra = ctypes.pointer(wintypes.ULONG(0))
        m1 = INPUT(type=INPUT_MOUSE)
        m1.mi = MOUSEINPUT(dx=2, dy=0, mouseData=0, dwFlags=MOUSEEVENTF_MOVE, time=0, dwExtraInfo=extra)
        m2 = INPUT(type=INPUT_MOUSE)
        m2.mi = MOUSEINPUT(dx=-2, dy=0, mouseData=0, dwFlags=MOUSEEVENTF_MOVE, time=0, dwExtraInfo=extra)
        time.sleep(0.015)
        _send_input(m1)
        time.sleep(0.02)
        _send_input(m2)


def click_at(x: int, y: int, hold_sec: float = 0.045, pre_delay: float = 0.035) -> None:
    """Click at absolute screen coordinates (x, y) reliably inside Roblox."""
    move_mouse(x, y, roblox_hover_fix=True)
    time.sleep(pre_delay)

    extra = ctypes.pointer(wintypes.ULONG(0))
    down = INPUT(type=INPUT_MOUSE)
    down.mi = MOUSEINPUT(dx=0, dy=0, mouseData=0, dwFlags=MOUSEEVENTF_LEFTDOWN, time=0, dwExtraInfo=extra)
    up = INPUT(type=INPUT_MOUSE)
    up.mi = MOUSEINPUT(dx=0, dy=0, mouseData=0, dwFlags=MOUSEEVENTF_LEFTUP, time=0, dwExtraInfo=extra)

    _send_input(down)
    time.sleep(hold_sec)
    _send_input(up)


def fast_left_click(hold_sec: float = 0.008) -> None:
    """Instant ultra-low-latency left click at current cursor position (for timing wheel QTE)."""
    extra = ctypes.pointer(wintypes.ULONG(0))
    down = INPUT(type=INPUT_MOUSE)
    down.mi = MOUSEINPUT(dx=0, dy=0, mouseData=0, dwFlags=MOUSEEVENTF_LEFTDOWN, time=0, dwExtraInfo=extra)
    up = INPUT(type=INPUT_MOUSE)
    up.mi = MOUSEINPUT(dx=0, dy=0, mouseData=0, dwFlags=MOUSEEVENTF_LEFTUP, time=0, dwExtraInfo=extra)

    _send_input(down)
    time.sleep(hold_sec)
    _send_input(up)


def scroll_wheel(notches: int, step_delay: float = 0.035) -> None:
    """Scroll mouse wheel vertically (negative = zoom camera OUT in Roblox, positive = zoom IN)."""
    if notches == 0:
        return
    direction = 1 if notches > 0 else -1
    delta = wintypes.DWORD((direction * WHEEL_DELTA) & 0xFFFFFFFF)
    extra = ctypes.pointer(wintypes.ULONG(0))
    for _ in range(abs(int(notches))):
        ev = INPUT(type=INPUT_MOUSE)
        ev.mi = MOUSEINPUT(dx=0, dy=0, mouseData=delta, dwFlags=MOUSEEVENTF_WHEEL, time=0, dwExtraInfo=extra)
        _send_input(ev)
        time.sleep(step_delay)


def get_screen_size() -> Tuple[int, int]:
    """Return primary screen (width, height) in physical pixels."""
    return int(user32.GetSystemMetrics(0)), int(user32.GetSystemMetrics(1))


PROCESS_QUERY_LIMITED_INFORMATION = 0x1000
ROBLOX_PROCESS_NAMES = {"robloxplayerbeta.exe", "windows10universal.exe", "roblox.exe"}

kernel32.OpenProcess.argtypes = [wintypes.DWORD, wintypes.BOOL, wintypes.DWORD]
kernel32.OpenProcess.restype = wintypes.HANDLE
kernel32.QueryFullProcessImageNameW.argtypes = [
    wintypes.HANDLE,
    wintypes.DWORD,
    wintypes.LPWSTR,
    ctypes.POINTER(wintypes.DWORD),
]
kernel32.QueryFullProcessImageNameW.restype = wintypes.BOOL
kernel32.CloseHandle.argtypes = [wintypes.HANDLE]
kernel32.CloseHandle.restype = wintypes.BOOL


def _get_hwnd_process_name(hwnd: int) -> str:
    """Return lowercase executable basename owning `hwnd`, or empty string on failure."""
    pid = wintypes.DWORD(0)
    user32.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
    if not pid.value:
        return ""
    hproc = kernel32.OpenProcess(PROCESS_QUERY_LIMITED_INFORMATION, False, pid.value)
    if not hproc:
        return ""
    try:
        size = wintypes.DWORD(512)
        buf = ctypes.create_unicode_buffer(size.value)
        if kernel32.QueryFullProcessImageNameW(hproc, 0, buf, ctypes.byref(size)):
            full = buf.value
            slash = max(full.rfind("\\"), full.rfind("/"))
            return full[slash + 1 :].lower() if slash >= 0 else full.lower()
        return ""
    finally:
        kernel32.CloseHandle(hproc)


def find_roblox_hwnd() -> Optional[int]:
    """Return HWND of the real visible Roblox Player window (never a browser tab named 'Roblox - Opera/Chrome')."""
    result: list[int] = []

    @ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)
    def enum_cb(hwnd: int, _lparam: int) -> bool:
        if not user32.IsWindowVisible(hwnd):
            return True
        length = user32.GetWindowTextLengthW(hwnd)
        if length <= 0:
            return True
        buf = ctypes.create_unicode_buffer(length + 1)
        user32.GetWindowTextW(hwnd, buf, length + 1)
        title = buf.value.strip()
        if title == "Roblox" or title.startswith("Roblox "):
            proc_name = _get_hwnd_process_name(hwnd)
            if proc_name in ROBLOX_PROCESS_NAMES:
                result.append(hwnd)
                return False
        return True

    user32.EnumWindows(enum_cb, 0)
    return result[0] if result else None


def get_roblox_rect() -> Tuple[int, int, int, int]:
    """
    Return (left, top, width, height) of the Roblox client area in screen coordinates.
    Falls back to the full primary monitor if Roblox isn't detected or is minimized.
    """
    hwnd = find_roblox_hwnd()
    if hwnd and not user32.IsIconic(hwnd):
        rect = wintypes.RECT()
        if user32.GetClientRect(hwnd, ctypes.byref(rect)):
            pt = wintypes.POINT(0, 0)
            user32.ClientToScreen(hwnd, ctypes.byref(pt))
            w = rect.right - rect.left
            h = rect.bottom - rect.top
            if w >= 320 and h >= 240:
                return int(pt.x), int(pt.y), int(w), int(h)
    sw, sh = get_screen_size()
    return 0, 0, sw, sh


def is_roblox_foreground() -> bool:
    hwnd = find_roblox_hwnd()
    if not hwnd:
        return False
    return user32.GetForegroundWindow() == hwnd


def focus_roblox_window() -> bool:
    """Reliably bring the Roblox window to the foreground (bypasses Windows background focus lock)."""
    hwnd = find_roblox_hwnd()
    if not hwnd:
        return False
    if user32.IsIconic(hwnd):
        user32.ShowWindow(hwnd, 9)  # SW_RESTORE
    if user32.GetForegroundWindow() == hwnd:
        return True

    # AttachThreadInput trick allows reliably transferring foreground focus to Roblox
    fg_hwnd = user32.GetForegroundWindow()
    cur_tid = kernel32.GetCurrentThreadId()
    fg_tid = user32.GetWindowThreadProcessId(fg_hwnd, None) if fg_hwnd else 0
    tgt_tid = user32.GetWindowThreadProcessId(hwnd, None)

    attached_fg = False
    attached_tgt = False
    try:
        if fg_tid and fg_tid != cur_tid:
            attached_fg = bool(user32.AttachThreadInput(cur_tid, fg_tid, True))
        if tgt_tid and tgt_tid != cur_tid:
            attached_tgt = bool(user32.AttachThreadInput(cur_tid, tgt_tid, True))

        user32.BringWindowToTop(hwnd)
        user32.SetForegroundWindow(hwnd)
        user32.SetFocus(hwnd)
    except Exception:
        try:
            user32.SetForegroundWindow(hwnd)
        except Exception:
            pass
    finally:
        if attached_tgt:
            user32.AttachThreadInput(cur_tid, tgt_tid, False)
        if attached_fg:
            user32.AttachThreadInput(cur_tid, fg_tid, False)

    time.sleep(0.18)
    return user32.GetForegroundWindow() == hwnd


def is_vk_down(vk_code: int) -> bool:
    """Return True if the specified virtual key is currently pressed."""
    return bool(user32.GetAsyncKeyState(vk_code) & 0x8000)


def prevent_sleep(enable: bool) -> bool:
    """
    Prevent Windows from turning off the display or entering sleep while the bot is running.
    Pass enable=False when the bot stops to restore normal Windows power settings.
    """
    flags = (ES_CONTINUOUS | ES_SYSTEM_REQUIRED | ES_DISPLAY_REQUIRED) if enable else ES_CONTINUOUS
    try:
        res = kernel32.SetThreadExecutionState(wintypes.DWORD(flags))
        return res != 0
    except Exception:
        return False
