"""Lightweight Roblox session monitor & optional Private Server launcher (auto-walk removed)."""

from __future__ import annotations

import glob
import os
import re
import subprocess
import threading
import time
import urllib.parse
from dataclasses import dataclass
from typing import Callable, Optional, Tuple

import input_win32 as inp

# Intentionally blank for public open-source distribution — users enter their own optional URL in Settings.
DEFAULT_PRIVATE_SERVER_URL = ""
BLUE_LOCK_PLACE_ID = "132767904294856"


@dataclass
class RobloxSessionInfo:
    log_path: str
    job_id: str
    place_id: str
    server_ip: str
    join_timestamp_utc: str
    disconnected_after_join: bool = False


_JOIN_RE = re.compile(
    r"^(\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2})\.\d+Z.*?!\s*Joining game '([^']+)' place (\d+) at ([\d\.]+)"
)


def get_latest_roblox_session() -> Optional[RobloxSessionInfo]:
    """Read the latest active Roblox Player log to inspect current JobId, PlaceId, and disconnect state."""
    log_dir = os.path.join(os.environ.get("LOCALAPPDATA", ""), "Roblox", "logs")
    if not os.path.isdir(log_dir):
        return None
    files = sorted(
        (f for f in glob.glob(os.path.join(log_dir, "*Player*.log")) if "CrashHandler" not in f),
        key=os.path.getmtime,
        reverse=True,
    )
    for fpath in files[:4]:
        try:
            with open(fpath, "r", encoding="utf-8", errors="ignore") as fh:
                lines = fh.readlines()
        except Exception:
            continue
        last_join: Optional[Tuple[int, re.Match]] = None
        for idx, line in enumerate(lines):
            m = _JOIN_RE.match(line)
            if m:
                last_join = (idx, m)
        if last_join is not None:
            j_idx, jm = last_join
            disconnected = False
            for tail in lines[j_idx + 1 :]:
                if (
                    "Client:Disconnect" in tail
                    or "shutDown: (stage:UGCGame)" in tail
                    or "Closing connection to " in tail
                ):
                    disconnected = True
            return RobloxSessionInfo(
                log_path=fpath,
                job_id=jm.group(2),
                place_id=jm.group(3),
                server_ip=jm.group(4),
                join_timestamp_utc=jm.group(1),
                disconnected_after_join=disconnected,
            )
    return None


def build_direct_roblox_uri(server_url: str) -> Optional[str]:
    """Convert a roblox.com/share?code=...&type=Server URL into a direct roblox:// deep link."""
    url = server_url.strip()
    if not url:
        return None
    if url.lower().startswith("roblox://"):
        return url
    try:
        parsed = urllib.parse.urlparse(url)
        qs = urllib.parse.parse_qs(parsed.query)
        code = (qs.get("code") or [""])[0].strip()
        stype = (qs.get("type") or ["Server"])[0].strip()
        if code:
            return f"roblox://navigation/share_links?code={code}&type={stype}"
    except Exception:
        pass
    return None


def kill_roblox_client() -> None:
    """Force-close any existing/stuck RobloxPlayerBeta.exe processes cleanly."""
    try:
        subprocess.run(
            ["taskkill", "/IM", "RobloxPlayerBeta.exe", "/F"],
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
            timeout=5,
        )
    except Exception:
        pass


def launch_private_server(
    server_url: str,
    log_fn: Callable[[str], None],
    stop_event: Optional[threading.Event] = None,
    timeout_sec: float = 55.0,
) -> Optional[RobloxSessionInfo]:
    """Launch the user-configured Private Server URL directly via Roblox protocol handler."""
    url = (server_url or "").strip()
    if not url:
        log_fn("Private Server URL boş — otomatik yeniden bağlanma atlandı.")
        return None

    direct_uri = build_direct_roblox_uri(url)
    target = direct_uri or url

    prev_sess = get_latest_roblox_session()
    prev_ts = prev_sess.join_timestamp_utc if prev_sess else ""

    kill_roblox_client()
    time.sleep(1.5)

    log_fn(f"Özel sunucu başlatılıyor: {url}")
    try:
        os.startfile(target)  # type: ignore[attr-defined]
    except Exception as exc:
        log_fn(f"HATA: Özel sunucu açılamadı: {exc}")
        return None

    deadline = time.time() + timeout_sec
    while time.time() < deadline:
        if stop_event and stop_event.is_set():
            return None
        sess = get_latest_roblox_session()
        if (
            sess is not None
            and not sess.disconnected_after_join
            and sess.join_timestamp_utc != prev_ts
            and inp.find_roblox_hwnd()
        ):
            log_fn(f"Sunucuya bağlanıldı! (Place: {sess.place_id}, Job: {sess.job_id[:8]}...)")
            time.sleep(3.0)
            inp.focus_roblox_window()
            return sess
        time.sleep(1.0)

    log_fn("UYARI: Roblox sunucusuna giriş zaman aşımına uğradı.")
    return None
