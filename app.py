"""Premium Blue Lock Egoist Dark desktop application for Blue Lock Farm AFK Bot (Multi-Language v3.0)."""

from __future__ import annotations

import datetime
import os
import subprocess
import sys
import threading
import time
import tkinter as tk
from tkinter import messagebox
from typing import Callable, List, Optional, Tuple

import customtkinter as ctk
from PIL import Image

import i18n
import input_win32 as inp
import server_navigator as nav
import ui_art
import updater
import vision
from app_paths import append_line_durable
from bot_core import (
    BotConfig,
    BotStats,
    TournamentBot,
    clear_runtime_logs,
    get_app_dir,
    run_live_diagnostic,
)
from daily_store import ALL_DAYS_KEY, DailyArchiveStore
from rewards_store import MatchRecord, RewardEntry, RewardStore
from version import APP_VERSION

# Stable internal tab identifiers (language-independent)
TAB_LIVE = "live"
TAB_MATCHES = "matches"
TAB_REWARDS = "rewards"
TAB_DAILY = "daily"
TAB_SETTINGS = "settings"
TAB_GUIDE = "guide"


def resource_path(rel_path: str) -> str:
    """Resolve bundled asset path in both PyInstaller frozen EXE and source mode."""
    base = getattr(sys, "_MEIPASS", os.path.dirname(os.path.abspath(__file__)))
    return os.path.join(base, rel_path)


def aura_colors(aura: str) -> Tuple[str, str]:
    """Return (text_color, badge_bg) matching Blue Lock Farm aura rarities."""
    low = aura.lower()
    if "predator" in low:
        return "#FB7185", "#3B111C"
    if "flow" in low:
        return "#38BDF8", "#0C2A3E"
    if "shadow" in low:
        return "#C084FC", "#28153E"
    return "#CBD5E1", "#1E293B"


class RegionSelectorOverlay(tk.Toplevel):
    """Fullscreen translucent overlay to let the user drag-select a custom match options region."""

    def __init__(
        self,
        master: tk.Misc,
        on_selected: Callable[[Tuple[int, int, int, int]], None],
        prompt_text: str,
    ) -> None:
        super().__init__(master)
        self._on_selected = on_selected
        self.attributes("-fullscreen", True)
        self.attributes("-topmost", True)
        self.attributes("-alpha", 0.30)
        self.configure(bg="black")

        self.canvas = tk.Canvas(self, bg="black", highlightthickness=0, cursor="cross")
        self.canvas.pack(fill=tk.BOTH, expand=True)

        sw, _ = inp.get_screen_size()
        self.canvas.create_text(
            sw // 2,
            64,
            text=prompt_text,
            fill="#00D9FF",
            font=("Segoe UI", 16, "bold"),
        )

        self._start_x = 0
        self._start_y = 0
        self._rect_id: Optional[int] = None

        self.canvas.bind("<ButtonPress-1>", self._on_press)
        self.canvas.bind("<B1-Motion>", self._on_drag)
        self.canvas.bind("<ButtonRelease-1>", self._on_release)
        self.bind("<Escape>", lambda _e: self._cancel())

    def _cancel(self) -> None:
        self.destroy()
        self.master.deiconify()

    def _on_press(self, event: tk.Event) -> None:
        self._start_x = event.x_root
        self._start_y = event.y_root
        if self._rect_id:
            self.canvas.delete(self._rect_id)
        self._rect_id = self.canvas.create_rectangle(
            event.x, event.y, event.x, event.y, outline="#00D9FF", width=3
        )

    def _on_drag(self, event: tk.Event) -> None:
        if self._rect_id:
            self.canvas.coords(
                self._rect_id,
                self._start_x - self.winfo_rootx(),
                self._start_y - self.winfo_rooty(),
                event.x,
                event.y,
            )

    def _on_release(self, event: tk.Event) -> None:
        x1 = min(self._start_x, event.x_root)
        y1 = min(self._start_y, event.y_root)
        x2 = max(self._start_x, event.x_root)
        y2 = max(self._start_y, event.y_root)
        w = x2 - x1
        h = y2 - y1
        self.destroy()
        if w >= 80 and h >= 60:
            self._on_selected((int(x1), int(y1), int(w), int(h)))
        else:
            self.master.deiconify()


class UpdateDialog(ctk.CTkToplevel):
    """Sleek 1-click update modal showing changelog, SHA-256 verification, and live download progress."""

    def __init__(self, master: "BlueLockDesktopApp", info: updater.UpdateInfo) -> None:
        super().__init__(master)
        self._app = master
        self._info = info
        self._cancel_event = threading.Event()
        self._downloading = False
        lang = master.lang

        self.title(i18n.tr(lang, "upd_dlg_title", ver=info.latest_version))
        self.geometry("490x360")
        self.resizable(False, False)
        self.configure(fg_color=master.BG)
        self.transient(master)
        self.grab_set()
        self.protocol("WM_DELETE_WINDOW", self._on_cancel)

        card = ctk.CTkFrame(
            self, fg_color=master.SURFACE, corner_radius=14, border_width=1, border_color=master.BORDER
        )
        card.pack(fill="both", expand=True, padx=14, pady=14)

        ctk.CTkLabel(
            card,
            text=f"⬆  {i18n.tr(lang, 'upd_dlg_title', ver=info.latest_version)}",
            font=ctk.CTkFont(family="Segoe UI", size=17, weight="bold"),
            text_color=master.GOLD,
        ).pack(anchor="w", padx=16, pady=(14, 2))

        size_mb = info.size_bytes / (1024 * 1024) if info.size_bytes > 0 else 0.0
        mode_lbl = i18n.tr(lang, "upd_mode_exe") if info.mode == "exe" else i18n.tr(lang, "upd_mode_full")
        size_txt = f"  •  {size_mb:.1f} MB ({mode_lbl})" if size_mb > 0 else f"  •  {mode_lbl}"
        ctk.CTkLabel(
            card,
            text=i18n.tr(lang, "upd_cur_new", cur=info.current_version, new=info.latest_version) + size_txt,
            font=ctk.CTkFont(family="Segoe UI", size=11, weight="bold"),
            text_color=master.CYAN,
        ).pack(anchor="w", padx=16, pady=(0, 8))

        notes_box = ctk.CTkTextbox(
            card,
            height=120,
            corner_radius=9,
            fg_color=master.BG,
            border_width=1,
            border_color=master.BORDER,
            text_color=master.TEXT,
            font=ctk.CTkFont(family="Segoe UI", size=11),
            wrap="word",
        )
        notes_box.pack(fill="x", padx=16, pady=(0, 8))
        notes_box.insert("1.0", info.notes or i18n.tr(lang, "upd_default_notes"))
        notes_box.configure(state="disabled")

        ctk.CTkLabel(
            card,
            text=i18n.tr(lang, "upd_safe_note"),
            font=ctk.CTkFont(family="Segoe UI", size=11),
            text_color=master.GREEN,
        ).pack(anchor="w", padx=16, pady=(0, 8))

        self.progress_bar = ctk.CTkProgressBar(
            card, height=10, corner_radius=5, fg_color=master.BG, progress_color=master.GREEN
        )
        self.progress_bar.set(0.0)
        self.progress_bar.pack(fill="x", padx=16, pady=(0, 4))

        self.progress_lbl = ctk.CTkLabel(
            card,
            text=i18n.tr(lang, "upd_ready_hint"),
            font=ctk.CTkFont(family="Segoe UI", size=11),
            text_color=master.MUTED,
        )
        self.progress_lbl.pack(anchor="w", padx=16, pady=(0, 10))

        btn_row = ctk.CTkFrame(card, fg_color="transparent")
        btn_row.pack(fill="x", padx=16, pady=(0, 12))

        self.cancel_btn = ctk.CTkButton(
            btn_row,
            text=i18n.tr(lang, "btn_later"),
            command=self._on_cancel,
            height=36,
            width=95,
            corner_radius=9,
            fg_color=master.SURFACE_ALT,
            hover_color=master.SURFACE_HOVER,
            font=ctk.CTkFont(family="Segoe UI", size=12),
        )
        self.cancel_btn.pack(side="left")

        self.install_btn = ctk.CTkButton(
            btn_row,
            text=i18n.tr(lang, "btn_update_now"),
            command=self._start_download,
            height=36,
            corner_radius=9,
            fg_color=master.GREEN,
            hover_color=master.GREEN_HOVER,
            text_color="#022C22",
            font=ctk.CTkFont(family="Segoe UI", size=12, weight="bold"),
        )
        self.install_btn.pack(side="right", fill="x", expand=True, padx=(10, 0))

    def _on_cancel(self) -> None:
        if self._downloading:
            self._cancel_event.set()
        try:
            self.destroy()
        except Exception:
            pass

    def _start_download(self) -> None:
        lang = self._app.lang
        if self._downloading:
            return
        if not updater.can_self_update():
            messagebox.showinfo(
                i18n.tr(lang, "upd_dev_title"),
                i18n.tr(lang, "upd_dev_msg", ver=self._info.latest_version),
                parent=self,
            )
            return

        if self._app.bot.is_running:
            self._app.toggle_bot()

        self._downloading = True
        self.install_btn.configure(state="disabled", text=i18n.tr(lang, "btn_downloading"))
        self.cancel_btn.configure(text=i18n.tr(lang, "btn_cancel"))
        self.progress_lbl.configure(text=i18n.tr(lang, "btn_downloading"), text_color=self._app.CYAN)

        def worker() -> None:
            try:
                def on_prog(done: int, total: int) -> None:
                    frac = (done / float(total)) if total > 0 else 0.0
                    mb_d = done / (1024 * 1024)
                    mb_t = total / (1024 * 1024)
                    txt = (
                        i18n.tr(lang, "upd_dl_prog", pct=int(round(frac * 100)), d=mb_d, t=mb_t)
                        if total > 0
                        else i18n.tr(lang, "upd_dl_mb", d=mb_d)
                    )
                    self.after(0, lambda f=min(1.0, frac), s=txt: self._set_prog(f, s))

                dl_path = updater.download_update(
                    self._info, progress_cb=on_prog, cancel_event=self._cancel_event
                )
                self.after(0, lambda: self._set_prog(1.0, i18n.tr(lang, "upd_sha_ok")))
                updater.launch_self_updater(dl_path, self._info)
                self._app.after(200, self._app._on_close)
            except Exception as exc:
                self.after(0, lambda msg=str(exc): self._on_error(msg))

        threading.Thread(target=worker, name="UpdateDownloader", daemon=True).start()

    def _set_prog(self, frac: float, text: str) -> None:
        try:
            self.progress_bar.set(frac)
            self.progress_lbl.configure(text=text)
        except Exception:
            pass

    def _on_error(self, msg: str) -> None:
        self._downloading = False
        lang = self._app.lang
        try:
            self.install_btn.configure(state="normal", text=i18n.tr(lang, "btn_retry"))
            self.cancel_btn.configure(text=i18n.tr(lang, "btn_close"))
            self.progress_lbl.configure(text=f"Error: {msg}", text_color=self._app.RED)
        except Exception:
            pass


class BlueLockDesktopApp(ctk.CTk):
    # Blue Lock Egoist Dark Palette
    BG = "#070B14"
    SURFACE = "#0F1626"
    SURFACE_ALT = "#162036"
    SURFACE_HOVER = "#1E2B47"
    BORDER = "#1F2E4D"
    TEXT = "#F8FAFC"
    MUTED = "#94A3B8"
    DIM = "#64748B"

    CYAN = "#00D9FF"
    CYAN_DARK = "#083344"
    GREEN = "#10B981"
    GREEN_HOVER = "#059669"
    RED = "#F43F5E"
    RED_HOVER = "#E11D48"
    GOLD = "#FBBF24"
    VIOLET = "#A855F7"

    def __init__(self) -> None:
        ctk.set_appearance_mode("dark")
        ctk.set_default_color_theme("blue")
        super().__init__()

        self.config_data = BotConfig.load()
        self.lang = i18n.normalize_lang(self.config_data.language)

        self.title(self._t("app_title"))
        self.geometry("1220x780")
        self.minsize(1080, 680)
        self.configure(fg_color=self.BG)

        icon_ico = resource_path(os.path.join("assets", "app_icon.ico"))
        if os.path.exists(icon_ico):
            try:
                self.iconbitmap(icon_ico)
            except Exception:
                pass

        self._thumb_refs: List[ctk.CTkImage] = []
        self._logo_img: Optional[ctk.CTkImage] = None
        icon_png = resource_path(os.path.join("assets", "app_icon.png"))
        if os.path.exists(icon_png):
            try:
                pil_logo = Image.open(icon_png)
                self._logo_img = ctk.CTkImage(light_image=pil_logo, dark_image=pil_logo, size=(46, 46))
            except Exception:
                self._logo_img = None

        self.daily_store = DailyArchiveStore()
        self.reward_store = RewardStore(daily_store=self.daily_store)
        self._known_today_key = self.daily_store.today_key()
        self._selected_day = self._known_today_key
        self._day_label_to_key: dict[str, str] = {}
        self._day_keys_order: list[str] = []
        self._reward_filter = "ALL"
        self._move_filter = "ALL"
        self._live_log_filter = "ALL"
        self._current_state = "DURDURULDU"
        self._active_tab = TAB_LIVE
        self._kpi_bar_refs: dict[str, ctk.CTkImage] = {}
        self._hourly_chart_ref: Optional[ctk.CTkImage] = None
        self._dirty_tabs: set[str] = {TAB_MATCHES, TAB_REWARDS, TAB_DAILY}
        self._shell: Optional[ctk.CTkFrame] = None

        self.bot = TournamentBot(
            config=self.config_data,
            reward_store=self.reward_store,
            on_log=self._threadsafe_log,
            on_state=self._threadsafe_state,
            on_stats=self._threadsafe_stats,
            on_reward=self._threadsafe_reward,
            on_match=self._threadsafe_match,
            daily_store=self.daily_store,
            on_day_rollover=self._threadsafe_day_rollover,
        )

        self._session_start_ts: Optional[float] = None
        self._uptime_job: Optional[str] = None
        self._closing = False
        self._hotkey_stop = threading.Event()
        self._available_update: Optional[updater.UpdateInfo] = None

        self._build_ui()
        self._refresh_day_selector()
        self._load_persisted_logs_and_kpis()
        self._update_rules_strip()
        self._start_hotkey_listener()
        self._tick_uptime()
        self.protocol("WM_DELETE_WINDOW", self._on_close)

        self._append_log(
            f"Blue Lock Farm Bot v{APP_VERSION} ready! Data folder: {get_app_dir()}",
            persist=False,
        )
        self.after(2500, lambda: self._check_updates_async(manual=False))

    # ── Localization Helpers ───────────────────────────────────────────────────
    def _t(self, key: str, **kwargs: object) -> str:
        return i18n.tr(self.lang, key, **kwargs)

    def _fmt_day(self, day_key: str, today_key: Optional[str] = None) -> str:
        return i18n.format_day(day_key, today_key=today_key, lang=self.lang)

    def _on_language_selected(self, label: str) -> None:
        new_code = i18n.LANG_LABEL_TO_CODE.get(label, "en")
        if new_code == self.lang:
            return
        self.lang = new_code
        self.config_data.language = new_code
        self.config_data.save()
        self._rebuild_ui_for_language()

    def _rebuild_ui_for_language(self) -> None:
        cur_tab = self._active_tab
        self.title(self._t("app_title"))
        if self._shell is not None:
            self._shell.destroy()
            self._shell = None
        self._dirty_tabs = {TAB_MATCHES, TAB_REWARDS, TAB_DAILY}
        self._build_ui()
        self._refresh_day_selector()
        self._load_persisted_logs_and_kpis()
        self._update_rules_strip()
        self._select_navigation(cur_tab)
        self._apply_state_visual(self._current_state)
        if self._available_update and self._available_update.update_available:
            self.update_btn.configure(text=f"⬆  v{self._available_update.latest_version}")
            self.update_btn.pack(fill="x", padx=10, pady=(6, 8))

    # ── UI Construction ────────────────────────────────────────────────────────
    def _build_ui(self) -> None:
        shell = ctk.CTkFrame(self, fg_color=self.BG, corner_radius=0)
        shell.pack(fill="both", expand=True)
        self._shell = shell

        # ── Left Navigation Sidebar (Deep Space Obsidian) ──────────────────────
        sidebar = ctk.CTkFrame(
            shell, width=234, fg_color="#080E1C", corner_radius=0,
            border_width=1, border_color="#16223A",
        )
        sidebar.pack(side="left", fill="y")
        sidebar.pack_propagate(False)

        brand = ctk.CTkFrame(sidebar, fg_color="transparent")
        brand.pack(fill="x", padx=16, pady=(18, 14))
        if self._logo_img is not None:
            ctk.CTkLabel(brand, text="", image=self._logo_img).pack(side="left", padx=(0, 10))
        brand_copy = ctk.CTkFrame(brand, fg_color="transparent")
        brand_copy.pack(side="left", fill="x", expand=True)
        ctk.CTkLabel(
            brand_copy, text="BLUE LOCK", text_color=self.TEXT,
            font=ctk.CTkFont(family="Segoe UI", size=15, weight="bold"),
        ).pack(anchor="w")
        ctk.CTkLabel(
            brand_copy, text=self._t("brand_sub"), text_color=self.CYAN,
            font=ctk.CTkFont(family="Consolas", size=9, weight="bold"),
        ).pack(anchor="w", pady=(1, 0))

        ctk.CTkFrame(sidebar, height=1, fg_color="#16243E").pack(fill="x", padx=14, pady=(0, 12))

        self._nav_items: dict[str, tuple[ctk.CTkFrame, ctk.CTkButton, str]] = {}
        self._nav_badges: dict[str, ctk.CTkLabel] = {}
        self._page_meta: dict[str, tuple[str, str]] = {
            TAB_LIVE: (self._t("page_live_title"), self._t("page_live_sub")),
            TAB_MATCHES: (self._t("page_matches_title"), self._t("page_matches_sub")),
            TAB_REWARDS: (self._t("page_rewards_title"), self._t("page_rewards_sub")),
            TAB_DAILY: (self._t("page_daily_title"), self._t("page_daily_sub")),
            TAB_SETTINGS: (self._t("page_settings_title"), self._t("page_settings_sub")),
            TAB_GUIDE: (self._t("page_guide_title"), self._t("page_guide_sub")),
        }

        self.content_area = ctk.CTkFrame(shell, fg_color=self.BG, corner_radius=0)
        self.content_area.pack(side="left", fill="both", expand=True)

        self.tabs = ctk.CTkTabview(
            self.content_area,
            command=self._on_tab_changed,
            fg_color=self.SURFACE,
            segmented_button_fg_color=self.BG,
            segmented_button_selected_color="#1D4ED8",
            segmented_button_selected_hover_color="#2563EB",
            segmented_button_unselected_color=self.SURFACE_ALT,
            segmented_button_unselected_hover_color=self.SURFACE_HOVER,
            border_width=1,
            border_color=self.BORDER,
            corner_radius=14,
        )

        nav_groups = [
            (
                self._t("group_ops"),
                [
                    ("live", self._t("nav_live"), TAB_LIVE, False),
                    ("matches", self._t("nav_matches"), TAB_MATCHES, True),
                    ("rewards", self._t("nav_rewards"), TAB_REWARDS, True),
                    ("daily", self._t("nav_daily"), TAB_DAILY, False),
                ],
            ),
            (
                self._t("group_sys"),
                [
                    ("settings", self._t("nav_settings"), TAB_SETTINGS, False),
                    ("guide", self._t("nav_guide"), TAB_GUIDE, False),
                ],
            ),
        ]

        for g_idx, (group_title, items) in enumerate(nav_groups):
            ctk.CTkLabel(
                sidebar, text=group_title, text_color="#475569",
                font=ctk.CTkFont(family="Segoe UI", size=9, weight="bold"),
            ).pack(anchor="w", padx=18, pady=(8 if g_idx > 0 else 0, 5))

            for icon_key, label, tab_id, has_badge in items:
                row = ctk.CTkFrame(sidebar, fg_color="transparent", height=38)
                row.pack(fill="x", padx=10, pady=2)
                row.pack_propagate(False)

                marker = ctk.CTkFrame(row, fg_color="transparent", width=3, corner_radius=2)
                marker.pack(side="left", fill="y", padx=(0, 6), pady=4)

                button = ctk.CTkButton(
                    row,
                    text=f"  {label}",
                    image=ui_art.get_nav_icon(icon_key, "#64748B", 17),
                    compound="left",
                    anchor="w",
                    height=36,
                    corner_radius=9,
                    fg_color="transparent",
                    hover_color="#111C33",
                    text_color=self.MUTED,
                    font=ctk.CTkFont(family="Segoe UI", size=12, weight="bold"),
                    command=lambda n=tab_id: self._select_navigation(n),
                )
                button.pack(side="left", fill="both", expand=True)
                self._nav_items[tab_id] = (marker, button, icon_key)

                if has_badge:
                    badge = ctk.CTkLabel(
                        row,
                        text="0",
                        fg_color="#132038",
                        text_color="#94A3B8",
                        corner_radius=8,
                        font=ctk.CTkFont(family="Consolas", size=10, weight="bold"),
                        padx=7,
                        pady=1,
                    )
                    badge.place(relx=0.95, rely=0.5, anchor="e")
                    self._nav_badges[tab_id] = badge

        # Sidebar footer: quick language selector + live telemetry + version + auto-updater CTA
        footer = ctk.CTkFrame(
            sidebar, fg_color="#0D1629", corner_radius=12, border_width=1, border_color="#1B2A47"
        )
        footer.pack(side="bottom", fill="x", padx=12, pady=12)

        lang_row = ctk.CTkFrame(footer, fg_color="transparent")
        lang_row.pack(fill="x", padx=10, pady=(9, 4))
        ctk.CTkLabel(
            lang_row, text="🌐", text_color=self.CYAN,
            font=ctk.CTkFont(family="Segoe UI", size=12),
        ).pack(side="left", padx=(2, 6))
        self.sidebar_lang_menu = ctk.CTkOptionMenu(
            lang_row,
            values=[lbl for _, lbl in i18n.LANGUAGES],
            command=self._on_language_selected,
            height=24,
            corner_radius=7,
            fg_color="#13213A",
            button_color="#1D4ED8",
            button_hover_color="#2563EB",
            dropdown_fg_color=self.SURFACE,
            dropdown_hover_color=self.SURFACE_HOVER,
            text_color=self.TEXT,
            font=ctk.CTkFont(family="Segoe UI", size=10, weight="bold"),
        )
        self.sidebar_lang_menu.set(i18n.LANG_CODE_TO_LABEL.get(self.lang, "English"))
        self.sidebar_lang_menu.pack(side="left", fill="x", expand=True)

        ctk.CTkFrame(footer, height=1, fg_color="#182744").pack(fill="x", padx=10, pady=(4, 6))

        ft_hdr = ctk.CTkFrame(footer, fg_color="transparent")
        ft_hdr.pack(fill="x", padx=12, pady=(0, 5))
        ctk.CTkLabel(
            ft_hdr, text=self._t("bot_status"), text_color="#64748B",
            font=ctk.CTkFont(family="Segoe UI", size=9, weight="bold"),
        ).pack(side="left")
        ctk.CTkLabel(
            ft_hdr, text=f"v{APP_VERSION}", fg_color="#13213A", text_color=self.CYAN,
            corner_radius=6, font=ctk.CTkFont(family="Consolas", size=9, weight="bold"), padx=6, pady=1,
        ).pack(side="right")

        self.status_pill = ctk.CTkLabel(
            footer, text=f"●  {i18n.translate_state(self._current_state, self.lang)}",
            fg_color="#182236", text_color=self.MUTED,
            corner_radius=8, font=ctk.CTkFont(family="Segoe UI", size=11, weight="bold"), padx=10, pady=5,
        )
        self.status_pill.pack(fill="x", padx=10)

        self.uptime_lbl = ctk.CTkLabel(
            footer, text=f"{self._t('uptime_prefix')}  00:00:00",
            font=ctk.CTkFont(family="Consolas", size=10), text_color=self.DIM,
        )
        self.uptime_lbl.pack(anchor="w", padx=12, pady=(6, 9))

        self.update_btn = ctk.CTkButton(
            footer, text=self._t("btn_update_avail"), command=self._open_update_dialog,
            height=30, corner_radius=8, fg_color="#854D0E", hover_color="#A16207",
            text_color="#FEF3C7", font=ctk.CTkFont(family="Segoe UI", size=10, weight="bold"),
        )

        # ── Top Command Bar ────────────────────────────────────────────────────
        top = ctk.CTkFrame(self.content_area, fg_color="transparent")
        top.pack(fill="x", padx=18, pady=(14, 8))

        top_title = ctk.CTkFrame(top, fg_color="transparent")
        top_title.pack(side="left", fill="x", expand=True)
        self.page_title_lbl = ctk.CTkLabel(
            top_title, text=self._t("page_live_title"), text_color=self.TEXT,
            font=ctk.CTkFont(family="Segoe UI", size=20, weight="bold"),
        )
        self.page_title_lbl.pack(anchor="w")
        self.page_subtitle_lbl = ctk.CTkLabel(
            top_title, text=self._t("page_live_sub"),
            text_color=self.MUTED, font=ctk.CTkFont(family="Segoe UI", size=10),
        )
        self.page_subtitle_lbl.pack(anchor="w", pady=(1, 0))

        action_group = ctk.CTkFrame(top, fg_color="transparent")
        action_group.pack(side="right", pady=2)

        self.test_btn = ctk.CTkButton(
            action_group,
            text=self._t("btn_test"),
            image=ui_art.get_nav_icon("scan", "#CBD5E1", 15),
            compound="left",
            command=self.run_test,
            height=38,
            width=122,
            corner_radius=10,
            fg_color=self.SURFACE,
            hover_color=self.SURFACE_HOVER,
            border_width=1,
            border_color=self.BORDER,
            text_color=self.TEXT,
            font=ctk.CTkFont(family="Segoe UI", size=12, weight="bold"),
        )
        self.test_btn.pack(side="left", padx=(0, 8))

        is_running = self.bot.is_running
        self.toggle_btn = ctk.CTkButton(
            action_group,
            text=self._t("btn_stop") if is_running else self._t("btn_start"),
            image=ui_art.get_nav_icon("stop" if is_running else "play", "#FFFFFF" if is_running else "#022C22", 14),
            compound="left",
            command=self.toggle_bot,
            height=38,
            width=172,
            corner_radius=10,
            fg_color=self.RED if is_running else self.GREEN,
            hover_color=self.RED_HOVER if is_running else self.GREEN_HOVER,
            text_color="white" if is_running else "#022C22",
            font=ctk.CTkFont(family="Segoe UI", size=13, weight="bold"),
        )
        self.toggle_btn.pack(side="left")

        # ── Global Day Selector Bar ────────────────────────────────────────────
        day_bar = ctk.CTkFrame(
            self.content_area, fg_color=self.SURFACE, corner_radius=11, border_width=1, border_color=self.BORDER
        )
        day_bar.pack(fill="x", padx=18, pady=(0, 10))

        ctk.CTkLabel(
            day_bar,
            text=self._t("day_label"),
            image=ui_art.get_nav_icon("daily", self.CYAN, 15),
            compound="left",
            font=ctk.CTkFont(family="Segoe UI", size=11, weight="bold"),
            text_color=self.CYAN,
        ).pack(side="left", padx=(12, 8), pady=6)

        self.day_prev_btn = ctk.CTkButton(
            day_bar, text="◀", command=self._select_prev_day, width=28, height=26, corner_radius=7,
            fg_color=self.SURFACE_ALT, hover_color=self.SURFACE_HOVER,
            font=ctk.CTkFont(family="Segoe UI", size=10, weight="bold"),
        )
        self.day_prev_btn.pack(side="left", padx=(0, 4), pady=6)

        self.day_menu = ctk.CTkOptionMenu(
            day_bar,
            values=[self._fmt_day(self._selected_day, self._known_today_key)],
            command=self._on_day_menu_selected,
            width=218,
            height=28,
            corner_radius=8,
            fg_color=self.SURFACE_ALT,
            button_color="#1D4ED8",
            button_hover_color="#2563EB",
            dropdown_fg_color=self.SURFACE,
            dropdown_hover_color=self.SURFACE_HOVER,
            text_color=self.TEXT,
            font=ctk.CTkFont(family="Segoe UI", size=11, weight="bold"),
        )
        self.day_menu.pack(side="left", padx=(0, 4), pady=6)

        self.day_next_btn = ctk.CTkButton(
            day_bar, text="▶", command=self._select_next_day, width=28, height=26, corner_radius=7,
            fg_color=self.SURFACE_ALT, hover_color=self.SURFACE_HOVER,
            font=ctk.CTkFont(family="Segoe UI", size=10, weight="bold"),
        )
        self.day_next_btn.pack(side="left", padx=(0, 8), pady=6)

        self.day_today_btn = ctk.CTkButton(
            day_bar,
            text=self._t("day_today_active"),
            command=self._jump_to_today,
            width=84,
            height=26,
            corner_radius=7,
            fg_color="#065F46",
            hover_color="#047857",
            text_color="#ECFDF5",
            font=ctk.CTkFont(family="Segoe UI", size=11, weight="bold"),
        )
        self.day_today_btn.pack(side="left", padx=(0, 8), pady=6)

        self.day_scope_badge = ctk.CTkLabel(
            day_bar, text=self._t("day_scope_today"),
            font=ctk.CTkFont(family="Segoe UI", size=10), text_color=self.DIM,
        )
        self.day_scope_badge.pack(side="left", padx=(2, 0), pady=6)

        ctk.CTkButton(
            day_bar,
            text=self._t("btn_day_folder"),
            image=ui_art.get_nav_icon("folder", "#CBD5E1", 14),
            compound="left",
            command=self._open_selected_day_folder,
            width=118,
            height=26,
            corner_radius=7,
            fg_color=self.SURFACE_ALT,
            hover_color=self.SURFACE_HOVER,
            font=ctk.CTkFont(family="Segoe UI", size=11),
        ).pack(side="right", padx=(0, 10), pady=6)

        # ── Four Visual KPI Cards ──────────────────────────────────────────────
        kpi_grid = ctk.CTkFrame(self.content_area, fg_color="transparent")
        kpi_grid.pack(fill="x", padx=18, pady=(0, 12))
        for c in range(4):
            kpi_grid.grid_columnconfigure(c, weight=1, uniform="kpi")

        self.kpi_matches_val, self.kpi_matches_sub, self.kpi_matches_pill, self.kpi_matches_bar = self._make_kpi_card(
            kpi_grid, 0, self._t("kpi_matches"), "0", self._t("kpi_matches_sub", w=0, s=0), self.CYAN, "matches"
        )
        self.kpi_rewards_val, self.kpi_rewards_sub, self.kpi_rewards_pill, self.kpi_rewards_bar = self._make_kpi_card(
            kpi_grid, 1, self._t("kpi_rewards"), str(self.reward_store.total_count(self._selected_day)),
            self._t("kpi_rewards_day"), self.VIOLET, "rewards"
        )
        self.kpi_moves_val, self.kpi_moves_sub, self.kpi_moves_pill, self.kpi_moves_bar = self._make_kpi_card(
            kpi_grid, 2, self._t("kpi_moves"), "0", "S:0 · K:0 · A:0", self.GOLD, "moves"
        )
        self.kpi_wheel_val, self.kpi_wheel_sub, self.kpi_wheel_pill, self.kpi_wheel_bar = self._make_kpi_card(
            kpi_grid, 3, self._t("kpi_wheel"), "—", "Perfect: 0 · Good: 0 · Poor: 0", self.GREEN, "wheel"
        )

        # ── Pages (6 clean views — Memory & Mobile removed!) ───────────────────
        self.tab_live = self.tabs.add(TAB_LIVE)
        self.tab_matches = self.tabs.add(TAB_MATCHES)
        self.tab_rewards = self.tabs.add(TAB_REWARDS)
        self.tab_daily = self.tabs.add(TAB_DAILY)
        self.tab_settings = self.tabs.add(TAB_SETTINGS)
        self.tab_guide = self.tabs.add(TAB_GUIDE)

        self._build_live_tab()
        self._build_matches_tab()
        self._build_rewards_tab()
        self._build_daily_tab()
        self._build_settings_tab()
        self._build_guide_tab()
        self.tabs.pack(fill="both", expand=True, padx=18, pady=(0, 14))
        self.tabs._segmented_button.grid_remove()
        self._select_navigation(self._active_tab)

    def _select_navigation(self, tab_id: str) -> None:
        self._active_tab = tab_id
        self.tabs.set(tab_id)
        for name, (marker, button, icon_key) in self._nav_items.items():
            active = name == tab_id
            marker.configure(fg_color=self.CYAN if active else "transparent")
            button.configure(
                fg_color="#0D2538" if active else "transparent",
                text_color="#F8FAFC" if active else self.MUTED,
                hover_color="#12314A" if active else "#111C33",
                image=ui_art.get_nav_icon(icon_key, self.CYAN if active else "#64748B", 17),
            )
            if name in self._nav_badges:
                self._nav_badges[name].configure(
                    fg_color="#083344" if active else "#132038",
                    text_color=self.CYAN if active else "#94A3B8",
                )
        title, sub = self._page_meta.get(tab_id, (self._t("page_live_title"), ""))
        self.page_title_lbl.configure(text=title)
        self.page_subtitle_lbl.configure(text=sub)
        self._refresh_tab_if_dirty(tab_id)

    def _refresh_tab_if_dirty(self, tab_id: str) -> None:
        if tab_id not in self._dirty_tabs:
            return
        self._dirty_tabs.discard(tab_id)
        if tab_id == TAB_MATCHES:
            self._refresh_matches_view()
        elif tab_id == TAB_REWARDS:
            self._refresh_rewards_view()
        elif tab_id == TAB_DAILY:
            self._refresh_daily_tab()

    def _make_kpi_card(
        self,
        parent: ctk.CTkFrame,
        col: int,
        title: str,
        value: str,
        subtitle: str,
        accent: str,
        icon_key: str,
    ) -> Tuple[ctk.CTkLabel, ctk.CTkLabel, ctk.CTkLabel, ctk.CTkLabel]:
        card = ctk.CTkFrame(
            parent, fg_color=self.SURFACE, corner_radius=13, border_width=1, border_color=self.BORDER
        )
        pad_l = 0 if col == 0 else 6
        pad_r = 0 if col == 3 else 6
        card.grid(row=0, column=col, sticky="nsew", padx=(pad_l, pad_r))

        top_row = ctk.CTkFrame(card, fg_color="transparent")
        top_row.pack(fill="x", padx=13, pady=(11, 2))
        ctk.CTkLabel(
            top_row, text=title, font=ctk.CTkFont(family="Segoe UI", size=10, weight="bold"), text_color=self.MUTED,
        ).pack(side="left")

        icon_chip = ctk.CTkFrame(top_row, fg_color="#111C33", corner_radius=8, width=28, height=28)
        icon_chip.pack(side="right")
        icon_chip.pack_propagate(False)
        ctk.CTkLabel(icon_chip, text="", image=ui_art.get_nav_icon(icon_key, accent, 15)).place(
            relx=0.5, rely=0.5, anchor="center"
        )

        val_row = ctk.CTkFrame(card, fg_color="transparent")
        val_row.pack(fill="x", padx=13, pady=(0, 3))
        val_lbl = ctk.CTkLabel(
            val_row, text=value, font=ctk.CTkFont(family="Segoe UI", size=24, weight="bold"), text_color=self.TEXT,
        )
        val_lbl.pack(side="left")

        pill_lbl = ctk.CTkLabel(
            val_row, text="", fg_color="#111C33", text_color=accent, corner_radius=7,
            font=ctk.CTkFont(family="Consolas", size=10, weight="bold"), padx=7, pady=2,
        )
        pill_lbl.pack(side="right", pady=(4, 0))

        sub_lbl = ctk.CTkLabel(
            card, text=subtitle, font=ctk.CTkFont(family="Segoe UI", size=10), text_color=self.DIM,
        )
        sub_lbl.pack(anchor="w", padx=13, pady=(0, 6))

        bar_lbl = ctk.CTkLabel(card, text="", height=8)
        bar_lbl.pack(fill="x", padx=13, pady=(0, 10))
        return val_lbl, sub_lbl, pill_lbl, bar_lbl

    # ── Tab 1: Live Control & Log ──────────────────────────────────────────────
    def _build_live_tab(self) -> None:
        strip = ctk.CTkFrame(
            self.tab_live, fg_color=self.SURFACE_ALT, corner_radius=10, border_width=1, border_color=self.BORDER
        )
        strip.pack(fill="x", padx=8, pady=(6, 8))

        self.rules_strip_lbl = ctk.CTkLabel(
            strip, text="", font=ctk.CTkFont(family="Segoe UI", size=11, weight="bold"), text_color=self.CYAN,
        )
        self.rules_strip_lbl.pack(side="left", padx=12, pady=7)

        log_hdr = ctk.CTkFrame(
            self.tab_live, fg_color="#0A1120", corner_radius=9, border_width=1, border_color=self.BORDER
        )
        log_hdr.pack(fill="x", padx=8, pady=(0, 4))

        dots = ctk.CTkFrame(log_hdr, fg_color="transparent")
        dots.pack(side="left", padx=(10, 8), pady=6)
        for col in ("#FB7185", "#FBBF24", "#34D399"):
            ctk.CTkFrame(dots, width=8, height=8, corner_radius=4, fg_color=col).pack(side="left", padx=2)

        ctk.CTkLabel(
            log_hdr, text=self._t("console_hdr"),
            font=ctk.CTkFont(family="Consolas", size=10, weight="bold"), text_color=self.MUTED,
        ).pack(side="left", padx=(0, 12))

        self._live_filter_btns: dict[str, ctk.CTkButton] = {}
        live_filters = (
            ("ALL", self._t("filter_all")),
            ("PERFECT", self._t("filter_perfect")),
            ("REWARD", self._t("filter_reward")),
            ("WARN", self._t("filter_warn")),
        )
        for code, lbl in live_filters:
            active = code == self._live_log_filter
            b = ctk.CTkButton(
                log_hdr,
                text=lbl,
                command=lambda v=code: self._on_live_log_filter(v),
                height=22,
                width=68,
                corner_radius=6,
                fg_color="#1D4ED8" if active else self.SURFACE_ALT,
                hover_color=self.SURFACE_HOVER,
                text_color="#FFFFFF" if active else self.MUTED,
                font=ctk.CTkFont(family="Segoe UI", size=10, weight="bold"),
            )
            b.pack(side="left", padx=(0, 4), pady=5)
            self._live_filter_btns[code] = b

        ctk.CTkButton(
            log_hdr, text=self._t("btn_clear"), command=self._clear_log, height=22, width=68, corner_radius=6,
            fg_color=self.SURFACE_ALT, hover_color=self.SURFACE_HOVER, font=ctk.CTkFont(family="Segoe UI", size=10),
        ).pack(side="right", padx=(4, 8), pady=5)

        ctk.CTkButton(
            log_hdr, text=self._t("btn_copy"), command=self._copy_log, height=22, width=68, corner_radius=6,
            fg_color=self.SURFACE_ALT, hover_color=self.SURFACE_HOVER, font=ctk.CTkFont(family="Segoe UI", size=10),
        ).pack(side="right", pady=5)

        self.live_day_banner = ctk.CTkLabel(
            self.tab_live, text="", fg_color="#3B2506", text_color="#FCD34D", corner_radius=8,
            font=ctk.CTkFont(family="Segoe UI", size=11, weight="bold"), padx=10, pady=4,
        )

        self.log_box = ctk.CTkTextbox(
            self.tab_live, fg_color="#050811", text_color="#E2E8F0", corner_radius=10,
            border_width=1, border_color=self.BORDER, font=ctk.CTkFont(family="Consolas", size=11),
            wrap="word", state="disabled",
        )
        self.log_box.pack(fill="both", expand=True, padx=8, pady=(2, 8))

        tb = self.log_box._textbox
        tb.tag_config("ts", foreground="#64748B")
        tb.tag_config("perfect", foreground="#34D399")
        tb.tag_config("reward", foreground="#FBBF24")
        tb.tag_config("action", foreground="#38BDF8")
        tb.tag_config("warn", foreground="#FB7185")

    # ── Tab 2: Match History & Analytics ───────────────────────────────────────
    def _build_matches_tab(self) -> None:
        ana_card = ctk.CTkFrame(self.tab_matches, fg_color=self.SURFACE_ALT, corner_radius=10)
        ana_card.pack(fill="x", padx=8, pady=(6, 8))

        ana_top = ctk.CTkFrame(ana_card, fg_color="transparent")
        ana_top.pack(fill="x", padx=12, pady=(8, 4))

        self.match_ana_title = ctk.CTkLabel(
            ana_top, text="", font=ctk.CTkFont(family="Segoe UI", size=12, weight="bold"), text_color=self.CYAN,
        )
        self.match_ana_title.pack(side="left")

        ctk.CTkButton(
            ana_top, text=self._t("btn_open_csv"), command=self._open_matches_csv, height=26, width=138,
            corner_radius=8, fg_color="#065F46", hover_color="#047857",
            font=ctk.CTkFont(family="Segoe UI", size=11, weight="bold"),
        ).pack(side="right")

        ctk.CTkButton(
            ana_top, text=self._t("btn_open_match_txt"), command=self._open_matches_txt, height=26, width=132,
            corner_radius=8, fg_color="#1D4ED8", hover_color="#2563EB",
            font=ctk.CTkFont(family="Segoe UI", size=11, weight="bold"),
        ).pack(side="right", padx=(0, 6))

        self.match_ana_stats = ctk.CTkLabel(
            ana_card, text="", font=ctk.CTkFont(family="Segoe UI", size=11), text_color=self.MUTED,
        )
        self.match_ana_stats.pack(anchor="w", padx=12, pady=(2, 10))

        m_hdr = ctk.CTkFrame(self.tab_matches, fg_color="transparent")
        m_hdr.pack(fill="x", padx=8, pady=(0, 4))

        ctk.CTkLabel(
            m_hdr, text=self._t("matches_list_hdr"),
            font=ctk.CTkFont(family="Segoe UI", size=11, weight="bold"), text_color=self.MUTED,
        ).pack(side="left")

        ctk.CTkButton(
            m_hdr, text=self._t("btn_reset_matches"), command=self._clear_matches, height=24, width=142,
            corner_radius=7, fg_color="#3B111C", hover_color="#591829", text_color="#FDA4AF",
            font=ctk.CTkFont(family="Segoe UI", size=11),
        ).pack(side="right")

        self.matches_scroll = ctk.CTkScrollableFrame(
            self.tab_matches, fg_color="#060A12", corner_radius=10, border_width=1, border_color=self.BORDER,
        )
        self.matches_scroll.pack(fill="both", expand=True, padx=8, pady=(2, 8))

    # ── Tab 3: Reward Vault ────────────────────────────────────────────────────
    def _build_rewards_tab(self) -> None:
        sum_card = ctk.CTkFrame(self.tab_rewards, fg_color=self.SURFACE_ALT, corner_radius=10)
        sum_card.pack(fill="x", padx=8, pady=(6, 8))

        sum_top = ctk.CTkFrame(sum_card, fg_color="transparent")
        sum_top.pack(fill="x", padx=12, pady=(8, 4))

        self.rewards_summary_title = ctk.CTkLabel(
            sum_top, text="", font=ctk.CTkFont(family="Segoe UI", size=12, weight="bold"), text_color=self.GOLD,
        )
        self.rewards_summary_title.pack(side="left")

        ctk.CTkButton(
            sum_top, text=self._t("btn_open_rewards_txt"), command=self._open_rewards_txt, height=26, width=155,
            corner_radius=8, fg_color="#1D4ED8", hover_color="#2563EB",
            font=ctk.CTkFont(family="Segoe UI", size=11, weight="bold"),
        ).pack(side="right")

        ctk.CTkButton(
            sum_top, text=self._t("btn_open_folder"), command=self._open_app_folder, height=26, width=116,
            corner_radius=8, fg_color=self.SURFACE, hover_color=self.SURFACE_HOVER,
            font=ctk.CTkFont(family="Segoe UI", size=11),
        ).pack(side="right", padx=(0, 6))

        self.summary_badges_frame = ctk.CTkFrame(sum_card, fg_color="transparent")
        self.summary_badges_frame.pack(fill="x", padx=12, pady=(2, 10))

        self._reward_filter_btns: dict[str, ctk.CTkButton] = {}

        feed_hdr = ctk.CTkFrame(self.tab_rewards, fg_color="transparent")
        feed_hdr.pack(fill="x", padx=8, pady=(0, 4))
        ctk.CTkLabel(
            feed_hdr, text=self._t("lbl_filter"),
            font=ctk.CTkFont(family="Segoe UI", size=11, weight="bold"), text_color=self.MUTED, width=72, anchor="w",
        ).pack(side="left", padx=(0, 4))

        for fkey, flbl in (("ALL", self._t("filter_all")), ("Shadow", "Shadow"), ("Predator", "Predator"), ("Flow State", "Flow State")):
            btn = ctk.CTkButton(
                feed_hdr, text=flbl, command=lambda v=fkey: self._on_reward_filter(v), height=25, width=90,
                corner_radius=7, fg_color=self.SURFACE_ALT, hover_color=self.SURFACE_HOVER, text_color=self.TEXT,
                font=ctk.CTkFont(family="Segoe UI", size=10, weight="bold"),
            )
            btn.pack(side="left", padx=(0, 5))
            self._reward_filter_btns[fkey] = btn

        ctk.CTkButton(
            feed_hdr, text=self._t("btn_reset_rewards"), command=self._clear_rewards, height=24, width=116,
            corner_radius=7, fg_color="#3B111C", hover_color="#591829", text_color="#FDA4AF",
            font=ctk.CTkFont(family="Segoe UI", size=11),
        ).pack(side="right")

        spray_hdr = ctk.CTkFrame(self.tab_rewards, fg_color="transparent")
        spray_hdr.pack(fill="x", padx=8, pady=(0, 5))
        ctk.CTkLabel(
            spray_hdr, text=self._t("lbl_spray"),
            font=ctk.CTkFont(family="Segoe UI", size=11, weight="bold"), text_color=self.MUTED, width=72, anchor="w",
        ).pack(side="left", padx=(0, 4))

        for fname in ("Shadow Spray Paint", "Predator Spray Paint", "Flow State Spray Paint"):
            btn = ctk.CTkButton(
                spray_hdr, text=fname, command=lambda v=fname: self._on_reward_filter(v), height=25, width=152,
                corner_radius=7, fg_color=self.SURFACE_ALT, hover_color=self.SURFACE_HOVER, text_color=self.TEXT,
                font=ctk.CTkFont(family="Segoe UI", size=10, weight="bold"),
            )
            btn.pack(side="left", padx=(0, 5))
            self._reward_filter_btns[fname] = btn

        self.rewards_scroll = ctk.CTkScrollableFrame(
            self.tab_rewards, fg_color="#060A12", corner_radius=10, border_width=1, border_color=self.BORDER,
        )
        self.rewards_scroll.pack(fill="both", expand=True, padx=8, pady=(2, 8))

    # ── Tab 4: Day-by-Day Archive & Moves ──────────────────────────────────────
    def _build_daily_tab(self) -> None:
        days_card = ctk.CTkFrame(self.tab_daily, fg_color=self.SURFACE_ALT, corner_radius=10)
        days_card.pack(fill="x", padx=8, pady=(6, 6))

        d_top = ctk.CTkFrame(days_card, fg_color="transparent")
        d_top.pack(fill="x", padx=12, pady=(7, 3))

        self.daily_overview_title = ctk.CTkLabel(
            d_top, text="", font=ctk.CTkFont(family="Segoe UI", size=12, weight="bold"), text_color=self.CYAN,
        )
        self.daily_overview_title.pack(side="left")

        ctk.CTkButton(
            d_top, text=self._t("btn_open_moves_txt"), command=self._open_selected_moves_txt, height=25, width=132,
            corner_radius=8, fg_color="#1D4ED8", hover_color="#2563EB",
            font=ctk.CTkFont(family="Segoe UI", size=11, weight="bold"),
        ).pack(side="right")

        ctk.CTkButton(
            d_top, text=self._t("btn_open_day_dir"), command=self._open_selected_day_folder, height=25, width=124,
            corner_radius=8, fg_color=self.SURFACE, hover_color=self.SURFACE_HOVER,
            font=ctk.CTkFont(family="Segoe UI", size=11),
        ).pack(side="right", padx=(0, 6))

        days_wrap = ctk.CTkFrame(days_card, fg_color="transparent", height=84)
        days_wrap.pack(fill="x", padx=10, pady=(2, 6))
        days_wrap.pack_propagate(False)
        self.days_list_scroll = ctk.CTkScrollableFrame(
            days_wrap, fg_color="#060A12", corner_radius=8, border_width=1, border_color=self.BORDER,
        )
        self.days_list_scroll.pack(fill="both", expand=True)

        mv_sum_card = ctk.CTkFrame(
            self.tab_daily, fg_color=self.SURFACE_ALT, corner_radius=10, border_width=1, border_color=self.BORDER
        )
        mv_sum_card.pack(fill="x", padx=8, pady=(0, 6))

        mv_top = ctk.CTkFrame(mv_sum_card, fg_color="transparent")
        mv_top.pack(fill="x", padx=12, pady=(7, 3))

        self.move_summary_lbl = ctk.CTkLabel(
            mv_top, text="—", font=ctk.CTkFont(family="Segoe UI", size=11, weight="bold"), text_color=self.GOLD,
        )
        self.move_summary_lbl.pack(side="left")

        legend = ctk.CTkFrame(mv_top, fg_color="transparent")
        legend.pack(side="right")
        for l_col, l_txt in ((self.CYAN, "Shoot"), (self.GOLD, "Keep"), (self.VIOLET, "Pass A")):
            ctk.CTkFrame(legend, width=8, height=8, corner_radius=2, fg_color=l_col).pack(side="left", padx=(8, 3))
            ctk.CTkLabel(
                legend, text=l_txt, font=ctk.CTkFont(family="Segoe UI", size=10), text_color=self.MUTED
            ).pack(side="left")

        self.hourly_chart_lbl = ctk.CTkLabel(mv_sum_card, text="", fg_color="#060B15", corner_radius=8)
        self.hourly_chart_lbl.pack(fill="x", padx=10, pady=(2, 8))

        mv_hdr = ctk.CTkFrame(self.tab_daily, fg_color="transparent")
        mv_hdr.pack(fill="x", padx=8, pady=(0, 4))

        ctk.CTkLabel(
            mv_hdr, text=self._t("moves_timeline_hdr"),
            font=ctk.CTkFont(family="Segoe UI", size=11, weight="bold"), text_color=self.MUTED,
        ).pack(side="left", padx=(0, 8))

        self._move_filter_btns: dict[str, ctk.CTkButton] = {}
        for fname in ("ALL", "Shoot for goal", "Keep ball", "Pass to Player A"):
            short = {
                "ALL": self._t("filter_all"),
                "Shoot for goal": "⚽ Shoot",
                "Keep ball": "🛡 Keep",
                "Pass to Player A": "➡ Pass A",
            }[fname]
            btn = ctk.CTkButton(
                mv_hdr, text=short, command=lambda v=fname: self._on_move_filter(v), height=24, width=86,
                corner_radius=7, fg_color=self.SURFACE_ALT, hover_color=self.SURFACE_HOVER, text_color=self.TEXT,
                font=ctk.CTkFont(family="Segoe UI", size=10, weight="bold"),
            )
            btn.pack(side="left", padx=(0, 5))
            self._move_filter_btns[fname] = btn

        self.moves_log_box = ctk.CTkTextbox(
            self.tab_daily, fg_color="#060A12", text_color="#E2E8F0", corner_radius=10,
            border_width=1, border_color=self.BORDER, font=ctk.CTkFont(family="Consolas", size=11),
            wrap="none", state="disabled",
        )
        self.moves_log_box.pack(fill="both", expand=True, padx=8, pady=(2, 8))
        mtb = self.moves_log_box._textbox
        mtb.tag_config("ts", foreground="#64748B")
        mtb.tag_config("shoot", foreground="#38BDF8")
        mtb.tag_config("keep", foreground="#FBBF24")
        mtb.tag_config("passa", foreground="#C084FC")
        mtb.tag_config("perf", foreground="#34D399")
        mtb.tag_config("good", foreground="#FBBF24")
        mtb.tag_config("poor", foreground="#FB7185")
        mtb.tag_config("dim", foreground="#475569")

    # ── Tab 5: Settings & Calibration (Auto-Walk & Mobile Removed!) ────────────
    def _build_settings_tab(self) -> None:
        scroll = ctk.CTkScrollableFrame(self.tab_settings, fg_color="transparent")
        scroll.pack(fill="both", expand=True, padx=4, pady=4)

        # Card 0: Language Selection
        c_lang = ctk.CTkFrame(scroll, fg_color=self.SURFACE_ALT, corner_radius=12)
        c_lang.pack(fill="x", padx=4, pady=(2, 8))

        l_row = ctk.CTkFrame(c_lang, fg_color="transparent")
        l_row.pack(fill="x", padx=14, pady=10)
        ctk.CTkLabel(
            l_row, text=self._t("set_lang_title"),
            font=ctk.CTkFont(family="Segoe UI", size=13, weight="bold"), text_color=self.CYAN,
        ).pack(side="left")

        self.settings_lang_menu = ctk.CTkOptionMenu(
            l_row,
            values=[lbl for _, lbl in i18n.LANGUAGES],
            command=self._on_language_selected,
            width=160,
            height=30,
            corner_radius=8,
            fg_color=self.BG,
            button_color="#1D4ED8",
            button_hover_color="#2563EB",
            dropdown_fg_color=self.SURFACE,
            dropdown_hover_color=self.SURFACE_HOVER,
            text_color=self.TEXT,
            font=ctk.CTkFont(family="Segoe UI", size=12, weight="bold"),
        )
        self.settings_lang_menu.set(i18n.LANG_CODE_TO_LABEL.get(self.lang, "English"))
        self.settings_lang_menu.pack(side="right")

        ctk.CTkLabel(
            l_row, text=self._t("set_lang_lbl"),
            font=ctk.CTkFont(family="Segoe UI", size=12), text_color=self.MUTED,
        ).pack(side="right", padx=(0, 10))

        # Card A: Timing Wheel
        c_wheel = ctk.CTkFrame(scroll, fg_color=self.SURFACE_ALT, corner_radius=12)
        c_wheel.pack(fill="x", padx=4, pady=(0, 8))

        ctk.CTkLabel(
            c_wheel, text=self._t("set_wheel_title"),
            font=ctk.CTkFont(family="Segoe UI", size=13, weight="bold"), text_color=self.GREEN,
        ).pack(anchor="w", padx=14, pady=(10, 4))

        w_row = ctk.CTkFrame(c_wheel, fg_color="transparent")
        w_row.pack(fill="x", padx=14, pady=(2, 10))

        self.wheel_var = ctk.BooleanVar(value=self.config_data.wheel_enabled)
        ctk.CTkSwitch(
            w_row, text=self._t("set_wheel_switch"), variable=self.wheel_var, progress_color=self.GREEN,
            font=ctk.CTkFont(family="Segoe UI", size=12, weight="bold"),
        ).pack(side="left")

        lead_box = ctk.CTkFrame(w_row, fg_color="transparent")
        lead_box.pack(side="right")

        self.lead_lbl = ctk.CTkLabel(
            lead_box, text=self._t("set_lead_lbl", ms=self.config_data.wheel_lead_ms),
            font=ctk.CTkFont(family="Segoe UI", size=12, weight="bold"), text_color=self.GOLD, width=116,
        )
        self.lead_lbl.pack(side="left", padx=(0, 8))

        self.lead_slider = ctk.CTkSlider(
            lead_box, from_=0, to=120, number_of_steps=120, width=155,
            progress_color=self.GREEN, button_color=self.CYAN, command=self._on_lead_slide,
        )
        self.lead_slider.set(max(0, min(120, self.config_data.wheel_lead_ms)))
        self.lead_slider.pack(side="right")

        ctk.CTkLabel(
            c_wheel, text=self._t("set_wheel_tip"),
            font=ctk.CTkFont(family="Segoe UI", size=11), text_color=self.DIM,
        ).pack(anchor="w", padx=14, pady=(0, 8))

        ch_row = ctk.CTkFrame(c_wheel, fg_color="transparent")
        ch_row.pack(fill="x", padx=14, pady=(0, 10))

        ctk.CTkLabel(
            ch_row, text=self._t("set_choice_lbl"),
            font=ctk.CTkFont(family="Segoe UI", size=12), text_color=self.TEXT,
        ).pack(side="left")

        ch_right = ctk.CTkFrame(ch_row, fg_color="transparent")
        ch_right.pack(side="right")

        self.choice_wait_lbl = ctk.CTkLabel(
            ch_right, text=f"{self.config_data.choice_wait_sec:.1f} {self._t('sec_unit')}",
            font=ctk.CTkFont(family="Segoe UI", size=12, weight="bold"), text_color=self.CYAN, width=60,
        )
        self.choice_wait_lbl.pack(side="left", padx=(0, 8))

        self.choice_wait_slider = ctk.CTkSlider(
            ch_right, from_=0.5, to=3.5, number_of_steps=30, width=145,
            progress_color=self.CYAN, button_color=self.GREEN, command=self._on_choice_wait_slide,
        )
        self.choice_wait_slider.set(self.config_data.choice_wait_sec)
        self.choice_wait_slider.pack(side="right")

        # Card B: Polling, Anti-AFK & Playtime Rewards
        c_afk = ctk.CTkFrame(scroll, fg_color=self.SURFACE_ALT, corner_radius=12)
        c_afk.pack(fill="x", padx=4, pady=(0, 8))

        ctk.CTkLabel(
            c_afk, text=self._t("set_afk_title"),
            font=ctk.CTkFont(family="Segoe UI", size=13, weight="bold"), text_color=self.CYAN,
        ).pack(anchor="w", padx=14, pady=(10, 6))

        a_row = ctk.CTkFrame(c_afk, fg_color="transparent")
        a_row.pack(fill="x", padx=14, pady=(0, 12))

        ctk.CTkLabel(
            a_row, text=self._t("set_interval_lbl"), font=ctk.CTkFont(family="Segoe UI", size=12), text_color=self.TEXT
        ).pack(side="left", padx=(0, 8))

        self.interval_entry = ctk.CTkEntry(
            a_row, width=68, height=32, corner_radius=8, fg_color=self.BG, border_color=self.BORDER, justify="center"
        )
        self.interval_entry.insert(0, str(self.config_data.check_interval_sec))
        self.interval_entry.pack(side="left", padx=(0, 24))

        self.afk_var = ctk.BooleanVar(value=self.config_data.anti_afk_enabled)
        ctk.CTkSwitch(
            a_row, text=self._t("set_afk_switch"), variable=self.afk_var, progress_color=self.CYAN,
            font=ctk.CTkFont(family="Segoe UI", size=12),
        ).pack(side="left", padx=(0, 8))

        self.afk_entry = ctk.CTkEntry(
            a_row, width=68, height=32, corner_radius=8, fg_color=self.BG, border_color=self.BORDER, justify="center"
        )
        self.afk_entry.insert(0, str(self.config_data.anti_afk_interval_sec))
        self.afk_entry.pack(side="left")

        pt_row = ctk.CTkFrame(c_afk, fg_color="transparent")
        pt_row.pack(fill="x", padx=14, pady=(0, 12))

        self.playtime_var = ctk.BooleanVar(value=self.config_data.playtime_rewards_enabled)
        ctk.CTkSwitch(
            pt_row, text=self._t("set_playtime_switch"), variable=self.playtime_var, progress_color=self.GOLD,
            font=ctk.CTkFont(family="Segoe UI", size=12, weight="bold"),
        ).pack(side="left")

        ctk.CTkButton(
            pt_row, text=self._t("btn_check_now"), command=self._trigger_playtime_check, height=26, width=136,
            corner_radius=7, fg_color="#854D0E", hover_color="#A16207", text_color="#FEF08A",
            font=ctk.CTkFont(family="Segoe UI", size=11, weight="bold"),
        ).pack(side="right")

        # Card C: Optional Private Server & Sleep Guard (NO Auto-Walk!)
        c_sys = ctk.CTkFrame(scroll, fg_color=self.SURFACE_ALT, corner_radius=12)
        c_sys.pack(fill="x", padx=4, pady=(0, 8))

        ctk.CTkLabel(
            c_sys, text=self._t("set_sys_title"),
            font=ctk.CTkFont(family="Segoe UI", size=13, weight="bold"), text_color=self.GOLD,
        ).pack(anchor="w", padx=14, pady=(10, 6))

        url_row = ctk.CTkFrame(c_sys, fg_color="transparent")
        url_row.pack(fill="x", padx=14, pady=(0, 8))

        ctk.CTkLabel(
            url_row, text=self._t("set_server_url_lbl"),
            font=ctk.CTkFont(family="Segoe UI", size=11, weight="bold"), text_color=self.MUTED,
        ).pack(side="left", padx=(0, 8))

        self.server_url_entry = ctk.CTkEntry(
            url_row, height=30, corner_radius=8, fg_color=self.BG, border_color=self.BORDER,
            placeholder_text="https://www.roblox.com/share?code=...&type=Server",
        )
        if self.config_data.private_server_url:
            self.server_url_entry.insert(0, self.config_data.private_server_url)
        self.server_url_entry.pack(side="left", fill="x", expand=True)

        ctk.CTkButton(
            url_row, text=self._t("btn_rejoin_now"), command=self._manual_rejoin_now, height=30, width=116,
            corner_radius=7, fg_color="#1D4ED8", hover_color="#2563EB",
            font=ctk.CTkFont(family="Segoe UI", size=11, weight="bold"),
        ).pack(side="right", padx=(8, 0))

        s_row = ctk.CTkFrame(c_sys, fg_color="transparent")
        s_row.pack(fill="x", padx=14, pady=(0, 6))

        self.reconnect_var = ctk.BooleanVar(value=self.config_data.auto_reconnect_enabled)
        ctk.CTkSwitch(
            s_row, text=self._t("set_reconnect_switch"), variable=self.reconnect_var, progress_color=self.GOLD,
            font=ctk.CTkFont(family="Segoe UI", size=12, weight="bold"),
        ).pack(side="left")

        self.sleep_guard_var = ctk.BooleanVar(value=self.config_data.prevent_sleep_enabled)
        ctk.CTkSwitch(
            s_row, text=self._t("set_sleep_switch"), variable=self.sleep_guard_var, progress_color=self.GREEN,
            font=ctk.CTkFont(family="Segoe UI", size=12),
        ).pack(side="right")

        ctk.CTkLabel(
            c_sys, text=self._t("set_manual_field_note"),
            font=ctk.CTkFont(family="Segoe UI", size=11), text_color=self.CYAN,
        ).pack(anchor="w", padx=14, pady=(2, 10))

        # Card D: Region & Window
        c_roi = ctk.CTkFrame(scroll, fg_color=self.SURFACE_ALT, corner_radius=12)
        c_roi.pack(fill="x", padx=4, pady=(0, 8))

        r_row = ctk.CTkFrame(c_roi, fg_color="transparent")
        r_row.pack(fill="x", padx=14, pady=12)

        self.topmost_var = ctk.BooleanVar(value=bool(self.attributes("-topmost")))
        ctk.CTkCheckBox(
            r_row, text=self._t("set_topmost"), variable=self.topmost_var,
            command=lambda: self.attributes("-topmost", self.topmost_var.get()),
            checkbox_width=18, checkbox_height=18, font=ctk.CTkFont(family="Segoe UI", size=12), text_color=self.TEXT,
        ).pack(side="left")

        ctk.CTkButton(
            r_row, text=self._t("btn_reset"), command=self._reset_roi, height=28, width=80, corner_radius=8,
            fg_color=self.SURFACE, hover_color=self.SURFACE_HOVER, font=ctk.CTkFont(family="Segoe UI", size=11),
        ).pack(side="right", padx=(6, 0))

        ctk.CTkButton(
            r_row, text=self._t("btn_pick_roi"), command=self._pick_roi, height=28, width=142, corner_radius=8,
            fg_color=self.SURFACE, hover_color=self.SURFACE_HOVER, text_color=self.CYAN,
            font=ctk.CTkFont(family="Segoe UI", size=11, weight="bold"),
        ).pack(side="right")

        self.roi_lbl = ctk.CTkLabel(
            r_row, text=self._roi_status_text(), font=ctk.CTkFont(family="Segoe UI", size=11), text_color=self.MUTED,
        )
        self.roi_lbl.pack(side="right", padx=(0, 10))

        # Card E: Auto-Update Check
        c_upd = ctk.CTkFrame(scroll, fg_color=self.SURFACE_ALT, corner_radius=12)
        c_upd.pack(fill="x", padx=4, pady=(0, 10))

        u_row = ctk.CTkFrame(c_upd, fg_color="transparent")
        u_row.pack(fill="x", padx=14, pady=10)

        self.update_status_lbl = ctk.CTkLabel(
            u_row, text=self._t("set_upd_status", ver=APP_VERSION),
            font=ctk.CTkFont(family="Segoe UI", size=12), text_color=self.TEXT,
        )
        self.update_status_lbl.pack(side="left")

        self.check_upd_btn = ctk.CTkButton(
            u_row, text=self._t("btn_check_upd"), command=lambda: self._check_updates_async(manual=True),
            height=28, width=182, corner_radius=8, fg_color="#0F766E", hover_color="#115E59",
            text_color="#CCFBF1", font=ctk.CTkFont(family="Segoe UI", size=11, weight="bold"),
        )
        self.check_upd_btn.pack(side="right")

        ctk.CTkButton(
            scroll, text=self._t("btn_save_settings"), command=self._save_settings, height=40, corner_radius=10,
            fg_color="#1D4ED8", hover_color="#2563EB", font=ctk.CTkFont(family="Segoe UI", size=13, weight="bold"),
        ).pack(fill="x", padx=4, pady=(0, 8))

    # ── Tab 6: Localized User Guide ────────────────────────────────────────────
    def _build_guide_tab(self) -> None:
        scroll = ctk.CTkScrollableFrame(self.tab_guide, fg_color="transparent")
        scroll.pack(fill="both", expand=True, padx=4, pady=4)

        # CRITICAL RED WARNING BANNER (always pinned at the top of Guide)
        warn_card = ctk.CTkFrame(
            scroll,
            fg_color="#2A0A10",
            corner_radius=12,
            border_width=2,
            border_color="#EF4444",
        )
        warn_card.pack(fill="x", padx=4, pady=(2, 12))

        ctk.CTkLabel(
            warn_card,
            text=self._t("guide_critical_title"),
            fg_color="#B91C1C",
            text_color="#FFFFFF",
            corner_radius=6,
            font=ctk.CTkFont(family="Segoe UI", size=11, weight="bold"),
            padx=10,
            pady=3,
        ).pack(anchor="w", padx=14, pady=(12, 6))

        ctk.CTkLabel(
            warn_card,
            text=self._t("guide_critical_body"),
            font=ctk.CTkFont(family="Segoe UI", size=14, weight="bold"),
            text_color="#FF4D4F",
            justify="left",
            anchor="w",
            wraplength=750,
        ).pack(fill="x", padx=14, pady=(2, 6))

        ctk.CTkLabel(
            warn_card,
            text=self._t("guide_critical_sub"),
            font=ctk.CTkFont(family="Segoe UI", size=11),
            text_color="#FECACA",
            justify="left",
            anchor="w",
            wraplength=750,
        ).pack(fill="x", padx=14, pady=(0, 12))

        palette = (self.CYAN, self.GREEN, self.GOLD, "#38BDF8", self.VIOLET, "#F59E0B", "#FB7185")
        for idx, (title, body) in enumerate(i18n.get_guide_sections(self.lang)):
            color = palette[idx % len(palette)]
            card = ctk.CTkFrame(
                scroll, fg_color=self.SURFACE_ALT, corner_radius=12, border_width=1, border_color=self.BORDER
            )
            card.pack(fill="x", padx=4, pady=(2, 8))

            ctk.CTkLabel(
                card, text=title, font=ctk.CTkFont(family="Segoe UI", size=13, weight="bold"), text_color=color,
            ).pack(anchor="w", padx=14, pady=(10, 4))

            ctk.CTkLabel(
                card, text=body, font=ctk.CTkFont(family="Segoe UI", size=11), text_color=self.TEXT,
                justify="left", anchor="w", wraplength=760,
            ).pack(fill="x", padx=14, pady=(0, 11))

    # ── Match History Rendering ────────────────────────────────────────────────
    def _refresh_matches_view(self) -> None:
        dk = self._selected_day
        day_lbl = self._fmt_day(dk, self._known_today_key)
        ana = self.reward_store.match_analytics(dk)
        day_matches = self.reward_store.matches_for_day(dk)
        tot = int(ana["total"])
        if tot == 0:
            self.match_ana_title.configure(text=self._t("matches_title_empty", day=day_lbl))
            self.match_ana_stats.configure(text=self._t("matches_empty_sub", day=day_lbl), text_color=self.MUTED)
        else:
            avg_m, avg_s = divmod(int(ana["avg_dur_sec"]), 60)
            self.match_ana_title.configure(
                text=self._t("matches_title_full", day=day_lbl, tot=tot, wr=ana["win_rate"])
            )
            self.match_ana_stats.configure(
                text=self._t(
                    "matches_stats_full",
                    w=ana["wins"], l=ana["losses"], gf=ana["goals_for"], ga=ana["goals_against"],
                    dur=f"{avg_m:02d}:{avg_s:02d}",
                ),
                text_color=self.TEXT,
            )

        for child in self.matches_scroll.winfo_children():
            child.destroy()

        if not day_matches:
            ctk.CTkLabel(
                self.matches_scroll, text=self._t("matches_empty_list", day=day_lbl),
                font=ctk.CTkFont(family="Segoe UI", size=12), text_color=self.DIM, wraplength=580,
            ).pack(pady=36)
            return

        for rec in reversed(day_matches[-45:]):
            row = ctk.CTkFrame(
                self.matches_scroll, fg_color=self.SURFACE, corner_radius=10, border_width=1, border_color=self.BORDER,
            )
            row.pack(fill="x", padx=4, pady=4)

            if rec.result == "WIN":
                res_txt, res_fg, res_bg = self._t("res_win"), "#34D399", "#063626"
            elif rec.result == "LOSS":
                res_txt, res_fg, res_bg = self._t("res_loss"), "#FB7185", "#3B111C"
            else:
                res_txt, res_fg, res_bg = self._t("res_done"), "#94A3B8", "#1E293B"

            ctk.CTkLabel(
                row, text=res_txt, fg_color=res_bg, text_color=res_fg, corner_radius=7,
                font=ctk.CTkFont(family="Segoe UI", size=10, weight="bold"), width=90, pady=5,
            ).pack(side="left", padx=(10, 8), pady=10)

            score_box = ctk.CTkFrame(row, fg_color=self.BG, corner_radius=8, border_width=1, border_color=self.BORDER)
            score_box.pack(side="left", padx=(0, 10), pady=8)
            if rec.our_score is not None and rec.opp_score is not None:
                ctk.CTkLabel(
                    score_box, text=str(rec.our_score), text_color="#34D399",
                    font=ctk.CTkFont(family="Segoe UI", size=14, weight="bold"),
                ).pack(side="left", padx=(10, 3), pady=3)
                ctk.CTkLabel(
                    score_box, text="-", text_color=self.MUTED,
                    font=ctk.CTkFont(family="Segoe UI", size=13, weight="bold"),
                ).pack(side="left")
                ctk.CTkLabel(
                    score_box, text=str(rec.opp_score), text_color="#FB7185",
                    font=ctk.CTkFont(family="Segoe UI", size=14, weight="bold"),
                ).pack(side="left", padx=(3, 10), pady=3)
            else:
                ctk.CTkLabel(
                    score_box, text="—", text_color=self.DIM,
                    font=ctk.CTkFont(family="Segoe UI", size=13, weight="bold"),
                ).pack(padx=14, pady=3)

            mid = ctk.CTkFrame(row, fg_color="transparent")
            mid.pack(side="left", fill="x", expand=True, pady=6)

            perf_str = f"Perfect: {rec.perfect_pct}%" if rec.perfect_pct is not None else "Perfect: —"
            ctk.CTkLabel(
                mid,
                text=self._t(
                    "match_row_meta",
                    dur=rec.duration_text, perf=perf_str,
                    s=rec.moves_shoot, k=rec.moves_keep, a=rec.moves_pass_a,
                ),
                font=ctk.CTkFont(family="Segoe UI", size=11, weight="bold"), text_color=self.TEXT,
            ).pack(anchor="w")

            ctk.CTkLabel(
                mid, text=rec.timestamp, font=ctk.CTkFont(family="Consolas", size=10), text_color=self.DIM,
            ).pack(anchor="w", pady=(1, 0))

            if rec.reward_name:
                rfg, rbg = aura_colors(rec.reward_aura)
                ctk.CTkLabel(
                    row, text=rec.reward_display, fg_color=rbg, text_color=rfg, corner_radius=8,
                    font=ctk.CTkFont(family="Segoe UI", size=11, weight="bold"), padx=10, pady=5,
                ).pack(side="right", padx=10)

    def _open_matches_txt(self) -> None:
        path = self.daily_store.matches_txt_path(self._selected_day) if self._selected_day != ALL_DAYS_KEY else self.reward_store.match_txt_path
        if not os.path.exists(path):
            with open(path, "w", encoding="utf-8") as f:
                f.write(f"# Blue Lock Farm Bot - Match Log ({self._fmt_day(self._selected_day)})\n")
        try:
            os.startfile(path)
        except Exception as exc:
            messagebox.showerror(self._t("msg_file_err"), str(exc))

    def _open_matches_csv(self) -> None:
        path = self.daily_store.matches_csv_path(self._selected_day) if self._selected_day != ALL_DAYS_KEY else self.reward_store.match_csv_path
        if not os.path.exists(path):
            messagebox.showinfo(self._t("msg_no_csv_title"), self._t("msg_no_csv_body"))
            return
        try:
            os.startfile(path)
        except Exception as exc:
            messagebox.showerror(self._t("msg_file_err"), str(exc))

    def _clear_matches(self) -> None:
        if not self.reward_store.matches_for_day(self._selected_day):
            return
        lbl = self._fmt_day(self._selected_day, self._known_today_key)
        if messagebox.askyesno(self._t("btn_reset_matches"), self._t("msg_reset_matches_q", day=lbl)):
            self.reward_store.clear_matches(self._selected_day)
            self._refresh_matches_view()
            self._refresh_kpis_for_selected_day()
            self._refresh_daily_tab()

    # ── Rewards View Rendering ─────────────────────────────────────────────────
    def _on_reward_filter(self, val: str) -> None:
        self._reward_filter = val
        self._refresh_rewards_view()

    def _style_reward_filter_buttons(self) -> None:
        day_entries = self.reward_store.entries_for_day(self._selected_day)
        for fkey, btn in self._reward_filter_btns.items():
            cnt = sum(e.quantity for e in day_entries if e.matches_filter("all" if fkey == "ALL" else fkey))
            disp = self._t("filter_all") if fkey == "ALL" else fkey
            label = f"{disp} ({cnt})" if cnt > 0 else disp
            active = fkey == self._reward_filter
            if active:
                low = fkey.lower()
                if "shadow" in low:
                    fg, hv, tc = "#7C3AED", "#6D28D9", "#FFFFFF"
                elif "predator" in low:
                    fg, hv, tc = "#E11D48", "#BE123C", "#FFFFFF"
                elif "flow" in low:
                    fg, hv, tc = "#0284C7", "#0369A1", "#FFFFFF"
                else:
                    fg, hv, tc = "#1D4ED8", "#2563EB", "#FFFFFF"
                btn.configure(text=label, fg_color=fg, hover_color=hv, text_color=tc)
            else:
                btn.configure(
                    text=label, fg_color=self.SURFACE_ALT, hover_color=self.SURFACE_HOVER,
                    text_color=self.MUTED if cnt == 0 else self.TEXT,
                )

    def _refresh_rewards_view(self) -> None:
        dk = self._selected_day
        day_lbl = self._fmt_day(dk, self._known_today_key)
        day_entries = self.reward_store.entries_for_day(dk)
        total = self.reward_store.total_count(dk)
        self.kpi_rewards_val.configure(text=str(total))
        self.rewards_summary_title.configure(text=self._t("rewards_summary_title", day=day_lbl, tot=total))
        self._style_reward_filter_buttons()

        for child in self.summary_badges_frame.winfo_children():
            child.destroy()

        summary = self.reward_store.summary_counts(dk)
        if not summary:
            ctk.CTkLabel(
                self.summary_badges_frame, text=self._t("rewards_summary_empty", day=day_lbl),
                font=ctk.CTkFont(family="Segoe UI", size=11), text_color=self.DIM,
            ).pack(anchor="w")
        else:
            row_frame = ctk.CTkFrame(self.summary_badges_frame, fg_color="transparent")
            row_frame.pack(fill="x")
            for idx, (name, aura, qty) in enumerate(summary[:6]):
                if idx > 0 and idx % 3 == 0:
                    row_frame = ctk.CTkFrame(self.summary_badges_frame, fg_color="transparent")
                    row_frame.pack(fill="x", pady=(5, 0))
                fg, bg = aura_colors(aura)
                is_sp = ("spray" in name.lower()) or ("paint" in name.lower())
                prefix = "🎨 " if is_sp else ""
                short_name = name if len(name) <= 22 else (name[:21].rstrip() + "…")
                label = f"{prefix}{short_name} ({aura}) ×{qty}" if aura else f"{prefix}{short_name} ×{qty}"
                ctk.CTkLabel(
                    row_frame, text=label, fg_color=bg, text_color=fg, corner_radius=8,
                    font=ctk.CTkFont(family="Segoe UI", size=11, weight="bold"), padx=10, pady=4,
                ).pack(side="left", padx=(0, 6))

        for child in self.rewards_scroll.winfo_children():
            child.destroy()
        self._thumb_refs.clear()

        flt_arg = "all" if self._reward_filter == "ALL" else self._reward_filter
        filtered = [e for e in day_entries if e.matches_filter(flt_arg)]
        if not filtered:
            flt_disp = self._t("filter_all") if self._reward_filter == "ALL" else self._reward_filter
            msg = (
                self._t("rewards_empty_day", day=day_lbl)
                if not day_entries
                else self._t("rewards_empty_filter", flt=flt_disp, day=day_lbl)
            )
            ctk.CTkLabel(
                self.rewards_scroll, text=msg, font=ctk.CTkFont(family="Segoe UI", size=12),
                text_color=self.DIM, wraplength=560,
            ).pack(pady=36)
            return

        for entry in reversed(filtered[-45:]):
            fg, bg = aura_colors(entry.aura)
            row = ctk.CTkFrame(
                self.rewards_scroll, fg_color=self.SURFACE, corner_radius=10, border_width=1, border_color=self.BORDER,
            )
            row.pack(fill="x", padx=4, pady=4)

            thumb_lbl = None
            if entry.image_path and os.path.exists(entry.image_path):
                try:
                    im = Image.open(entry.image_path)
                    ctk_im = ctk.CTkImage(light_image=im, dark_image=im, size=(42, 42))
                    self._thumb_refs.append(ctk_im)
                    thumb_lbl = ctk.CTkLabel(row, text="", image=ctk_im)
                except Exception:
                    thumb_lbl = None

            if thumb_lbl is not None:
                thumb_lbl.pack(side="left", padx=(10, 10), pady=8)
            else:
                ctk.CTkLabel(
                    row, text="🏆", fg_color=bg, text_color=fg, corner_radius=8, width=40, height=40,
                    font=ctk.CTkFont(size=16),
                ).pack(side="left", padx=(10, 10), pady=8)

            info_col = ctk.CTkFrame(row, fg_color="transparent")
            info_col.pack(side="left", fill="x", expand=True, pady=6)

            top_line = ctk.CTkFrame(info_col, fg_color="transparent")
            top_line.pack(anchor="w")

            ctk.CTkLabel(
                top_line, text=entry.name, font=ctk.CTkFont(family="Segoe UI", size=13, weight="bold"),
                text_color=self.TEXT,
            ).pack(side="left")

            if entry.aura or entry.is_spray_paint:
                badge_txt = f"🎨 {entry.filter_category}" if entry.is_spray_paint else entry.aura
                ctk.CTkLabel(
                    top_line, text=badge_txt, fg_color=bg, text_color=fg, corner_radius=6,
                    font=ctk.CTkFont(family="Segoe UI", size=10, weight="bold"), padx=8, pady=2,
                ).pack(side="left", padx=(8, 0))

            meta_text = (
                f"{entry.timestamp}   •   {self._t('score_lbl')}: {entry.score_text}"
                if entry.score_text
                else entry.timestamp
            )
            ctk.CTkLabel(
                info_col, text=meta_text, font=ctk.CTkFont(family="Consolas", size=10), text_color=self.DIM,
            ).pack(anchor="w", pady=(2, 0))

            ctk.CTkLabel(
                row, text=f"x{entry.quantity}", fg_color=self.SURFACE_ALT, text_color=self.GOLD, corner_radius=8,
                font=ctk.CTkFont(family="Segoe UI", size=13, weight="bold"), padx=12, pady=4,
            ).pack(side="right", padx=12)

    def _open_rewards_txt(self) -> None:
        path = self.daily_store.rewards_txt_path(self._selected_day) if self._selected_day != ALL_DAYS_KEY else self.reward_store.txt_path
        if not os.path.exists(path):
            with open(path, "w", encoding="utf-8") as f:
                f.write(f"# Blue Lock Farm Bot - Rewards ({self._fmt_day(self._selected_day)})\n")
        try:
            os.startfile(path)
        except Exception as exc:
            messagebox.showerror(self._t("msg_file_err"), str(exc))

    def _open_app_folder(self) -> None:
        try:
            subprocess.Popen(["explorer", get_app_dir()])
        except Exception:
            pass

    def _clear_rewards(self) -> None:
        if not self.reward_store.entries_for_day(self._selected_day):
            return
        lbl = self._fmt_day(self._selected_day, self._known_today_key)
        if messagebox.askyesno(self._t("btn_reset_rewards"), self._t("msg_reset_rewards_q", day=lbl)):
            self.reward_store.clear_rewards(self._selected_day)
            self._refresh_rewards_view()
            self._refresh_kpis_for_selected_day()
            self._refresh_daily_tab()

    # ── Settings & Controls Callbacks ──────────────────────────────────────────
    def _manual_rejoin_now(self) -> None:
        if self.bot.is_running:
            messagebox.showwarning(self._t("msg_bot_running"), self._t("msg_stop_first"))
            return
        self._save_settings(silent=True)
        if not self.config_data.private_server_url:
            messagebox.showinfo(self._t("set_sys_title"), self._t("msg_no_url"))
            return
        self._select_navigation(TAB_LIVE)
        self._append_log("🔄 Private Server launch triggered...")

        def worker() -> None:
            try:
                nav.launch_private_server(self.config_data.private_server_url, log_fn=self._threadsafe_log)
            except Exception as exc:
                self._threadsafe_log(f"Error: {exc}")

        threading.Thread(target=worker, daemon=True).start()

    def _update_rules_strip(self) -> None:
        wheel_txt = (
            self._t("rules_wheel_on", ms=self.config_data.wheel_lead_ms)
            if self.config_data.wheel_enabled
            else self._t("rules_wheel_off")
        )
        srv_txt = (
            self._t("rules_srv_on")
            if (self.config_data.auto_reconnect_enabled and self.config_data.private_server_url)
            else self._t("rules_srv_off")
        )
        chk_txt = self._t("rules_check", s=self.config_data.check_interval_sec)
        self.rules_strip_lbl.configure(
            text=f"⚡ Shoot > Keep > A ({self.config_data.choice_wait_sec:.1f}s)   •   {wheel_txt}   •   {srv_txt}   •   {chk_txt}"
        )

    def _on_choice_wait_slide(self, value: float) -> None:
        sec = round(float(value), 1)
        self.choice_wait_lbl.configure(text=f"{sec:.1f} {self._t('sec_unit')}")
        self.config_data.choice_wait_sec = sec
        self._update_rules_strip()

    def _on_lead_slide(self, value: float) -> None:
        ms = int(round(value))
        self.lead_lbl.configure(text=self._t("set_lead_lbl", ms=ms))
        self.config_data.wheel_lead_ms = ms
        self._update_rules_strip()

    def _roi_status_text(self) -> str:
        if self.config_data.custom_roi:
            _, _, w, h = self.config_data.custom_roi
            return self._t("roi_custom", w=w, h=h)
        return self._t("roi_auto")

    def _save_settings(self, silent: bool = False) -> bool:
        try:
            interval = max(10, int(self.interval_entry.get().strip()))
            afk_interval = max(30, int(self.afk_entry.get().strip()))
        except ValueError:
            if not silent:
                messagebox.showerror(self._t("msg_err_title"), self._t("msg_err_int"))
            return False

        self.config_data.language = self.lang
        self.config_data.check_interval_sec = interval
        self.config_data.anti_afk_enabled = bool(self.afk_var.get())
        self.config_data.anti_afk_interval_sec = afk_interval
        self.config_data.prevent_sleep_enabled = bool(self.sleep_guard_var.get())
        srv_url = self.server_url_entry.get().strip()
        self.config_data.private_server_url = srv_url
        self.config_data.auto_reconnect_enabled = bool(self.reconnect_var.get()) if srv_url else False
        if not srv_url:
            self.reconnect_var.set(False)
        self.config_data.playtime_rewards_enabled = bool(self.playtime_var.get())
        self.config_data.wheel_enabled = bool(self.wheel_var.get())
        self.config_data.wheel_lead_ms = int(round(self.lead_slider.get()))
        self.config_data.choice_wait_sec = round(float(self.choice_wait_slider.get()), 1)
        self.config_data.save()
        self._update_rules_strip()

        if not silent:
            self._append_log(
                f"Settings saved | Wait: {self.config_data.choice_wait_sec:.1f}s | Lead: {self.config_data.wheel_lead_ms}ms | Lang: {self.lang}"
            )
        return True

    def _check_updates_async(self, manual: bool = False) -> None:
        if manual:
            try:
                self.check_upd_btn.configure(state="disabled", text=self._t("btn_checking_upd"))
            except Exception:
                pass

        def worker() -> None:
            info = updater.check_for_update()
            if not self._closing:
                try:
                    self.after(0, lambda i=info: self._on_update_checked(i, manual))
                except Exception:
                    pass

        threading.Thread(target=worker, name="UpdateChecker", daemon=True).start()

    def _on_update_checked(self, info: updater.UpdateInfo, manual: bool) -> None:
        if self._closing:
            return
        try:
            self.check_upd_btn.configure(state="normal", text=self._t("btn_check_upd"))
        except Exception:
            pass

        if info.update_available:
            self._available_update = info
            try:
                self.update_btn.configure(text=f"⬆  v{info.latest_version}")
                self.update_btn.pack(fill="x", padx=10, pady=(6, 8))
                self.update_status_lbl.configure(
                    text=self._t("upd_avail_lbl", new=info.latest_version, cur=info.current_version),
                    text_color=self.GOLD,
                )
            except Exception:
                pass
            if manual:
                self._open_update_dialog()
        else:
            if info.error:
                if manual:
                    try:
                        self.update_status_lbl.configure(
                            text=self._t("upd_err_lbl", ver=APP_VERSION), text_color=self.MUTED
                        )
                    except Exception:
                        pass
                    messagebox.showinfo(
                        self._t("msg_upd_check_title"),
                        self._t("msg_upd_check_err", ver=APP_VERSION, err=info.error),
                    )
            else:
                try:
                    self.update_status_lbl.configure(
                        text=self._t("upd_ok_lbl", ver=APP_VERSION), text_color=self.GREEN
                    )
                except Exception:
                    pass
                if manual:
                    messagebox.showinfo(
                        self._t("msg_upd_latest_title"),
                        self._t("msg_upd_latest_body", ver=APP_VERSION),
                    )

    def _open_update_dialog(self) -> None:
        if self._available_update is None:
            self._check_updates_async(manual=True)
            return
        UpdateDialog(self, self._available_update)

    def _trigger_playtime_check(self) -> None:
        self.config_data.playtime_rewards_enabled = True
        self.playtime_var.set(True)
        self.config_data.save()
        self.bot.request_playtime_check_now()
        self._append_log("🎁 Playtime Rewards check queued!")

    def _pick_roi(self) -> None:
        self.iconify()
        self.after(250, lambda: RegionSelectorOverlay(self, self._on_roi_selected, self._t("roi_overlay_text")))

    def _on_roi_selected(self, roi: Tuple[int, int, int, int]) -> None:
        self.deiconify()
        self.config_data.custom_roi = roi
        self.config_data.save()
        self.roi_lbl.configure(text=self._roi_status_text())
        self._append_log(f"Custom scan region saved: {roi}")

    def _reset_roi(self) -> None:
        self.config_data.custom_roi = None
        self.config_data.save()
        self.roi_lbl.configure(text=self._roi_status_text())
        self._append_log("Scan region reset to Auto.")

    def toggle_bot(self) -> None:
        if self.bot.is_running:
            self.bot.stop()
            self._session_start_ts = None
            self.toggle_btn.configure(
                text=self._t("btn_start"),
                image=ui_art.get_nav_icon("play", "#022C22", 14),
                fg_color=self.GREEN,
                hover_color=self.GREEN_HOVER,
                text_color="#022C22",
            )
        else:
            if not self._save_settings(silent=True):
                messagebox.showerror(self._t("msg_err_title"), self._t("msg_err_int"))
                return
            self._session_start_ts = time.time()
            self.bot.start()
            self.toggle_btn.configure(
                text=self._t("btn_stop"),
                image=ui_art.get_nav_icon("stop", "#FFFFFF", 13),
                fg_color=self.RED,
                hover_color=self.RED_HOVER,
                text_color="white",
            )

    def run_test(self) -> None:
        self._select_navigation(TAB_LIVE)
        self._append_log("Scanning screen (F9)...")

        def worker() -> None:
            try:
                report = run_live_diagnostic(self.config_data)
                self._threadsafe_log(report)
            except Exception as exc:
                self._threadsafe_log(f"Test error: {exc}")

        threading.Thread(target=worker, daemon=True).start()

    def _start_hotkey_listener(self) -> None:
        def listener() -> None:
            f8_prev = False
            f9_prev = False
            while not self._hotkey_stop.is_set():
                f8_now = inp.is_vk_down(inp.VK_F8)
                f9_now = inp.is_vk_down(inp.VK_F9)
                if f8_now and not f8_prev:
                    self.after(0, self.toggle_bot)
                if f9_now and not f9_prev:
                    self.after(0, self.run_test)
                f8_prev = f8_now
                f9_prev = f9_now
                time.sleep(0.05)

        threading.Thread(target=listener, name="HotkeyListener", daemon=True).start()

    def _tick_uptime(self) -> None:
        if self._closing:
            return
        new_day = self.daily_store.check_rollover()
        if new_day:
            self._handle_day_rollover(new_day)
        elif self.daily_store.today_key() != self._known_today_key:
            self._handle_day_rollover(self.daily_store.today_key())

        if self._session_start_ts is not None and self.bot.is_running:
            elapsed = int(time.time() - self._session_start_ts)
            h, rem = divmod(elapsed, 3600)
            m, s = divmod(rem, 60)
            self.uptime_lbl.configure(text=f"{self._t('uptime_prefix')}  {h:02d}:{m:02d}:{s:02d}", text_color=self.CYAN)
        else:
            self.uptime_lbl.configure(text_color=self.DIM)
        self._uptime_job = self.after(1000, self._tick_uptime)

    # ── Day-by-Day Archive & Midnight Rollover Handlers ────────────────────────
    def _refresh_day_selector(self) -> None:
        today = self.daily_store.today_key()
        self._known_today_key = today
        days = self.daily_store.list_days(include_today=True)
        self._day_keys_order = list(days) + [ALL_DAYS_KEY]
        self._day_label_to_key.clear()
        labels: list[str] = []
        for dk in self._day_keys_order:
            lbl = self._fmt_day(dk, today)
            self._day_label_to_key[lbl] = dk
            labels.append(lbl)
        if self._selected_day not in self._day_keys_order:
            self._selected_day = today
        self.day_menu.configure(values=labels)
        self.day_menu.set(self._fmt_day(self._selected_day, today))

        is_today = self._selected_day == today
        is_all = self._selected_day == ALL_DAYS_KEY
        if is_today:
            self.day_today_btn.configure(fg_color="#065F46", hover_color="#047857", text=self._t("day_today_active"))
            self.day_scope_badge.configure(text=self._t("day_scope_today"), text_color=self.DIM)
        elif is_all:
            self.day_today_btn.configure(fg_color="#1D4ED8", hover_color="#2563EB", text=self._t("day_today"))
            self.day_scope_badge.configure(text=self._t("day_scope_all", n=len(days)), text_color=self.CYAN)
        else:
            self.day_today_btn.configure(fg_color="#1D4ED8", hover_color="#2563EB", text=self._t("day_today"))
            self.day_scope_badge.configure(text=self._t("day_scope_archive"), text_color=self.GOLD)

    def _on_day_menu_selected(self, label: str) -> None:
        dk = self._day_label_to_key.get(label)
        if dk:
            self._select_day(dk)

    def _select_day(self, day_key: str) -> None:
        self._selected_day = day_key
        self._refresh_day_selector()
        self._load_persisted_logs_and_kpis()
        self._dirty_tabs.update({TAB_MATCHES, TAB_REWARDS, TAB_DAILY})
        self._refresh_tab_if_dirty(self.tabs.get())

    def _select_prev_day(self) -> None:
        days = self.daily_store.list_days(include_today=True)
        if not days:
            return
        if self._selected_day == ALL_DAYS_KEY:
            self._select_day(days[0])
            return
        if self._selected_day in days:
            idx = days.index(self._selected_day)
            if idx + 1 < len(days):
                self._select_day(days[idx + 1])

    def _select_next_day(self) -> None:
        days = self.daily_store.list_days(include_today=True)
        if not days:
            return
        if self._selected_day == ALL_DAYS_KEY:
            self._select_day(days[0])
            return
        if self._selected_day in days:
            idx = days.index(self._selected_day)
            if idx > 0:
                self._select_day(days[idx - 1])

    def _jump_to_today(self) -> None:
        self._select_day(self.daily_store.today_key())

    def _open_selected_day_folder(self) -> None:
        target = (
            self.daily_store.days_root
            if self._selected_day == ALL_DAYS_KEY
            else self.daily_store.ensure_day(self._selected_day)
        )
        try:
            subprocess.Popen(["explorer", target])
        except Exception:
            pass

    def _open_selected_moves_txt(self) -> None:
        dk = self.daily_store.today_key() if self._selected_day == ALL_DAYS_KEY else self._selected_day
        path = self.daily_store.moves_txt_path(dk)
        if not os.path.exists(path):
            self.daily_store.ensure_day(dk)
            with open(path, "w", encoding="utf-8") as f:
                f.write(f"# Blue Lock Farm Bot - Daily Moves ({self._fmt_day(dk)})\n")
        try:
            os.startfile(path)
        except Exception as exc:
            messagebox.showerror(self._t("msg_file_err"), str(exc))

    def _threadsafe_day_rollover(self, new_day_key: str) -> None:
        self.after(0, lambda d=new_day_key: self._handle_day_rollover(d))

    def _handle_day_rollover(self, new_day_key: str) -> None:
        was_watching_today = self._selected_day == self._known_today_key
        self._known_today_key = new_day_key
        self.daily_store.ensure_day(new_day_key)
        if was_watching_today:
            self._selected_day = new_day_key
        self._refresh_day_selector()
        self._load_persisted_logs_and_kpis()
        self._dirty_tabs.update({TAB_MATCHES, TAB_REWARDS, TAB_DAILY})
        self._refresh_tab_if_dirty(self.tabs.get())

    def _on_move_filter(self, val: str) -> None:
        self._move_filter = val
        self._refresh_daily_tab()

    def _on_live_log_filter(self, val: str) -> None:
        self._live_log_filter = val
        for lf, b in self._live_filter_btns.items():
            active = lf == val
            b.configure(
                fg_color="#1D4ED8" if active else self.SURFACE_ALT,
                text_color="#FFFFFF" if active else self.MUTED,
            )
        self._load_persisted_logs_and_kpis()

    def _line_matches_live_filter(self, line: str) -> bool:
        flt = self._live_log_filter
        if flt == "ALL":
            return True
        if flt == "PERFECT":
            return "PERFECT" in line or "Çember" in line
        if flt == "REWARD":
            return "ÖDÜL" in line or "🏆" in line or "🎁" in line or "Playtime" in line
        if flt == "WARN":
            return any(k in line for k in ("HATA", "UYARI", "POOR", "pasif", "kopmuş", "atılmış", "Error"))
        return True

    def _on_tab_changed(self) -> None:
        self._select_navigation(self.tabs.get())

    def _refresh_kpis_for_selected_day(self) -> None:
        dk = self._selected_day
        if dk == ALL_DAYS_KEY:
            st_all = self.bot.stats
            m_played = st_all.matches_played
            m_won = st_all.matches_won
            m_skip = st_all.skipped_weak
            rew_tot = self.reward_store.total_count(ALL_DAYS_KEY)
            pt_tot = self.daily_store.get_all_time_stats().playtime_rewards_count
            s_c, k_c, a_c = st_all.clicks_shoot, st_all.clicks_keep, st_all.clicks_pass_a
            w_p, w_g, w_m = st_all.wheel_perfect, st_all.wheel_good, st_all.wheel_missed
            rew_sub = self._t("kpi_rewards_all_pt", pt=pt_tot) if pt_tot > 0 else self._t("kpi_rewards_all")
        else:
            ds = self.daily_store.get_stats(dk)
            m_played = ds.matches_played
            m_won = ds.matches_won
            m_skip = ds.skipped_weak
            rew_tot = self.reward_store.total_count(dk)
            pt_tot = ds.playtime_rewards_count
            s_c, k_c, a_c = ds.clicks_shoot, ds.clicks_keep, ds.clicks_pass_a
            w_p, w_g, w_m = ds.wheel_perfect, ds.wheel_good, ds.wheel_missed
            rew_sub = self._t("kpi_rewards_day_pt", pt=pt_tot) if pt_tot > 0 else self._t("kpi_rewards_day")

        if TAB_MATCHES in self._nav_badges:
            self._nav_badges[TAB_MATCHES].configure(text=str(m_played))
        if TAB_REWARDS in self._nav_badges:
            self._nav_badges[TAB_REWARDS].configure(text=str(rew_tot))

        wr = int(round((m_won / float(m_played)) * 100)) if m_played > 0 else 0
        self.kpi_matches_val.configure(text=str(m_played))
        self.kpi_matches_pill.configure(text=f"{wr}% W/R" if m_played > 0 else "—")
        self.kpi_matches_sub.configure(text=self._t("kpi_matches_sub", w=m_won, s=m_skip))
        b_m = ui_art.render_stacked_bar_image(
            [(m_won, self.CYAN), (max(0, m_played - m_won), "#1E293B")] if m_played > 0 else []
        )
        self._kpi_bar_refs["m"] = b_m
        self.kpi_matches_bar.configure(image=b_m)

        self.kpi_rewards_val.configure(text=str(rew_tot))
        self.kpi_rewards_pill.configure(text=f"+{pt_tot} PT" if pt_tot > 0 else self._t("kpi_rewards_pill"))
        self.kpi_rewards_sub.configure(text=rew_sub)
        b_r = ui_art.render_stacked_bar_image(
            [(rew_tot, self.VIOLET), (pt_tot, self.GOLD)] if (rew_tot + pt_tot) > 0 else []
        )
        self._kpi_bar_refs["r"] = b_r
        self.kpi_rewards_bar.configure(image=b_r)

        tot_moves = s_c + k_c + a_c
        s_pct = int(round((s_c / float(tot_moves)) * 100)) if tot_moves > 0 else 0
        self.kpi_moves_val.configure(text=str(tot_moves))
        self.kpi_moves_pill.configure(text=f"Shoot {s_pct}%" if tot_moves > 0 else "—")
        self.kpi_moves_sub.configure(text=f"S:{s_c}  ·  K:{k_c}  ·  A:{a_c}")
        b_mv = ui_art.render_stacked_bar_image(
            [(s_c, self.CYAN), (k_c, self.GOLD), (a_c, self.VIOLET)] if tot_moves > 0 else []
        )
        self._kpi_bar_refs["mv"] = b_mv
        self.kpi_moves_bar.configure(image=b_mv)

        w_all = w_p + w_g + w_m
        p_pct = int(round((w_p / float(w_all)) * 100)) if w_all > 0 else None
        self.kpi_wheel_val.configure(text=f"{p_pct}%" if p_pct is not None else "—")
        self.kpi_wheel_pill.configure(text=f"{w_p} Perfect" if w_all > 0 else "—")
        self.kpi_wheel_sub.configure(text=f"Perfect: {w_p}  ·  Good: {w_g}  ·  Poor: {w_m}")
        b_w = ui_art.render_stacked_bar_image(
            [(w_p, self.GREEN), (w_g, self.GOLD), (w_m, self.RED)] if w_all > 0 else []
        )
        self._kpi_bar_refs["w"] = b_w
        self.kpi_wheel_bar.configure(image=b_w)

    def _refresh_daily_tab(self) -> None:
        today = self.daily_store.today_key()
        dk = self._selected_day
        day_lbl = self._fmt_day(dk, today)
        days = self.daily_store.list_days(include_today=True)
        self.daily_overview_title.configure(text=self._t("daily_overview_title", n=len(days), day=day_lbl))

        for child in self.days_list_scroll.winfo_children():
            child.destroy()

        for dkey in days:
            ds = self.daily_store.get_stats(dkey)
            rew_n = self.reward_store.total_count(dkey)
            is_sel = dkey == dk
            row = ctk.CTkFrame(
                self.days_list_scroll,
                fg_color="#172554" if is_sel else self.SURFACE,
                corner_radius=8,
                border_width=1,
                border_color=self.CYAN if is_sel else self.BORDER,
            )
            row.pack(fill="x", padx=3, pady=2)

            ctk.CTkLabel(
                row, text=self._fmt_day(dkey, today),
                font=ctk.CTkFont(family="Segoe UI", size=11, weight="bold"),
                text_color=self.CYAN if is_sel else self.TEXT, width=172, anchor="w",
            ).pack(side="left", padx=(8, 6), pady=5)

            perf_txt = f"{ds.perfect_pct}%" if ds.perfect_pct is not None else "—"
            pt_txt = f"+{ds.playtime_rewards_count}PT" if ds.playtime_rewards_count > 0 else ""
            summary_txt = self._t(
                "daily_row_summary",
                m=ds.matches_played, w=ds.matches_won, r=rew_n, pt=pt_txt,
                s=ds.clicks_shoot, k=ds.clicks_keep, a=ds.clicks_pass_a, perf=perf_txt,
            )
            ctk.CTkLabel(
                row, text=summary_txt, font=ctk.CTkFont(family="Consolas", size=10),
                text_color=self.TEXT if is_sel else self.MUTED,
            ).pack(side="left", fill="x", expand=True, padx=(0, 6))

            ctk.CTkButton(
                row, text=self._t("btn_selected") if is_sel else self._t("btn_view"),
                command=lambda k=dkey: self._select_day(k), width=64, height=22, corner_radius=6,
                fg_color="#1D4ED8" if is_sel else self.SURFACE_ALT, hover_color="#2563EB",
                font=ctk.CTkFont(family="Segoe UI", size=10, weight="bold"),
            ).pack(side="right", padx=6, pady=4)

        moves = self.daily_store.load_moves(dk)
        s_cnt = sum(1 for m in moves if "shoot" in m.move.lower())
        k_cnt = sum(1 for m in moves if "keep" in m.move.lower())
        a_cnt = sum(1 for m in moves if "pass" in m.move.lower())
        tot_m = s_cnt + k_cnt + a_cnt
        if tot_m > 0:
            sp = int(round(s_cnt / tot_m * 100))
            kp = int(round(k_cnt / tot_m * 100))
            ap = int(round(a_cnt / tot_m * 100))
            self.move_summary_lbl.configure(
                text=self._t("moves_dist_full", day=day_lbl, tot=tot_m, s=s_cnt, sp=sp, k=k_cnt, kp=kp, a=a_cnt, ap=ap)
            )
        else:
            self.move_summary_lbl.configure(text=self._t("moves_dist_empty", day=day_lbl))

        hourly = self.daily_store.hourly_move_breakdown(dk)
        chart_img = ui_art.render_hourly_chart_image(hourly, width=820, height=78)
        self._hourly_chart_ref = chart_img
        self.hourly_chart_lbl.configure(image=chart_img)

        short_map = {
            "ALL": self._t("filter_all"),
            "Shoot for goal": "⚽ Shoot",
            "Keep ball": "🛡 Keep",
            "Pass to Player A": "➡ Pass A",
        }
        cnt_map = {"ALL": tot_m, "Shoot for goal": s_cnt, "Keep ball": k_cnt, "Pass to Player A": a_cnt}
        for fname, btn in self._move_filter_btns.items():
            c = cnt_map[fname]
            lbl_txt = f"{short_map[fname]} ({c})" if c > 0 else short_map[fname]
            active = fname == self._move_filter
            btn.configure(
                text=lbl_txt,
                fg_color="#1D4ED8" if active else self.SURFACE_ALT,
                hover_color="#2563EB" if active else self.SURFACE_HOVER,
                text_color="#FFFFFF" if active else (self.MUTED if c == 0 else self.TEXT),
            )

        self.moves_log_box.configure(state="normal")
        self.moves_log_box.delete("1.0", "end")
        mtb = self.moves_log_box._textbox

        filtered_moves = [m for m in moves if self._move_filter == "ALL" or m.move == self._move_filter]
        if not filtered_moves:
            mtb.insert("end", self._t("moves_empty_filter", day=day_lbl) + "\n", "ts")
            self.moves_log_box.configure(state="disabled")
            return

        seen_lbl = self._t("moves_seen")
        for ev in reversed(filtered_moves[-600:]):
            ts_disp = ev.timestamp if dk == ALL_DAYS_KEY else ev.time_hhmmss
            mtb.insert("end", f"[{ts_disp}] ", "ts")

            low = ev.move.lower()
            if "shoot" in low:
                mtb.insert("end", f"{'⚽ Shoot for goal':<20}", "shoot")
            elif "keep" in low:
                mtb.insert("end", f"{'🛡 Keep ball':<20}", "keep")
            else:
                mtb.insert("end", f"{'➡ Pass to Player A':<20}", "passa")

            if ev.wheel_grade:
                gtag = "perf" if ev.wheel_grade == "PERFECT" else ("good" if ev.wheel_grade == "GOOD" else "poor")
                mtb.insert("end", " | ", "dim")
                mtb.insert("end", f"{ev.wheel_grade:<7}", gtag)
            else:
                mtb.insert("end", " | —      ", "dim")

            if ev.seen_options:
                mtb.insert("end", f" | {seen_lbl}: {ev.seen_options}", "ts")
            mtb.insert("end", "\n")

        self.moves_log_box.configure(state="disabled")

    # ── Logging & Live State Updates ───────────────────────────────────────────
    def _load_persisted_logs_and_kpis(self) -> None:
        dk = self._selected_day
        today = self.daily_store.today_key()
        day_lbl = self._fmt_day(dk, today)

        if dk != today and dk != ALL_DAYS_KEY:
            self.live_day_banner.configure(
                text=self._t("archive_banner", day=day_lbl, today=self._fmt_day(today))
            )
            self.live_day_banner.pack(fill="x", padx=8, pady=(0, 4), before=self.log_box)
        else:
            self.live_day_banner.pack_forget()

        old_lines = [ln for ln in self.daily_store.load_logs(dk, max_lines=600) if self._line_matches_live_filter(ln)]
        self.log_box.configure(state="normal")
        self.log_box.delete("1.0", "end")
        tb = self.log_box._textbox
        if old_lines:
            tb.insert("end", self._t("log_header", day=day_lbl, n=len(old_lines)) + "\n", "ts")
            for ln in old_lines:
                tag = None
                if "PERFECT" in ln or "kazanıldı" in ln or "BAŞARILI" in ln:
                    tag = "perfect"
                elif "ÖDÜL" in ln or "🏆" in ln or "🌙" in ln or "🎁" in ln:
                    tag = "reward"
                elif "Seçim →" in ln or "Start" in ln:
                    tag = "action"
                elif "HATA" in ln or "UYARI" in ln or "pasif" in ln or "kopmuş" in ln or "POOR" in ln:
                    tag = "warn"
                if tag:
                    tb.insert("end", f"{ln}\n", tag)
                else:
                    tb.insert("end", f"{ln}\n")
        else:
            tb.insert("end", self._t("log_empty", day=day_lbl) + "\n", "ts")
        self.log_box.see("end")
        self.log_box.configure(state="disabled")

        self._refresh_kpis_for_selected_day()

    def _clear_log(self) -> None:
        self.log_box.configure(state="normal")
        self.log_box.delete("1.0", "end")
        self.log_box.configure(state="disabled")
        lbl = self._fmt_day(self._selected_day, self._known_today_key)
        if messagebox.askyesno(self._t("btn_clear"), self._t("msg_reset_logs_q", day=lbl)):
            self.daily_store.clear_logs(self._selected_day)
            if self._selected_day == ALL_DAYS_KEY:
                clear_runtime_logs()

    def _copy_log(self) -> None:
        text = self.log_box.get("1.0", "end").strip()
        if text:
            self.clipboard_clear()
            self.clipboard_append(text)
            self._append_log("Copied log to clipboard.", persist=False)

    def _append_log(self, msg: str, persist: bool = True) -> None:
        today = self.daily_store.today_key()
        if today != self._known_today_key:
            self._handle_day_rollover(today)

        ts = datetime.datetime.now().strftime("%H:%M:%S")
        if self._selected_day in (today, ALL_DAYS_KEY):
            self.log_box.configure(state="normal")
            tb = self.log_box._textbox
            for line in msg.splitlines():
                if not self._line_matches_live_filter(line):
                    continue
                tag = None
                if "PERFECT" in line or "kazanıldı" in line or "BAŞARILI" in line:
                    tag = "perfect"
                elif "ÖDÜL" in line or "🏆" in line or "🌙" in line or "🎁" in line:
                    tag = "reward"
                elif "Seçim →" in line or "Start" in line:
                    tag = "action"
                elif "HATA" in line or "UYARI" in line or "pasif" in line or "kopmuş" in line or "POOR" in line:
                    tag = "warn"

                tb.insert("end", f"[{ts}] ", "ts")
                if tag:
                    tb.insert("end", f"{line}\n", tag)
                else:
                    tb.insert("end", f"{line}\n")
            self.log_box.see("end")
            self.log_box.configure(state="disabled")
        if persist:
            full_ts = datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S")
            log_path = os.path.join(get_app_dir(), "bot_runtime.log")
            chunk = "".join(f"[{full_ts}] {line}\n" for line in msg.splitlines())
            append_line_durable(log_path, chunk)
            self.daily_store.append_log(msg)

    def _threadsafe_log(self, msg: str) -> None:
        self.after(0, lambda m=msg: self._append_log(m, persist=False))

    def _threadsafe_reward(self, _entry: RewardEntry) -> None:
        def _upd() -> None:
            self._refresh_kpis_for_selected_day()
            self._dirty_tabs.update({TAB_REWARDS, TAB_DAILY})
            self._refresh_tab_if_dirty(self.tabs.get())

        self.after(0, _upd)

    def _threadsafe_match(self, _record: MatchRecord) -> None:
        def _upd() -> None:
            self._refresh_kpis_for_selected_day()
            self._dirty_tabs.update({TAB_MATCHES, TAB_DAILY})
            self._refresh_tab_if_dirty(self.tabs.get())

        self.after(0, _upd)

    def _apply_state_visual(self, state: str) -> None:
        fg, bg = self.MUTED, "#1B2436"
        if state == "MAÇTA":
            fg, bg = self.GREEN, "#063626"
        elif state == "ÇEMBER TAKİBİ":
            fg, bg = self.CYAN, "#083344"
        elif state.startswith("BEKLİYOR"):
            fg, bg = self.GOLD, "#332508"
        elif state == "SUNUCUYA GİRİLİYOR":
            fg, bg = self.VIOLET, "#28153E"
        elif state == "PLAYTIME ÖDÜL":
            fg, bg = self.GOLD, "#3B2706"
        elif state in ("KONTROL EDİLİYOR", "BAŞLATILIYOR"):
            fg, bg = self.CYAN, "#0F2438"
        elif state == "HATA":
            fg, bg = self.RED, "#3B111C"

        disp_state = i18n.translate_state(state, self.lang)
        self.status_pill.configure(text=f"●  {disp_state}", text_color=fg, fg_color=bg)
        if state == "DURDURULDU":
            self._session_start_ts = None
            self.toggle_btn.configure(
                text=self._t("btn_start"),
                image=ui_art.get_nav_icon("play", "#022C22", 14),
                fg_color=self.GREEN,
                hover_color=self.GREEN_HOVER,
                text_color="#022C22",
            )

    def _threadsafe_state(self, state: str) -> None:
        self._current_state = state
        self.after(0, lambda s=state: self._apply_state_visual(s))

    def _threadsafe_stats(self, _stats: BotStats) -> None:
        def update() -> None:
            self._refresh_kpis_for_selected_day()
            if self.tabs.get() == TAB_DAILY:
                self._refresh_daily_tab()
            cur_ms = int(self.config_data.wheel_lead_ms)
            if int(round(self.lead_slider.get())) != cur_ms:
                self.lead_slider.set(max(0, min(120, cur_ms)))
                self.lead_lbl.configure(text=self._t("set_lead_lbl", ms=cur_ms))
                self._update_rules_strip()

        self.after(0, update)

    def _on_close(self) -> None:
        self._closing = True
        self._hotkey_stop.set()
        if self._uptime_job is not None:
            try:
                self.after_cancel(self._uptime_job)
            except Exception:
                pass
            self._uptime_job = None
        self.bot.stop()
        try:
            self.bot.stats.save()
            self.config_data.save()
        except Exception:
            pass
        inp.release_movement_keys()
        inp.prevent_sleep(False)
        try:
            self.quit()
            self.destroy()
        finally:
            os._exit(0)


if __name__ == "__main__":
    app = BlueLockDesktopApp()
    app.mainloop()
