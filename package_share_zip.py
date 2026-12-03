"""Verify BlueLockFarmBot.exe and package a clean, zero-personal-data ZIP on the Desktop."""

from __future__ import annotations

import ctypes
import os
import subprocess
import time
import zipfile

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
DIST_DIR = os.path.join(BASE_DIR, "dist", "BlueLockFarmBot")
EXE_PATH = os.path.join(DIST_DIR, "BlueLockFarmBot.exe")
DESKTOP_DIR = os.path.join(os.environ["USERPROFILE"], "Desktop")
ZIP_PATH = os.path.join(DESKTOP_DIR, "BlueLockFarmBot_Paylasim.zip")

EXCLUDE_FILES = {
    "config.json",
    "match_history.json",
    "match_and_rewards_log.txt",
    "match_history.csv",
    "rewards_log.json",
    "rewards_log.txt",
    "disconnect_log.txt",
    "bot_runtime.log",
    "walk_path.json",
    "spawn_memory.json",
    "session_runs.json",
    "session_runs_log.txt",
    "lifetime_stats.json",
    "playtime_rewards_log.txt",
}
EXCLUDE_DIRS = {"rewards_captures", "spawn_snapshots", "__pycache__"}

README_TEXT = """BLUE LOCK FARM BOT v3.0 — OPEN-SOURCE TOURNAMENT AFK BOT (WINDOWS 10/11)
========================================================================

QUICK START (EN):
1. Extract this ZIP archive to a normal folder first (do NOT run directly inside the ZIP).
2. Double-click "BlueLockFarmBot.exe".
   - If Windows SmartScreen pops up: click "More info" -> "Run anyway".
3. Pick your language from the bottom-left 🌐 selector (EN / TR / DE / FR / ES / PT / RU / JA).
4. In Roblox Blue Lock Farm, walk your character onto the field in front of "[E] Tournament".
5. Press F8 to Start / Stop (F9 runs a read-only Screen Test).

HIZLI BAŞLANGIÇ (TR):
1. Bu ZIP dosyasını önce bir klasöre çıkart (ZIP içinden direkt açma).
2. "BlueLockFarmBot.exe" dosyasına çift tıkla ("Ek bilgi" -> "Yine de çalıştır").
3. Sol alttaki 🌐 menüsünden dilini seçebilirsin.
4. Roblox'ta karakterini sahada "[E] Tournament" yazısının önüne kendin götür.
5. F8 ile başlat / durdur (F9 tıklamadan ekran testi yapar).

NOTE / NOT:
- Keep "BlueLockFarmBot.exe" together with the "_internal" folder.
- User logs & rewards are saved safely in %LOCALAPPDATA%\\BlueLockFarmBot.
"""


def _find_bluelock_hwnd() -> int:
    user32 = ctypes.windll.user32
    found = [0]

    @ctypes.WINFUNCTYPE(ctypes.c_bool, ctypes.c_void_p, ctypes.c_void_p)
    def enum_cb(hwnd, _lparam):
        if user32.IsWindowVisible(hwnd):
            n = user32.GetWindowTextLengthW(hwnd)
            if n > 0:
                buf = ctypes.create_unicode_buffer(n + 1)
                user32.GetWindowTextW(hwnd, buf, n + 1)
                if buf.value.startswith("Blue Lock Farm"):
                    found[0] = int(hwnd)
                    return False
        return True

    user32.EnumWindows(enum_cb, 0)
    return found[0]


def main() -> None:
    # 1. Verify EXE launches & closes cleanly (language-agnostic window check)
    proc = subprocess.Popen([EXE_PATH])
    hwnd = 0
    for _ in range(100):
        time.sleep(0.2)
        if proc.poll() is not None:
            raise RuntimeError(f"EXE exited early with code {proc.returncode}")
        hwnd = _find_bluelock_hwnd()
        if hwnd:
            break
    assert hwnd, "EXE window did not appear!"
    time.sleep(1.2)
    assert proc.poll() is None, "EXE crashed after startup!"
    ctypes.windll.user32.PostMessageW(hwnd, 0x0010, 0, 0)
    try:
        proc.wait(timeout=6)
    except subprocess.TimeoutExpired:
        ctypes.windll.user32.PostMessageW(hwnd, 0x0010, 0, 0)
        proc.wait(timeout=10)
    print(f"VERIFIED: BlueLockFarmBot.exe launched & exited cleanly (HWND={hwnd}, exit={proc.returncode})")

    # 2. Build clean shareable ZIP on Desktop
    file_count = 0
    with zipfile.ZipFile(ZIP_PATH, "w", compression=zipfile.ZIP_DEFLATED, compresslevel=9) as zf:
        zf.writestr("BlueLockFarmBot/README.txt", README_TEXT.encode("utf-8"))
        for root, dirs, files in os.walk(DIST_DIR):
            dirs[:] = [d for d in dirs if d not in EXCLUDE_DIRS]
            for fn in files:
                if fn in EXCLUDE_FILES:
                    continue
                full = os.path.join(root, fn)
                rel = os.path.relpath(full, DIST_DIR)
                zf.write(full, os.path.join("BlueLockFarmBot", rel))
                file_count += 1

    size_mb = os.path.getsize(ZIP_PATH) / (1024 * 1024)
    print(f"ZIP CREATED: {ZIP_PATH}")
    print(f"Files packed: {file_count + 1} | Size: {size_mb:.2f} MB")


if __name__ == "__main__":
    main()
