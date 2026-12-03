"""Version & auto-update release coordinates for Blue Lock Farm Bot."""

from __future__ import annotations

APP_VERSION = "3.0.0"

GITHUB_OWNER = "Rynia"
GITHUB_REPO = "blue-lock-farm-bot-releases"

UPDATE_MANIFEST_URL = (
    f"https://github.com/{GITHUB_OWNER}/{GITHUB_REPO}/releases/latest/download/version.json"
)
GITHUB_LATEST_API_URL = (
    f"https://api.github.com/repos/{GITHUB_OWNER}/{GITHUB_REPO}/releases/latest"
)
GITHUB_RELEASES_PAGE = f"https://github.com/{GITHUB_OWNER}/{GITHUB_REPO}/releases"
