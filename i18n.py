"""Multi-language (i18n) translation engine for Blue Lock Farm Bot (8 languages).

Supported languages:
  - en: English
  - tr: Türkçe
  - de: Deutsch
  - fr: Français
  - es: Español
  - pt: Português
  - ru: Русский
  - ja: 日本語
"""

from __future__ import annotations

import locale
import re
from typing import Dict, List, Tuple

LANGUAGES: Tuple[Tuple[str, str], ...] = (
    ("en", "English"),
    ("tr", "Türkçe"),
    ("de", "Deutsch"),
    ("fr", "Français"),
    ("es", "Español"),
    ("pt", "Português"),
    ("ru", "Русский"),
    ("ja", "日本語"),
)

LANG_CODE_TO_LABEL: Dict[str, str] = dict(LANGUAGES)
LANG_LABEL_TO_CODE: Dict[str, str] = {label: code for code, label in LANGUAGES}

MONTH_NAMES: Dict[str, Tuple[str, ...]] = {
    "en": ("", "Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"),
    "tr": ("", "Ocak", "Şubat", "Mart", "Nisan", "Mayıs", "Haziran", "Temmuz", "Ağustos", "Eylül", "Ekim", "Kasım", "Aralık"),
    "de": ("", "Jan", "Feb", "Mär", "Apr", "Mai", "Jun", "Jul", "Aug", "Sep", "Okt", "Nov", "Dez"),
    "fr": ("", "Jan", "Fév", "Mar", "Avr", "Mai", "Juin", "Juil", "Août", "Sep", "Oct", "Nov", "Déc"),
    "es": ("", "Ene", "Feb", "Mar", "Abr", "May", "Jun", "Jul", "Ago", "Sep", "Oct", "Nov", "Dic"),
    "pt": ("", "Jan", "Fev", "Mar", "Abr", "Mai", "Jun", "Jul", "Ago", "Set", "Out", "Nov", "Dez"),
    "ru": ("", "Янв", "Фев", "Мар", "Апр", "Май", "Июн", "Июл", "Авг", "Сен", "Окт", "Ноя", "Дек"),
    "ja": ("", "1月", "2月", "3月", "4月", "5月", "6月", "7月", "8月", "9月", "10月", "11月", "12月"),
}


_LOCALE_HINTS: Tuple[Tuple[str, Tuple[str, ...]], ...] = (
    ("tr", ("tr", "turkish", "türk")),
    ("de", ("de", "german", "deutsch")),
    ("fr", ("fr", "french", "français", "francais")),
    ("es", ("es", "spanish", "español", "espanol")),
    ("pt", ("pt", "portuguese", "português", "portugues")),
    ("ru", ("ru", "russian", "русск")),
    ("ja", ("ja", "jp", "japanese", "日本")),
)


def detect_system_language() -> str:
    """Detect user's Windows locale on first launch (handles both 'tr_TR' and 'Turkish_Turkey'); defaults to English."""
    try:
        loc = (locale.getlocale()[0] or "").lower()
        for code, prefixes in _LOCALE_HINTS:
            if any(loc.startswith(p) for p in prefixes):
                return code
    except Exception:
        pass
    return "en"


def normalize_lang(code: str) -> str:
    c = (code or "").strip().lower()
    if c in LANG_CODE_TO_LABEL:
        return c
    if c in LANG_LABEL_TO_CODE:
        return LANG_LABEL_TO_CODE[c]
    return "en"


_STRINGS: Dict[str, Dict[str, str]] = {
    "en": {
        "app_title": "Blue Lock Farm — Tournament AFK Bot",
        "brand_sub": "EGOIST  ·  CONTROL",
        "group_ops": "OPERATIONS",
        "group_sys": "SYSTEM",
        "nav_live": "Live Console",
        "nav_matches": "Match History",
        "nav_rewards": "Reward Vault",
        "nav_daily": "Daily & Moves",
        "nav_settings": "Settings",
        "nav_guide": "Guide",
        "page_live_title": "Live Control Center",
        "page_live_sub": "Real-time activity log, hotkeys, and active bot rules",
        "page_matches_title": "Match History & Analytics",
        "page_matches_sub": "Score logs, win rate, average match time, and Excel export",
        "page_rewards_title": "Reward Vault",
        "page_rewards_sub": "Visual tournament reward archive with Aura & Spray Paint filters",
        "page_daily_title": "Daily Archive & Moves",
        "page_daily_sub": "00:00 – 23:59 day-by-day stats, hourly chart, and move timeline",
        "page_settings_title": "Bot Settings",
        "page_settings_sub": "Timing wheel, Playtime Rewards, Anti-AFK, language, and server",
        "page_guide_title": "User Guide",
        "page_guide_sub": "Quick setup, hotkeys, tips, and troubleshooting",
        "bot_status": "BOT STATUS",
        "uptime_prefix": "Uptime",
        "btn_test": " Test (F7)",
        "btn_start": " START  (F8)",
        "btn_stop": " STOP  (F8)",
        "btn_update_avail": "⬆  Update Available!",
        "day_label": " Day:",
        "day_today_active": "● Today",
        "day_today": "Today",
        "day_today_suffix": "(Today)",
        "day_all_label": "🌐 All Days (Total)",
        "day_scope_today": "00:00 – 23:59  ·  Auto new day at 00:00",
        "day_scope_all": "Combined summary across {n} days",
        "day_scope_archive": "Archived day (00:00 – 23:59)",
        "btn_day_folder": " Day Folder",
        "kpi_matches": "MATCHES",
        "kpi_rewards": "REWARD VAULT",
        "kpi_moves": "MOVES",
        "kpi_wheel": "TIMING WHEEL",
        "kpi_matches_sub": "Wins: {w}  ·  Skipped: {s}",
        "kpi_rewards_pill": "VAULT",
        "kpi_rewards_all": "All-time total rewards",
        "kpi_rewards_all_pt": "All days • +{pt} Playtime",
        "kpi_rewards_day": "Selected day rewards",
        "kpi_rewards_day_pt": "Daily rewards • +{pt} Playtime",
        "console_hdr": "LIVE CONSOLE",
        "filter_all": "All",
        "filter_perfect": "Perfect",
        "filter_reward": "Reward",
        "filter_warn": "Alert",
        "btn_clear": "Clear",
        "btn_copy": "Copy",
        "archive_banner": "📅 Viewing past day archive: {day} (00:00–23:59) — new live events are recorded to today ({today}).",
        "log_header": "── {day} logs ({n} lines) ──",
        "log_empty": "── {day} (00:00 – 23:59) — no logs yet ──",
        "rules_wheel_on": "Wheel: {ms}ms",
        "rules_wheel_off": "Wheel: Off",
        "rules_srv_on": "Auto-Rejoin: On",
        "rules_srv_off": "Auto-Rejoin: Off",
        "rules_check": "Check: {s}s",
        "matches_title_empty": "Match Stats  •  {day}",
        "matches_empty_sub": "No recorded matches for {day} — scores, durations, and rewards appear here automatically.",
        "matches_title_full": "{day}  •  Total {tot} Matches  (Win Rate: {wr}%)",
        "matches_stats_full": "Wins: {w}   •   Losses: {l}   •   Total Goals: {gf} - {ga}   •   Avg. Duration: {dur}",
        "matches_list_hdr": "Completed Matches (Score • Duration • Perfect • Reward)",
        "matches_empty_list": "📊 No completed tournament matches recorded for {day} yet.",
        "btn_open_csv": "📊 Open Excel (CSV)",
        "btn_open_match_txt": "📄 Open Match Log",
        "btn_reset_matches": "Reset Match Logs",
        "res_win": "WIN",
        "res_loss": "LOSS",
        "res_done": "DONE",
        "match_row_meta": "Time: {dur}   •   {perf}   •   Moves: {s}S/{k}K/{a}A",
        "rewards_summary_title": "{day} — Reward Summary  (Total: {tot})",
        "rewards_summary_empty": "No recorded rewards for {day} yet.",
        "btn_open_rewards_txt": "📄 Open rewards_log.txt",
        "btn_open_folder": "📁 Open Folder",
        "lbl_filter": "Filter:",
        "lbl_spray": "🎨 Spray:",
        "btn_reset_rewards": "Clear History",
        "rewards_empty_day": "🏆 No tournament rewards recorded for {day} yet.",
        "rewards_empty_filter": "No rewards matching filter '{flt}' ({day}).",
        "score_lbl": "Score",
        "daily_overview_title": "📅 Day-by-Day Summary ({n} Days)  •  Selected: {day}",
        "btn_open_moves_txt": "📄 Open Moves Log",
        "btn_open_day_dir": "📁 Day Folder",
        "daily_row_summary": "Matches: {m} ({w}W)  •  Rewards: {r}{pt}  •  S:{s} / K:{k} / A:{a}  •  Perfect: {perf}",
        "btn_selected": "Active",
        "btn_view": "View",
        "moves_dist_full": "{day} Moves (Total {tot}):   ⚽ Shoot: {s} ({sp}%)   •   🛡 Keep: {k} ({kp}%)   •   ➡ Pass A: {a} ({ap}%)",
        "moves_dist_empty": "{day}: No move records yet.",
        "moves_timeline_hdr": "Move Timeline:",
        "moves_empty_filter": "  📅 No move records matching this filter for {day}.",
        "moves_seen": "Seen",
        "set_wheel_title": "Timing Wheel (Perfect / Good)",
        "set_wheel_switch": "Auto Perfect Timing Wheel Hit",
        "set_lead_lbl": "Lead: {ms} ms",
        "set_wheel_tip": "Tip: The bot reads the game's actual Perfect/Good result after each hit and auto-calibrates Lead (ms).",
        "set_choice_lbl": "Option Scan Wait (avoids missing Shoot / Keep):",
        "sec_unit": "s",
        "set_afk_title": "Tournament Polling & Anti-AFK",
        "set_interval_lbl": "Check Interval (s):",
        "set_afk_switch": "Anti-AFK Jump (s):",
        "set_playtime_switch": "🎁 Auto Playtime Rewards (collect Ready! boxes 2.5s apart when red '!' badge appears)",
        "btn_check_now": "🎁 Check Now",
        "set_sys_title": "Private Server (Optional) & Power Guard",
        "set_server_url_lbl": "Private Server URL (optional):",
        "set_reconnect_switch": "Auto-Rejoin Private Server on Disconnect (requires URL above)",
        "set_sleep_switch": "Prevent Windows Sleep / Display Off",
        "set_manual_field_note": "ℹ Stand your character directly in front of '[E] Tournament' on the field before pressing F8.",
        "btn_rejoin_now": "🔄 Rejoin Now",
        "set_topmost": "Keep window always on top",
        "btn_reset": "Reset",
        "btn_pick_roi": "Select Custom Region",
        "roi_custom": "Region: Custom ({w}x{h})",
        "roi_auto": "Region: Auto",
        "set_lang_title": "🌐 Language / Dil",
        "set_lang_lbl": "Interface Language:",
        "set_upd_status": "🔄 App Version: v{ver}  •  Auto-update check active",
        "btn_check_upd": "🔄 Check for Updates",
        "btn_checking_upd": "Checking...",
        "btn_save_settings": "💾  Save Settings",
        "upd_avail_lbl": "⬆ New version available: v{new} (Current: v{cur})",
        "upd_err_lbl": "⚠ Could not check updates (v{ver})",
        "upd_ok_lbl": "✅ You are using the latest version (v{ver})",
        "upd_dlg_title": "Update Available — v{ver}",
        "upd_mode_exe": "Fast EXE Update",
        "upd_mode_full": "Full Package Update",
        "upd_cur_new": "Current: v{cur}  →  New: v{new}",
        "upd_default_notes": "• Bug fixes and performance improvements.",
        "upd_safe_note": "🛡 All your settings, logs, match history, and rewards are safely preserved.",
        "upd_ready_hint": "Click once to download and automatically relaunch.",
        "btn_later": "Later",
        "btn_cancel": "Cancel",
        "btn_close": "Close",
        "btn_update_now": "⬇  Update & Restart Now",
        "btn_downloading": "Downloading...",
        "btn_retry": "⬇  Retry",
        "upd_dl_prog": "Downloading: {pct}%  ({d:.1f} / {t:.1f} MB)",
        "upd_dl_mb": "Downloading: {d:.1f} MB",
        "upd_sha_ok": "SHA-256 verified! Applying update and restarting...",
        "upd_dev_title": "Source Mode",
        "upd_dev_msg": "New version found (v{ver}), but you are running from Python source.\nOne-click self-update works inside the packaged BlueLockFarmBot.exe.",
        "roi_overlay_text": "Drag to select the match options area (Shoot / Keep / Pass A)   (ESC to cancel)",
        "msg_err_title": "Invalid Value",
        "msg_err_int": "Time intervals must be valid whole numbers.",
        "msg_file_err": "Could Not Open File",
        "msg_no_csv_title": "No Records Yet",
        "msg_no_csv_body": "The Excel (CSV) file will be created automatically once a match completes on this day.",
        "msg_reset_matches_q": "Clear recorded match history for {day}?",
        "msg_reset_rewards_q": "Clear recorded reward history for {day}?",
        "msg_reset_logs_q": "Also clear the saved daily log file on disk for {day}?",
        "msg_bot_running": "Bot Running",
        "msg_stop_first": "Stop the bot with F8 first.",
        "msg_no_url": "Please enter a valid Roblox Private Server URL in Settings first.",
        "msg_upd_check_title": "Update Check",
        "msg_upd_check_err": "Could not reach the update server right now.\nCurrent version: v{ver}\nDetail: {err}",
        "msg_upd_latest_title": "Up to Date",
        "msg_upd_latest_body": "You are already running the latest Blue Lock Farm Bot! (v{ver})",
        "st_stopped": "STOPPED",
        "st_starting": "STARTING",
        "st_checking": "CHECKING",
        "st_in_match": "IN MATCH",
        "st_wheel": "TIMING WHEEL",
        "st_waiting": "WAITING ({s}s)",
        "st_playtime": "PLAYTIME REWARD",
        "st_joining": "JOINING SERVER",
        "st_error": "ERROR",
        "guide_critical_title": "⚠  CRITICAL REQUIREMENT — READ BEFORE STARTING!",
        "guide_critical_body": "FOR THE BOT TO WORK, YOU MUST WALK ONTO THE FIELD AND THE \"TOURNAMENT\" PROMPT MUST BE VISIBLE WHILE STANDING STILL — OTHERWISE IT WILL NOT WORK!",
        "guide_critical_sub": "Walk your character onto the field manually, stop right where \"[E] Tournament\" is clearly visible on screen, verify with F7 if needed, and only then press F8.",
        "guide_sections": [
            (
                "1. Step-by-Step Setup & First Launch",
                "1) Open Roblox and join Blue Lock Farm (both F11 fullscreen and windowed mode are supported).\n"
                "2) Make sure the Roblox window is visible on your screen (do not minimize or cover it).\n"
                "3) Manually walk your character onto the pitch and stand still where '[E] Tournament' stays visible.\n"
                "4) Optional: Press F7 to run a read-only Screen Test — the Live Console shows what the bot sees without clicking.\n"
                "5) Press F8 (or click the green START button) to begin automated farming.\n"
                "• Press F8 again at any moment to stop immediately.",
            ),
            (
                "2. Tournament Loop & Match Decision Priority",
                "• Every configured check interval (default 60s), the bot checks the screen and presses 'E'.\n"
                "• If the tournament shows 'Completed!', the bot waits quietly without wasting clicks.\n"
                "• Once the Tournament menu opens, it clicks 'Equip Best' automatically:\n"
                "   - Bright yellow Start button (ACTIVE) → enters the match immediately (even if a weaker-team popup appears).\n"
                "   - Dimmed / locked Start button (INACTIVE) → closes with 'X' and waits for the next check cycle.\n"
                "• Inside a match, the bot scans all available choices for 2.0s (adjustable in Settings) and always picks in strict priority:\n"
                "   1) Shoot for goal    →    2) Keep ball    →    3) Pass to Player A",
            ),
            (
                "3. Auto-Calibrating Perfect Timing Wheel",
                "• Immediately after picking a choice, the cursor moves to a safe parking zone (never clicks Forfeit or HUD buttons).\n"
                "• The vision engine measures the rotating indicator's exact angular speed in real time and clicks at the center of the green 'Perfect' arc.\n"
                "• After every hit, the bot reads the game's actual Perfect / Good / Poor feedback and auto-calibrates Lead (ms) live.\n"
                "• Tip: If your PC/monitor has unusual latency, you can manually adjust Lead (ms) in Settings (default auto-calibrates within a few hits).",
            ),
            (
                "4. Reward Vault, Aura Filters & Daily Archive (00:00–23:59)",
                "• At the end of every match, the bot records final score (e.g. 10 - 0), match duration, Perfect %, and the reward card\n"
                "  (cleaned canonical locker name + accurate Shadow / Predator / Flow State / Spray Paint tag + card thumbnail).\n"
                "• Floor XX labels are automatically filtered out so your vault stays clean.\n"
                "• Every day (00:00–23:59) is archived separately with automatic midnight rollover. Switch days or choose 'All Days' from the top bar.\n"
                "• Export match reports to Excel (CSV), inspect 24-hour move graphs, or open raw TXT logs anytime.",
            ),
            (
                "5. Playtime Rewards, Anti-AFK & Windows Sleep Guard",
                "• Playtime Rewards: Never opens the Rewards window needlessly — it waits until the red '!' badge appears,\n"
                "  claims every 'Ready!' box 2.5s apart (strictly avoids the 299 Robux 'Claim All' button), and closes with 'X'.\n"
                "• Anti-AFK: Periodically taps Space to jump in place so Roblox never kicks you after 20 minutes of inactivity.\n"
                "• Sleep Guard: Prevents Windows sleep and display shutoff while the bot is running, and restores normal power settings when stopped.",
            ),
            (
                "6. Optional Private Server Auto-Rejoin",
                "• You can paste your own Roblox Private Server link in Settings to automatically rejoin if disconnected or kicked.\n"
                "• Note: Auto-Walk has been removed — after rejoining a server, walk your character back onto the field in front of '[E] Tournament'.",
            ),
            (
                "7. Hotkeys, Troubleshooting & Common Fixes",
                "• F8: Start / Stop Bot immediately    • F7: Read-only Screen Test (no clicks)\n"
                "• Bot presses 'E' but Tournament menu doesn't open:\n"
                "   → Check that your character is standing close enough on the field so '[E] Tournament' stays visible while idle.\n"
                "• Match options aren't detected on an unusual resolution or Windows display scaling:\n"
                "   → Go to Settings → 'Select Custom Region' and drag a box around the Shoot / Keep / Pass area.\n"
                "• Windows SmartScreen blue popup when opening BlueLockFarmBot.exe:\n"
                "   → Unsigned open-source EXE warning; click 'More info' → 'Run anyway'.\n"
                "• Data location: All logs, rewards, and settings are stored safely in %LOCALAPPDATA%\\BlueLockFarmBot (preserved across updates).\n"
                "• Need help or found a bug? Report it on GitHub Issues or via our contact email in the repository README.",
            ),
        ],
    },
    "tr": {
        "app_title": "Blue Lock Farm — Turnuva AFK Botu",
        "brand_sub": "EGOIST  ·  CONTROL",
        "group_ops": "OPERASYON",
        "group_sys": "SİSTEM",
        "nav_live": "Canlı Konsol",
        "nav_matches": "Maç Geçmişi",
        "nav_rewards": "Ödül Kasası",
        "nav_daily": "Günlük & Hamle",
        "nav_settings": "Ayarlar",
        "nav_guide": "Rehber",
        "page_live_title": "Canlı Kontrol Merkezi",
        "page_live_sub": "Gerçek zamanlı aktivite günlüğü, kısayollar ve aktif bot kuralları",
        "page_matches_title": "Maç Geçmişi & Analiz",
        "page_matches_sub": "Skor kayıtları, galibiyet oranı, ortalama süre ve Excel raporu",
        "page_rewards_title": "Ödül Kasası",
        "page_rewards_sub": "Aura ve Spray Paint filtreli görsel turnuva ödül arşivi",
        "page_daily_title": "Günlük Arşiv & Hamleler",
        "page_daily_sub": "00:00 – 23:59 gün gün istatistikler, saatlik grafik ve hamle çizelgesi",
        "page_settings_title": "Bot Ayarları",
        "page_settings_sub": "Zamanlama çemberi, Playtime Rewards, Anti-AFK, dil ve sunucu",
        "page_guide_title": "Kullanım Rehberi",
        "page_guide_sub": "Hızlı başlangıç, kısayollar, ipuçları ve sorun giderme",
        "bot_status": "BOT DURUMU",
        "uptime_prefix": "Süre",
        "btn_test": " Test (F7)",
        "btn_start": " BAŞLAT  (F8)",
        "btn_stop": " DURDUR  (F8)",
        "btn_update_avail": "⬆  Güncelleme Hazır!",
        "day_label": " Gün:",
        "day_today_active": "● Bugün",
        "day_today": "Bugün",
        "day_today_suffix": "(Bugün)",
        "day_all_label": "🌐 Tüm Günler (Toplam)",
        "day_scope_today": "00:00 – 23:59  ·  00:00'da otomatik yeni gün",
        "day_scope_all": "Toplam {n} günün birleşik özeti",
        "day_scope_archive": "Arşiv günü (00:00 – 23:59)",
        "btn_day_folder": " Gün Klasörü",
        "kpi_matches": "MAÇLAR",
        "kpi_rewards": "ÖDÜL KASASI",
        "kpi_moves": "HAMLELER",
        "kpi_wheel": "ÇEMBER VURUŞU",
        "kpi_matches_sub": "Galibiyet: {w}  ·  Atlanan: {s}",
        "kpi_rewards_pill": "KASA",
        "kpi_rewards_all": "Tüm günler toplam ödül",
        "kpi_rewards_all_pt": "Tüm günler • +{pt} Playtime",
        "kpi_rewards_day": "Seçili gün ödülü",
        "kpi_rewards_day_pt": "Günlük ödül • +{pt} Playtime",
        "console_hdr": "CANLI KONSOL",
        "filter_all": "Tümü",
        "filter_perfect": "Perfect",
        "filter_reward": "Ödül",
        "filter_warn": "Uyarı",
        "btn_clear": "Temizle",
        "btn_copy": "Kopyala",
        "archive_banner": "📅 Geçmiş gün arşivi görüntüleniyor: {day} (00:00–23:59) — yeni canlı kayıtlar bugüne ({today}) yazılır.",
        "log_header": "── {day} kayıtları ({n} satır) ──",
        "log_empty": "── {day} (00:00 – 23:59) — henüz log kaydı yok ──",
        "rules_wheel_on": "Çember: {ms}ms",
        "rules_wheel_off": "Çember: Kapalı",
        "rules_srv_on": "Oto-Bağlan: Açık",
        "rules_srv_off": "Oto-Bağlan: Kapalı",
        "rules_check": "Kontrol: {s}s",
        "matches_title_empty": "Maç İstatistikleri  •  {day}",
        "matches_empty_sub": "{day} için kayıtlı maç yok — maçlar tamamlandıkça skor, süre ve ödüller bu güne kaydedilir.",
        "matches_title_full": "{day}  •  Toplam {tot} Maç  (Kazanma Oranı: %{wr})",
        "matches_stats_full": "Galibiyet: {w}   •   Mağlubiyet: {l}   •   Toplam Gol: {gf} - {ga}   •   Ort. Süre: {dur}",
        "matches_list_hdr": "Tamamlanan Maçlar (Skor • Süre • Perfect • Ödül)",
        "matches_empty_list": "📊 {day} tarihinde henüz kaydedilmiş turnuva maçı yok.",
        "btn_open_csv": "📊 Excel (CSV) Aç",
        "btn_open_match_txt": "📄 Maç Logu Aç",
        "btn_reset_matches": "Maç Kayıtlarını Sıfırla",
        "res_win": "GALİBİYET",
        "res_loss": "MAĞLUBİYET",
        "res_done": "BİTTİ",
        "match_row_meta": "Süre: {dur}   •   {perf}   •   Hamle: {s}S/{k}K/{a}A",
        "rewards_summary_title": "{day} — Ödül Özeti  (Toplam: {tot})",
        "rewards_summary_empty": "{day} için henüz kaydedilmiş ödül yok.",
        "btn_open_rewards_txt": "📄 rewards_log.txt Aç",
        "btn_open_folder": "📁 Klasörü Aç",
        "lbl_filter": "Filtre:",
        "lbl_spray": "🎨 Spray:",
        "btn_reset_rewards": "Geçmişi Sıfırla",
        "rewards_empty_day": "🏆 {day} tarihinde henüz kaydedilmiş turnuva ödülü yok.",
        "rewards_empty_filter": "'{flt}' filtresine uyan ödül bulunamadı ({day}).",
        "score_lbl": "Skor",
        "daily_overview_title": "📅 Gün Gün Özet ({n} Gün)  •  Seçili: {day}",
        "btn_open_moves_txt": "📄 Hamle Logu Aç",
        "btn_open_day_dir": "📁 Günlük Klasörü",
        "daily_row_summary": "Maç: {m} ({w}G)  •  Ödül: {r}{pt}  •  S:{s} / K:{k} / A:{a}  •  Perfect: {perf}",
        "btn_selected": "Seçili",
        "btn_view": "İncele",
        "moves_dist_full": "{day} Hamleleri (Toplam {tot}):   ⚽ Shoot: {s} (%{sp})   •   🛡 Keep: {k} (%{kp})   •   ➡ Pass A: {a} (%{ap})",
        "moves_dist_empty": "{day}: Henüz hamle kaydı yok.",
        "moves_timeline_hdr": "Hamle Zaman Çizelgesi:",
        "moves_empty_filter": "  📅 {day} için bu filtrede hamle kaydı yok.",
        "moves_seen": "Seçenekler",
        "set_wheel_title": "Zamanlama Çemberi (Perfect / Good)",
        "set_wheel_switch": "Otomatik Perfect Çember Vuruşu",
        "set_lead_lbl": "Avans: {ms} ms",
        "set_wheel_tip": "İpucu: Bot vuruş sonrası oyunun gerçek Perfect/Good kararını okur ve Avans (ms) değerini otomatik kalibre eder.",
        "set_choice_lbl": "Seçenek İnceleme Süresi (Shoot / Keep kaçırmamak için):",
        "sec_unit": "sn",
        "set_afk_title": "Turnuva Kontrolü & Anti-AFK",
        "set_interval_lbl": "Kontrol Aralığı (sn):",
        "set_afk_switch": "Anti-AFK Zıplama (sn):",
        "set_playtime_switch": "🎁 Otomatik Playtime Ödülleri (Rewards'ta kırmızı '!' ünlem çıkınca 2.5 sn arayla topla)",
        "btn_check_now": "🎁 Şimdi Kontrol Et",
        "set_sys_title": "Özel Sunucu (İsteğe Bağlı) & Güç Koruması",
        "set_server_url_lbl": "Private Server URL (opsiyonel):",
        "set_reconnect_switch": "Bağlantı Kopunca Özel Sunucuya Geri Gir (URL gerekir)",
        "set_sleep_switch": "Uyku / Ekran Kapanmasını Engelle",
        "set_manual_field_note": "ℹ F8'e basmadan önce karakterini manuel olarak sahadaki '[E] Tournament' önüne götür.",
        "btn_rejoin_now": "🔄 Şimdi Bağlan",
        "set_topmost": "Pencereyi hep üstte tut",
        "btn_reset": "Sıfırla",
        "btn_pick_roi": "Özel Bölge Seç",
        "roi_custom": "Bölge: Özel ({w}x{h})",
        "roi_auto": "Bölge: Otomatik",
        "set_lang_title": "🌐 Dil / Language",
        "set_lang_lbl": "Arayüz Dili:",
        "set_upd_status": "🔄 Uygulama Sürümü: v{ver}  •  Otomatik güncelleme kontrolü aktif",
        "btn_check_upd": "🔄 Güncellemeleri Denetle",
        "btn_checking_upd": "Denetleniyor...",
        "btn_save_settings": "💾  Ayarları Kaydet",
        "upd_avail_lbl": "⬆ Yeni sürüm mevcut: v{new} (Mevcut: v{cur})",
        "upd_err_lbl": "⚠ Güncelleme kontrol edilemedi (v{ver})",
        "upd_ok_lbl": "✅ Güncel sürüm kullanıyorsun (v{ver})",
        "upd_dlg_title": "Güncelleme Hazır — v{ver}",
        "upd_mode_exe": "Hızlı EXE Güncellemesi",
        "upd_mode_full": "Tam Paket Güncellemesi",
        "upd_cur_new": "Mevcut: v{cur}  →  Yeni: v{new}",
        "upd_default_notes": "• Hata düzeltmeleri ve performans iyileştirmeleri.",
        "upd_safe_note": "🛡 Tüm ayarların, logların, maç geçmişin ve ödüllerin korunur (silinmez).",
        "upd_ready_hint": "Tek tıkla indirip uygulamayı otomatik yenileyebilirsin.",
        "btn_later": "Sonra",
        "btn_cancel": "İptal",
        "btn_close": "Kapat",
        "btn_update_now": "⬇  Şimdi Güncelle & Yeniden Başlat",
        "btn_downloading": "İndiriliyor...",
        "btn_retry": "⬇  Tekrar Dene",
        "upd_dl_prog": "İndiriliyor: %{pct}  ({d:.1f} / {t:.1f} MB)",
        "upd_dl_mb": "İndiriliyor: {d:.1f} MB",
        "upd_sha_ok": "SHA-256 doğrulandı! Güncelleme uygulanıp yeniden başlatılıyor...",
        "upd_dev_title": "Geliştirici Modu",
        "upd_dev_msg": "Yeni sürüm bulundu (v{ver}), ancak şu an Python kaynak kodundan çalışıyorsun.\nTek tık güncelleme kurulumsuz BlueLockFarmBot.exe içinde otomatik çalışır.",
        "roi_overlay_text": "Seçeneklerin (Keep ball / Shoot for goal / Pass to Player A) çıktığı alanı fareyle seçin  (İptal: ESC)",
        "msg_err_title": "Hatalı Değer",
        "msg_err_int": "Süre değerleri tam sayı olmalıdır.",
        "msg_file_err": "Dosya Açılamadı",
        "msg_no_csv_title": "Henüz Kayıt Yok",
        "msg_no_csv_body": "Bu gün için tamamlanmış maç olduğunda Excel (CSV) dosyası otomatik oluşacaktır.",
        "msg_reset_matches_q": "{day} için kayıtlı maç geçmişi temizlensin mi?",
        "msg_reset_rewards_q": "{day} için kayıtlı ödül geçmişi temizlensin mi?",
        "msg_reset_logs_q": "{day} için diskteki günlük log dosyası da sıfırlansın mı?",
        "msg_bot_running": "Bot Çalışıyor",
        "msg_stop_first": "Önce botu F8 ile durdurun.",
        "msg_no_url": "Önce Ayarlar kısmına geçerli bir Roblox Private Server URL girin.",
        "msg_upd_check_title": "Güncelleme Kontrolü",
        "msg_upd_check_err": "Güncelleme sunucusuna şu an ulaşılamadı.\nMevcut sürüm: v{ver}\nDetay: {err}",
        "msg_upd_latest_title": "Güncel Sürüm",
        "msg_upd_latest_body": "En güncel Blue Lock Farm Bot sürümünü kullanıyorsun! (v{ver})",
        "st_stopped": "DURDURULDU",
        "st_starting": "BAŞLATILIYOR",
        "st_checking": "KONTROL EDİLİYOR",
        "st_in_match": "MAÇTA",
        "st_wheel": "ÇEMBER TAKİBİ",
        "st_waiting": "BEKLİYOR ({s}s)",
        "st_playtime": "PLAYTIME ÖDÜL",
        "st_joining": "SUNUCUYA GİRİLİYOR",
        "st_error": "HATA",
        "guide_critical_title": "⚠  KRİTİK KURAL — BAŞLAMADAN ÖNCE MUTLAKA OKUYUN!",
        "guide_critical_body": "BOTUN ÇALIŞMASI İÇİN SAHAYA GİTMENİZ VE DURDUĞUNUZ ZAMAN \"TOURNAMENT\" YAZISININ GÖZÜKMESİ ŞARTTIR, YOKSA ÇALIŞMAZ!",
        "guide_critical_sub": "Karakterinizi sahaya kendiniz yürütün, ekranda \"[E] Tournament\" yazısı sabit ve net görünürken durun; isterseniz F7 ile test edip ancak ondan sonra F8'e basın.",
        "guide_sections": [
            (
                "1. Adım Adım Kurulum & İlk Başlatma",
                "1) Roblox'ta Blue Lock Farm oyununa girin (F11 tam ekran veya pencereli modun ikisi de sorunsuz çalışır).\n"
                "2) Roblox penceresinin ekranda görünür olduğundan emin olun (simge durumuna küçültmeyin, üstünü başka pencereyle kapatmayın).\n"
                "3) Karakterinizi manuel olarak sahaya götürün ve durduğunuzda '[E] Tournament' yazısının ekranda sabit göründüğü noktada bekleyin.\n"
                "4) İsteğe bağlı: Klavyeden F7'a basarak tıklamasız Ekran Testi yapın — Canlı Konsol botun ekranda neleri gördüğünü anında yazar.\n"
                "5) F8 tuşuna basın (veya sağ üstteki yeşil BAŞLAT butonuna tıklayın) — bot tüm turnuva döngüsünü devralır.\n"
                "• İstediğiniz an tekrar F8'e basarak botu anında durdurabilirsiniz.",
            ),
            (
                "2. Turnuva Menüsü & Maç İçi Karar Öncelikleri",
                "• Bot ayarladığınız kontrol aralığında (varsayılan 60 sn) ekranı tarar ve 'E' tuşuna basar.\n"
                "• Turnuva 'Completed!' durumundaysa gereksiz yere tıklamaz, sonraki turu bekler.\n"
                "• Turnuva menüsü açılınca otomatik 'Equip Best' butonuna tıklar:\n"
                "   - Start butonu parlak sarı (AKTİF) ise — takım güç uyarısı çıksa bile — maça hemen girer.\n"
                "   - Start butonu sönük/kilitli (PASİF) ise 'X' ile menüyü kapatıp sonraki kontrolü bekler.\n"
                "• Maç içinde seçenekler göründüğünde 2.0 sn (Ayarlar'dan değiştirilebilir) tüm kartları tarar ve kesin sırayla seçer:\n"
                "   1) Shoot for goal    →    2) Keep ball    →    3) Pass to Player A",
            ),
            (
                "3. Otomatik Kalibre Edilen Perfect Zamanlama Çemberi",
                "• Her seçenek tıklamasından hemen sonra imleç güvenli parka çekilir (Forfeit veya HUD butonlarına asla basmaz).\n"
                "• Görüntü motoru dönen çubuğun açısal hızını anlık ölçer ve tam yeşil 'Perfect' yayının ortasında tıklar.\n"
                "• Her vuruş sonrası oyunun gerçek Perfect / Good / Poor sonucunu okuyup Avans (ms) değerini canlı olarak otomatik kalibre eder.\n"
                "• İpucu: Farklı monitör/gecikme değerlerinde Ayarlar sekmesinden Avans (ms) değerini elle de ince ayarlayabilirsiniz.",
            ),
            (
                "4. Ödül Kasası, Aura Filtreleri & Günlük Arşiv (00:00–23:59)",
                "• Her maç bitiminde skor (10 - 0 vb.), maç süresi, %Perfect oranı ve ödül kartı otomatik kaydedilir\n"
                "  (temiz locker adı + doğru Shadow / Predator / Flow State / Spray Paint etiketi + kart küçük görseli).\n"
                "• 'Floor XX' yazıları otomatik ayıklanır; kasa geçmişiniz her zaman temiz kalır.\n"
                "• Loglar, ödüller, maçlar ve hamleler 00:00–23:59 gün gün ayrılır; gece 00:00'da otomatik yeni gün açılır.\n"
                "• Üst çubuktan geçmiş günlere veya 'Tüm Günler' görünümüne geçebilir, Excel (CSV) ve TXT raporlarını açabilirsiniz.",
            ),
            (
                "5. Playtime Ödülleri, Anti-AFK & Güç Koruması",
                "• Playtime Ödülleri: 'Rewards' penceresini gereksiz yere açmaz — sadece kırmızı '!' bildirimi çıktığında açar,\n"
                "  'Ready!' kutularını 2.5 sn arayla toplar (299 Robux 'Claim All' butonuna kesinlikle basmaz) ve 'X' ile kapatır.\n"
                "• Anti-AFK: Bekleme sırasında karakteri yerinden oynatmadan düzenli Space zıplaması yapar (20 dk AFK kick'ini önler).\n"
                "• Güç Koruması: Bot çalışırken Windows uyku modunu ve ekran kapanmasını engeller; durdurunca normale döndürür.",
            ),
            (
                "6. İsteğe Bağlı Özel Sunucu (Private Server)",
                "• Ayarlar sekmesine kendi ücretsiz Roblox Private Server linkinizi eklerseniz, bağlantı kopması veya kick durumunda bot sunucuya geri bağlanır.\n"
                "• Not: Otomatik sahaya yürüyüş kaldırıldığı için sunucuya yeniden girildiğinde karakteri '[E] Tournament' önüne kendiniz götürmelisiniz.",
            ),
            (
                "7. Kısayollar, Sorun Giderme & Sık Karşılaşılan Durumlar",
                "• F8 : Botu Anında Başlat / Durdur    • F7 : Ekranı Test Et (hiçbir yere tıklamaz)\n"
                "• Bot 'E' tuşuna basıyor ama turnuva menüsü açılmıyor:\n"
                "   → Karakterin sahada yeterince yakında değil veya durduğunda '[E] Tournament' yazısı ekranda net görünmüyor. Konumunu düzelt.\n"
                "• Farklı çözünürlük / Windows ölçeklemede maç seçenekleri okunmuyorsa:\n"
                "   → Ayarlar → 'Özel Bölge Seç' ile Shoot / Keep / Pass butonlarının çıktığı alanı fareyle seç.\n"
                "• BlueLockFarmBot.exe açılırken Windows SmartScreen mavi uyarı verirse:\n"
                "   → İmzalanmamış açık kaynak EXE uyarısıdır; 'Ek bilgi' → 'Yine de çalıştır' diyerek açabilirsin.\n"
                "• Kayıt klasörü: Tüm ayarların, logların ve ödüllerin %LOCALAPPDATA%\\BlueLockFarmBot içinde saklanır (güncellemede silinmez).\n"
                "• Hata veya önerin mi var? GitHub Issues sayfasından veya README'deki Gmail adresinden bildirebilirsin!",
            ),
        ],
    },
    "de": {
        "app_title": "Blue Lock Farm — Turnier AFK Bot",
        "group_ops": "BETRIEB",
        "group_sys": "SYSTEM",
        "nav_live": "Live-Konsole",
        "nav_matches": "Spielverlauf",
        "nav_rewards": "Belohnungen",
        "nav_daily": "Tagesarchiv",
        "nav_settings": "Einstellungen",
        "nav_guide": "Anleitung",
        "page_live_title": "Live-Kontrollzentrum",
        "page_live_sub": "Echtzeit-Aktivitätsprotokoll, Hotkeys und aktive Bot-Regeln",
        "page_matches_title": "Spielverlauf & Analyse",
        "page_matches_sub": "Ergebnisse, Siegrate, Spieldauer und Excel-Export",
        "page_rewards_title": "Belohnungstresor",
        "page_rewards_sub": "Visuelles Turnier-Belohnungsarchiv mit Aura- & Spray-Filtern",
        "page_daily_title": "Tagesarchiv & Züge",
        "page_daily_sub": "00:00 – 23:59 Tagesstatistiken, Stundendiagramm und Zugverlauf",
        "page_settings_title": "Bot-Einstellungen",
        "page_settings_sub": "Timing-Kreis, Playtime Rewards, Anti-AFK, Sprache und Server",
        "page_guide_title": "Benutzerhandbuch",
        "page_guide_sub": "Schnellstart, Tastenkürzel, Tipps und Fehlerbehebung",
        "bot_status": "BOT-STATUS",
        "uptime_prefix": "Laufzeit",
        "btn_test": " Test (F7)",
        "btn_start": " STARTEN  (F8)",
        "btn_stop": " STOPPEN  (F8)",
        "btn_update_avail": "⬆  Update verfügbar!",
        "day_label": " Tag:",
        "day_today_active": "● Heute",
        "day_today": "Heute",
        "day_today_suffix": "(Heute)",
        "day_all_label": "🌐 Alle Tage (Gesamt)",
        "day_scope_today": "00:00 – 23:59  ·  Neuer Tag automatisch um 00:00",
        "day_scope_all": "Gesamtübersicht über {n} Tage",
        "day_scope_archive": "Archivierter Tag (00:00 – 23:59)",
        "btn_day_folder": " Tagesordner",
        "kpi_matches": "SPIELE",
        "kpi_rewards": "BELOHNUNGEN",
        "kpi_moves": "ZÜGE",
        "kpi_wheel": "TIMING-KREIS",
        "kpi_matches_sub": "Siege: {w}  ·  Übersprungen: {s}",
        "kpi_rewards_pill": "TRESOR",
        "kpi_rewards_all": "Gesamtbelohnungen",
        "kpi_rewards_all_pt": "Alle Tage • +{pt} Playtime",
        "kpi_rewards_day": "Belohnungen am Tag",
        "kpi_rewards_day_pt": "Tagesbelohnungen • +{pt} Playtime",
        "console_hdr": "LIVE-KONSOLE",
        "filter_all": "Alle",
        "filter_perfect": "Perfect",
        "filter_reward": "Belohnung",
        "filter_warn": "Warnung",
        "btn_clear": "Leeren",
        "btn_copy": "Kopieren",
        "archive_banner": "📅 Archivansicht: {day} (00:00–23:59) — neue Einträge werden für heute ({today}) gespeichert.",
        "log_header": "── {day} Protokolle ({n} Zeilen) ──",
        "log_empty": "── {day} (00:00 – 23:59) — noch keine Einträge ──",
        "rules_wheel_on": "Kreis: {ms}ms",
        "rules_wheel_off": "Kreis: Aus",
        "rules_srv_on": "Auto-Rejoin: An",
        "rules_srv_off": "Auto-Rejoin: Aus",
        "rules_check": "Prüfung: {s}s",
        "matches_title_empty": "Spielstatistiken  •  {day}",
        "matches_empty_sub": "Noch keine Spiele für {day} gespeichert.",
        "matches_title_full": "{day}  •  Gesamt {tot} Spiele  (Siegrate: {wr}%)",
        "matches_stats_full": "Siege: {w}   •   Niederlagen: {l}   •   Tore: {gf} - {ga}   •   Ø Dauer: {dur}",
        "matches_list_hdr": "Abgeschlossene Spiele (Ergebnis • Dauer • Perfect • Belohnung)",
        "matches_empty_list": "📊 Noch keine abgeschlossenen Turnierspiele für {day}.",
        "btn_open_csv": "📊 Excel (CSV) öffnen",
        "btn_open_match_txt": "📄 Spiel-Log öffnen",
        "btn_reset_matches": "Spiele zurücksetzen",
        "res_win": "SIEG",
        "res_loss": "NIEDERLAGE",
        "res_done": "FERTIG",
        "match_row_meta": "Dauer: {dur}   •   {perf}   •   Züge: {s}S/{k}K/{a}A",
        "rewards_summary_title": "{day} — Belohnungsübersicht  (Gesamt: {tot})",
        "rewards_summary_empty": "Noch keine Belohnungen für {day}.",
        "btn_open_rewards_txt": "📄 rewards_log.txt öffnen",
        "btn_open_folder": "📁 Ordner öffnen",
        "lbl_filter": "Filter:",
        "lbl_spray": "🎨 Spray:",
        "btn_reset_rewards": "Verlauf leeren",
        "rewards_empty_day": "🏆 Noch keine Turnierbelohnungen für {day}.",
        "rewards_empty_filter": "Keine Belohnungen für Filter '{flt}' ({day}).",
        "score_lbl": "Stand",
        "daily_overview_title": "📅 Tagesübersicht ({n} Tage)  •  Ausgewählt: {day}",
        "btn_open_moves_txt": "📄 Zug-Log öffnen",
        "btn_open_day_dir": "📁 Tagesordner",
        "daily_row_summary": "Spiele: {m} ({w}S)  •  Bel.: {r}{pt}  •  S:{s} / K:{k} / A:{a}  •  Perfect: {perf}",
        "btn_selected": "Aktiv",
        "btn_view": "Ansehen",
        "moves_dist_full": "{day} Züge (Gesamt {tot}):   ⚽ Shoot: {s} ({sp}%)   •   🛡 Keep: {k} ({kp}%)   •   ➡ Pass A: {a} ({ap}%)",
        "moves_dist_empty": "{day}: Noch keine Züge aufgezeichnet.",
        "moves_timeline_hdr": "Zugverlauf:",
        "moves_empty_filter": "  📅 Keine Züge für diesen Filter am {day}.",
        "moves_seen": "Gesehen",
        "set_wheel_title": "Timing-Kreis (Perfect / Good)",
        "set_wheel_switch": "Automatischer Perfect-Treffer",
        "set_lead_lbl": "Vorlauf: {ms} ms",
        "set_wheel_tip": "Tipp: Der Bot liest das echte Perfect/Good-Ergebnis und kalibriert den Vorlauf automatisch.",
        "set_choice_lbl": "Wartezeit für Optionen (verpasst kein Shoot / Keep):",
        "sec_unit": "s",
        "set_afk_title": "Turnier-Prüfung & Anti-AFK",
        "set_interval_lbl": "Prüfintervall (s):",
        "set_afk_switch": "Anti-AFK Sprung (s):",
        "set_playtime_switch": "🎁 Auto Playtime Rewards (bei rotem '!' alle 'Ready!'-Boxen im 2.5s-Takt einsammeln)",
        "btn_check_now": "🎁 Jetzt prüfen",
        "set_sys_title": "Privater Server (Optional) & Energieschutz",
        "set_server_url_lbl": "Private Server URL (optional):",
        "set_reconnect_switch": "Bei Verbindungsabbruch automatisch neu beitreten",
        "set_sleep_switch": "Windows-Standby / Bildschirm-Aus verhindern",
        "set_manual_field_note": "ℹ Stelle deinen Charakter manuell auf dem Feld vor '[E] Tournament', bevor du F8 drückst.",
        "btn_rejoin_now": "🔄 Jetzt verbinden",
        "set_topmost": "Fenster immer im Vordergrund halten",
        "btn_reset": "Zurücksetzen",
        "btn_pick_roi": "Bereich wählen",
        "roi_custom": "Bereich: Benutzerdef. ({w}x{h})",
        "roi_auto": "Bereich: Automatisch",
        "set_lang_title": "🌐 Sprache / Language",
        "set_lang_lbl": "Oberflächensprache:",
        "set_upd_status": "🔄 App-Version: v{ver}  •  Auto-Update-Prüfung aktiv",
        "btn_check_upd": "🔄 Nach Updates suchen",
        "btn_checking_upd": "Prüfe...",
        "btn_save_settings": "💾  Einstellungen speichern",
        "upd_avail_lbl": "⬆ Neue Version verfügbar: v{new} (Aktuell: v{cur})",
        "upd_err_lbl": "⚠ Update-Prüfung fehlgeschlagen (v{ver})",
        "upd_ok_lbl": "✅ Du nutzt die neueste Version (v{ver})",
        "upd_dlg_title": "Update verfügbar — v{ver}",
        "btn_later": "Später",
        "btn_cancel": "Abbrechen",
        "btn_close": "Schließen",
        "btn_update_now": "⬇  Jetzt aktualisieren & neu starten",
        "btn_downloading": "Lädt herunter...",
        "btn_retry": "⬇  Erneut versuchen",
        "st_stopped": "GESTOPPT",
        "st_starting": "STARTET",
        "st_checking": "PRÜFT",
        "st_in_match": "IM SPIEL",
        "st_wheel": "TIMING-KREIS",
        "st_waiting": "WARTET ({s}s)",
        "st_playtime": "PLAYTIME-BELOHNUNG",
        "st_joining": "VERBINDET",
        "st_error": "FEHLER",
        "guide_critical_title": "⚠  WICHTIGE VORAUSSETZUNG — VOR DEM START LESEN!",
        "guide_critical_body": "DAMIT DER BOT FUNKTIONIERT, MUSST DU AUF DAS FELD GEHEN UND BEIM STEHENBLEIBEN MUSS \"TOURNAMENT\" SICHTBAR SEIN — SONST FUNKTIONIERT ER NICHT!",
        "guide_critical_sub": "Laufe manuell mit deinem Charakter aufs Feld, bleibe genau dort stehen, wo \"[E] Tournament\" klar sichtbar ist, und drücke erst dann F8.",
        "guide_sections": [
            (
                "1. Schritt-für-Schritt-Einrichtung & Start",
                "1) Starte Blue Lock Farm in Roblox (Vollbild F11 oder Fenstermodus — nicht minimieren).\n"
                "2) Gehe manuell aufs Feld und bleibe direkt vor '[E] Tournament' stehen, sodass der Hinweis dauerhaft sichtbar bleibt.\n"
                "3) Optional: Drücke F7 für einen Bildschirmtest ohne Klicks (zeigt in der Live-Konsole, was der Bot erkennt).\n"
                "4) Drücke F8 (oder klicke auf STARTEN) — drücke jederzeit erneut F8 zum sofortigen Stoppen.",
            ),
            (
                "2. Turnier-Ablauf & Spielprioritäten",
                "• Der Bot drückt im eingestellten Intervall (Standard 60s) 'E'. Bei 'Completed!' wartet er ruhig ab.\n"
                "• Im Menü klickt er 'Equip Best' und startet das Spiel automatisch, sobald Start gelb/aktiv ist.\n"
                "• Im Spiel scannt er 2.0s alle Optionen und wählt streng nach Priorität:\n"
                "   1) Shoot for goal    →    2) Keep ball    →    3) Pass to Player A",
            ),
            (
                "3. Auto-Kalibrierung Timing-Kreis (Perfect)",
                "• Nach jeder Wahl parkt der Mauszeiger sicher weg von Forfeit-Buttons.\n"
                "• Der Bot misst die Drehgeschwindigkeit in Echtzeit, trifft die grüne Perfect-Zone und kalibriert den Vorlauf (ms) live nach.",
            ),
            (
                "4. Belohnungstresor, Filter & Tagesarchiv (00:00–23:59)",
                "• Speichert Score, Dauer, Perfect-% und Belohnungen (saubere Namen + Shadow / Predator / Flow State / Spray Paint + Bild) ohne 'Floor XX'-Fehler.\n"
                "• Alle Daten werden täglich (00:00–23:59) archiviert inkl. Excel-Export (CSV) und 24h-Diagramm.",
            ),
            (
                "5. Playtime Rewards, Anti-AFK & Privater Server",
                "• Playtime Rewards: Öffnet Rewards nur beim roten '!', sammelt 'Ready!' im 2.5s-Takt ein (klickt niemals 299 Robux 'Claim All').\n"
                "• Anti-AFK springt regelmäßig per Space; Energieschutz verhindert Windows-Standby.\n"
                "• Optionaler Private-Server-Link in den Einstellungen verbindet bei Kick neu (danach wieder manuell aufs Feld laufen).",
            ),
            (
                "6. Tastenkürzel & Fehlerbehebung",
                "• F8: Start / Stopp    • F7: Bildschirmtest ohne Klicks\n"
                "• Menü öffnet nicht? Prüfe, ob '[E] Tournament' im Stehen klar sichtbar ist.\n"
                "• Optionen nicht erkannt? Einstellungen → 'Bereich wählen' nutzen.\n"
                "• Datenordner: %LOCALAPPDATA%\\BlueLockFarmBot (bleibt bei Updates erhalten).",
            ),
        ],
    },
    "fr": {
        "app_title": "Blue Lock Farm — Bot AFK Tournoi",
        "group_ops": "OPÉRATIONS",
        "group_sys": "SYSTÈME",
        "nav_live": "Console Live",
        "nav_matches": "Matchs",
        "nav_rewards": "Récompenses",
        "nav_daily": "Journalier",
        "nav_settings": "Paramètres",
        "nav_guide": "Guide",
        "page_live_title": "Centre de Contrôle Live",
        "page_live_sub": "Journal en temps réel, raccourcis et règles actives du bot",
        "page_matches_title": "Historique & Analyse des Matchs",
        "page_matches_sub": "Scores, taux de victoire, durée moyenne et export Excel",
        "page_rewards_title": "Coffre à Récompenses",
        "page_rewards_sub": "Archive visuelle des récompenses avec filtres Aura et Spray Paint",
        "page_daily_title": "Archive Journalière & Actions",
        "page_daily_sub": "00:00 – 23:59 statistiques par jour, graphique horaire et chronologie",
        "page_settings_title": "Paramètres du Bot",
        "page_settings_sub": "Roue de timing, Playtime Rewards, Anti-AFK, langue et serveur",
        "page_guide_title": "Guide d'Utilisation",
        "page_guide_sub": "Démarrage rapide, raccourcis et dépannage",
        "bot_status": "ÉTAT DU BOT",
        "uptime_prefix": "Durée",
        "btn_test": " Test (F7)",
        "btn_start": " DÉMARRER (F8)",
        "btn_stop": " ARRÊTER (F8)",
        "btn_update_avail": "⬆  Mise à jour dispo !",
        "day_label": " Jour :",
        "day_today_active": "● Aujourd'hui",
        "day_today": "Aujourd'hui",
        "day_today_suffix": "(Aujourd'hui)",
        "day_all_label": "🌐 Tous les jours (Total)",
        "day_scope_today": "00:00 – 23:59  ·  Nouveau jour auto à 00:00",
        "day_scope_all": "Résumé combiné sur {n} jours",
        "day_scope_archive": "Jour archivé (00:00 – 23:59)",
        "btn_day_folder": " Dossier Jour",
        "kpi_matches": "MATCHS",
        "kpi_rewards": "RÉCOMPENSES",
        "kpi_moves": "ACTIONS",
        "kpi_wheel": "ROUE TIMING",
        "kpi_matches_sub": "Victoires : {w}  ·  Ignorés : {s}",
        "kpi_rewards_pill": "COFFRE",
        "kpi_rewards_all": "Total de tous les jours",
        "kpi_rewards_all_pt": "Tous les jours • +{pt} Playtime",
        "kpi_rewards_day": "Récompenses du jour",
        "kpi_rewards_day_pt": "Récompenses • +{pt} Playtime",
        "console_hdr": "CONSOLE LIVE",
        "filter_all": "Tous",
        "filter_perfect": "Perfect",
        "filter_reward": "Récomp.",
        "filter_warn": "Alerte",
        "btn_clear": "Effacer",
        "btn_copy": "Copier",
        "btn_open_csv": "📊 Ouvrir Excel (CSV)",
        "btn_open_match_txt": "📄 Log Matchs",
        "btn_reset_matches": "Réinitialiser",
        "res_win": "VICTOIRE",
        "res_loss": "DÉFAITE",
        "res_done": "TERMINÉ",
        "btn_open_rewards_txt": "📄 rewards_log.txt",
        "btn_open_folder": "📁 Ouvrir Dossier",
        "lbl_filter": "Filtre :",
        "lbl_spray": "🎨 Spray :",
        "btn_reset_rewards": "Vider l'historique",
        "score_lbl": "Score",
        "btn_open_moves_txt": "📄 Log Actions",
        "btn_open_day_dir": "📁 Dossier Jour",
        "btn_selected": "Actif",
        "btn_view": "Voir",
        "moves_timeline_hdr": "Chronologie des actions :",
        "set_wheel_title": "Roue de Timing (Perfect / Good)",
        "set_wheel_switch": "Frappe automatique Perfect sur la roue",
        "set_lead_lbl": "Avance : {ms} ms",
        "set_choice_lbl": "Temps d'analyse des options (Shoot / Keep) :",
        "set_afk_title": "Vérification Tournoi & Anti-AFK",
        "set_interval_lbl": "Intervalle (s) :",
        "set_afk_switch": "Saut Anti-AFK (s) :",
        "set_playtime_switch": "🎁 Playtime Rewards auto (récupère les boîtes Ready! quand '!' apparaît)",
        "btn_check_now": "🎁 Vérifier",
        "set_sys_title": "Serveur Privé (Optionnel) & Veille",
        "set_server_url_lbl": "URL Serveur Privé (optionnel) :",
        "set_reconnect_switch": "Rejoindre auto le serveur privé après déconnexion",
        "set_sleep_switch": "Empêcher la mise en veille Windows",
        "set_manual_field_note": "ℹ Placez votre personnage manuellement devant '[E] Tournament' sur le terrain avant F8.",
        "btn_rejoin_now": "🔄 Rejoindre",
        "set_topmost": "Garder la fenêtre toujours au premier plan",
        "btn_reset": "Réinit.",
        "btn_pick_roi": "Zone personnalisée",
        "set_lang_title": "🌐 Langue / Language",
        "set_lang_lbl": "Langue de l'interface :",
        "btn_check_upd": "🔄 Vérifier mises à jour",
        "btn_save_settings": "💾  Enregistrer les paramètres",
        "btn_later": "Plus tard",
        "btn_cancel": "Annuler",
        "btn_close": "Fermer",
        "btn_update_now": "⬇  Mettre à jour & Redémarrer",
        "st_stopped": "ARRÊTÉ",
        "st_starting": "DÉMARRAGE",
        "st_checking": "VÉRIFICATION",
        "st_in_match": "EN MATCH",
        "st_wheel": "ROUE TIMING",
        "st_waiting": "ATTENTE ({s}s)",
        "st_playtime": "PLAYTIME REWARD",
        "st_joining": "CONNEXION",
        "st_error": "ERREUR",
        "guide_critical_title": "⚠  CONDITION INDISPENSABLE — À LIRE AVANT DE DÉMARRER !",
        "guide_critical_body": "POUR QUE LE BOT FONCTIONNE, VOUS DEVEZ ALLER SUR LE TERRAIN ET LE TEXTE \"TOURNAMENT\" DOIT RESTER VISIBLE À L'ARRÊT — SINON IL NE FONCTIONNERA PAS !",
        "guide_critical_sub": "Déplacez manuellement votre personnage sur le terrain, arrêtez-vous là où \"[E] Tournament\" est bien visible à l'écran, puis appuyez sur F8.",
        "guide_sections": [
            (
                "1. Configuration & Premier Lancement",
                "1) Lancez Blue Lock Farm dans Roblox (plein écran F11 ou mode fenêtré — ne réduisez pas la fenêtre).\n"
                "2) Marchez manuellement sur le terrain et arrêtez-vous devant '[E] Tournament' afin que le texte reste visible.\n"
                "3) Optionnel : appuyez sur F7 pour tester la détection sans cliquer (visible dans la Console Live).\n"
                "4) Appuyez sur F8 (ou cliquez sur DÉMARRER) — rappuyez sur F8 à tout moment pour arrêter.",
            ),
            (
                "2. Tournoi & Priorités en Match",
                "• Le bot appuie sur 'E' à l'intervalle choisi (60s par défaut) et attend si le tournoi indique 'Completed!'.\n"
                "• Dans le menu, il clique sur 'Equip Best' puis lance dès que Start est jaune/actif.\n"
                "• En match, il analyse 2.0s et choisit dans cet ordre strict :\n"
                "   1) Shoot for goal    →    2) Keep ball    →    3) Pass to Player A",
            ),
            (
                "3. Roue de Timing Perfect Auto-Calibrée",
                "• Le curseur se place en zone sûre après chaque choix (ne clique jamais sur Forfeit).\n"
                "• Mesure la vitesse angulaire en temps réel, vise le centre vert Perfect et calibre l'avance (ms) automatiquement.",
            ),
            (
                "4. Coffre à Récompenses & Archive Journalière (00:00–23:59)",
                "• Enregistre score, durée, % Perfect et récompenses (noms propres + Shadow / Predator / Flow State / Spray Paint) sans parasites 'Floor XX'.\n"
                "• Archivage jour par jour avec nouveau jour automatique à minuit et export Excel (CSV).",
            ),
            (
                "5. Playtime Rewards, Anti-AFK & Serveur Privé",
                "• Playtime Rewards : ouvre uniquement quand le badge rouge '!' apparaît, récupère 'Ready!' toutes les 2.5s (évite 299 Robux 'Claim All').\n"
                "• Anti-AFK saute via Espace ; la protection empêche la mise en veille Windows.\n"
                "• Lien Serveur Privé optionnel dans Paramètres pour rejoindre après déconnexion (puis marchez vers '[E] Tournament').",
            ),
            (
                "6. Raccourcis & Dépannage",
                "• F8 : Démarrer / Arrêter    • F7 : Test d'écran sans cliquer\n"
                "• Le menu ne s'ouvre pas ? Vérifiez que '[E] Tournament' reste bien visible quand vous êtes immobile.\n"
                "• Options non détectées ? Utilisez Paramètres → 'Zone personnalisée'.\n"
                "• Données locales : %LOCALAPPDATA%\\BlueLockFarmBot (conservées lors des mises à jour).",
            ),
        ],
    },
    "es": {
        "app_title": "Blue Lock Farm — Bot AFK de Torneos",
        "group_ops": "OPERACIONES",
        "group_sys": "SISTEMA",
        "nav_live": "Consola Live",
        "nav_matches": "Partidos",
        "nav_rewards": "Recompensas",
        "nav_daily": "Diario y Jugadas",
        "nav_settings": "Ajustes",
        "nav_guide": "Guía",
        "page_live_title": "Centro de Control en Vivo",
        "page_live_sub": "Registro en tiempo real, atajos y reglas activas del bot",
        "page_matches_title": "Historial y Análisis de Partidos",
        "page_matches_sub": "Marcadores, porcentaje de victoria, duración y exportación Excel",
        "page_rewards_title": "Bóveda de Recompensas",
        "page_rewards_sub": "Archivo visual con filtros de Aura y Spray Paint",
        "page_daily_title": "Archivo Diario y Jugadas",
        "page_daily_sub": "00:00 – 23:59 estadísticas diarias, gráfico por hora y línea de tiempo",
        "page_settings_title": "Configuración del Bot",
        "page_settings_sub": "Rueda de tiempo, Playtime Rewards, Anti-AFK, idioma y servidor",
        "page_guide_title": "Guía de Uso",
        "page_guide_sub": "Inicio rápido, atajos y solución de problemas",
        "bot_status": "ESTADO DEL BOT",
        "uptime_prefix": "Tiempo",
        "btn_test": " Test (F7)",
        "btn_start": " INICIAR  (F8)",
        "btn_stop": " DETENER  (F8)",
        "btn_update_avail": "⬆  ¡Actualización!",
        "day_label": " Día:",
        "day_today_active": "● Hoy",
        "day_today": "Hoy",
        "day_today_suffix": "(Hoy)",
        "day_all_label": "🌐 Todos los días (Total)",
        "day_scope_today": "00:00 – 23:59  ·  Nuevo día automático a las 00:00",
        "day_scope_all": "Resumen combinado de {n} días",
        "day_scope_archive": "Día archivado (00:00 – 23:59)",
        "btn_day_folder": " Carpeta Día",
        "kpi_matches": "PARTIDOS",
        "kpi_rewards": "RECOMPENSAS",
        "kpi_moves": "JUGADAS",
        "kpi_wheel": "RUEDA TIMING",
        "kpi_matches_sub": "Victorias: {w}  ·  Omitidos: {s}",
        "kpi_rewards_pill": "BÓVEDA",
        "console_hdr": "CONSOLA EN VIVO",
        "filter_all": "Todos",
        "filter_perfect": "Perfect",
        "filter_reward": "Premio",
        "filter_warn": "Alerta",
        "btn_clear": "Limpiar",
        "btn_copy": "Copiar",
        "res_win": "VICTORIA",
        "res_loss": "DERROTA",
        "res_done": "HECHO",
        "lbl_filter": "Filtro:",
        "set_wheel_title": "Rueda de Timing (Perfect / Good)",
        "set_wheel_switch": "Golpe automático Perfect en la rueda",
        "set_lead_lbl": "Adelanto: {ms} ms",
        "set_afk_title": "Control de Torneo y Anti-AFK",
        "set_interval_lbl": "Intervalo (s):",
        "set_afk_switch": "Salto Anti-AFK (s):",
        "set_playtime_switch": "🎁 Auto Playtime Rewards (recoge cajas Ready! cuando sale '!')",
        "btn_check_now": "🎁 Revisar ahora",
        "set_sys_title": "Servidor Privado (Opcional) y Energía",
        "set_server_url_lbl": "URL Servidor Privado (opcional):",
        "set_reconnect_switch": "Reconectar automáticamente al Servidor Privado",
        "set_sleep_switch": "Evitar suspensión de Windows / pantalla apagada",
        "set_manual_field_note": "ℹ Coloca tu personaje manualmente frente a '[E] Tournament' en el campo antes de pulsar F8.",
        "btn_rejoin_now": "🔄 Reconectar",
        "set_topmost": "Mantener ventana siempre visible",
        "set_lang_title": "🌐 Idioma / Language",
        "set_lang_lbl": "Idioma de la interfaz:",
        "btn_check_upd": "🔄 Buscar actualizaciones",
        "btn_save_settings": "💾  Guardar Ajustes",
        "btn_later": "Luego",
        "btn_cancel": "Cancelar",
        "btn_close": "Cerrar",
        "btn_update_now": "⬇  Actualizar y Reiniciar",
        "st_stopped": "DETENIDO",
        "st_starting": "INICIANDO",
        "st_checking": "REVISANDO",
        "st_in_match": "EN PARTIDO",
        "st_wheel": "RUEDA TIMING",
        "st_waiting": "ESPERANDO ({s}s)",
        "st_playtime": "PLAYTIME REWARD",
        "st_joining": "CONECTANDO",
        "st_error": "ERROR",
        "guide_critical_title": "⚠  REQUISITO CRÍTICO — ¡LÉELO ANTES DE EMPEZAR!",
        "guide_critical_body": "PARA QUE EL BOT FUNCIONE, DEBES IR AL CAMPO Y AL DETENERTE EL TEXTO \"TOURNAMENT\" DEBE SER VISIBLE EN PANTALLA — ¡DE LO CONTRARIO NO FUNCIONARÁ!",
        "guide_critical_sub": "Lleva a tu personaje manualmente al campo, detente justo donde \"[E] Tournament\" se vea claramente en pantalla y solo entonces pulsa F8.",
        "guide_sections": [
            (
                "1. Configuración Paso a Paso",
                "1) Abre Blue Lock Farm en Roblox (pantalla completa F11 o ventana — no la minimices).\n"
                "2) Camina manualmente al campo y quédate quieto frente a '[E] Tournament' hasta ver el aviso fijo.\n"
                "3) Opcional: pulsa F7 para hacer una prueba de pantalla sin clics.\n"
                "4) Pulsa F8 (o el botón verde INICIAR) — vuelve a pulsar F8 para detener al instante.",
            ),
            (
                "2. Menú de Torneo y Prioridades en Partido",
                "• Pulsa 'E' cada intervalo configurado (60s por defecto) y espera si aparece 'Completed!'.\n"
                "• Pulsa 'Equip Best' y entra al partido si Start está amarillo/activo.\n"
                "• En partido analiza 2.0s y elige en orden estricto:\n"
                "   1) Shoot for goal    →    2) Keep ball    →    3) Pass to Player A",
            ),
            (
                "3. Rueda de Timing Perfect Auto-Calibrada",
                "• El cursor se aparta de Forfeit tras cada jugada.\n"
                "• Mide la velocidad de giro en vivo, acierta el centro verde Perfect y calibra el adelanto (ms) automáticamente.",
            ),
            (
                "4. Bóveda de Recompensas y Archivo Diario (00:00–23:59)",
                "• Guarda marcador, duración, % Perfect y premios (nombres limpios + Shadow / Predator / Flow State / Spray Paint) filtrando 'Floor XX'.\n"
                "• Archivo diario con cambio automático a medianoche y exportación a Excel (CSV).",
            ),
            (
                "5. Playtime Rewards, Anti-AFK y Servidor Privado",
                "• Playtime Rewards solo se abre con el icono rojo '!' y recoge cajas 'Ready!' cada 2.5s (nunca pulsa 299 Robux 'Claim All').\n"
                "• Anti-AFK salta con Espacio y el protector evita que Windows entre en suspensión.\n"
                "• URL de Servidor Privado opcional en Ajustes para reconectar si te desconectas.",
            ),
            (
                "6. Atajos y Solución de Problemas",
                "• F8: Iniciar / Detener    • F7: Prueba de pantalla sin clics\n"
                "• Si no abre el torneo, confirma que '[E] Tournament' está visible estando quieto.\n"
                "• Si no detecta opciones en tu monitor, usa Ajustes → 'Select Custom Region'.\n"
                "• Datos locales: %LOCALAPPDATA%\\BlueLockFarmBot (no se borran al actualizar).",
            ),
        ],
    },
    "pt": {
        "app_title": "Blue Lock Farm — Bot AFK de Torneio",
        "group_ops": "OPERAÇÕES",
        "group_sys": "SISTEMA",
        "nav_live": "Console Vivo",
        "nav_matches": "Partidas",
        "nav_rewards": "Recompensas",
        "nav_daily": "Diário e Jogadas",
        "nav_settings": "Configurações",
        "nav_guide": "Guia",
        "page_live_title": "Centro de Controle ao Vivo",
        "page_live_sub": "Registro em tempo real, atalhos e regras ativas do bot",
        "page_matches_title": "Histórico e Análise de Partidas",
        "page_matches_sub": "Placares, taxa de vitória, duração média e exportação Excel",
        "page_rewards_title": "Cofre de Recompensas",
        "page_rewards_sub": "Arquivo visual com filtros de Aura e Spray Paint",
        "page_daily_title": "Arquivo Diário e Jogadas",
        "page_daily_sub": "00:00 – 23:59 estatísticas diárias, gráfico por hora e linha do tempo",
        "page_settings_title": "Configurações do Bot",
        "page_settings_sub": "Roda de tempo, Playtime Rewards, Anti-AFK, idioma e servidor",
        "page_guide_title": "Guia de Uso",
        "page_guide_sub": "Início rápido, atalhos e solução de problemas",
        "bot_status": "STATUS DO BOT",
        "uptime_prefix": "Tempo",
        "btn_test": " Testar (F7)",
        "btn_start": " INICIAR  (F8)",
        "btn_stop": " PARAR  (F8)",
        "btn_update_avail": "⬆  Atualização!",
        "day_label": " Dia:",
        "day_today_active": "● Hoje",
        "day_today": "Hoje",
        "day_today_suffix": "(Hoje)",
        "day_all_label": "🌐 Todos os dias (Total)",
        "day_scope_today": "00:00 – 23:59  ·  Novo dia automático às 00:00",
        "day_scope_all": "Resumo combinado de {n} dias",
        "day_scope_archive": "Dia arquivado (00:00 – 23:59)",
        "btn_day_folder": " Pasta do Dia",
        "kpi_matches": "PARTIDAS",
        "kpi_rewards": "RECOMPENSAS",
        "kpi_moves": "JOGADAS",
        "kpi_wheel": "RODA TIMING",
        "kpi_matches_sub": "Vitórias: {w}  ·  Puladas: {s}",
        "kpi_rewards_pill": "COFRE",
        "console_hdr": "CONSOLE AO VIVO",
        "filter_all": "Todos",
        "filter_perfect": "Perfect",
        "filter_reward": "Prêmio",
        "filter_warn": "Alerta",
        "btn_clear": "Limpar",
        "btn_copy": "Copiar",
        "res_win": "VITÓRIA",
        "res_loss": "DERROTA",
        "res_done": "FIM",
        "lbl_filter": "Filtro:",
        "set_wheel_title": "Roda de Timing (Perfect / Good)",
        "set_wheel_switch": "Acerto automático Perfect na roda",
        "set_lead_lbl": "Avanço: {ms} ms",
        "set_afk_title": "Torneio e Anti-AFK",
        "set_interval_lbl": "Intervalo (s):",
        "set_afk_switch": "Pulo Anti-AFK (s):",
        "set_playtime_switch": "🎁 Auto Playtime Rewards (coleta caixas Ready! quando aparece '!')",
        "btn_check_now": "🎁 Verificar agora",
        "set_sys_title": "Servidor Privado (Opcional) e Energia",
        "set_server_url_lbl": "URL Servidor Privado (opcional):",
        "set_reconnect_switch": "Reconectar ao Servidor Privado se cair",
        "set_sleep_switch": "Impedir suspensão / desligamento de tela",
        "set_manual_field_note": "ℹ Posicione seu personagem manualmente em frente a '[E] Tournament' no campo antes de apertar F8.",
        "btn_rejoin_now": "🔄 Reconectar",
        "set_topmost": "Manter janela sempre no topo",
        "set_lang_title": "🌐 Idioma / Language",
        "set_lang_lbl": "Idioma da interface:",
        "btn_check_upd": "🔄 Verificar atualizações",
        "btn_save_settings": "💾  Salvar Configurações",
        "btn_later": "Depois",
        "btn_cancel": "Cancelar",
        "btn_close": "Fechar",
        "btn_update_now": "⬇  Atualizar e Reiniciar",
        "st_stopped": "PARADO",
        "st_starting": "INICIANDO",
        "st_checking": "VERIFICANDO",
        "st_in_match": "EM PARTIDA",
        "st_wheel": "RODA TIMING",
        "st_waiting": "AGUARDANDO ({s}s)",
        "st_playtime": "PLAYTIME REWARD",
        "st_joining": "CONECTANDO",
        "st_error": "ERRO",
        "guide_critical_title": "⚠  REGRA CRÍTICA — LEIA ANTES DE COMEÇAR!",
        "guide_critical_body": "PARA O BOT FUNCIONAR, VOCÊ PRECISA IR ATÉ O CAMPO E AO PARAR O TEXTO \"TOURNAMENT\" PRECISA ESTAR VISÍVEL NA TELA — CASO CONTRÁRIO NÃO FUNCIONARÁ!",
        "guide_critical_sub": "Leve seu personagem manualmente até o campo, pare onde \"[E] Tournament\" fique bem visível na tela e só então pressione F8.",
        "guide_sections": [
            (
                "1. Configuração Passo a Passo",
                "1) Abra o Blue Lock Farm no Roblox (tela cheia F11 ou janela — não minimize).\n"
                "2) Caminhe manualmente até o campo e fique parado em frente ao '[E] Tournament' visível.\n"
                "3) Opcional: pressione F7 para testar a leitura da tela sem clicar.\n"
                "4) Pressione F8 (ou clique em INICIAR) — aperte F8 novamente para parar na hora.",
            ),
            (
                "2. Menu do Torneio & Prioridades na Partida",
                "• Pressiona 'E' no intervalo definido (padrão 60s) e aguarda se mostrar 'Completed!'.\n"
                "• Clica em 'Equip Best' e inicia a partida sempre que o botão Start estiver amarelo/ativo.\n"
                "• Na partida analisa 2.0s e escolhe na ordem exata:\n"
                "   1) Shoot for goal    →    2) Keep ball    →    3) Pass to Player A",
            ),
            (
                "3. Roda de Timing Perfect Auto-Calibrada",
                "• Move o mouse para uma área segura após cada escolha (nunca clica em Forfeit).\n"
                "• Mede a velocidade da barra em tempo real, acerta o centro verde Perfect e calibra o avanço (ms) ao vivo.",
            ),
            (
                "4. Cofre de Recompensas & Arquivo Diário (00:00–23:59)",
                "• Salva placar, duração, % Perfect e prêmios (nomes limpos + Shadow / Predator / Flow State / Spray Paint) sem ruído de 'Floor XX'.\n"
                "• Separação automática por dia à meia-noite com exportação para Excel (CSV).",
            ),
            (
                "5. Playtime Rewards, Anti-AFK & Servidor Privado",
                "• Playtime Rewards: só abre quando aparece o '!' vermelho e coleta 'Ready!' a cada 2.5s (nunca clica em 299 Robux 'Claim All').\n"
                "• Anti-AFK pula com Espaço e o protetor impede o Windows de suspender.\n"
                "• Link de Servidor Privado opcional em Configurações para reconectar em caso de queda.",
            ),
            (
                "6. Atalhos & Solução de Problemas",
                "• F8: Iniciar / Parar    • F7: Teste de tela sem cliques\n"
                "• Torneio não abre? Confirme se '[E] Tournament' continua visível com o personagem parado.\n"
                "• Opções não detectadas? Use Configurações → 'Select Custom Region'.\n"
                "• Pasta de dados: %LOCALAPPDATA%\\BlueLockFarmBot (mantida em atualizações).",
            ),
        ],
    },
    "ru": {
        "app_title": "Blue Lock Farm — Турнирный AFK Бот",
        "group_ops": "ОПЕРАЦИИ",
        "group_sys": "СИСТЕМА",
        "nav_live": "Консоль",
        "nav_matches": "Матчи",
        "nav_rewards": "Награды",
        "nav_daily": "По дням",
        "nav_settings": "Настройки",
        "nav_guide": "Гайд",
        "page_live_title": "Панель управления Live",
        "page_live_sub": "Журнал событий, горячие клавиши и активные правила бота",
        "page_matches_title": "История матчей и анализ",
        "page_matches_sub": "Счёт, процент побед, среднее время и экспорт в Excel",
        "page_rewards_title": "Хранилище наград",
        "page_rewards_sub": "Визуальный архив наград с фильтрами Aura и Spray Paint",
        "page_daily_title": "Архив по дням и ходам",
        "page_daily_sub": "00:00 – 23:59 статистика по дням, график по часам и таймлайн",
        "page_settings_title": "Настройки бота",
        "page_settings_sub": "Колесо тайминга, Playtime Rewards, Anti-AFK, язык и сервер",
        "page_guide_title": "Руководство",
        "page_guide_sub": "Быстрый старт, горячие клавиши и решение проблем",
        "bot_status": "СТАТУС БОТА",
        "uptime_prefix": "Время",
        "btn_test": " Тест (F7)",
        "btn_start": " СТАРТ  (F8)",
        "btn_stop": " СТОП  (F8)",
        "btn_update_avail": "⬆  Доступно обновление!",
        "day_label": " День:",
        "day_today_active": "● Сегодня",
        "day_today": "Сегодня",
        "day_today_suffix": "(Сегодня)",
        "day_all_label": "🌐 Все дни (Итого)",
        "day_scope_today": "00:00 – 23:59  ·  Новый день в 00:00",
        "day_scope_all": "Сводка за {n} дн.",
        "day_scope_archive": "Архивный день (00:00 – 23:59)",
        "btn_day_folder": " Папка дня",
        "kpi_matches": "МАТЧИ",
        "kpi_rewards": "НАГРАДЫ",
        "kpi_moves": "ХОДЫ",
        "kpi_wheel": "ТАЙМИНГ",
        "kpi_matches_sub": "Победы: {w}  ·  Пропущено: {s}",
        "kpi_rewards_pill": "АРХИВ",
        "console_hdr": "КОНСОЛЬ",
        "filter_all": "Все",
        "filter_perfect": "Perfect",
        "filter_reward": "Награда",
        "filter_warn": "Важно",
        "btn_clear": "Очистить",
        "btn_copy": "Копировать",
        "res_win": "ПОБЕДА",
        "res_loss": "ПОРАЖЕНИЕ",
        "res_done": "ЗАВЕРШЁН",
        "lbl_filter": "Фильтр:",
        "set_wheel_title": "Колесо тайминга (Perfect / Good)",
        "set_wheel_switch": "Авто-попадание в Perfect",
        "set_lead_lbl": "Упреждение: {ms} мс",
        "set_afk_title": "Проверка турнира и Anti-AFK",
        "set_interval_lbl": "Интервал (с):",
        "set_afk_switch": "Прыжок Anti-AFK (с):",
        "set_playtime_switch": "🎁 Авто Playtime Rewards (собирает Ready! при красном '!')",
        "btn_check_now": "🎁 Проверить",
        "set_sys_title": "Приватный сервер (опц.) и Питание",
        "set_server_url_lbl": "Ссылка на приватный сервер:",
        "set_reconnect_switch": "Авто-перезаход на приватный сервер при вылете",
        "set_sleep_switch": "Запретить сон и выключение экрана Windows",
        "set_manual_field_note": "ℹ Встаньте персонажем на поле перед '[E] Tournament' вручную, затем нажмите F8.",
        "btn_rejoin_now": "🔄 Войти",
        "set_topmost": "Поверх всех окон",
        "set_lang_title": "🌐 Язык / Language",
        "set_lang_lbl": "Язык интерфейса:",
        "btn_check_upd": "🔄 Проверить обновления",
        "btn_save_settings": "💾  Сохранить настройки",
        "btn_later": "Позже",
        "btn_cancel": "Отмена",
        "btn_close": "Закрыть",
        "btn_update_now": "⬇  Обновить и перезапустить",
        "st_stopped": "ОСТАНОВЛЕН",
        "st_starting": "ЗАПУСК",
        "st_checking": "ПРОВЕРКА",
        "st_in_match": "В МАТЧЕ",
        "st_wheel": "ТАЙМИНГ",
        "st_waiting": "ОЖИДАНИЕ ({s}с)",
        "st_playtime": "PLAYTIME НАГРАДА",
        "st_joining": "ВХОД НА СЕРВЕР",
        "st_error": "ОШИБКА",
        "guide_critical_title": "⚠  ВАЖНОЕ ТРЕБОВАНИЕ — ПРОЧТИТЕ ПЕРЕД ЗАПУСКОМ!",
        "guide_critical_body": "ЧТОБЫ БОТ РАБОТАЛ, ВЫ ДОЛЖНЫ ВЫЙТИ НА ПОЛЕ И ПРИ ОСТАНОВКЕ НА ЭКРАНЕ ДОЛЖНА БЫТЬ ВИДНА НАДПИСЬ \"TOURNAMENT\" — ИНАЧЕ ОН НЕ БУДЕТ РАБОТАТЬ!",
        "guide_critical_sub": "Дойдите персонажем до поля вручную, остановитесь там, где чётко видна подсказка \"[E] Tournament\", и только после этого нажмите F8.",
        "guide_sections": [
            (
                "1. Пошаговая настройка и запуск",
                "1) Откройте Blue Lock Farm в Roblox (полный экран F11 или окно — не сворачивайте).\n"
                "2) Вручную выйдите на поле и встаньте прямо перед '[E] Tournament', чтобы надпись оставалась видимой.\n"
                "3) По желанию нажмите F7 для теста экрана без кликов (в Консоли видно, что распознаёт бот).\n"
                "4) Нажмите F8 (или зелёную кнопку СТАРТ) — повторное нажатие F8 мгновенно остановит бота.",
            ),
            (
                "2. Турнир и приоритеты в матче",
                "• Бот нажимает 'E' с заданным интервалом (по умолчанию 60с) и ждёт, если указано 'Completed!'.\n"
                "• Нажимает 'Equip Best' и заходит в матч, когда кнопка Start активна (ярко-жёлтая).\n"
                "• В матче сканирует варианты 2.0с и строго выбирает по порядку:\n"
                "   1) Shoot for goal    →    2) Keep ball    →    3) Pass to Player A",
            ),
            (
                "3. Автокалибровка колеса тайминга (Perfect)",
                "• После выбора курсор уводится в безопасную зону (никогда не нажмёт Forfeit).\n"
                "• Бот измеряет скорость вращения стрелки, попадает в центр зелёной зоны Perfect и сам калибрует упреждение (мс).",
            ),
            (
                "4. Хранилище наград и архив по дням (00:00–23:59)",
                "• Записывает счёт, длительность, % Perfect и награды (чистые названия + Shadow / Predator / Flow State / Spray Paint) без мусора 'Floor XX'.\n"
                "• Автоматическое разделение по дням в полночь и экспорт в Excel (CSV).",
            ),
            (
                "5. Playtime Rewards, Anti-AFK и Приватный сервер",
                "• Playtime Rewards открывается только при появлении красного '!', забирает 'Ready!' с паузой 2.5с (не нажимает 299 Robux 'Claim All').\n"
                "• Anti-AFK прыгает пробелом; защита питания не даёт Windows уснуть.\n"
                "• В Настройках можно указать ссылку на приватный сервер для авто-перезахода при вылете.",
            ),
            (
                "6. Горячие клавиши и решение проблем",
                "• F8: Старт / Стоп    • F7: Тест экрана без кликов\n"
                "• Меню турнира не открывается? Убедитесь, что '[E] Tournament' видно на экране, пока персонаж стоит.\n"
                "• Не видит кнопки в матче? Используйте Настройки → 'Select Custom Region'.\n"
                "• Данные хранятся в %LOCALAPPDATA%\\BlueLockFarmBot (не удаляются при обновлениях).",
            ),
        ],
    },
    "ja": {
        "app_title": "Blue Lock Farm — トーナメント AFK Bot",
        "group_ops": "メイン",
        "group_sys": "システム",
        "nav_live": "ライブコンソール",
        "nav_matches": "試合履歴",
        "nav_rewards": "報酬ボックス",
        "nav_daily": "日別アーカイブ",
        "nav_settings": "設定",
        "nav_guide": "ガイド",
        "page_live_title": "ライブコントロール",
        "page_live_sub": "リアルタイムログ、ショートカット、有効なルール",
        "page_matches_title": "試合履歴・分析",
        "page_matches_sub": "スコア記録、勝率、平均時間、Excel出力",
        "page_rewards_title": "報酬ボックス",
        "page_rewards_sub": "オーラ＆スプレーペイントで絞り込める報酬アーカイブ",
        "page_daily_title": "日別アーカイブ・行動履歴",
        "page_daily_sub": "00:00 – 23:59 日別統計、時間帯グラフ、行動ログ",
        "page_settings_title": "ボット設定",
        "page_settings_sub": "タイミングホイール、Playtime報酬、Anti-AFK、言語設定",
        "page_guide_title": "使い方ガイド",
        "page_guide_sub": "クイックスタート、ショートカット、トラブル対処",
        "bot_status": "ボット状態",
        "uptime_prefix": "稼働",
        "btn_test": " テスト (F7)",
        "btn_start": " 開始  (F8)",
        "btn_stop": " 停止  (F8)",
        "btn_update_avail": "⬆  アップデートあり！",
        "day_label": " 日付:",
        "day_today_active": "● 今日",
        "day_today": "今日",
        "day_today_suffix": "(今日)",
        "day_all_label": "🌐 全期間 (合計)",
        "day_scope_today": "00:00 – 23:59  ·  00:00に自動で新しい日を作成",
        "day_scope_all": "全 {n} 日間の合計サマリー",
        "day_scope_archive": "過去アーカイブ (00:00 – 23:59)",
        "btn_day_folder": " フォルダ",
        "kpi_matches": "試合数",
        "kpi_rewards": "報酬数",
        "kpi_moves": "アクション",
        "kpi_wheel": "ホイール精度",
        "kpi_matches_sub": "勝利: {w}  ·  スキップ: {s}",
        "kpi_rewards_pill": "報酬",
        "console_hdr": "ライブコンソール",
        "filter_all": "すべて",
        "filter_perfect": "Perfect",
        "filter_reward": "報酬",
        "filter_warn": "警告",
        "btn_clear": "クリア",
        "btn_copy": "コピー",
        "res_win": "勝利",
        "res_loss": "敗北",
        "res_done": "完了",
        "lbl_filter": "フィルター:",
        "set_wheel_title": "タイミングホイール (Perfect / Good)",
        "set_wheel_switch": "自動でPerfectを狙う",
        "set_lead_lbl": "先行入力: {ms} ms",
        "set_afk_title": "トーナメント監視 & Anti-AFK",
        "set_interval_lbl": "確認間隔 (秒):",
        "set_afk_switch": "Anti-AFK ジャンプ (秒):",
        "set_playtime_switch": "🎁 Playtime報酬の自動回収 (赤い '!' が出たら自動受取)",
        "btn_check_now": "🎁 今すぐ確認",
        "set_sys_title": "プライベートサーバー (任意) & スリープ防止",
        "set_server_url_lbl": "プライベートサーバーURL (任意):",
        "set_reconnect_switch": "切断時にプライベートサーバーへ自動再接続",
        "set_sleep_switch": "Windowsのスリープ / 画面オフを防止",
        "set_manual_field_note": "ℹ F8を押す前に、フィールド上の '[E] Tournament' の前に手動で移動してください。",
        "btn_rejoin_now": "🔄 再接続",
        "set_topmost": "ウィンドウを常に最前面に表示",
        "set_lang_title": "🌐 言語 / Language",
        "set_lang_lbl": "表示言語:",
        "btn_check_upd": "🔄 アップデート確認",
        "btn_save_settings": "💾  設定を保存",
        "btn_later": "後で",
        "btn_cancel": "キャンセル",
        "btn_close": "閉じる",
        "btn_update_now": "⬇  今すぐ更新＆再起動",
        "st_stopped": "停止中",
        "st_starting": "起動中",
        "st_checking": "確認中",
        "st_in_match": "試合中",
        "st_wheel": "ホイール計測",
        "st_waiting": "待機中 ({s}秒)",
        "st_playtime": "報酬回収中",
        "st_joining": "サーバー接続中",
        "st_error": "エラー",
        "guide_critical_title": "⚠  最重要ルール — 開始前に必ずお読みください！",
        "guide_critical_body": "ボットを動作させるには、必ずフィールドへ移動し、立ち止まった状態で画面に「TOURNAMENT」が表示されている必要があります — 表示されていないと動作しません！",
        "guide_critical_sub": "キャラクターを手動でフィールドに移動させ、画面上に「[E] Tournament」がはっきり表示された位置で停止してから F8 を押してください。",
        "guide_sections": [
            (
                "1. ステップ別セットアップ & 起動方法",
                "1) RobloxでBlue Lock Farmを開きます（F11全画面・ウィンドウ両対応／最小化しないでください）。\n"
                "2) 手動でフィールドへ移動し、「[E] Tournament」が表示され続ける位置で停止します。\n"
                "3) 任意：F7キーでクリック無しの画面テストを実行し、認識状態をライブコンソールで確認できます。\n"
                "4) F8キー（または緑の開始ボタン）で開始します。もう一度F8を押すといつでも即停止します。",
            ),
            (
                "2. トーナメント進行 & 試合中の優先順位",
                "• 設定した間隔（初期値60秒）で「E」を押します。「Completed!」表示中は自動で待機します。\n"
                "• メニューが開いたら「Equip Best」を押し、Startが黄色く有効ならそのまま試合に入ります。\n"
                "• 試合中は2.0秒スキャンし、必ず以下の優先順位で選択します：\n"
                "   1) Shoot for goal    →    2) Keep ball    →    3) Pass to Player A",
            ),
            (
                "3. 自動キャリブレーション Perfect タイミングホイール",
                "• 選択直後にカーソルを安全エリアへ退避し、Forfeit誤クリックを防ぎます。\n"
                "• 回転速度をリアルタイム計測して緑のPerfect中央を狙い、実際の判定から先行入力(ms)を自動調整します。",
            ),
            (
                "4. 報酬ボックス & 日別アーカイブ (00:00–23:59)",
                "• スコア、試合時間、Perfect率、報酬カード（正確なロッカー名 + Shadow / Predator / Flow State / Spray Paint）を記録し、「Floor XX」誤検出を除外します。\n"
                "• 毎日00:00に自動で新しい日へ切り替わり、Excel (CSV) 出力にも対応しています。",
            ),
            (
                "5. Playtime報酬・Anti-AFK・プライベートサーバー",
                "• Playtime報酬：赤い「!」が出た時だけ開き、「Ready!」を2.5秒間隔で回収（299 RobuxのClaim Allは絶対に押しません）。\n"
                "• Anti-AFK（Spaceジャンプ）とWindowsスリープ防止が自動稼働します。\n"
                "• 設定にプライベートサーバーURLを入れると切断時に自動再接続できます（再接続後は手動でフィールドへ移動してください）。",
            ),
            (
                "6. ショートカット & トラブルシューティング",
                "• F8：ボット開始 / 停止    • F7：画面テスト（クリック無し）\n"
                "• メニューが開かない場合：立ち止まった状態で「[E] Tournament」が見えているか確認してください。\n"
                "• 選択肢が認識されない場合：設定 →「Select Custom Region」でエリアを指定してください。\n"
                "• データ保存先：%LOCALAPPDATA%\\BlueLockFarmBot（アップデートしても消えません）。",
            ),
        ],
    },
}


def tr(lang: str, key: str, **kwargs: object) -> str:
    """Lookup localized string with automatic fallback to English."""
    code = normalize_lang(lang)
    val = _STRINGS.get(code, {}).get(key)
    if val is None:
        val = _STRINGS["en"].get(key, key)
    if isinstance(val, str) and kwargs:
        try:
            return val.format(**kwargs)
        except Exception:
            return val
    return str(val)


def get_guide_sections(lang: str) -> List[Tuple[str, str]]:
    code = normalize_lang(lang)
    secs = _STRINGS.get(code, {}).get("guide_sections")
    if not secs:
        secs = _STRINGS["en"]["guide_sections"]
    return list(secs)  # type: ignore[arg-type]


def format_day(day_key: str, today_key: str | None = None, lang: str = "en") -> str:
    """Format '2026-11-28' cleanly in the active language."""
    code = normalize_lang(lang)
    if day_key == "ALL":
        return tr(code, "day_all_label")
    try:
        y, m, d = (int(p) for p in day_key.split("-"))
        months = MONTH_NAMES.get(code, MONTH_NAMES["en"])
        m_name = months[m] if 1 <= m <= 12 else f"{m:02d}"
        if code == "ja":
            base = f"{y}年{m_name}{d}日"
        elif code == "en":
            base = f"{m_name} {d}, {y}"
        else:
            base = f"{d} {m_name} {y}"
    except Exception:
        base = day_key
    if today_key and day_key == today_key:
        return f"{base} {tr(code, 'day_today_suffix')}"
    return base


def translate_state(raw_state: str, lang: str) -> str:
    """Translate internal Turkish bot_core state strings into the active UI language."""
    code = normalize_lang(lang)
    s = (raw_state or "").strip()
    m_wait = re.match(r"^BEKLİYOR\s*\((\d+)s\)$", s)
    if m_wait:
        return tr(code, "st_waiting", s=m_wait.group(1))
    mapping = {
        "DURDURULDU": "st_stopped",
        "BAŞLATILIYOR": "st_starting",
        "KONTROL EDİLİYOR": "st_checking",
        "MAÇTA": "st_in_match",
        "ÇEMBER TAKİBİ": "st_wheel",
        "PLAYTIME ÖDÜL": "st_playtime",
        "SUNUCUYA GİRİLİYOR": "st_joining",
        "HATA": "st_error",
    }
    k = mapping.get(s)
    return tr(code, k) if k else s
