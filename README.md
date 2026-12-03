<div align="center">

# ⚽ Blue Lock Farm Bot

**Open-Source Tournament AFK & Auto-Calibrating Perfect Timing Wheel Bot for Roblox *Blue Lock Farm***

[![Latest Release](https://img.shields.io/github/v/release/Rynia/blue-lock-farm-bot-releases?style=for-the-badge&logo=github&color=00B4D8)](https://github.com/Rynia/blue-lock-farm-bot-releases/releases/latest)
[![Downloads](https://img.shields.io/github/downloads/Rynia/blue-lock-farm-bot-releases/total?style=for-the-badge&color=10B981)](https://github.com/Rynia/blue-lock-farm-bot-releases/releases)
[![Platform](https://img.shields.io/badge/Windows-10%20%2F%2011-0078D6?style=for-the-badge&logo=windows)](https://github.com/Rynia/blue-lock-farm-bot-releases/releases/latest)
[![Languages](https://img.shields.io/badge/Languages-8-8B5CF6?style=for-the-badge)](#-supported-languages-8)
[![License](https://img.shields.io/badge/License-GPLv3-F59E0B?style=for-the-badge)](LICENSE)

<p>
  <strong>100% External Computer Vision (Windows OCR + OpenCV + Standard Win32 Input)</strong><br>
  <em>Zero memory injection · Zero DLLs · Zero game file modifications · Zero exploits</em>
</p>

[⬇ Download Latest Release](https://github.com/Rynia/blue-lock-farm-bot-releases/releases/latest) · [✨ Features](#-features) · [🌍 Languages](#-supported-languages-8) · [⌨ Hotkeys](#-hotkeys) · [🛠 Troubleshooting](#-troubleshooting) · [🐛 Report a Bug](#-bug-reports--contact)

</div>

---

> [!CAUTION]
> **CRITICAL REQUIREMENT — READ BEFORE STARTING!**
>
> **FOR THE BOT TO WORK, YOU MUST MANUALLY WALK ONTO THE FIELD AND THE `[E] TOURNAMENT` PROMPT MUST BE VISIBLE WHILE STANDING STILL — OTHERWISE IT WILL NOT WORK!**
>
> *(TR: BOTUN ÇALIŞMASI İÇİN SAHAYA GİTMENİZ VE DURDUĞUNUZ ZAMAN "TOURNAMENT" YAZISININ GÖZÜKMESİ ŞARTTIR, YOKSA ÇALIŞMAZ!)*

---

## ⬇ Download & Quick Start (No Python Required)

1. Go to the **[Releases Page](https://github.com/Rynia/blue-lock-farm-bot-releases/releases/latest)** and download **`BlueLockFarmBot_Paylasim.zip`**.
2. Extract the ZIP to any folder and run **`BlueLockFarmBot.exe`**.
   - If Windows SmartScreen appears (unsigned open-source EXE), click **More info → Run anyway**.
3. Open Roblox ***Blue Lock Farm*** (F11 fullscreen or windowed — do not minimize).
4. **Walk your character onto the field** and stop where **`[E] Tournament`** stays clearly visible on screen.
5. Press **`F8`** (or click **START**) — the bot handles everything from there! Press **`F8`** again anytime to stop.

---

## ✨ Features

| Feature | What It Does |
| :--- | :--- |
| 🎯 **Smart Tournament Loop** | Polls `[E] Tournament` on your interval, skips `Completed!` quietly, clicks `Equip Best`, and joins every active yellow `Start` match automatically. |
| ⚡ **Strict Match Priority** | Scans options cleanly (`2.0s`, adjustable) and always picks in exact order: **`1) Shoot for goal`** → **`2) Keep ball`** → **`3) Pass to Player A`**. |
| 🟢 **Auto-Calibrating Perfect Wheel** | Measures the indicator's angular speed in real time, parks the cursor safely away from `Forfeit`, hits the center of the green **Perfect** zone, and auto-calibrates Lead (`ms`) from actual in-game results. |
| 🏆 **Clean Reward Vault & Filters** | Captures every reward card with clean locker names (`Manshine City Elite`, `Bas Munchen Masters`, `PXG Elite`, `Ubers Elite`, `Japan U-20`, `Victory Parade`, `Side B`, `Spray Paint`, etc.), accurate **Shadow / Predator / Flow State** tags, card thumbnails, and automatic `Floor XX` filtering. |
| 📅 **Day-by-Day Archive (00:00–23:59)** | Automatic midnight rollover with separate daily logs, match stats, win rate, 24-hour move chart, move timeline, and **Excel (CSV)** export. |
| 🎁 **Safe Playtime Rewards** | Waits until the red `!` badge appears, claims every `Ready!` box 2.5s apart (strictly avoids the 299 Robux `Claim All` button), and closes cleanly. |
| 🛡 **Anti-AFK & Sleep Guard** | Periodic in-place Space jump prevents Roblox's 20-minute idle kick; Windows Sleep Guard keeps your PC awake while farming and restores power settings on stop. |
| 🔄 **1-Click Auto-Updater** | Checks GitHub Releases with **SHA-256 verification** while preserving all settings, logs, and rewards in `%LOCALAPPDATA%\BlueLockFarmBot`. |

---

## 🌍 Supported Languages (8)

Auto-detects your Windows language on first launch, and switches **instantly without restart** from the sidebar (`🌐`) or **Settings**:

| English | Türkçe | Deutsch | Français | Español | Português | Русский | 日本語 |
| :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| `en` | `tr` | `de` | `fr` | `es` | `pt` | `ru` | `ja` |

---

## ⌨ Hotkeys

| Key | Action |
| :---: | :--- |
| **`F8`** | **Start / Stop** the bot immediately |
| **`F9`** | **Read-Only Screen Test** — prints what the bot currently detects in Live Console without clicking |

---

## 🛠 Troubleshooting

<details>
<summary><strong>The bot presses "E" but the Tournament menu never opens</strong></summary>

Make sure you manually walked onto the field and stopped at a spot where **`[E] Tournament`** remains clearly visible on screen while idle. Also ensure the Roblox window is not minimized or covered by another window. You can press **`F9`** to check what the bot sees without clicking.

</details>

<details>
<summary><strong>Match choices (Shoot / Keep / Pass) aren't detected on my monitor</strong></summary>

If you use an unusual aspect ratio or Windows display scaling, go to **Settings → Select Custom Region** and drag a box around the match choices area.

</details>

<details>
<summary><strong>Windows SmartScreen shows a blue warning when launching BlueLockFarmBot.exe</strong></summary>

Because this is a free open-source build without a paid code-signing certificate, Windows SmartScreen may warn on first run. Click **More info → Run anyway** (or inspect and run directly from the Python source below).

</details>

<details>
<summary><strong>Where are my logs, match history, and reward screenshots saved?</strong></summary>

Everything is saved locally in **`%LOCALAPPDATA%\BlueLockFarmBot`** (organized by day in `days/YYYY-MM-DD/`). Updating the app never deletes your data.

</details>

---

## 💻 Run from Source (Python 3.11+)

```bash
git clone https://github.com/Rynia/blue-lock-farm-bot-releases.git
cd blue-lock-farm-bot-releases
pip install -r requirements.txt
python app.py
```

---

## 🐛 Bug Reports & Contact

Found a bug, OCR misread, translation issue, or have a feature idea?

- 🐞 Open an issue on **[GitHub Issues](https://github.com/Rynia/blue-lock-farm-bot-releases/issues)**
- 📧 Email: **[ryniastudios@gmail.com](mailto:ryniastudios@gmail.com)** *(or [ozmenmuharrem894@gmail.com](mailto:ozmenmuharrem894@gmail.com))*

---

## ⚠ Disclaimer & License

This project is an independent open-source automation tool built for educational and personal use. It relies strictly on external screen reading and standard Windows keyboard/mouse input — it never injects into or modifies Roblox client memory or game files. Use responsibly and at your own discretion.

Released under the **[GNU General Public License v3.0 (GPLv3)](LICENSE)** — anyone redistributing or modifying this project must keep it open-source under the same license and credit the original project.
