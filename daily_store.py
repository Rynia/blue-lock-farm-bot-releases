"""Day-by-day (00:00 - 23:59) persistent archive for logs, matches, rewards, moves, and stats."""

from __future__ import annotations

import csv
import datetime
import json
import os
import re
import threading
from collections import Counter, defaultdict
from dataclasses import asdict, dataclass
from typing import Callable, Dict, List, Optional, Tuple

from app_paths import append_line_durable, atomic_write_json, get_data_dir

TR_MONTHS = (
    "",
    "Ocak",
    "Şubat",
    "Mart",
    "Nisan",
    "Mayıs",
    "Haziran",
    "Temmuz",
    "Ağustos",
    "Eylül",
    "Ekim",
    "Kasım",
    "Aralık",
)

ALL_DAYS_KEY = "ALL"

_TS_PREFIX_RE = re.compile(r"^\[(\d{4}-\d{2}-\d{2})\s+(\d{2}:\d{2}:\d{2})\]\s*(.*)$")
_MOVE_LINE_RE = re.compile(
    r"Seçim\s*→\s*(Shoot for goal|Keep ball|Pass to Player A)"
    r"(?:\s*\(görülenler:\s*([^)]*)\))?"
    r"(?:\s*(\(\d+,\s*\d+\)))?",
    re.IGNORECASE,
)
_WHEEL_LINE_RE = re.compile(r"Çember\s*→\s*(PERFECT!?|GOOD|POOR!?|Kaçırıldı)", re.IGNORECASE)
_PLAYTIME_CLAIMED_RE = re.compile(r"(\d+)\s+adet\s+Playtime\s+ödülü\s+toplandı", re.IGNORECASE)


def format_day_tr(day_key: str, today_key: Optional[str] = None) -> str:
    """Format '2026-11-28' as '28 Kasım 2026' (or '28 Kasım 2026 (Bugün)')."""
    if day_key == ALL_DAYS_KEY:
        return "🌐 Tüm Günler (Toplam)"
    try:
        y, m, d = (int(p) for p in day_key.split("-"))
        month_name = TR_MONTHS[m] if 1 <= m <= 12 else f"{m:02d}"
        base = f"{d} {month_name} {y}"
    except Exception:
        base = day_key
    if today_key and day_key == today_key:
        return f"{base} (Bugün)"
    return base


def extract_day_key(timestamp_str: str, fallback: Optional[str] = None) -> str:
    """Extract 'YYYY-MM-DD' from a timestamp string like '2026-11-28 14:35:00'."""
    s = (timestamp_str or "").strip()
    if len(s) >= 10 and s[4] == "-" and s[7] == "-":
        cand = s[:10]
        if cand[:4].isdigit() and cand[5:7].isdigit() and cand[8:10].isdigit():
            return cand
    return fallback or datetime.datetime.now().strftime("%Y-%m-%d")


@dataclass
class MoveEvent:
    timestamp: str           # "2026-11-28 14:32:10"
    move: str                # "Shoot for goal", "Keep ball", "Pass to Player A"
    wheel_grade: str = ""    # "PERFECT", "GOOD", "POOR", ""
    wheel_detail: str = ""   # Optional detail
    seen_options: str = ""   # e.g. "Shoot, Pass A"
    coords: str = ""         # e.g. "(1313, 781)"

    @property
    def time_hhmmss(self) -> str:
        parts = self.timestamp.split(" ")
        return parts[1] if len(parts) > 1 else self.timestamp

    @property
    def hour_key(self) -> str:
        t = self.time_hhmmss
        return t[:2] if len(t) >= 2 and t[:2].isdigit() else "00"


@dataclass
class DailyStats:
    day_key: str
    matches_played: int = 0
    matches_won: int = 0
    matches_lost: int = 0
    skipped_weak: int = 0
    clicks_shoot: int = 0
    clicks_keep: int = 0
    clicks_pass_a: int = 0
    wheel_perfect: int = 0
    wheel_good: int = 0
    wheel_missed: int = 0
    afk_jumps: int = 0
    rewards_count: int = 0
    playtime_rewards_count: int = 0

    @property
    def total_moves(self) -> int:
        return self.clicks_shoot + self.clicks_keep + self.clicks_pass_a

    @property
    def total_wheels(self) -> int:
        return self.wheel_perfect + self.wheel_good + self.wheel_missed

    @property
    def perfect_pct(self) -> Optional[int]:
        tot = self.total_wheels
        if tot <= 0:
            return None
        return int(round((self.wheel_perfect / float(tot)) * 100))

    @classmethod
    def from_dict(cls, day_key: str, raw: dict) -> "DailyStats":
        return cls(
            day_key=day_key,
            matches_played=max(0, int(raw.get("matches_played", 0))),
            matches_won=max(0, int(raw.get("matches_won", 0))),
            matches_lost=max(0, int(raw.get("matches_lost", 0))),
            skipped_weak=max(0, int(raw.get("skipped_weak", 0))),
            clicks_shoot=max(0, int(raw.get("clicks_shoot", 0))),
            clicks_keep=max(0, int(raw.get("clicks_keep", 0))),
            clicks_pass_a=max(0, int(raw.get("clicks_pass_a", 0))),
            wheel_perfect=max(0, int(raw.get("wheel_perfect", 0))),
            wheel_good=max(0, int(raw.get("wheel_good", 0))),
            wheel_missed=max(0, int(raw.get("wheel_missed", 0))),
            afk_jumps=max(0, int(raw.get("afk_jumps", 0))),
            rewards_count=max(0, int(raw.get("rewards_count", 0))),
            playtime_rewards_count=max(0, int(raw.get("playtime_rewards_count", 0))),
        )


class DailyArchiveStore:
    """
    Manages strict calendar-day (00:00:00 - 23:59:59) folders under `<data_dir>/days/YYYY-MM-DD/`.
    Automatically creates a new day folder the instant the local clock reaches 00:00:00, and
    retroactively migrates existing legacy runtime logs, matches, and rewards on first launch.
    """

    def __init__(
        self,
        data_dir: Optional[str] = None,
        now_fn: Callable[[], datetime.datetime] = datetime.datetime.now,
    ) -> None:
        self.data_dir = data_dir or get_data_dir()
        self.days_root = os.path.join(self.data_dir, "days")
        self._now_fn = now_fn
        self._lock = threading.RLock()
        self._stats_cache: Dict[str, DailyStats] = {}
        self._moves_cache: Dict[str, List[MoveEvent]] = {}
        self._last_day_key: str = self.today_key()

        os.makedirs(self.days_root, exist_ok=True)
        self._backfill_legacy_once()
        self.ensure_day(self.today_key())

    # ── Clock & Path Helpers ───────────────────────────────────────────────────
    def now(self) -> datetime.datetime:
        return self._now_fn()

    def today_key(self) -> str:
        return self.now().strftime("%Y-%m-%d")

    def check_rollover(self) -> Optional[str]:
        """Return the new day_key if midnight (00:00) has passed since the last check, else None."""
        with self._lock:
            cur = self.today_key()
            if cur != self._last_day_key:
                self._last_day_key = cur
                self.ensure_day(cur)
                return cur
            return None

    def day_dir(self, day_key: str) -> str:
        return os.path.join(self.days_root, day_key)

    def runtime_log_path(self, day_key: str) -> str:
        return os.path.join(self.day_dir(day_key), "runtime.log")

    def stats_path(self, day_key: str) -> str:
        return os.path.join(self.day_dir(day_key), "stats.json")

    def moves_json_path(self, day_key: str) -> str:
        return os.path.join(self.day_dir(day_key), "moves.json")

    def moves_txt_path(self, day_key: str) -> str:
        return os.path.join(self.day_dir(day_key), "moves_log.txt")

    def matches_json_path(self, day_key: str) -> str:
        return os.path.join(self.day_dir(day_key), "matches.json")

    def matches_txt_path(self, day_key: str) -> str:
        return os.path.join(self.day_dir(day_key), "matches_log.txt")

    def matches_csv_path(self, day_key: str) -> str:
        return os.path.join(self.day_dir(day_key), "matches.csv")

    def rewards_json_path(self, day_key: str) -> str:
        return os.path.join(self.day_dir(day_key), "rewards.json")

    def rewards_txt_path(self, day_key: str) -> str:
        return os.path.join(self.day_dir(day_key), "rewards_log.txt")

    def ensure_day(self, day_key: str) -> str:
        with self._lock:
            d = self.day_dir(day_key)
            os.makedirs(d, exist_ok=True)
            sp = self.stats_path(day_key)
            if not os.path.exists(sp):
                st = DailyStats(day_key=day_key)
                self._stats_cache[day_key] = st
                atomic_write_json(sp, asdict(st))
            return d

    def list_days(self, include_today: bool = True) -> List[str]:
        """Return available day keys sorted newest-first (e.g. ['2026-11-29', '2026-11-28', ...])."""
        with self._lock:
            days = set()
            if os.path.isdir(self.days_root):
                for name in os.listdir(self.days_root):
                    if re.fullmatch(r"\d{4}-\d{2}-\d{2}", name) and os.path.isdir(os.path.join(self.days_root, name)):
                        days.add(name)
            if include_today:
                tk = self.today_key()
                self.ensure_day(tk)
                days.add(tk)
            return sorted(days, reverse=True)

    # ── Stats Read / Write ─────────────────────────────────────────────────────
    def get_stats(self, day_key: str) -> DailyStats:
        with self._lock:
            if day_key == ALL_DAYS_KEY:
                return self.get_all_time_stats()
            if day_key in self._stats_cache:
                return self._stats_cache[day_key]
            sp = self.stats_path(day_key)
            if os.path.exists(sp):
                try:
                    with open(sp, "r", encoding="utf-8") as f:
                        raw = json.load(f)
                    if isinstance(raw, dict):
                        st = DailyStats.from_dict(day_key, raw)
                        self._stats_cache[day_key] = st
                        return st
                except Exception:
                    pass
            st = DailyStats(day_key=day_key)
            self._stats_cache[day_key] = st
            return st

    def get_all_time_stats(self) -> DailyStats:
        with self._lock:
            agg = DailyStats(day_key=ALL_DAYS_KEY)
            for dk in self.list_days(include_today=True):
                s = self.get_stats(dk)
                agg.matches_played += s.matches_played
                agg.matches_won += s.matches_won
                agg.matches_lost += s.matches_lost
                agg.skipped_weak += s.skipped_weak
                agg.clicks_shoot += s.clicks_shoot
                agg.clicks_keep += s.clicks_keep
                agg.clicks_pass_a += s.clicks_pass_a
                agg.wheel_perfect += s.wheel_perfect
                agg.wheel_good += s.wheel_good
                agg.wheel_missed += s.wheel_missed
                agg.afk_jumps += s.afk_jumps
                agg.rewards_count += s.rewards_count
                agg.playtime_rewards_count += s.playtime_rewards_count
            return agg

    def _save_stats(self, st: DailyStats) -> None:
        self._stats_cache[st.day_key] = st
        atomic_write_json(self.stats_path(st.day_key), asdict(st))

    def increment_stat(self, field_name: str, delta: int = 1, now: Optional[datetime.datetime] = None) -> DailyStats:
        with self._lock:
            dt = now or self.now()
            dk = dt.strftime("%Y-%m-%d")
            self.ensure_day(dk)
            st = self.get_stats(dk)
            if hasattr(st, field_name):
                cur = int(getattr(st, field_name))
                setattr(st, field_name, max(0, cur + int(delta)))
                self._save_stats(st)
            return st

    # ── Runtime Logs (Day-Separated) ───────────────────────────────────────────
    def append_log(self, msg: str, now: Optional[datetime.datetime] = None) -> Tuple[str, str]:
        """Append message to today's `days/YYYY-MM-DD/runtime.log`. Returns (day_key, formatted_chunk)."""
        with self._lock:
            dt = now or self.now()
            dk = dt.strftime("%Y-%m-%d")
            self.ensure_day(dk)
            ts = dt.strftime("%Y-%m-%d %H:%M:%S")
            chunk = "".join(f"[{ts}] {ln}\n" for ln in msg.splitlines() if ln.strip() != "")
            if not chunk:
                chunk = f"[{ts}] {msg}\n"
            append_line_durable(self.runtime_log_path(dk), chunk)
            return dk, chunk

    def load_logs(self, day_key: str, max_lines: int = 800) -> List[str]:
        with self._lock:
            if day_key == ALL_DAYS_KEY:
                # Merge last lines across recent days chronologically
                all_lines: List[str] = []
                for dk in reversed(self.list_days(include_today=True)):
                    p = self.runtime_log_path(dk)
                    if os.path.exists(p):
                        try:
                            with open(p, "r", encoding="utf-8", errors="ignore") as f:
                                all_lines.extend(ln.rstrip("\r\n") for ln in f if ln.strip())
                        except Exception:
                            pass
                return all_lines[-max_lines:]

            p = self.runtime_log_path(day_key)
            if not os.path.exists(p):
                return []
            try:
                with open(p, "r", encoding="utf-8", errors="ignore") as f:
                    lines = [ln.rstrip("\r\n") for ln in f if ln.strip()]
                return lines[-max_lines:]
            except Exception:
                return []

    def clear_logs(self, day_key: str) -> None:
        with self._lock:
            if day_key == ALL_DAYS_KEY:
                for dk in self.list_days(include_today=True):
                    p = self.runtime_log_path(dk)
                    if os.path.exists(p):
                        try:
                            with open(p, "w", encoding="utf-8") as f:
                                f.write("")
                        except Exception:
                            pass
                return
            p = self.runtime_log_path(day_key)
            if os.path.exists(p):
                try:
                    with open(p, "w", encoding="utf-8") as f:
                        f.write("")
                except Exception:
                    pass

    # ── Timestamped Move Events (Shoot / Keep ball / Pass to Player A) ─────────
    def load_moves(self, day_key: str) -> List[MoveEvent]:
        with self._lock:
            if day_key == ALL_DAYS_KEY:
                merged: List[MoveEvent] = []
                for dk in reversed(self.list_days(include_today=True)):
                    merged.extend(self.load_moves(dk))
                return merged
            if day_key in self._moves_cache:
                return list(self._moves_cache[day_key])
            mp = self.moves_json_path(day_key)
            result: List[MoveEvent] = []
            if os.path.exists(mp):
                try:
                    with open(mp, "r", encoding="utf-8") as f:
                        raw = json.load(f)
                    if isinstance(raw, list):
                        for item in raw:
                            result.append(
                                MoveEvent(
                                    timestamp=str(item.get("timestamp", "")),
                                    move=str(item.get("move", "")),
                                    wheel_grade=str(item.get("wheel_grade", "")),
                                    wheel_detail=str(item.get("wheel_detail", "")),
                                    seen_options=str(item.get("seen_options", "")),
                                    coords=str(item.get("coords", "")),
                                )
                            )
                except Exception:
                    result = []
            self._moves_cache[day_key] = result
            return list(result)

    def record_move(
        self,
        move: str,
        seen_options: str = "",
        coords: str = "",
        now: Optional[datetime.datetime] = None,
    ) -> MoveEvent:
        """Record a single tournament move with exact timestamp into today's day archive."""
        with self._lock:
            dt = now or self.now()
            dk = dt.strftime("%Y-%m-%d")
            self.ensure_day(dk)
            ev = MoveEvent(
                timestamp=dt.strftime("%Y-%m-%d %H:%M:%S"),
                move=move,
                seen_options=seen_options,
                coords=coords,
            )
            moves = self.load_moves(dk)
            moves.append(ev)
            self._moves_cache[dk] = moves
            atomic_write_json(self.moves_json_path(dk), [asdict(m) for m in moves])

            opt_part = f" | Görülenler: {seen_options}" if seen_options else ""
            coord_part = f" | Konum: {coords}" if coords else ""
            append_line_durable(self.moves_txt_path(dk), f"[{ev.timestamp}] {ev.move}{opt_part}{coord_part}\n")

            # Increment daily move counter
            st = self.get_stats(dk)
            low = move.lower()
            if "shoot" in low:
                st.clicks_shoot += 1
            elif "keep" in low:
                st.clicks_keep += 1
            else:
                st.clicks_pass_a += 1
            self._save_stats(st)
            return ev

    def record_wheel_result(
        self,
        grade: str,
        detail: str = "",
        now: Optional[datetime.datetime] = None,
        attach_to_last_move: bool = True,
    ) -> DailyStats:
        """Record a timing wheel outcome (PERFECT / GOOD / POOR) for today and attach to last move."""
        with self._lock:
            dt = now or self.now()
            dk = dt.strftime("%Y-%m-%d")
            self.ensure_day(dk)
            g = (grade or "POOR").upper()
            if g not in ("PERFECT", "GOOD"):
                g = "POOR"

            st = self.get_stats(dk)
            if g == "PERFECT":
                st.wheel_perfect += 1
            elif g == "GOOD":
                st.wheel_good += 1
            else:
                st.wheel_missed += 1
            self._save_stats(st)

            if attach_to_last_move:
                moves = self.load_moves(dk)
                if moves and not moves[-1].wheel_grade:
                    moves[-1].wheel_grade = g
                    moves[-1].wheel_detail = detail
                    self._moves_cache[dk] = moves
                    atomic_write_json(self.moves_json_path(dk), [asdict(m) for m in moves])
            return st

    def hourly_move_breakdown(self, day_key: str) -> List[Tuple[str, int, int, int]]:
        """Return sorted list of (hour_label '14:00', shoot, keep, pass_a) for active hours in day_key."""
        moves = self.load_moves(day_key)
        buckets: Dict[str, List[int]] = defaultdict(lambda: [0, 0, 0])
        for m in moves:
            h = m.hour_key
            low = m.move.lower()
            if "shoot" in low:
                buckets[h][0] += 1
            elif "keep" in low:
                buckets[h][1] += 1
            else:
                buckets[h][2] += 1
        out: List[Tuple[str, int, int, int]] = []
        for h in sorted(buckets.keys()):
            s, k, a = buckets[h]
            out.append((f"{h}:00", s, k, a))
        return out

    # ── Daily Match & Reward Mirrors ───────────────────────────────────────────
    def record_match_mirror(self, match_dict: dict, human_line: str, csv_row: list) -> str:
        """Mirror a finished match into `days/YYYY-MM-DD/matches.{json,txt,csv}` and update daily stats."""
        with self._lock:
            dk = extract_day_key(str(match_dict.get("timestamp", "")), fallback=self.today_key())
            self.ensure_day(dk)

            # Append to daily matches.json
            mpath = self.matches_json_path(dk)
            existing: list = []
            if os.path.exists(mpath):
                try:
                    with open(mpath, "r", encoding="utf-8") as f:
                        raw = json.load(f)
                    if isinstance(raw, list):
                        existing = raw
                except Exception:
                    existing = []
            existing.append(match_dict)
            atomic_write_json(mpath, existing)

            # Append human TXT
            append_line_durable(self.matches_txt_path(dk), human_line)

            # Append Excel UTF-8 BOM CSV
            cpath = self.matches_csv_path(dk)
            try:
                need_hdr = not os.path.exists(cpath) or os.path.getsize(cpath) == 0
                with open(cpath, "a", encoding="utf-8-sig", newline="") as f:
                    w = csv.writer(f, delimiter=";")
                    if need_hdr:
                        w.writerow(
                            [
                                "Tarih",
                                "Sonuç",
                                "Bizim Gol",
                                "Rakip Gol",
                                "Skor",
                                "Süre",
                                "Ödül Adı",
                                "Varyant",
                                "Adet",
                                "Perfect",
                                "Good",
                                "Poor",
                                "Shoot",
                                "Keep",
                                "Pass A",
                            ]
                        )
                    w.writerow(csv_row)
            except Exception:
                pass

            # Reconcile daily match counts
            st = self.get_stats(dk)
            st.matches_played = max(st.matches_played, len(existing))
            st.matches_won = max(st.matches_won, sum(1 for m in existing if m.get("result") == "WIN"))
            st.matches_lost = max(st.matches_lost, sum(1 for m in existing if m.get("result") == "LOSS"))
            self._save_stats(st)
            return dk

    def record_reward_mirror(self, reward_dict: dict, human_line: str) -> str:
        """Mirror a reward entry into `days/YYYY-MM-DD/rewards.{json,txt}` and update daily stats."""
        with self._lock:
            dk = extract_day_key(str(reward_dict.get("timestamp", "")), fallback=self.today_key())
            self.ensure_day(dk)

            rpath = self.rewards_json_path(dk)
            existing: list = []
            if os.path.exists(rpath):
                try:
                    with open(rpath, "r", encoding="utf-8") as f:
                        raw = json.load(f)
                    if isinstance(raw, list):
                        existing = raw
                except Exception:
                    existing = []
            existing.append(reward_dict)
            atomic_write_json(rpath, existing)
            append_line_durable(self.rewards_txt_path(dk), human_line)

            st = self.get_stats(dk)
            st.rewards_count = sum(max(1, int(x.get("quantity", 1))) for x in existing)
            self._save_stats(st)
            return dk

    def clear_day_matches(self, day_key: str) -> None:
        with self._lock:
            targets = self.list_days(include_today=True) if day_key == ALL_DAYS_KEY else [day_key]
            for dk in targets:
                atomic_write_json(self.matches_json_path(dk), [])
                for p in (self.matches_txt_path(dk), self.matches_csv_path(dk)):
                    if os.path.exists(p):
                        try:
                            with open(p, "w", encoding="utf-8") as f:
                                f.write("")
                        except Exception:
                            pass

    def clear_day_rewards(self, day_key: str) -> None:
        with self._lock:
            targets = self.list_days(include_today=True) if day_key == ALL_DAYS_KEY else [day_key]
            for dk in targets:
                atomic_write_json(self.rewards_json_path(dk), [])
                p = self.rewards_txt_path(dk)
                if os.path.exists(p):
                    try:
                        with open(p, "w", encoding="utf-8") as f:
                            f.write("")
                    except Exception:
                        pass
                st = self.get_stats(dk)
                st.rewards_count = 0
                self._save_stats(st)

    # ── One-Time Retroactive Migration of Existing Historical Files ────────────
    def _backfill_legacy_once(self) -> None:
        sentinel = os.path.join(self.days_root, ".backfilled_v1")
        if os.path.exists(sentinel):
            return

        logs_by_day: Dict[str, List[str]] = defaultdict(list)
        moves_by_day: Dict[str, List[MoveEvent]] = defaultdict(list)
        stats_by_day: Dict[str, DailyStats] = {}

        def _get_st(dk: str) -> DailyStats:
            if dk not in stats_by_day:
                stats_by_day[dk] = DailyStats(day_key=dk)
            return stats_by_day[dk]

        # 1) Split existing bot_runtime.log into per-day runtime.log + parse moves/wheels/events!
        legacy_log = os.path.join(self.data_dir, "bot_runtime.log")
        if os.path.exists(legacy_log):
            last_dk: Optional[str] = None
            try:
                with open(legacy_log, "r", encoding="utf-8", errors="ignore") as f:
                    for raw_ln in f:
                        ln = raw_ln.rstrip("\r\n")
                        if not ln.strip():
                            continue
                        m = _TS_PREFIX_RE.match(ln)
                        if m:
                            dk, hhmmss, body = m.group(1), m.group(2), m.group(3)
                            last_dk = dk
                            ts_full = f"{dk} {hhmmss}"
                        else:
                            if not last_dk:
                                continue
                            dk, body = last_dk, ln
                            ts_full = f"{dk} 00:00:00"

                        logs_by_day[dk].append(ln)
                        st = _get_st(dk)

                        mv = _MOVE_LINE_RE.search(body)
                        if mv:
                            move_name = mv.group(1)
                            seen_opts = (mv.group(2) or "").strip()
                            coords = (mv.group(3) or "").strip()
                            moves_by_day[dk].append(
                                MoveEvent(
                                    timestamp=ts_full,
                                    move=move_name,
                                    seen_options=seen_opts,
                                    coords=coords,
                                )
                            )
                            low = move_name.lower()
                            if "shoot" in low:
                                st.clicks_shoot += 1
                            elif "keep" in low:
                                st.clicks_keep += 1
                            else:
                                st.clicks_pass_a += 1
                            continue

                        wh = _WHEEL_LINE_RE.search(body)
                        if wh:
                            g_raw = wh.group(1).upper()
                            if g_raw.startswith("PERFECT"):
                                grade = "PERFECT"
                                st.wheel_perfect += 1
                            elif g_raw.startswith("GOOD"):
                                grade = "GOOD"
                                st.wheel_good += 1
                            else:
                                grade = "POOR"
                                st.wheel_missed += 1
                            if moves_by_day[dk] and not moves_by_day[dk][-1].wheel_grade:
                                moves_by_day[dk][-1].wheel_grade = grade
                            continue

                        if "Anti-AFK:" in body:
                            st.afk_jumps += 1
                        elif "Atlanıyor" in body or "güçsüz" in body.lower() and "çıkılıyor" in body.lower():
                            st.skipped_weak += 1
                        else:
                            pm = _PLAYTIME_CLAIMED_RE.search(body)
                            if pm:
                                st.playtime_rewards_count += int(pm.group(1))
            except Exception:
                pass

        # 2) Split existing match_history.json into per-day matches.{json,txt,csv}
        matches_by_day: Dict[str, List[dict]] = defaultdict(list)
        legacy_matches = os.path.join(self.data_dir, "match_history.json")
        if os.path.exists(legacy_matches):
            try:
                with open(legacy_matches, "r", encoding="utf-8") as f:
                    raw_m = json.load(f)
                if isinstance(raw_m, list):
                    for item in raw_m:
                        if not isinstance(item, dict):
                            continue
                        dk = extract_day_key(str(item.get("timestamp", "")))
                        matches_by_day[dk].append(item)
            except Exception:
                pass

        # 3) Split existing rewards_log.json into per-day rewards.{json,txt}
        rewards_by_day: Dict[str, List[dict]] = defaultdict(list)
        legacy_rewards = os.path.join(self.data_dir, "rewards_log.json")
        if os.path.exists(legacy_rewards):
            try:
                with open(legacy_rewards, "r", encoding="utf-8") as f:
                    raw_r = json.load(f)
                if isinstance(raw_r, list):
                    for item in raw_r:
                        if not isinstance(item, dict):
                            continue
                        dk = extract_day_key(str(item.get("timestamp", "")))
                        rewards_by_day[dk].append(item)
            except Exception:
                pass

        all_days = set(logs_by_day.keys()) | set(matches_by_day.keys()) | set(rewards_by_day.keys())
        for dk in sorted(all_days):
            d_path = self.day_dir(dk)
            os.makedirs(d_path, exist_ok=True)
            st = _get_st(dk)

            if logs_by_day.get(dk):
                try:
                    with open(self.runtime_log_path(dk), "w", encoding="utf-8") as f:
                        f.write("\n".join(logs_by_day[dk]) + "\n")
                except Exception:
                    pass

            mvs = moves_by_day.get(dk, [])
            if mvs:
                atomic_write_json(self.moves_json_path(dk), [asdict(x) for x in mvs])
                try:
                    with open(self.moves_txt_path(dk), "w", encoding="utf-8") as f:
                        for ev in mvs:
                            grd = f" | Çember: {ev.wheel_grade}" if ev.wheel_grade else ""
                            opt = f" | Görülenler: {ev.seen_options}" if ev.seen_options else ""
                            f.write(f"[{ev.timestamp}] {ev.move}{grd}{opt}\n")
                except Exception:
                    pass

            ms = matches_by_day.get(dk, [])
            if ms:
                atomic_write_json(self.matches_json_path(dk), ms)
                st.matches_played = max(st.matches_played, len(ms))
                st.matches_won = max(st.matches_won, sum(1 for x in ms if x.get("result") == "WIN"))
                st.matches_lost = max(st.matches_lost, sum(1 for x in ms if x.get("result") == "LOSS"))
                st.clicks_shoot = max(st.clicks_shoot, sum(int(x.get("moves_shoot", 0)) for x in ms))
                st.clicks_keep = max(st.clicks_keep, sum(int(x.get("moves_keep", 0)) for x in ms))
                st.clicks_pass_a = max(st.clicks_pass_a, sum(int(x.get("moves_pass_a", 0)) for x in ms))
                st.wheel_perfect = max(st.wheel_perfect, sum(int(x.get("wheel_perfect", 0)) for x in ms))
                st.wheel_good = max(st.wheel_good, sum(int(x.get("wheel_good", 0)) for x in ms))
                st.wheel_missed = max(st.wheel_missed, sum(int(x.get("wheel_missed", 0)) for x in ms))

                try:
                    with open(self.matches_txt_path(dk), "w", encoding="utf-8") as f:
                        for x in ms:
                            res_tr = (
                                "KAZANDI"
                                if x.get("result") == "WIN"
                                else ("KAYBETTİ" if x.get("result") == "LOSS" else "TAMAMLANDI")
                            )
                            os_v, op_v = x.get("our_score"), x.get("opp_score")
                            sc_t = f"{os_v} - {op_v}" if (os_v is not None and op_v is not None) else "—"
                            dm, ds = divmod(max(0, int(x.get("duration_sec", 0))), 60)
                            rname = x.get("reward_name", "")
                            raura = x.get("reward_aura", "")
                            rqty = max(1, int(x.get("reward_qty", 0) or 1))
                            rdisp = (
                                f"{rname} [{raura}] x{rqty}" if (rname and raura) else (f"{rname} x{rqty}" if rname else "—")
                            )
                            f.write(
                                f"[{x.get('timestamp', '')}] {res_tr:<10} | Skor: {sc_t:<7} | Süre: {dm:02d}:{ds:02d} "
                                f"| Ödül: {rdisp:<30} | Hamle(S/K/A): {x.get('moves_shoot', 0)}/{x.get('moves_keep', 0)}/{x.get('moves_pass_a', 0)}\n"
                            )
                except Exception:
                    pass

                try:
                    with open(self.matches_csv_path(dk), "w", encoding="utf-8-sig", newline="") as f:
                        w = csv.writer(f, delimiter=";")
                        w.writerow(
                            [
                                "Tarih",
                                "Sonuç",
                                "Bizim Gol",
                                "Rakip Gol",
                                "Skor",
                                "Süre",
                                "Ödül Adı",
                                "Varyant",
                                "Adet",
                                "Perfect",
                                "Good",
                                "Poor",
                                "Shoot",
                                "Keep",
                                "Pass A",
                            ]
                        )
                        for x in ms:
                            res_tr = (
                                "KAZANDI"
                                if x.get("result") == "WIN"
                                else ("KAYBETTİ" if x.get("result") == "LOSS" else "TAMAMLANDI")
                            )
                            os_v, op_v = x.get("our_score"), x.get("opp_score")
                            sc_t = f"{os_v} - {op_v}" if (os_v is not None and op_v is not None) else "—"
                            dm, ds = divmod(max(0, int(x.get("duration_sec", 0))), 60)
                            w.writerow(
                                [
                                    x.get("timestamp", ""),
                                    res_tr,
                                    "" if os_v is None else os_v,
                                    "" if op_v is None else op_v,
                                    sc_t,
                                    f"{dm:02d}:{ds:02d}",
                                    x.get("reward_name", ""),
                                    x.get("reward_aura", ""),
                                    x.get("reward_qty", "") if x.get("reward_name") else "",
                                    x.get("wheel_perfect", 0),
                                    x.get("wheel_good", 0),
                                    x.get("wheel_missed", 0),
                                    x.get("moves_shoot", 0),
                                    x.get("moves_keep", 0),
                                    x.get("moves_pass_a", 0),
                                ]
                            )
                except Exception:
                    pass

            rws = rewards_by_day.get(dk, [])
            if rws:
                atomic_write_json(self.rewards_json_path(dk), rws)
                st.rewards_count = sum(max(1, int(x.get("quantity", 1))) for x in rws)
                try:
                    with open(self.rewards_txt_path(dk), "w", encoding="utf-8") as f:
                        for x in rws:
                            aura_p = f" [{x.get('aura')}]" if x.get("aura") else ""
                            sc_p = f" | Skor: {x.get('score_text')}" if x.get("score_text") else ""
                            f.write(
                                f"[{x.get('timestamp', '')}] {x.get('name', 'Turnuva Ödülü')}{aura_p} x{max(1, int(x.get('quantity', 1)))}{sc_p}\n"
                            )
                except Exception:
                    pass

            self._save_stats(st)

        try:
            with open(sentinel, "w", encoding="utf-8") as f:
                f.write(f"backfilled_at={self.now().strftime('%Y-%m-%d %H:%M:%S')}\n")
        except Exception:
            pass
