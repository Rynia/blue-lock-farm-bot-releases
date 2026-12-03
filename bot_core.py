"""Core state machine and configuration for Blue Lock Farm Tournament AFK Bot."""

from __future__ import annotations

import datetime
import json
import os
import sys
import threading
import time
from dataclasses import asdict, dataclass, field
from typing import Callable, Optional, Tuple

import i18n
import input_win32 as inp
import server_navigator as nav
import vision
import wheel_tracker
from app_paths import append_line_durable, atomic_write_json, get_data_dir
from daily_store import DailyArchiveStore, format_day_tr
from rewards_store import MatchRecord, RewardEntry, RewardStore


def get_app_dir() -> str:
    """Return persistent %LOCALAPPDATA%\\BlueLockFarmBot directory so logs & memory survive updates/restarts."""
    return get_data_dir()


CONFIG_PATH = os.path.join(get_data_dir(), "config.json")
DISCONNECT_LOG_PATH = os.path.join(get_data_dir(), "disconnect_log.txt")
RUNTIME_LOG_PATH = os.path.join(get_data_dir(), "bot_runtime.log")
LIFETIME_STATS_PATH = os.path.join(get_data_dir(), "lifetime_stats.json")
PLAYTIME_LOG_PATH = os.path.join(get_data_dir(), "playtime_rewards_log.txt")


def load_recent_runtime_logs(max_lines: int = 500) -> list[str]:
    if not os.path.exists(RUNTIME_LOG_PATH):
        return []
    try:
        with open(RUNTIME_LOG_PATH, "r", encoding="utf-8", errors="ignore") as f:
            lines = [ln.rstrip("\r\n") for ln in f.readlines() if ln.strip()]
        return lines[-max_lines:]
    except Exception:
        return []


def clear_runtime_logs() -> None:
    try:
        with open(RUNTIME_LOG_PATH, "w", encoding="utf-8") as f:
            f.write("")
    except Exception:
        pass


@dataclass
class BotConfig:
    language: str = field(default_factory=i18n.detect_system_language)
    check_interval_sec: int = 60          # How often to check tournament while waiting/completed
    anti_afk_enabled: bool = True         # Jump in place periodically to prevent 20m Roblox AFK kick
    anti_afk_interval_sec: int = 180      # Seconds between Anti-AFK jumps
    prevent_sleep_enabled: bool = True    # Prevent Windows display-off & sleep while bot is running
    auto_reconnect_enabled: bool = False  # Optional: auto-rejoin Private Server if URL is configured
    private_server_url: str = nav.DEFAULT_PRIVATE_SERVER_URL
    playtime_rewards_enabled: bool = True # Claim all Ready! Playtime Rewards when red '!' badge appears
    wheel_enabled: bool = True            # Auto-hit green 'Perfect' zone on timing circle after selection
    wheel_lead_ms: int = 52               # Predictive lead time in ms (auto-calibrates live to monitor/Roblox lag)
    choice_wait_sec: float = 2.0          # Seconds to inspect ALL match options before choosing (avoids premature Pass A)
    action_cooldown_sec: float = 0.55     # Delay after clicking a match option (when wheel disabled)
    poll_delay_sec: float = 0.10          # Fast loop sleep while in match
    custom_roi: Optional[Tuple[int, int, int, int]] = None  # (left, top, width, height) in screen coords

    def save(self, path: str = CONFIG_PATH) -> None:
        atomic_write_json(path, asdict(self))

    @classmethod
    def load(cls, path: str = CONFIG_PATH) -> "BotConfig":
        if not os.path.exists(path):
            return cls()
        try:
            with open(path, "r", encoding="utf-8") as f:
                raw = json.load(f)
            roi = raw.get("custom_roi")
            if isinstance(roi, list) and len(roi) == 4:
                raw["custom_roi"] = tuple(int(v) for v in roi)
            else:
                raw["custom_roi"] = None
            raw_lang = raw.get("language")
            lang = i18n.normalize_lang(str(raw_lang)) if raw_lang else i18n.detect_system_language()
            srv_url = str(raw.get("private_server_url", nav.DEFAULT_PRIVATE_SERVER_URL)).strip()
            return cls(
                language=lang,
                check_interval_sec=max(10, int(raw.get("check_interval_sec", 60))),
                anti_afk_enabled=bool(raw.get("anti_afk_enabled", True)),
                anti_afk_interval_sec=max(30, int(raw.get("anti_afk_interval_sec", 180))),
                prevent_sleep_enabled=bool(raw.get("prevent_sleep_enabled", True)),
                auto_reconnect_enabled=bool(raw.get("auto_reconnect_enabled", False)) if srv_url else False,
                private_server_url=srv_url,
                playtime_rewards_enabled=bool(raw.get("playtime_rewards_enabled", True)),
                wheel_enabled=bool(raw.get("wheel_enabled", True)),
                wheel_lead_ms=max(0, min(120, int(raw.get("wheel_lead_ms", 52)))),
                choice_wait_sec=max(0.4, min(4.0, float(raw.get("choice_wait_sec", 2.0)))),
                action_cooldown_sec=max(0.25, float(raw.get("action_cooldown_sec", 0.55))),
                poll_delay_sec=max(0.05, float(raw.get("poll_delay_sec", 0.10))),
                custom_roi=raw["custom_roi"],
            )
        except Exception:
            return cls()


@dataclass
class BotStats:
    matches_played: int = 0
    matches_won: int = 0
    skipped_weak: int = 0
    clicks_shoot: int = 0
    clicks_keep: int = 0
    clicks_pass_a: int = 0
    wheel_perfect: int = 0
    wheel_good: int = 0
    wheel_missed: int = 0
    afk_jumps: int = 0

    def save(self, path: str = LIFETIME_STATS_PATH) -> None:
        atomic_write_json(path, asdict(self))

    @classmethod
    def load(cls, reward_store: Optional[RewardStore] = None, path: str = LIFETIME_STATS_PATH) -> "BotStats":
        st = cls()
        if os.path.exists(path):
            try:
                with open(path, "r", encoding="utf-8") as f:
                    raw = json.load(f)
                if isinstance(raw, dict):
                    st = cls(
                        matches_played=max(0, int(raw.get("matches_played", 0))),
                        matches_won=max(0, int(raw.get("matches_won", 0))),
                        skipped_weak=max(0, int(raw.get("skipped_weak", 0))),
                        clicks_shoot=max(0, int(raw.get("clicks_shoot", 0))),
                        clicks_keep=max(0, int(raw.get("clicks_keep", 0))),
                        clicks_pass_a=max(0, int(raw.get("clicks_pass_a", 0))),
                        wheel_perfect=max(0, int(raw.get("wheel_perfect", 0))),
                        wheel_good=max(0, int(raw.get("wheel_good", 0))),
                        wheel_missed=max(0, int(raw.get("wheel_missed", 0))),
                        afk_jumps=max(0, int(raw.get("afk_jumps", 0))),
                    )
            except Exception:
                st = cls()

        # Reconcile with persistent match_history.json so KPIs NEVER fall below recorded match totals
        if reward_store is not None and reward_store.matches:
            ms = reward_store.matches
            st.matches_played = max(st.matches_played, len(ms))
            st.matches_won = max(st.matches_won, sum(1 for m in ms if m.result == "WIN"))
            st.clicks_shoot = max(st.clicks_shoot, sum(m.moves_shoot for m in ms))
            st.clicks_keep = max(st.clicks_keep, sum(m.moves_keep for m in ms))
            st.clicks_pass_a = max(st.clicks_pass_a, sum(m.moves_pass_a for m in ms))
            st.wheel_perfect = max(st.wheel_perfect, sum(m.wheel_perfect for m in ms))
            st.wheel_good = max(st.wheel_good, sum(m.wheel_good for m in ms))
            st.wheel_missed = max(st.wheel_missed, sum(m.wheel_missed for m in ms))
        return st


class TournamentBot:
    """Runs the Blue Lock Farm Tournament automation loop in a background thread."""

    def __init__(
        self,
        config: BotConfig,
        reward_store: RewardStore,
        on_log: Callable[[str], None],
        on_state: Callable[[str], None],
        on_stats: Callable[[BotStats], None],
        on_reward: Optional[Callable[[RewardEntry], None]] = None,
        on_match: Optional[Callable[[MatchRecord], None]] = None,
        daily_store: Optional[DailyArchiveStore] = None,
        on_day_rollover: Optional[Callable[[str], None]] = None,
    ) -> None:
        self.config = config
        self.reward_store = reward_store
        self.daily_store = daily_store or reward_store.daily_store
        self._on_log = on_log
        self._on_state = on_state
        self._on_stats = on_stats
        self._on_reward = on_reward
        self._on_match = on_match
        self._on_day_rollover = on_day_rollover

        self.stats = BotStats.load(reward_store=reward_store)
        self._stop_event = threading.Event()
        self._thread: Optional[threading.Thread] = None
        self._state = "DURDURULDU"
        self._last_afk_ts = time.time()
        self._expected_job_id: Optional[str] = None
        self._expected_place_id: str = nav.BLUE_LOCK_PLACE_ID
        self._playtime_cooldown_until: float = 0.0
        self._force_playtime_check: bool = False

    def _check_day_rollover(self) -> None:
        if self.daily_store is None:
            return
        new_day = self.daily_store.check_rollover()
        if new_day:
            banner = (
                f"🌙 Yeni gün açıldı: {format_day_tr(new_day)} (00:00) — "
                f"log, ödül, maç ve hamle kayıtları bu güne ayrıldı."
            )
            self.daily_store.append_log(banner)
            ts = datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S")
            append_line_durable(RUNTIME_LOG_PATH, f"[{ts}] {banner}\n")
            if self._on_day_rollover:
                self._on_day_rollover(new_day)
            self._on_log(banner)

    def request_playtime_check_now(self) -> None:
        """Schedule an immediate Playtime Rewards check on the next idle tick (never interrupts a match)."""
        self._force_playtime_check = True
        self._playtime_cooldown_until = 0.0

    @property
    def is_running(self) -> bool:
        return self._thread is not None and self._thread.is_alive()

    def _log(self, msg: str) -> None:
        self._check_day_rollover()
        self._on_log(msg)
        ts = datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        append_line_durable(RUNTIME_LOG_PATH, f"[{ts}] {msg}\n")
        if self.daily_store is not None:
            self.daily_store.append_log(msg)

    def _set_state(self, state: str) -> None:
        self._state = state
        self._on_state(state)

    def _emit_stats(self) -> None:
        self.stats.save()
        self._on_stats(self.stats)

    def _sleep_interruptible(self, seconds: float) -> bool:
        """Sleep up to `seconds`. Return False if stopped early."""
        end = time.time() + seconds
        while time.time() < end:
            if self._stop_event.is_set():
                return False
            time.sleep(min(0.15, max(0.01, end - time.time())))
        return True

    def start(self) -> None:
        if self.is_running:
            return
        self._stop_event.clear()
        self._last_afk_ts = time.time()
        self._thread = threading.Thread(target=self._run_loop, name="TournamentBot", daemon=True)
        self._thread.start()

    def stop(self) -> None:
        self._stop_event.set()
        if self._thread and self._thread.is_alive():
            self._thread.join(timeout=2.0)
        self._set_state("DURDURULDU")

    def _get_match_roi(self, rx: int, ry: int, rw: int, rh: int) -> Tuple[int, int, int, int]:
        """Return (left, top, width, height) for scanning match decision options."""
        if self.config.custom_roi is not None:
            return self.config.custom_roi
        # Options appear to the right of 'Forfeit Tournament' (bottom-center).
        # Scanning x: 54%..98%, y: 44%..95% excludes Forfeit and catches all stacked choices fast (~18ms).
        left = rx + int(rw * 0.54)
        top = ry + int(rh * 0.44)
        width = max(120, int(rw * 0.44))
        height = max(120, int(rh * 0.51))
        return left, top, width, height

    def _park_cursor_safely(self, rx: int, ry: int, rw: int, rh: int, release_hover: bool = False) -> None:
        """
        Move cursor to empty upper-left sky/grass (away from left HUD sidebar, Forfeit, and modals).
        When release_hover=True, sends a tiny SendInput relative move so Roblox immediately fires
        MouseLeave on the previously clicked button (prevents stuck hover glow/sparkle on 'Rewards'!).
        """
        inp.move_mouse(rx + int(rw * 0.25), ry + int(rh * 0.10), roblox_hover_fix=release_hover)

    def _maybe_anti_afk(self) -> None:
        if not self.config.anti_afk_enabled:
            return
        now = time.time()
        if now - self._last_afk_ts >= self.config.anti_afk_interval_sec:
            if inp.focus_roblox_window():
                inp.press_key("space", hold_sec=0.10)
                self.stats.afk_jumps += 1
                if self.daily_store is not None:
                    self.daily_store.increment_stat("afk_jumps", 1)
                self._emit_stats()
                self._log("Anti-AFK: Karakter yerinde zıplatıldı (Space).")
            self._last_afk_ts = now

    def _wait_with_countdown(
        self,
        total_seconds: int,
        ocr: Optional[vision.FastWindowsOCR] = None,
    ) -> bool:
        """Wait for `total_seconds` while running Anti-AFK and watching for the red '!' badge on Rewards."""
        end = time.time() + total_seconds
        last_shown = -1
        last_badge_poll = 0.0
        while time.time() < end:
            if self._stop_event.is_set():
                return False
            self._check_day_rollover()
            if self.config.playtime_rewards_enabled:
                if self._force_playtime_check:
                    return True
                now_t = time.time()
                if ocr is not None and now_t >= self._playtime_cooldown_until and (now_t - last_badge_poll) >= 6.0:
                    last_badge_poll = now_t
                    if inp.find_roblox_hwnd():
                        rx, ry, rw, rh = inp.get_roblox_rect()
                        # Lightweight read-only sidebar scan (zero clicks!)
                        side_w = max(200, int(rw * 0.28))
                        side_img = vision.capture_region(rx, ry, side_w, rh)
                        if vision.inspect_sidebar_rewards_button(ocr, side_img, origin_x=rx, origin_y=ry).has_alert_badge:
                            return True
            rem = max(0, int(end - time.time()))
            if rem != last_shown and (rem % 5 == 0 or rem <= 10):
                self._set_state(f"BEKLİYOR ({rem}s)")
                last_shown = rem
            self._maybe_anti_afk()
            time.sleep(0.2)
        return True

    def _close_menu(self, ocr: vision.FastWindowsOCR, menu: vision.MenuInspection) -> None:
        """Click the red X button to exit the Tournament menu and verify it closed."""
        for attempt in range(2):
            if self._stop_event.is_set():
                return
            if menu.close_x is not None:
                cx, cy = menu.close_x
                self._log(f"Menü kapatılıyor (X: {cx}, {cy})...")
                inp.click_at(cx, cy)
            else:
                # Fallback estimate: upper-right of the main panel relative to Start button
                rx, ry, rw, rh = inp.get_roblox_rect()
                fx = rx + int(rw * 0.745)
                fy = ry + int(rh * 0.115)
                self._log(f"X butonu tahmini konumdan tıklanıyor ({fx}, {fy})...")
                inp.click_at(fx, fy)

            if not self._sleep_interruptible(0.65):
                return

            rx, ry, rw, rh = inp.get_roblox_rect()
            frame = vision.capture_region(rx, ry, rw, rh)
            recheck = vision.inspect_tournament_menu(ocr, frame, origin_x=rx, origin_y=ry)
            if not recheck.menu_open:
                self._log("Turnuva menüsü kapatıldı.")
                return
            menu = recheck

        self._log("Uyarı: Menü kapanmamış görünüyor, sonraki kontrolde tekrar denenecek.")

    def _finalize_match_and_log(
        self,
        ocr: vision.FastWindowsOCR,
        won: bool,
        end_reason: str,
        duration_sec: int,
        m_shoot: int,
        m_keep: int,
        m_pass_a: int,
        m_perf: int,
        m_good: int,
        m_miss: int,
        initial_frame: Optional[object] = None,
        initial_score: Optional[Tuple[int, int]] = None,
        fallback_live_score: Optional[Tuple[int, int]] = None,
    ) -> None:
        """Capture both Final Score (e.g. 10 - 0) and Reward Card (e.g. Ubers Elite [Shadow] x1), then record full log."""
        final_score = initial_score
        detected_reward = None

        if initial_frame is not None:
            if final_score is None:
                final_score = vision.read_match_score(ocr, initial_frame)
            detected_reward = vision.detect_match_reward(ocr, initial_frame)

        deadline = time.time() + 2.8
        while (detected_reward is None or final_score is None) and time.time() < deadline and not self._stop_event.is_set():
            rx, ry, rw, rh = inp.get_roblox_rect()
            frame = vision.capture_region(rx, ry, rw, rh)
            if final_score is None:
                final_score = vision.read_match_score(ocr, frame)
            if detected_reward is None:
                detected_reward = vision.detect_match_reward(ocr, frame)
            if detected_reward is not None and final_score is not None:
                break
            if not self._sleep_interruptible(0.28):
                break

        if final_score is None:
            final_score = fallback_live_score

        our_s = final_score[0] if final_score else None
        opp_s = final_score[1] if final_score else None

        result = "WIN" if won else "DONE"
        if "lose" in end_reason.lower():
            result = "LOSS"
        if our_s is not None and opp_s is not None:
            if our_s > opp_s:
                result = "WIN"
            elif our_s < opp_s:
                result = "LOSS"

        rec, rew_entry = self.reward_store.record_match(
            result=result,
            our_score=our_s,
            opp_score=opp_s,
            duration_sec=duration_sec,
            end_reason=end_reason,
            moves_shoot=m_shoot,
            moves_keep=m_keep,
            moves_pass_a=m_pass_a,
            wheel_perfect=m_perf,
            wheel_good=m_good,
            wheel_missed=m_miss,
            reward_name=detected_reward.name if detected_reward else "",
            reward_aura=detected_reward.aura if detected_reward else "",
            reward_qty=detected_reward.quantity if detected_reward else 0,
            reward_raw_ocr=detected_reward.raw_ocr if detected_reward else "",
            reward_card_bgr=detected_reward.card_bgr if detected_reward else None,
        )

        res_label = "GALİBİYET" if rec.result == "WIN" else ("MAĞLUBİYET" if rec.result == "LOSS" else "BİTTİ")
        self._log(
            f"📊 MAÇ KAYDI → {res_label} | Skor: {rec.score_text} | Süre: {rec.duration_text} | Ödül: {rec.reward_display}"
        )
        if rew_entry is not None:
            self._log(f"🏆 ÖDÜL KAYDEDİLDİ → {rew_entry.display_title} x{rew_entry.quantity}")
            if self._on_reward:
                self._on_reward(rew_entry)
        if self._on_match:
            self._on_match(rec)

    def _play_match(self, ocr: vision.FastWindowsOCR) -> None:
        """Fast loop during an active tournament match."""
        self._set_state("MAÇTA")
        self._log("Maç başladı! Seçenekler taranıyor (Öncelik: Shoot > Keep ball > Pass A)...")
        self.stats.matches_played += 1
        if self.daily_store is not None:
            self.daily_store.increment_stat("matches_played", 1)
        self._emit_stats()

        match_start_ts = time.time()
        last_action_ts = time.time()
        last_status_check_ts = time.time()
        last_forfeit_seen_ts = time.time()
        last_wheel_done_ts = 0.0
        saw_forfeit_once = False
        last_live_score: Optional[Tuple[int, int]] = None

        # Per-match counters
        m_shoot = 0
        m_keep = 0
        m_pass_a = 0
        m_perf = 0
        m_good = 0
        m_miss = 0

        while not self._stop_event.is_set():
            rx, ry, rw, rh = inp.get_roblox_rect()
            ml, mt, mw, mh = self._get_match_roi(rx, ry, rw, rh)

            roi_frame = vision.capture_region(ml, mt, mw, mh)
            scan = vision.scan_match_region(ocr, roi_frame, origin_x=ml, origin_y=mt)

            action = scan.best_action()
            if action is not None:
                # Wait & inspect ALL options for `choice_wait_sec` (default 2.0s) before clicking
                # so slower-appearing 'Shoot for goal' or 'Keep ball' is NEVER beaten by 'Pass to Player A'!
                wait_sec = max(0.4, float(self.config.choice_wait_sec))
                self._log(f"Seçenekler göründü, tüm tercihler inceleniyor ({wait_sec:.1f} sn)...")

                best_shoot = scan.shoot_for_goal
                best_keep = scan.keep_ball
                best_pass_a = scan.pass_player_a
                confirm_end = time.time() + wait_sec

                while time.time() < confirm_end:
                    if self._stop_event.is_set():
                        return
                    if not self._sleep_interruptible(0.22):
                        return
                    rx, ry, rw, rh = inp.get_roblox_rect()
                    ml, mt, mw, mh = self._get_match_roi(rx, ry, rw, rh)
                    probe_frame = vision.capture_region(ml, mt, mw, mh)
                    pscan = vision.scan_match_region(ocr, probe_frame, origin_x=ml, origin_y=mt)
                    if pscan.shoot_for_goal is not None:
                        best_shoot = pscan.shoot_for_goal
                    if pscan.keep_ball is not None:
                        best_keep = pscan.keep_ball
                    if pscan.pass_player_a is not None:
                        best_pass_a = pscan.pass_player_a

                if best_shoot is not None:
                    label, box = "Shoot for goal", best_shoot
                elif best_keep is not None:
                    label, box = "Keep ball", best_keep
                elif best_pass_a is not None:
                    label, box = "Pass to Player A", best_pass_a
                else:
                    continue

                seen_summary = [
                    name
                    for name, b in (
                        ("Shoot", best_shoot),
                        ("Keep", best_keep),
                        ("Pass A", best_pass_a),
                    )
                    if b is not None
                ]
                self._log(f"Seçim → {label} (görülenler: {', '.join(seen_summary)}) ({box.cx}, {box.cy})")
                inp.click_at(box.cx, box.cy)
                self._park_cursor_safely(rx, ry, rw, rh)

                if self.daily_store is not None:
                    self.daily_store.record_move(
                        move=label,
                        seen_options=", ".join(seen_summary),
                        coords=f"({box.cx}, {box.cy})",
                    )

                if label == "Shoot for goal":
                    self.stats.clicks_shoot += 1
                    m_shoot += 1
                elif label == "Keep ball":
                    self.stats.clicks_keep += 1
                    m_keep += 1
                else:
                    self.stats.clicks_pass_a += 1
                    m_pass_a += 1
                self._emit_stats()

                last_action_ts = time.time()
                last_forfeit_seen_ts = time.time()

                if self.config.wheel_enabled:
                    self._set_state("ÇEMBER TAKİBİ")
                    wres = wheel_tracker.solve_timing_wheel(
                        rx,
                        ry,
                        rw,
                        rh,
                        lead_ms=float(self.config.wheel_lead_ms),
                        appear_timeout_sec=1.5,
                        active_timeout_sec=3.0,
                        stop_event=self._stop_event,
                        ocr=ocr,
                    )
                    self._set_state("MAÇTA")
                    if wres.detected:
                        last_action_ts = time.time()
                        last_forfeit_seen_ts = time.time()
                        last_wheel_done_ts = time.time()
                        ver_tag = f" [{wres.verified_by}]" if wres.verified_by else ""
                        cal_note = ""
                        if abs(wres.recommended_lead_delta_ms) >= 1.5:
                            old_ms = int(self.config.wheel_lead_ms)
                            new_ms = max(10, min(120, int(round(old_ms + wres.recommended_lead_delta_ms))))
                            if new_ms != old_ms:
                                self.config.wheel_lead_ms = new_ms
                                try:
                                    self.config.save()
                                except Exception:
                                    pass
                                cal_note = f" → Avans oto-kalibre: {old_ms}ms → {new_ms}ms"
                        if wres.grade == "PERFECT":
                            self.stats.wheel_perfect += 1
                            m_perf += 1
                            if self.daily_store is not None:
                                self.daily_store.record_wheel_result("PERFECT", detail=wres.detail)
                            self._log(f"Çember → PERFECT!{ver_tag} ({wres.detail}, {wres.elapsed_ms:.0f} ms){cal_note}")
                        elif wres.grade == "GOOD":
                            self.stats.wheel_good += 1
                            m_good += 1
                            if self.daily_store is not None:
                                self.daily_store.record_wheel_result("GOOD", detail=wres.detail)
                            self._log(f"Çember → GOOD{ver_tag} ({wres.detail}, {wres.elapsed_ms:.0f} ms){cal_note}")
                        else:
                            self.stats.wheel_missed += 1
                            m_miss += 1
                            if self.daily_store is not None:
                                self.daily_store.record_wheel_result("POOR", detail=wres.detail)
                            self._log(f"Çember → POOR!{ver_tag} ({wres.detail}){cal_note}")
                        self._emit_stats()
                        # Wait briefly so the already-clicked fading wheel disappears and NEVER triggers a phantom re-detect!
                        if not self._sleep_interruptible(0.45 if wres.clicked else 0.25):
                            return
                    else:
                        if not self._sleep_interruptible(0.20):
                            return
                else:
                    if not self._sleep_interruptible(self.config.action_cooldown_sec):
                        return
                continue

            # If wheel is somehow already visible on screen (e.g. bot started mid-wheel)
            # Cooldown prevents re-detecting the fading post-click wheel as a fake 'POOR!'
            if self.config.wheel_enabled and (time.time() - last_wheel_done_ts) >= 1.6:
                wl, wt, ww, wh = wheel_tracker.get_wheel_capture_rect(rx, ry, rw, rh)
                w_probe = vision.capture_region(wl, wt, ww, wh)
                if wheel_tracker.detect_wheel_target(w_probe) is not None:
                    self._park_cursor_safely(rx, ry, rw, rh)
                    self._set_state("ÇEMBER TAKİBİ")
                    wres = wheel_tracker.solve_timing_wheel(
                        rx,
                        ry,
                        rw,
                        rh,
                        lead_ms=float(self.config.wheel_lead_ms),
                        appear_timeout_sec=0.3,
                        active_timeout_sec=3.0,
                        stop_event=self._stop_event,
                        ocr=ocr,
                    )
                    self._set_state("MAÇTA")
                    if wres.detected:
                        last_action_ts = time.time()
                        last_wheel_done_ts = time.time()
                        ver_tag = f" [{wres.verified_by}]" if wres.verified_by else ""
                        if wres.grade == "PERFECT":
                            self.stats.wheel_perfect += 1
                            m_perf += 1
                            if self.daily_store is not None:
                                self.daily_store.record_wheel_result("PERFECT", detail=wres.detail, attach_to_last_move=False)
                            self._log(f"Çember → PERFECT!{ver_tag} ({wres.detail})")
                        elif wres.grade == "GOOD":
                            self.stats.wheel_good += 1
                            m_good += 1
                            if self.daily_store is not None:
                                self.daily_store.record_wheel_result("GOOD", detail=wres.detail, attach_to_last_move=False)
                            self._log(f"Çember → GOOD{ver_tag} ({wres.detail})")
                        else:
                            self.stats.wheel_missed += 1
                            m_miss += 1
                            if self.daily_store is not None:
                                self.daily_store.record_wheel_result("POOR", detail=wres.detail, attach_to_last_move=False)
                            self._log(f"Çember → POOR!{ver_tag} ({wres.detail})")
                        self._emit_stats()
                        if not self._sleep_interruptible(0.45 if wres.clicked else 0.25):
                            return
                        continue

            if scan.match_ended:
                if scan.won:
                    self.stats.matches_won += 1
                    self._emit_stats()
                    self._log(f"Maç kazanıldı! ({scan.end_reason})")
                else:
                    self._log(f"Maç bitti. ({scan.end_reason})")
                self._finalize_match_and_log(
                    ocr,
                    won=scan.won,
                    end_reason=scan.end_reason,
                    duration_sec=int(time.time() - match_start_ts),
                    m_shoot=m_shoot,
                    m_keep=m_keep,
                    m_pass_a=m_pass_a,
                    m_perf=m_perf,
                    m_good=m_good,
                    m_miss=m_miss,
                    fallback_live_score=last_live_score,
                )
                self._sleep_interruptible(1.8)
                return

            now = time.time()
            # Periodically check top/bottom status for 'You win!', 'match over!', live score, or 'Forfeit Tournament'
            if now - last_status_check_ts >= 2.0:
                last_status_check_ts = now
                full_frame = vision.capture_region(rx, ry, rw, rh)
                status = vision.scan_match_status_full(ocr, full_frame, origin_x=rx, origin_y=ry)

                if status["match_ended"]:
                    if status["won"]:
                        self.stats.matches_won += 1
                        self._emit_stats()
                        self._log(f"Maç kazanıldı! ({status['end_reason']})")
                    else:
                        self._log(f"Maç tamamlandı! ({status['end_reason']})")
                    self._finalize_match_and_log(
                        ocr,
                        won=bool(status["won"]),
                        end_reason=str(status["end_reason"]),
                        duration_sec=int(now - match_start_ts),
                        m_shoot=m_shoot,
                        m_keep=m_keep,
                        m_pass_a=m_pass_a,
                        m_perf=m_perf,
                        m_good=m_good,
                        m_miss=m_miss,
                        initial_frame=full_frame,
                        initial_score=status.get("score"),
                        fallback_live_score=last_live_score,
                    )
                    self._sleep_interruptible(1.8)
                    return

                if status["forfeit_visible"]:
                    saw_forfeit_once = True
                    last_forfeit_seen_ts = now
                    live_sc = vision.read_match_score(ocr, full_frame)
                    if live_sc is not None:
                        last_live_score = live_sc
                else:
                    quiet_sec = now - last_action_ts
                    no_forfeit_sec = now - last_forfeit_seen_ts
                    if (saw_forfeit_once and no_forfeit_sec >= 6.0 and quiet_sec >= 8.0) or (
                        not saw_forfeit_once and quiet_sec >= 16.0
                    ):
                        self._log("Maç sona erdi (Forfeit/seçenek kapandı). Skor ve ödül kaydediliyor...")
                        self._finalize_match_and_log(
                            ocr,
                            won=False,
                            end_reason="Maç tamamlandı",
                            duration_sec=int(now - match_start_ts),
                            m_shoot=m_shoot,
                            m_keep=m_keep,
                            m_pass_a=m_pass_a,
                            m_perf=m_perf,
                            m_good=m_good,
                            m_miss=m_miss,
                            initial_frame=full_frame,
                            fallback_live_score=last_live_score,
                        )
                        self._sleep_interruptible(1.5)
                        return

            # Safety timeout against infinite hang
            if now - match_start_ts > 600 and (now - last_action_ts) > 40:
                self._log("Maç zaman aşımına uğradı, ana döngüye dönülüyor.")
                return

            if not self._sleep_interruptible(self.config.poll_delay_sec):
                return

    def _record_disconnect(self, message: str) -> None:
        ts = datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        append_line_durable(DISCONNECT_LOG_PATH, f"[{ts}] {message}\n")

    def _rejoin_server(self, reason: str) -> bool:
        """Optionally rejoin the configured Private Server (user walks to the field manually)."""
        self._set_state("SUNUCUYA GİRİLİYOR")
        self._log(f"🔄 Özel sunucuya bağlanılıyor (Sebep: {reason})...")
        sess = nav.launch_private_server(
            self.config.private_server_url,
            log_fn=self._log,
            stop_event=self._stop_event,
        )
        if sess is None:
            return False

        self._expected_job_id = sess.job_id
        self._expected_place_id = sess.place_id
        self._playtime_cooldown_until = time.time() + 15.0
        self._force_playtime_check = False
        return True

    def _close_playtime_rewards_panel(
        self,
        ocr: vision.FastWindowsOCR,
        panel: vision.PlaytimeRewardsInspection,
    ) -> None:
        """Click the top-right red X button on the Playtime Rewards modal and confirm it closed."""
        cur = panel
        for _ in range(2):
            if self._stop_event.is_set():
                return
            rx, ry, rw, rh = inp.get_roblox_rect()
            if cur.close_x is not None:
                cx, cy = cur.close_x
                self._log(f"Playtime Rewards kapatılıyor (X: {cx}, {cy})...")
                inp.click_at(cx, cy)
            else:
                fx = rx + int(rw * 0.77)
                fy = ry + int(rh * 0.14)
                self._log(f"Playtime Rewards X tahmini konumdan tıklanıyor ({fx}, {fy})...")
                inp.click_at(fx, fy)
            self._park_cursor_safely(rx, ry, rw, rh, release_hover=True)
            if not self._sleep_interruptible(0.65):
                return
            rx, ry, rw, rh = inp.get_roblox_rect()
            recheck = vision.inspect_playtime_rewards_panel(
                ocr, vision.capture_region(rx, ry, rw, rh), origin_x=rx, origin_y=ry
            )
            if not recheck.panel_open:
                self._log("Playtime Rewards penceresi kapatıldı, turnuvaya dönülüyor.")
                return
            cur = recheck

    def _check_and_claim_playtime_rewards(
        self,
        ocr: vision.FastWindowsOCR,
        manual_force: bool = False,
        frame_hint: Optional[object] = None,
    ) -> bool:
        """
        Badge-driven Playtime Rewards auto-collector (ZERO unnecessary opens!):
          1) Checks the top-left corner of the left-sidebar 'Rewards' button for the red '!' badge.
             - If NO red '!' badge is visible (and not manually forced): DOES NOT open Rewards at all!
          2) When red '!' badge IS visible: opens 'Rewards', releases hover cleanly (MouseLeave),
             reads all 'Ready!' tiles (3-layer: OCR + crystal-proof white mask + white selection frame),
             and clicks each 'Ready!' tile ONE BY ONE with 2.5-second pacing + hover release.
          3) Re-scans cleanly, closes top-right red 'X', releases hover, and resumes Tournament farming.
        """
        self._force_playtime_check = False
        inp.focus_roblox_window()
        rx, ry, rw, rh = inp.get_roblox_rect()
        frame = frame_hint if frame_hint is not None else vision.capture_region(rx, ry, rw, rh)

        saw_alert_badge = False
        panel = vision.inspect_playtime_rewards_panel(ocr, frame, origin_x=rx, origin_y=ry)
        if not panel.panel_open:
            sb = vision.inspect_sidebar_rewards_button(ocr, frame, origin_x=rx, origin_y=ry)
            if not sb.found or sb.click_pos is None:
                return False
            if not sb.has_alert_badge and not manual_force:
                # No red '!' badge on Rewards -> zero reason to open Rewards at all!
                return False

            saw_alert_badge = sb.has_alert_badge
            self._set_state("PLAYTIME ÖDÜL")
            trigger_lbl = (
                f"Kırmızı '!' ünlem algılandı (kırmızı={sb.badge_red_px}px)"
                if sb.has_alert_badge
                else "Manuel kontrol"
            )
            self._log(
                f"🎁 {trigger_lbl} — 'Rewards' açılıyor ({sb.click_pos[0]}, {sb.click_pos[1]})..."
            )
            inp.click_at(sb.click_pos[0], sb.click_pos[1])
            self._park_cursor_safely(rx, ry, rw, rh, release_hover=True)
            if not self._sleep_interruptible(1.05):
                return False
            rx, ry, rw, rh = inp.get_roblox_rect()
            frame = vision.capture_region(rx, ry, rw, rh)
            panel = vision.inspect_playtime_rewards_panel(ocr, frame, origin_x=rx, origin_y=ry)

        if not panel.panel_open:
            self._log("Uyarı: 'Rewards' penceresi açılamadı.")
            self._playtime_cooldown_until = time.time() + 25.0
            return False

        # If red '!' badge was visible yet Pass 0 saw 0 Ready! tiles (e.g. modal pop-in still animating), retry once!
        if saw_alert_badge and panel.ready_count == 0:
            if not self._sleep_interruptible(0.75):
                return True
            rx, ry, rw, rh = inp.get_roblox_rect()
            frame = vision.capture_region(rx, ry, rw, rh)
            retry_panel = vision.inspect_playtime_rewards_panel(ocr, frame, origin_x=rx, origin_y=ry)
            if retry_panel.panel_open:
                panel = retry_panel

        self._set_state("PLAYTIME ÖDÜL")
        total_claimed_clicks = 0
        claimed_indices: list[int] = []

        # Up to 2 clean passes (Pass 1 grabs all initially Ready! tiles; Pass 2 catches any uncovered/newly Ready! ones)
        for pass_idx in range(2):
            if self._stop_event.is_set():
                return True
            ready_tiles = [t for t in panel.tiles if t.is_ready]
            if not ready_tiles:
                break

            idx_list = ", ".join(f"#{t.index}" for t in ready_tiles)
            if pass_idx == 0:
                self._log(
                    f"🎁 {len(ready_tiles)} adet 'Ready!' ödül bulundu ({idx_list}) — animasyon çakışmaması için 2.5 sn arayla toplanıyor..."
                )
            else:
                self._log(f"🎁 Doğrulama taramasında {len(ready_tiles)} adet daha 'Ready!' bulundu ({idx_list}) — alınıyor...")

            for tile in ready_tiles:
                if self._stop_event.is_set():
                    return True
                inp.click_at(tile.cx, tile.cy, hold_sec=0.05, pre_delay=0.03)
                self._park_cursor_safely(rx, ry, rw, rh, release_hover=True)
                total_claimed_clicks += 1
                claimed_indices.append(tile.index)
                # Wait 2.5 seconds between clicks so the floating reward animation clears cleanly!
                if not self._sleep_interruptible(2.5):
                    return True

            # Wait briefly after the last click so the final popup card completely disappears before re-scanning
            if not self._sleep_interruptible(0.5):
                return True
            rx, ry, rw, rh = inp.get_roblox_rect()
            verify_frame = vision.capture_region(rx, ry, rw, rh)
            verify_panel = vision.inspect_playtime_rewards_panel(ocr, verify_frame, origin_x=rx, origin_y=ry)
            if not verify_panel.panel_open:
                panel = verify_panel
                break
            panel = verify_panel

        if total_claimed_clicks > 0:
            uniq_str = ", ".join(f"#{i}" for i in claimed_indices)
            ts = datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S")
            append_line_durable(
                PLAYTIME_LOG_PATH,
                f"[{ts}] Playtime Ödülleri toplandı! ({total_claimed_clicks} Ready kutu: {uniq_str})\n",
            )
            if self.daily_store is not None:
                self.daily_store.increment_stat("playtime_rewards_count", total_claimed_clicks)
            self._log(f"🏆 {total_claimed_clicks} adet Playtime ödülü toplandı ({uniq_str})! X kapatılıp turnuvaya dönülüyor.")
            next_cooldown = 20.0
        else:
            unk_dbg = [
                f"#{t.index}='{t.status_text or 'boş'}'"
                for t in panel.tiles
                if not t.is_claimed and t.remaining_sec is None
            ]
            dbg_part = f" (belirsiz: {', '.join(unk_dbg[:4])})" if unk_dbg else ""
            self._log(f"Playtime Rewards: Şu an 'Ready!' ödül yok{dbg_part}, X kapatılıp turnuvaya dönülüyor.")
            next_cooldown = 60.0

        if panel.panel_open:
            self._close_playtime_rewards_panel(ocr, panel)
        self._playtime_cooldown_until = time.time() + next_cooldown
        return True

    def _run_loop(self) -> None:
        try:
            ocr = vision.FastWindowsOCR()
        except Exception as exc:
            self._log(f"HATA: OCR başlatılamadı: {exc}")
            self._set_state("HATA")
            return

        sleep_guard_active = False
        if self.config.prevent_sleep_enabled:
            sleep_guard_active = inp.prevent_sleep(True)
            if sleep_guard_active:
                self._log("Güç koruması aktif: Bot çalışırken Windows ekran kapatma ve uyku modu engellendi.")

        # Lock onto the current server JobId if Roblox is already running in Blue Lock Farm
        init_sess = nav.get_latest_roblox_session()
        if init_sess is not None and not init_sess.disconnected_after_join and inp.find_roblox_hwnd():
            self._expected_job_id = init_sess.job_id
            self._expected_place_id = init_sess.place_id
            self._log(f"Mevcut sunucu kilitlendi (Place: {init_sess.place_id}, Job: {init_sess.job_id[:8]}...).")
        else:
            self._expected_job_id = None

        self._log(f"Bot başlatıldı (OCR dili: {ocr.language_tag}). Roblox penceresi aranıyor...")
        self._set_state("BAŞLATILIYOR")

        try:
            # Small initial delay so user's finger lifts off F8
            if not self._sleep_interruptible(0.6):
                return

            while not self._stop_event.is_set():
                self._set_state("KONTROL EDİLİYOR")

                # Check A: Roblox window closed or crashed
                if not inp.find_roblox_hwnd():
                    self._record_disconnect("Roblox penceresi kapalı/çöktü")
                    if self.config.auto_reconnect_enabled and self.config.private_server_url:
                        if self._rejoin_server("Roblox kapalı / atılmış"):
                            continue
                        if not self._wait_with_countdown(20):
                            break
                        continue
                    self._log("Roblox penceresi bulunamadı! 10 saniye sonra tekrar denenecek...")
                    if not self._wait_with_countdown(10):
                        break
                    continue

                # Check B: Detect disconnected/home-screen Roblox OR wrong game/server change
                if self.config.auto_reconnect_enabled and self.config.private_server_url:
                    cur_sess = nav.get_latest_roblox_session()
                    if cur_sess is not None and cur_sess.disconnected_after_join:
                        msg = "Roblox açık ama aktif oyunda değil (ana ekran / çıkış yapılmış)"
                        self._log(f"UYARI: {msg}")
                        self._record_disconnect(msg)
                        if self._rejoin_server("Roblox ana ekranda"):
                            continue
                        if not self._wait_with_countdown(20):
                            break
                        continue
                    if cur_sess is not None and not cur_sess.disconnected_after_join:
                        if self._expected_job_id is None:
                            if cur_sess.place_id == nav.BLUE_LOCK_PLACE_ID:
                                self._expected_job_id = cur_sess.job_id
                                self._expected_place_id = cur_sess.place_id
                            else:
                                msg = f"Roblox farklı oyunda (Place: {cur_sess.place_id}), özel sunucuya geçiliyor"
                                self._log(f"UYARI: {msg}")
                                self._record_disconnect(msg)
                                if self._rejoin_server("Farklı oyun/sunucu"):
                                    continue
                                if not self._wait_with_countdown(20):
                                    break
                                continue
                        elif (
                            cur_sess.job_id != self._expected_job_id
                            or cur_sess.place_id != self._expected_place_id
                        ):
                            msg = (
                                f"Sunucu değişikliği algılandı! "
                                f"(Eski: {self._expected_job_id[:8]}... -> Yeni: {cur_sess.job_id[:8]}..., Place: {cur_sess.place_id})"
                            )
                            self._log(f"UYARI: {msg}")
                            self._record_disconnect(msg)
                            if self._rejoin_server("Sunucu değişikliği"):
                                continue
                            if not self._wait_with_countdown(20):
                                break
                            continue

                inp.focus_roblox_window()
                rx, ry, rw, rh = inp.get_roblox_rect()

                # Check C: Roblox Disconnected / Kicked modal on screen
                full_frame = vision.capture_region(rx, ry, rw, rh)
                disc = vision.detect_disconnect_popup(ocr, full_frame, origin_x=rx, origin_y=ry)
                if disc.disconnected:
                    self._record_disconnect(disc.message)
                    self._log(f"UYARI: Roblox bağlantısı kopmuş / atılmış! ({disc.message})")
                    self._log(f"Kopma kaydı yazıldı: {DISCONNECT_LOG_PATH}")
                    if self.config.auto_reconnect_enabled and self.config.private_server_url:
                        if self._rejoin_server("Bağlantı koptu / atıldı"):
                            continue
                        if not self._wait_with_countdown(20):
                            break
                        continue
                    if not self._wait_with_countdown(self.config.check_interval_sec):
                        break
                    continue

                # Step 1: Check if we're already inside a match (e.g. user pressed F8 mid-match)
                status = vision.scan_match_status_full(ocr, full_frame, origin_x=rx, origin_y=ry)
                if status["forfeit_visible"] and not status["match_ended"]:
                    self._log("Aktif maç tespit edildi! Doğrudan maç moduna geçiliyor.")
                    self._play_match(ocr)
                    # Check quickly (5s) in case the 15-minute tournament reset happened during our match!
                    if not self._wait_with_countdown(5):
                        break
                    continue

                # Step 1.5: If the 'Your team is much weaker...' [Cancel / Continue] modal is already open -> click Continue!
                cont_btn = vision.detect_weak_team_continue_popup(ocr, full_frame, origin_x=rx, origin_y=ry)
                if cont_btn is not None:
                    self._log(
                        f"Güçsüzlük onay penceresi açık — 'Continue' tıklanıyor ({cont_btn.cx}, {cont_btn.cy})..."
                    )
                    inp.click_at(cont_btn.cx, cont_btn.cy)
                    self._park_cursor_safely(rx, ry, rw, rh)
                    if not self._sleep_interruptible(1.1):
                        break
                    self._play_match(ocr)
                    if not self._wait_with_countdown(5):
                        break
                    continue

                # Step 1.75: Red '!' Badge-Driven Playtime Rewards (ONLY opens Rewards when red '!' is visible!)
                if self.config.playtime_rewards_enabled and (
                    self._force_playtime_check or time.time() >= self._playtime_cooldown_until
                ):
                    acted = self._check_and_claim_playtime_rewards(
                        ocr, manual_force=self._force_playtime_check, frame_hint=full_frame
                    )
                    if self._stop_event.is_set():
                        break
                    if acted:
                        rx, ry, rw, rh = inp.get_roblox_rect()
                        full_frame = vision.capture_region(rx, ry, rw, rh)

                # Step 2: Check if Tournament menu is already open, else trigger '[E] Tournament' reliably
                menu = vision.inspect_tournament_menu(ocr, full_frame, origin_x=rx, origin_y=ry)
                if not menu.menu_open:
                    prompt_box = vision.find_tournament_prompt_box(ocr, full_frame, origin_x=rx, origin_y=ry)
                    focused = inp.focus_roblox_window()
                    if not focused:
                        # Safe click on empty top-left grass to guarantee Windows transfers keyboard focus to Roblox
                        inp.click_at(rx + int(rw * 0.14), ry + int(rh * 0.45))
                        time.sleep(0.15)

                    self._log("E tuşuna basılıyor ([E] Tournament)...")
                    inp.press_key("e", hold_sec=0.18)
                    if not self._sleep_interruptible(0.95):
                        break
                    rx, ry, rw, rh = inp.get_roblox_rect()
                    full_frame = vision.capture_region(rx, ry, rw, rh)
                    menu = vision.inspect_tournament_menu(ocr, full_frame, origin_x=rx, origin_y=ry)

                    # If menu didn't open AND '[E] Tournament' pill is visibly on screen, click the pill directly & retry E!
                    if not menu.menu_open:
                        prompt_box = prompt_box or vision.find_tournament_prompt_box(
                            ocr, full_frame, origin_x=rx, origin_y=ry
                        )
                        if prompt_box is not None:
                            self._log(
                                f"'[E] Tournament' ekranda görünüyor — doğrudan tıklanıp E tekrar deneniyor ({prompt_box.cx}, {prompt_box.cy})..."
                            )
                            inp.click_at(prompt_box.cx, prompt_box.cy)
                            time.sleep(0.25)
                            inp.press_key("e", hold_sec=0.30)
                            if not self._sleep_interruptible(0.95):
                                break
                            rx, ry, rw, rh = inp.get_roblox_rect()
                            full_frame = vision.capture_region(rx, ry, rw, rh)
                            menu = vision.inspect_tournament_menu(ocr, full_frame, origin_x=rx, origin_y=ry)

                if not menu.menu_open:
                    self._log(
                        f"Turnuva menüsü açılmadı (Completed/beklemede olabilir). "
                        f"{self.config.check_interval_sec} sn sonra tekrar kontrol edilecek."
                    )
                    if not self._wait_with_countdown(self.config.check_interval_sec, ocr=ocr):
                        break
                    continue

                # Step 3: Menu is open -> click 'Equip Best'
                if menu.equip_best is not None:
                    self._log(f"Menü açıldı → 'Equip Best' tıklanıyor ({menu.equip_best.cx}, {menu.equip_best.cy})...")
                    inp.click_at(menu.equip_best.cx, menu.equip_best.cy)
                    self._park_cursor_safely(rx, ry, rw, rh)
                    if not self._sleep_interruptible(0.8):
                        break

                    # Re-inspect after equipping best team
                    rx, ry, rw, rh = inp.get_roblox_rect()
                    full_frame = vision.capture_region(rx, ry, rw, rh)
                    menu = vision.inspect_tournament_menu(ocr, full_frame, origin_x=rx, origin_y=ry)
                else:
                    self._log("Uyarı: 'Equip Best' butonu okunamadı, mevcut durum inceleniyor...")

                # Step 4: Only skip if Start button is actually DISABLED (dimmed/locked).
                # If Start is ACTIVE (bright yellow), ALWAYS play — even if a warning text says team is weaker!
                if menu.start_btn is not None and not menu.start_enabled:
                    v_val = f"V={menu.start_hsv[2]:.0f}" if menu.start_hsv else "sönük"
                    warn_note = f", uyarı: {menu.warning_text}" if menu.has_weak_warning else ""
                    self._log(f"Start butonu pasif ({v_val}{warn_note})! X ile çıkılıyor...")
                    self.stats.skipped_weak += 1
                    if self.daily_store is not None:
                        self.daily_store.increment_stat("skipped_weak", 1)
                    self._emit_stats()
                    self._close_menu(ocr, menu)
                    if not self._wait_with_countdown(self.config.check_interval_sec):
                        break
                    continue

                # Step 5: Start is ACTIVE -> Click Start (even if playable warning text is shown)!
                if menu.start_btn is not None and menu.start_enabled:
                    if menu.has_weak_warning:
                        self._log(
                            f"Güçsüzlük uyarısı var ama Start AKTİF! Yine de maça giriliyor ({menu.start_btn.cx}, {menu.start_btn.cy})..."
                        )
                    else:
                        self._log(f"Takım hazır! 'Start' tıklanıyor ({menu.start_btn.cx}, {menu.start_btn.cy})...")
                    inp.click_at(menu.start_btn.cx, menu.start_btn.cy)
                    self._park_cursor_safely(rx, ry, rw, rh)
                    if not self._sleep_interruptible(1.1):
                        break

                    # Check for the 'Your team is much weaker, and will almost certainly lose.' [Continue] modal!
                    # Retry Continue up to 2 times before ever touching Start again.
                    rx, ry, rw, rh = inp.get_roblox_rect()
                    check_frame = vision.capture_region(rx, ry, rw, rh)
                    for cont_try in range(2):
                        cont_btn = vision.detect_weak_team_continue_popup(ocr, check_frame, origin_x=rx, origin_y=ry)
                        if cont_btn is None:
                            break
                        self._log(
                            f"Güçsüzlük onay penceresi çıktı → 'Continue' tıklanıyor ({cont_btn.cx}, {cont_btn.cy})..."
                        )
                        inp.click_at(cont_btn.cx, cont_btn.cy, hold_sec=0.06, pre_delay=0.04)
                        self._park_cursor_safely(rx, ry, rw, rh)
                        if not self._sleep_interruptible(1.1):
                            break
                        rx, ry, rw, rh = inp.get_roblox_rect()
                        check_frame = vision.capture_region(rx, ry, rw, rh)

                    # Confirm menu actually closed before entering match loop
                    recheck = vision.inspect_tournament_menu(ocr, check_frame, origin_x=rx, origin_y=ry)
                    if recheck.menu_open:
                        if recheck.start_btn is not None and recheck.start_enabled:
                            self._log("Start tekrar tıklanıyor...")
                            inp.click_at(recheck.start_btn.cx, recheck.start_btn.cy)
                            self._park_cursor_safely(rx, ry, rw, rh)
                            if not self._sleep_interruptible(1.0):
                                break
                            rx, ry, rw, rh = inp.get_roblox_rect()
                            check2_frame = vision.capture_region(rx, ry, rw, rh)
                            cont_btn2 = vision.detect_weak_team_continue_popup(
                                ocr, check2_frame, origin_x=rx, origin_y=ry
                            )
                            if cont_btn2 is not None:
                                self._log(
                                    f"Güçsüzlük onay penceresi çıktı → 'Continue' tıklanıyor ({cont_btn2.cx}, {cont_btn2.cy})..."
                                )
                                inp.click_at(cont_btn2.cx, cont_btn2.cy)
                                self._park_cursor_safely(rx, ry, rw, rh)
                                if not self._sleep_interruptible(1.1):
                                    break
                                rx, ry, rw, rh = inp.get_roblox_rect()
                                check2_frame = vision.capture_region(rx, ry, rw, rh)
                            check2 = vision.inspect_tournament_menu(
                                ocr, check2_frame, origin_x=rx, origin_y=ry
                            )
                            if check2.menu_open:
                                self._log("Start tıklamasına rağmen menü kapanmadı (maç kilitli). X ile çıkılıyor.")
                                self.stats.skipped_weak += 1
                                if self.daily_store is not None:
                                    self.daily_store.increment_stat("skipped_weak", 1)
                                self._emit_stats()
                                self._close_menu(ocr, check2)
                                if not self._wait_with_countdown(self.config.check_interval_sec):
                                    break
                                continue
                        else:
                            self._log("Menü hala açık ve Start pasif. X ile çıkılıyor.")
                            self.stats.skipped_weak += 1
                            if self.daily_store is not None:
                                self.daily_store.increment_stat("skipped_weak", 1)
                            self._emit_stats()
                            self._close_menu(ocr, recheck)
                            if not self._wait_with_countdown(self.config.check_interval_sec):
                                break
                            continue

                    self._play_match(ocr)
                    # Check again after just 5 seconds in case a new 15-min tournament already spawned!
                    if not self._wait_with_countdown(5):
                        break
                else:
                    self._log("Start butonu bulunamadı. Menü kapatılıp bekleniyor...")
                    self._close_menu(ocr, menu)
                    if not self._wait_with_countdown(self.config.check_interval_sec):
                        break

        except Exception as exc:
            self._log(f"Beklenmeyen hata: {exc}")
            self._set_state("HATA")
        finally:
            inp.release_movement_keys()
            if sleep_guard_active:
                inp.prevent_sleep(False)
                self._log("Güç koruması kapatıldı: Windows normal ekran/uyku ayarına döndü.")
            ocr.close()
            if self._stop_event.is_set():
                self._log("Bot durduruldu.")
            self._set_state("DURDURULDU")


def run_live_diagnostic(config: BotConfig) -> str:
    """Capture current Roblox window (without clicking) and report everything the bot sees."""
    ocr = vision.FastWindowsOCR()
    try:
        hwnd = inp.find_roblox_hwnd()
        rx, ry, rw, rh = inp.get_roblox_rect()
        lines = [
            f"--- EKRAN TESTİ (OCR: {ocr.language_tag}) ---",
            f"Roblox penceresi: {'BULUNDU' if hwnd else 'BULUNAMADI (tüm ekran kullanılıyor)'} | Alan: ({rx}, {ry}, {rw}x{rh})",
        ]
        full_frame = vision.capture_region(rx, ry, rw, rh)
        menu = vision.inspect_tournament_menu(ocr, full_frame, origin_x=rx, origin_y=ry)
        if menu.menu_open:
            lines.append("Menü Durumu: AÇIK")
            lines.append(
                f"  Equip Best: {f'({menu.equip_best.cx}, {menu.equip_best.cy})' if menu.equip_best else 'YOK'}"
            )
            start_info = "YOK"
            if menu.start_btn:
                hsv_str = (
                    f"H={menu.start_hsv[0]:.0f} S={menu.start_hsv[1]:.0f} V={menu.start_hsv[2]:.0f}"
                    if menu.start_hsv
                    else ""
                )
                start_info = f"({menu.start_btn.cx}, {menu.start_btn.cy}) | {'AKTİF' if menu.start_enabled else 'PASİF'} [{hsv_str}]"
            lines.append(f"  Start: {start_info}")
            lines.append(f"  Güçsüzlük Uyarısı: {'VAR (Start aktifse yine de girilir)' if menu.has_weak_warning else 'YOK'}")
            lines.append(f"  Kapat (X): {menu.close_x if menu.close_x else 'BULUNAMADI'}")
        else:
            lines.append("Menü Durumu: KAPALI")
            if config.custom_roi:
                ml, mt, mw, mh = config.custom_roi
            else:
                ml = rx + int(rw * 0.54)
                mt = ry + int(rh * 0.44)
                mw = max(120, int(rw * 0.44))
                mh = max(120, int(rh * 0.51))
            roi_frame = vision.capture_region(ml, mt, mw, mh)
            scan = vision.scan_match_region(ocr, roi_frame, origin_x=ml, origin_y=mt)
            status = vision.scan_match_status_full(ocr, full_frame, origin_x=rx, origin_y=ry)
            wl, wt, ww, wh = wheel_tracker.get_wheel_capture_rect(rx, ry, rw, rh)
            w_target = wheel_tracker.detect_wheel_target(vision.capture_region(wl, wt, ww, wh))
            live_sc = vision.read_match_score(ocr, full_frame)
            live_rew = vision.detect_match_reward(ocr, full_frame)
            lines.append(f"Maç Bölgesi ({ml},{mt} {mw}x{mh}):")
            lines.append(f"  Forfeit görünür: {'EVET' if status['forfeit_visible'] else 'HAYIR'}")
            lines.append(f"  Skor okuması: {f'{live_sc[0]} - {live_sc[1]}' if live_sc else 'yok'}")
            lines.append(f"  Maç sonu algılandı: {'EVET (' + str(status['end_reason']) + ')' if status['match_ended'] else 'HAYIR'}")
            lines.append(
                f"  Ödül Kartı: {f'{live_rew.name} [{live_rew.aura}] x{live_rew.quantity}' if live_rew else 'yok'}"
            )
            lines.append(
                f"  Zamanlama Çemberi: {'AKTİF (Yeşil açı: ' + f'{w_target.green_center_deg:.1f}°' + ')' if w_target else 'yok'}"
            )
            lines.append(f"  Shoot for goal: {'BULUNDU' if scan.shoot_for_goal else 'yok'}")
            lines.append(f"  Keep ball: {'BULUNDU' if scan.keep_ball else 'yok'}")
            lines.append(f"  Pass to Player A: {'BULUNDU' if scan.pass_player_a else 'yok'}")
            best = scan.best_action()
            lines.append(f"  → Seçilecek Hamle: {best[0] if best else 'YOK'}")
        return "\n".join(lines)
    finally:
        ocr.close()
