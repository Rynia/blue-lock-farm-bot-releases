"""One-command GitHub Release publisher for Blue Lock Farm Bot auto-updater.

Examples:
  # Fast ~6.2 MB EXE-only update (99% of updates — friend updates in ~2 seconds!):
  py publish_release.py --version 2.6.1 --mode exe --notes "Hata düzeltildi ve performans artırıldı"

  # Full ~76.8 MB ZIP update (only when adding new Python packages or assets/icons):
  py publish_release.py --version 2.7.0 --mode full --notes "Yeni kütüphane ve ikon eklendi"
"""

from __future__ import annotations

import argparse
import json
import os
import re
import subprocess
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from typing import Any, Dict, Optional

import updater
from version import APP_VERSION, GITHUB_OWNER, GITHUB_REPO

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
VERSION_PY = os.path.join(BASE_DIR, "version.py")
DIST_EXE = os.path.join(BASE_DIR, "dist", "BlueLockFarmBot", "BlueLockFarmBot.exe")
DESKTOP_ZIP = os.path.join(os.environ["USERPROFILE"], "Desktop", "BlueLockFarmBot_Paylasim.zip")


def _get_github_token() -> str:
    env_tok = os.environ.get("GITHUB_TOKEN") or os.environ.get("GH_TOKEN") or ""
    if env_tok.strip():
        return env_tok.strip()
    proc = subprocess.run(
        ["git", "credential", "fill"],
        input="protocol=https\nhost=github.com\n\n",
        text=True,
        capture_output=True,
        check=False,
    )
    for ln in proc.stdout.splitlines():
        if ln.startswith("password="):
            tok = ln.split("=", 1)[1].strip()
            if tok:
                return tok
    raise RuntimeError(
        "GitHub kimlik bilgisi bulunamadı! 'git' ile GitHub oturumu açın veya GITHUB_TOKEN ortam değişkenini ayarlayın."
    )


def _gh_request(
    method: str,
    url: str,
    token: str,
    json_body: Optional[Dict[str, Any]] = None,
    raw_body: Optional[bytes] = None,
    content_type: str = "application/json",
    timeout: float = 120.0,
) -> Dict[str, Any]:
    headers = {
        "Authorization": f"token {token}",
        "User-Agent": "BlueLockFarmBot-Publisher",
        "Accept": "application/vnd.github+json",
    }
    data: Optional[bytes] = None
    if json_body is not None:
        data = json.dumps(json_body, ensure_ascii=False).encode("utf-8")
        headers["Content-Type"] = "application/json"
    elif raw_body is not None:
        data = raw_body
        headers["Content-Type"] = content_type

    req = urllib.request.Request(url, data=data, headers=headers, method=method)
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        txt = resp.read().decode("utf-8", errors="replace").strip()
        return json.loads(txt) if txt else {}


def _ensure_release_repo(token: str) -> None:
    repo_url = f"https://api.github.com/repos/{GITHUB_OWNER}/{GITHUB_REPO}"
    try:
        _gh_request("GET", repo_url, token)
        print(f"Release reposu hazır: {GITHUB_OWNER}/{GITHUB_REPO}")
        return
    except urllib.error.HTTPError as exc:
        if exc.code != 404:
            raise

    print(f"Releases-only repo oluşturuluyor: {GITHUB_OWNER}/{GITHUB_REPO} (kaynak kod yüklenmez)...")
    _gh_request(
        "POST",
        "https://api.github.com/user/repos",
        token,
        json_body={
            "name": GITHUB_REPO,
            "description": "Blue Lock Farm Bot automatic update releases (binaries & manifest only).",
            "private": False,
            "auto_init": True,
            "has_issues": False,
            "has_wiki": False,
            "has_projects": False,
        },
    )
    time.sleep(1.5)


def _bump_version_file(new_ver: str) -> None:
    with open(VERSION_PY, "r", encoding="utf-8") as f:
        src = f.read()
    updated = re.sub(r'APP_VERSION\s*=\s*"[^"]+"', f'APP_VERSION = "{new_ver}"', src, count=1)
    with open(VERSION_PY, "w", encoding="utf-8") as f:
        f.write(updated)


def _upload_asset(upload_url_template: str, token: str, file_path: str, asset_name: str, mime: str) -> str:
    base_upload = upload_url_template.split("{", 1)[0]
    url = f"{base_upload}?name={urllib.parse.quote(asset_name)}"
    with open(file_path, "rb") as f:
        raw = f.read()
    size_mb = len(raw) / (1024 * 1024)
    print(f"  Yükleniyor: {asset_name} ({size_mb:.2f} MB)...")
    res = _gh_request("POST", url, token, raw_body=raw, content_type=mime, timeout=300.0)
    return str(res.get("browser_download_url", ""))


def main() -> None:
    parser = argparse.ArgumentParser(description="Publish a Blue Lock Farm Bot update to GitHub Releases.")
    parser.add_argument("--version", default=APP_VERSION, help="Release version, e.g. 2.6.0")
    parser.add_argument("--mode", choices=("exe", "full"), default="exe", help="exe (~6MB fast) or full (~76MB ZIP)")
    parser.add_argument("--notes", default="Hata düzeltmeleri ve iyileştirmeler.", help="Changelog notes shown to user")
    parser.add_argument("--skip-build", action="store_true", help="Skip PyInstaller rebuild & use existing dist/ZIP")
    parser.add_argument("--include-zip", action="store_true", help="Also attach BlueLockFarmBot_Paylasim.zip")
    args = parser.parse_args()

    ver = args.version.strip().lstrip("vV")
    tag = f"v{ver}"

    if not args.skip_build:
        _bump_version_file(ver)
        print(f"[1/4] Sürüm {tag} olarak ayarlandı, BlueLockFarmBot.exe derleniyor...")
        subprocess.run(
            ["powershell", "-NoProfile", "-Command", "Stop-Process -Name 'BlueLockFarmBot' -Force -ErrorAction SilentlyContinue"],
            check=False,
        )
        time.sleep(0.5)
        subprocess.run([sys.executable, "-m", "PyInstaller", "--noconfirm", "BlueLockFarmBot.spec"], cwd=BASE_DIR, check=True)
        print("[2/4] EXE doğrulanıyor ve masaüstü paylaşım ZIP'i hazırlanıyor...")
        subprocess.run([sys.executable, "package_share_zip.py"], cwd=BASE_DIR, check=True)

    if not os.path.isfile(DIST_EXE):
        raise FileNotFoundError(f"EXE bulunamadı: {DIST_EXE}")
    if (args.mode == "full" or args.include_zip) and not os.path.isfile(DESKTOP_ZIP):
        raise FileNotFoundError(f"ZIP bulunamadı: {DESKTOP_ZIP}")

    target_file = DESKTOP_ZIP if args.mode == "full" else DIST_EXE
    target_asset_name = "BlueLockFarmBot_Paylasim.zip" if args.mode == "full" else "BlueLockFarmBot.exe"
    sha = updater.compute_sha256(target_file)
    size_bytes = os.path.getsize(target_file)

    manifest = {
        "version": ver,
        "mode": args.mode,
        "url": f"https://github.com/{GITHUB_OWNER}/{GITHUB_REPO}/releases/download/{tag}/{target_asset_name}",
        "sha256": sha,
        "size_bytes": size_bytes,
        "notes": args.notes.replace("\\n", "\n"),
        "release_url": f"https://github.com/{GITHUB_OWNER}/{GITHUB_REPO}/releases/tag/{tag}",
    }
    manifest_path = os.path.join(BASE_DIR, "build", "version.json")
    os.makedirs(os.path.dirname(manifest_path), exist_ok=True)
    with open(manifest_path, "w", encoding="utf-8") as f:
        json.dump(manifest, f, ensure_ascii=False, indent=2)

    print(f"[3/4] GitHub Releases ({GITHUB_OWNER}/{GITHUB_REPO} → {tag}) yayınlanıyor...")
    token = _get_github_token()
    _ensure_release_repo(token)

    # Delete existing release with same tag if re-publishing
    by_tag_url = f"https://api.github.com/repos/{GITHUB_OWNER}/{GITHUB_REPO}/releases/tags/{tag}"
    try:
        existing = _gh_request("GET", by_tag_url, token)
        if existing.get("id"):
            print(f"  Mevcut {tag} sürümü yenileniyor...")
            _gh_request("DELETE", f"https://api.github.com/repos/{GITHUB_OWNER}/{GITHUB_REPO}/releases/{existing['id']}", token)
            time.sleep(0.5)
    except urllib.error.HTTPError as exc:
        if exc.code != 404:
            raise

    rel = _gh_request(
        "POST",
        f"https://api.github.com/repos/{GITHUB_OWNER}/{GITHUB_REPO}/releases",
        token,
        json_body={
            "tag_name": tag,
            "name": f"Blue Lock Farm Bot {tag}",
            "body": manifest["notes"],
            "draft": False,
            "prerelease": False,
        },
    )
    upload_url = rel["upload_url"]

    _upload_asset(upload_url, token, DIST_EXE, "BlueLockFarmBot.exe", "application/octet-stream")
    if args.mode == "full" or args.include_zip:
        _upload_asset(upload_url, token, DESKTOP_ZIP, "BlueLockFarmBot_Paylasim.zip", "application/zip")
    _upload_asset(upload_url, token, manifest_path, "version.json", "application/json")

    print(f"[4/4] TAMAMLANDI! Canlı sürüm: {rel.get('html_url')}")
    print(f"      Manifest URL: https://github.com/{GITHUB_OWNER}/{GITHUB_REPO}/releases/latest/download/version.json")
    print(f"      Mode: {args.mode} | SHA-256: {sha[:16]}... | Boyut: {size_bytes / (1024*1024):.2f} MB")


if __name__ == "__main__":
    main()
