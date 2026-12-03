"""Centralized persistent data directory (%LOCALAPPDATA%\\BlueLockFarmBot) so logs & memory never disappear."""

from __future__ import annotations

import json
import os
import shutil
import sys
from typing import Any

APP_FOLDER_NAME = "BlueLockFarmBot"


def atomic_write_json(path: str, payload: Any) -> None:
    """Crash-safe atomic JSON write (temp file -> flush -> fsync -> atomic os.replace)."""
    parent = os.path.dirname(os.path.abspath(path))
    if parent:
        os.makedirs(parent, exist_ok=True)
    tmp_path = f"{path}.tmp.{os.getpid()}"
    try:
        with open(tmp_path, "w", encoding="utf-8") as f:
            json.dump(payload, f, ensure_ascii=False, indent=2)
            f.flush()
            try:
                os.fsync(f.fileno())
            except OSError:
                pass
        os.replace(tmp_path, path)
    except Exception:
        try:
            if os.path.exists(tmp_path):
                os.remove(tmp_path)
        except Exception:
            pass


def append_line_durable(path: str, text: str) -> None:
    """Append text and immediately flush+fsync so os._exit or power loss never loses log lines."""
    parent = os.path.dirname(os.path.abspath(path))
    if parent:
        os.makedirs(parent, exist_ok=True)
    try:
        with open(path, "a", encoding="utf-8") as f:
            f.write(text)
            f.flush()
            try:
                os.fsync(f.fileno())
            except OSError:
                pass
    except Exception:
        pass


def get_exe_dir() -> str:
    if getattr(sys, "frozen", False):
        return os.path.dirname(os.path.abspath(sys.executable))
    return os.path.dirname(os.path.abspath(__file__))


def get_data_dir() -> str:
    """Return persistent %LOCALAPPDATA%\\BlueLockFarmBot directory and migrate any legacy local files once."""
    local_app = os.environ.get("LOCALAPPDATA") or os.path.expanduser("~")
    data_dir = os.path.join(local_app, APP_FOLDER_NAME)
    os.makedirs(data_dir, exist_ok=True)
    _migrate_legacy_files(data_dir)
    return data_dir


_MIGRATED = False


def _migrate_legacy_files(data_dir: str) -> None:
    global _MIGRATED
    if _MIGRATED:
        return
    _MIGRATED = True

    legacy_dir = get_exe_dir()
    if os.path.normcase(os.path.abspath(legacy_dir)) == os.path.normcase(os.path.abspath(data_dir)):
        return

    legacy_files = (
        "config.json",
        "match_history.json",
        "match_and_rewards_log.txt",
        "match_history.csv",
        "rewards_log.json",
        "rewards_log.txt",
        "disconnect_log.txt",
        "bot_runtime.log",
        "walk_path.json",
    )
    for fname in legacy_files:
        src = os.path.join(legacy_dir, fname)
        dst = os.path.join(data_dir, fname)
        if os.path.exists(src) and not os.path.exists(dst):
            try:
                shutil.copy2(src, dst)
            except Exception:
                pass

    src_caps = os.path.join(legacy_dir, "rewards_captures")
    dst_caps = os.path.join(data_dir, "rewards_captures")
    if os.path.isdir(src_caps) and not os.path.exists(dst_caps):
        try:
            shutil.copytree(src_caps, dst_caps)
        except Exception:
            pass
