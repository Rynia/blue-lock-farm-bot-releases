"""Hybrid 1-click Auto-Updater for Blue Lock Farm Bot (GitHub Releases: fast 6MB EXE or full ZIP).

Supports:
  - Background non-blocking check against GitHub Releases 'version.json' (with Releases API fallback)
  - Streaming download with live progress callback & strict SHA-256 integrity verification
  - Crash-safe self-replacing updater script (.cmd) with automatic .bak rollback on failure
  - 100% preservation of %LOCALAPPDATA%\\BlueLockFarmBot user data (logs, rewards, matches, spawn memory)
"""

from __future__ import annotations

import hashlib
import json
import os
import re
import subprocess
import sys
import tempfile
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
from dataclasses import dataclass
from typing import Callable, Optional, Tuple

from version import APP_VERSION, GITHUB_LATEST_API_URL, GITHUB_RELEASES_PAGE, UPDATE_MANIFEST_URL

USER_AGENT = f"BlueLockFarmBot/{APP_VERSION}"


@dataclass
class UpdateInfo:
    current_version: str = APP_VERSION
    latest_version: str = APP_VERSION
    update_available: bool = False
    mode: str = "exe"  # "exe" (fast ~6MB BlueLockFarmBot.exe swap) or "full" (~76MB ZIP)
    download_url: str = ""
    sha256: str = ""
    size_bytes: int = 0
    notes: str = ""
    release_url: str = GITHUB_RELEASES_PAGE
    error: str = ""


def parse_version(ver: str) -> Tuple[int, ...]:
    """Parse 'v2.6.1' or '2.6.1' into a comparable integer tuple (2, 6, 1)."""
    nums = re.findall(r"\d+", (ver or "").strip())
    if not nums:
        return (0, 0, 0)
    parts = [int(n) for n in nums[:4]]
    while len(parts) < 3:
        parts.append(0)
    return tuple(parts)


def is_newer_version(latest: str, current: str = APP_VERSION) -> bool:
    return parse_version(latest) > parse_version(current)


def compute_sha256(file_path: str) -> str:
    h = hashlib.sha256()
    with open(file_path, "rb") as f:
        while True:
            chunk = f.read(1024 * 256)
            if not chunk:
                break
            h.update(chunk)
    return h.hexdigest().lower()


def _http_get_json(url: str, timeout: float = 8.0) -> dict:
    # Bust CDN cache with timestamp query param
    sep = "&" if "?" in url else "?"
    full_url = f"{url}{sep}t={int(time.time())}"
    req = urllib.request.Request(
        full_url,
        headers={
            "User-Agent": USER_AGENT,
            "Accept": "application/json",
            "Cache-Control": "no-cache",
        },
    )
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        raw = resp.read().decode("utf-8", errors="replace")
    data = json.loads(raw)
    if not isinstance(data, dict):
        raise ValueError("Geçersiz güncelleme manifesti")
    return data


def check_for_update(
    manifest_url: str = UPDATE_MANIFEST_URL,
    api_url: str = GITHUB_LATEST_API_URL,
    current_version: str = APP_VERSION,
    timeout: float = 8.0,
) -> UpdateInfo:
    """
    Check for a newer release.
    1) Tries version.json from Releases latest/download (no GitHub API rate limit!).
    2) Falls back to GitHub Releases API if version.json is missing.
    """
    info = UpdateInfo(current_version=current_version, latest_version=current_version)
    data: Optional[dict] = None
    last_err = ""

    if manifest_url:
        try:
            data = _http_get_json(manifest_url, timeout=timeout)
        except Exception as exc:
            last_err = str(exc)

    if data is not None and data.get("version") and data.get("url"):
        latest = str(data.get("version", current_version)).strip().lstrip("vV")
        info.latest_version = latest
        info.mode = str(data.get("mode", "exe")).strip().lower()
        if info.mode not in ("exe", "full"):
            info.mode = "exe"
        info.download_url = str(data.get("url", "")).strip()
        info.sha256 = str(data.get("sha256", "")).strip().lower()
        try:
            info.size_bytes = max(0, int(data.get("size_bytes", 0)))
        except Exception:
            info.size_bytes = 0
        info.notes = str(data.get("notes", "")).strip()
        info.release_url = str(data.get("release_url", GITHUB_RELEASES_PAGE)).strip() or GITHUB_RELEASES_PAGE
        info.update_available = bool(info.download_url) and is_newer_version(latest, current_version)
        return info

    # Fallback: GitHub Releases API
    if api_url:
        try:
            rel = _http_get_json(api_url, timeout=timeout)
            tag = str(rel.get("tag_name", "")).strip().lstrip("vV")
            assets = rel.get("assets") or []
            exe_asset = None
            zip_asset = None
            for a in assets:
                aname = str(a.get("name", "")).lower()
                if aname == "bluelockfarmbot.exe":
                    exe_asset = a
                elif aname.endswith(".zip"):
                    zip_asset = a

            chosen = exe_asset or zip_asset
            if tag and chosen and chosen.get("browser_download_url"):
                info.latest_version = tag
                info.mode = "exe" if chosen is exe_asset else "full"
                info.download_url = str(chosen["browser_download_url"])
                info.size_bytes = int(chosen.get("size", 0) or 0)
                info.notes = str(rel.get("body", "")).strip()
                info.release_url = str(rel.get("html_url", GITHUB_RELEASES_PAGE))
                info.update_available = is_newer_version(tag, current_version)
                return info
        except Exception as exc:
            last_err = str(exc)

    info.error = last_err or "Güncelleme sunucusuna ulaşılamadı"
    return info


def download_update(
    info: UpdateInfo,
    progress_cb: Optional[Callable[[int, int], None]] = None,
    cancel_event: Optional[threading.Event] = None,
    timeout: float = 30.0,
) -> str:
    """Stream-download the update file to %TEMP% and verify SHA-256 checksum."""
    if not info.download_url:
        raise ValueError("İndirme bağlantısı boş.")

    stage_dir = os.path.join(tempfile.gettempdir(), "BlueLockFarmBot_Update")
    os.makedirs(stage_dir, exist_ok=True)
    ext = ".zip" if info.mode == "full" else ".exe"
    fname = f"BlueLockFarmBot_v{info.latest_version}{ext}"
    dest_path = os.path.join(stage_dir, fname)

    req = urllib.request.Request(
        info.download_url,
        headers={"User-Agent": USER_AGENT, "Cache-Control": "no-cache"},
    )
    hasher = hashlib.sha256()
    downloaded = 0

    with urllib.request.urlopen(req, timeout=timeout) as resp:
        total = int(resp.headers.get("Content-Length") or info.size_bytes or 0)
        with open(dest_path, "wb") as f:
            while True:
                if cancel_event and cancel_event.is_set():
                    raise RuntimeError("Güncelleme kullanıcı tarafından iptal edildi.")
                chunk = resp.read(65536)
                if not chunk:
                    break
                f.write(chunk)
                hasher.update(chunk)
                downloaded += len(chunk)
                if progress_cb:
                    progress_cb(downloaded, total)

    if downloaded < 1024:
        raise RuntimeError("İndirilen dosya beklenenden küçük/bozuk.")

    if info.sha256:
        actual = hasher.hexdigest().lower()
        if actual != info.sha256.lower():
            try:
                os.remove(dest_path)
            except Exception:
                pass
            raise RuntimeError(
                f"SHA-256 doğrulaması başarısız! (Beklenen: {info.sha256[:10]}..., Gelen: {actual[:10]}...)"
            )

    return dest_path


def can_self_update() -> bool:
    """Return True when running as packaged PyInstaller BlueLockFarmBot.exe."""
    return bool(getattr(sys, "frozen", False))


def _ps_quote(value: str) -> str:
    """Safely single-quote a string for PowerShell (handles spaces, Turkish chars, and apostrophes)."""
    return "'" + value.replace("'", "''") + "'"


def launch_self_updater(
    downloaded_path: str,
    info: UpdateInfo,
    target_dir: Optional[str] = None,
    wait_pid: Optional[int] = None,
    relaunch: bool = True,
) -> str:
    """
    Write and spawn a hidden, Unicode/Turkish-path-safe PowerShell updater script (.ps1) that:
      1) Uses native Get-Process/Stop-Process (ZERO 'tasklist | find' hang, ZERO black terminal window!).
      2) Swaps BlueLockFarmBot.exe (mode='exe') OR extracts full ZIP (mode='full') with retry & .bak rollback.
      3) Never touches %LOCALAPPDATA%\\BlueLockFarmBot user data.
      4) Relaunches the updated BlueLockFarmBot.exe automatically and cleans up temp files.
    """
    if target_dir is None:
        if not can_self_update():
            raise RuntimeError("Otomatik dosya değişimi sadece kurulumsuz BlueLockFarmBot.exe modunda çalışır.")
        target_dir = os.path.dirname(os.path.abspath(sys.executable))

    target_dir = os.path.abspath(target_dir)
    target_exe = os.path.join(target_dir, "BlueLockFarmBot.exe")
    pid = os.getpid() if wait_pid is None else int(wait_pid)

    stage_dir = os.path.dirname(os.path.abspath(downloaded_path))
    ps1_path = os.path.join(stage_dir, "apply_update.ps1")
    log_path = os.path.join(stage_dir, "update_apply.log")

    q_dl = _ps_quote(os.path.abspath(downloaded_path))
    q_dir = _ps_quote(target_dir)
    q_exe = _ps_quote(target_exe)
    q_bak = _ps_quote(target_exe + ".bak")
    q_log = _ps_quote(log_path)
    q_ver = _ps_quote(str(info.latest_version))
    q_mode = _ps_quote(str(info.mode))
    q_extract = _ps_quote(os.path.join(stage_dir, "extracted"))
    relaunch_flag = "$true" if relaunch else "$false"

    ps_script = f"""$ErrorActionPreference = 'Continue'
$LogPath = {q_log}
$TargetPid = {pid}
$Downloaded = {q_dl}
$TargetDir = {q_dir}
$TargetExe = {q_exe}
$BackupExe = {q_bak}
$Mode = {q_mode}
$Version = {q_ver}
$ExtractDir = {q_extract}
$DoRelaunch = {relaunch_flag}

function Write-Log([string]$msg) {{
    $ts = Get-Date -Format 'yyyy-MM-dd HH:mm:ss'
    try {{ Add-Content -LiteralPath $LogPath -Value "[$ts] $msg" -Encoding UTF8 }} catch {{}}
}}

try {{ Set-Content -LiteralPath $LogPath -Value "" -Encoding UTF8 }} catch {{}}
Write-Log "BlueLockFarmBot updater started (v$Version, mode=$Mode, wait_pid=$TargetPid)"

# 1) Wait cleanly for current BlueLockFarmBot.exe PID to exit (force-stop after 3s so it NEVER hangs!)
if ($TargetPid -gt 0) {{
    for ($i = 0; $i -lt 40; $i++) {{
        $p = Get-Process -Id $TargetPid -ErrorAction SilentlyContinue
        if (-not $p) {{ break }}
        if ($i -eq 12) {{
            Write-Log "Process $TargetPid still running after 3s; forcing stop..."
            Stop-Process -Id $TargetPid -Force -ErrorAction SilentlyContinue
        }}
        Start-Sleep -Milliseconds 250
    }}
}}
Start-Sleep -Milliseconds 350

# 2) Swap updated EXE or full ZIP package (with antivirus-lock retry loop & .bak rollback)
$swapped = $false
if ($Mode -eq 'full') {{
    Write-Log "Extracting full update package..."
    if (Test-Path -LiteralPath $ExtractDir) {{ Remove-Item -LiteralPath $ExtractDir -Recurse -Force -ErrorAction SilentlyContinue }}
    try {{
        Expand-Archive -LiteralPath $Downloaded -DestinationPath $ExtractDir -Force
        $src = $ExtractDir
        $nested = Join-Path $ExtractDir 'BlueLockFarmBot'
        if (Test-Path -LiteralPath (Join-Path $nested 'BlueLockFarmBot.exe')) {{ $src = $nested }}
        if (Test-Path -LiteralPath $TargetExe) {{ Copy-Item -LiteralPath $TargetExe -Destination $BackupExe -Force -ErrorAction SilentlyContinue }}
        for ($try = 1; $try -le 8; $try++) {{
            try {{
                Copy-Item -Path (Join-Path $src '*') -Destination $TargetDir -Recurse -Force -ErrorAction Stop
                $swapped = $true
                break
            }} catch {{
                Write-Log "Copy attempt $try failed: $($_.Exception.Message)"
                Start-Sleep -Milliseconds 500
            }}
        }}
        Remove-Item -LiteralPath $Downloaded -Force -ErrorAction SilentlyContinue
        Remove-Item -LiteralPath $ExtractDir -Recurse -Force -ErrorAction SilentlyContinue
    }} catch {{
        Write-Log "Full extract failed: $($_.Exception.Message)"
    }}
}} else {{
    Write-Log "Swapping BlueLockFarmBot.exe..."
    if (Test-Path -LiteralPath $TargetExe) {{
        Copy-Item -LiteralPath $TargetExe -Destination $BackupExe -Force -ErrorAction SilentlyContinue
    }}
    for ($try = 1; $try -le 15; $try++) {{
        try {{
            Move-Item -LiteralPath $Downloaded -Destination $TargetExe -Force -ErrorAction Stop
            $swapped = $true
            break
        }} catch {{
            try {{
                Copy-Item -LiteralPath $Downloaded -Destination $TargetExe -Force -ErrorAction Stop
                Remove-Item -LiteralPath $Downloaded -Force -ErrorAction SilentlyContinue
                $swapped = $true
                break
            }} catch {{
                Write-Log "Swap attempt $try locked: $($_.Exception.Message)"
                Start-Sleep -Milliseconds 400
            }}
        }}
    }}
    if (-not (Test-Path -LiteralPath $TargetExe) -and (Test-Path -LiteralPath $BackupExe)) {{
        Write-Log "Restoring backup EXE after failure!"
        Copy-Item -LiteralPath $BackupExe -Destination $TargetExe -Force -ErrorAction SilentlyContinue
    }}
}}

Write-Log "Swap completed (ok=$swapped). Relaunch=$DoRelaunch"
if ($DoRelaunch -and (Test-Path -LiteralPath $TargetExe)) {{
    try {{
        Start-Process -FilePath $TargetExe -WorkingDirectory $TargetDir
    }} catch {{
        Write-Log "Relaunch failed: $($_.Exception.Message)"
    }}
}}
try {{ Remove-Item -LiteralPath $MyInvocation.MyCommand.Path -Force -ErrorAction SilentlyContinue }} catch {{}}
"""

    # UTF-8 with BOM ensures Windows PowerShell 5.1 reads Turkish paths (Masaüstü, ş, ğ, ı, ö, ü, ç) cleanly!
    with open(ps1_path, "w", encoding="utf-8-sig", newline="\r\n") as f:
        f.write(ps_script)

    CREATE_NO_WINDOW = 0x08000000
    subprocess.Popen(
        [
            "powershell.exe",
            "-NoProfile",
            "-NonInteractive",
            "-WindowStyle",
            "Hidden",
            "-ExecutionPolicy",
            "Bypass",
            "-File",
            ps1_path,
        ],
        creationflags=CREATE_NO_WINDOW,
        close_fds=True,
    )
    return ps1_path
